import math
import os
import re

from qgis.PyQt.QtCore import QSettings, QVariant
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QToolBar
from qgis.PyQt.QtWidgets import (
    QAction,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QInputDialog,
    QLabel,
    QMessageBox,
    QVBoxLayout
)
from qgis.core import (
    QgsFeature,
    QgsField,
    QgsGeometry,
    QgsMarkerSymbol,
    QgsPointXY,
    QgsProject,
    QgsRasterLayer,
    QgsRasterTransparency,
    QgsSingleSymbolRenderer,
    QgsVectorLayer,
    QgsCoordinateReferenceSystem
)
from qgis.gui import QgsProjectionSelectionWidget

PPB_MUSTER = {
    "BildZeilen": r"BildZeilen,(\d+)",
    "BildSpalten": r"BildSpalten,(\d+)",
    "BKS Ursprung": r"\{BKS,\{\{\{Ursprung,\{([^,]+),([^,]+),([^}]+)\}",
    "BildPos Ursprung": r"BildPos,\{\{\{Ursprung,\{([^,]+),([^,]+),([^}]+)\}"
}

XACHSE_MUSTER = r"xAchse,\{([^,]+),([^,]+),([^}]+)\}"
YACHSE_MUSTER = r"yAchse,\{([^,]+),([^,]+),([^}]+)\}"


class OrthoImportDialog:

    def __init__(self, iface):
        self.iface = iface
        self.aktion = None
        self.aktion_rc = None

    def initGui(self):

        import os
        icon_pfad = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "icon.svg"
        )
        icon = QIcon(icon_pfad) if os.path.exists(icon_pfad) else QIcon()

        # EIN Button/Menueeintrag -> Auswahlfenster AutoCad/AsBuilt vs. RealityCapture
        self.aktion = QAction(
            icon, "Profil-Ortho-Import",
            self.iface.mainWindow()
        )

        self.aktion.triggered.connect(self.quelle_waehlen)

        self.iface.addPluginToMenu(
            "Profil_Ortho_Import",
            self.aktion
        )
        # gemeinsame Profil-Workflow-Toolbar (alle Profil-Plugins in einer Reihe)
        tb = self.iface.mainWindow().findChild(QToolBar, "ProfilWorkflowToolBar")
        if tb is None:
            tb = self.iface.mainWindow().addToolBar("Profil-Workflow")
            tb.setObjectName("ProfilWorkflowToolBar")
        tb.addAction(self.aktion)


    def unload(self):

        if self.aktion:
            self.iface.removePluginMenu(
                "Profil_Ortho_Import",
                self.aktion
            )
            tb = self.iface.mainWindow().findChild(QToolBar, "ProfilWorkflowToolBar")
            if tb is not None:
                tb.removeAction(self.aktion)
        self.aktion = None
        self.aktion_rc = None

    def quelle_waehlen(self):
        """Auswahlfenster: AutoCad/AsBuilt oder RealityCapture? danach weiter."""
        box = QMessageBox(self.iface.mainWindow())
        box.setWindowTitle("Profil-Ortho-Import")
        box.setText("Welche Quelle soll importiert werden?")
        btn_asbuilt = box.addButton("AutoCad/AsBuilt", QMessageBox.AcceptRole)
        btn_rc = box.addButton("RealityCapture", QMessageBox.AcceptRole)
        box.addButton(QMessageBox.Cancel)
        box.exec_()
        if box.clickedButton() is btn_asbuilt:
            self.run()
        elif box.clickedButton() is btn_rc:
            self.run_rc()

    def run_rc(self):
        try:
            from .rc_import import RcOrthoImporter, BILD_FILTER
            from .rc_profil_import import RcProfilImporter

            img_files, _ = QFileDialog.getOpenFileNames(
                None,
                "RealityCapture-Orthobilder wählen",
                "",
                BILD_FILTER
            )
            if not img_files:
                raise Exception("Keine Orthobilder gewählt.")

            csv_datei, _ = QFileDialog.getOpenFileName(
                None,
                "Tachy-Punkte waehlen (CSV oder Shapefile) - "
                "Abbrechen fuer Flaechen-Modus",
                os.path.dirname(img_files[0]),
                "Punkte (*.csv *.txt *.shp);;CSV (*.csv);;"
                "Shapefile (*.shp);;Text (*.txt);;Alle Dateien (*.*)"
            )

            if csv_datei:
                praefix, bestaetigt = QInputDialog.getText(
                    self.iface.mainWindow(),
                    "Layer-Präfix",
                    "Präfix für Profilnägel, Aufmaß und Passpunkte:",
                    text=os.path.splitext(
                        os.path.basename(img_files[0])
                    )[0]
                )
                if not bestaetigt:
                    return
                importer = RcProfilImporter(
                    self.iface,
                    layer_prefix=praefix.strip()
                )
                importer.ausfuehren(img_files, csv_datei)
            else:
                importer = RcOrthoImporter(self.iface)
                importer.ausfuehren_mit_bildern(img_files)
        except Exception as fehler:
            QMessageBox.critical(
                None,
                "RealityCapture Ortho-Import",
                str(fehler)
            )

    def run(self):
        try:
            self.importieren()
        except Exception as fehler:
            QMessageBox.critical(
                None,
                "Profil_Ortho_Import",
                str(fehler)
            )

    def importieren(self):

        img_file, _ = QFileDialog.getOpenFileName(
            None,
            "Orthobild wählen",
            "",
            "*.tif *.tiff *.png *.jpg *.jpeg *.bmp *.gif *.jp2 *.j2k"
        )

        if not img_file:
            raise Exception("Kein Orthobild gewählt")

        ziel_crs = self.crs_festlegen()

        ppb_file, _ = QFileDialog.getOpenFileName(
            None,
            "PPB wählen",
            os.path.dirname(img_file),
            "*.ppb"
        )

        if not ppb_file:
            raise Exception("Keine PPB gewählt")

        prk_file = self.prk_fragen(os.path.dirname(ppb_file))

        txt = self.datei_lesen(ppb_file)

        ppb = self.ppb_lesen(txt)

        pixel_x, pixel_y, position_x, position_y, bildbreite, bildhoehe = \
            self.geometrie_berechnen(ppb)

        worldfile = self.worldfile_schreiben(
            img_file, pixel_x, pixel_y,
            position_x, position_y, bildhoehe
        )

        raster_layer = self.raster_laden(img_file, ziel_crs)

        count = 0

        if prk_file:
            count = self.passpunkte_laden(prk_file, ziel_crs)

        if (
            QgsProject.instance().crs().isValid() is False
            or QgsProject.instance().crs().authid() != ziel_crs.authid()
        ):
            QgsProject.instance().setCrs(ziel_crs)

        msg = f"""
PhoToPlan Profil-Ortho-Import für QGIS, Version 2.5

Position X = {position_x:.4f}
Position Y = {position_y:.4f}

Breite = {bildbreite:.4f}
Hoehe  = {bildhoehe:.4f}

Pixel X = {pixel_x:.10f}
Pixel Y = {pixel_y:.10f}

Passpunkte = {count}

Worldfile = {worldfile}

Weisse Bereiche werden transparent dargestellt.
"""

        QMessageBox.information(
            None,
            "PhoToPlan Profil-Ortho-Import für QGIS 2.3",
            msg
        )

    def crs_festlegen(self):

        settings = QSettings()
        letztes_crs_id = settings.value(
            "PhoToPlanImporter/crs", "", type=str
        )

        ziel_crs = None

        if letztes_crs_id:

            gemerkt = QgsCoordinateReferenceSystem.fromOgcWmsCrs(
                letztes_crs_id
            )

            antwort = QMessageBox.question(
                None,
                "Koordinatensystem",
                "Zuletzt verwendetes CRS erneut verwenden?\n\n"
                + letztes_crs_id,
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes
            )

            if antwort == QMessageBox.Yes:
                ziel_crs = gemerkt

        if ziel_crs is None or not ziel_crs.isValid():

            dialog = QDialog(None)
            dialog.setWindowTitle("Koordinatensystem wählen")

            layout = QVBoxLayout(dialog)

            hinweis = QLabel(
                "In welchem Koordinatensystem liegt das Orthobild?\n"
                "(z. B. ETRS89 / UTM oder das Projektkoordinatensystem "
                "aus PhoToPlan)"
            )
            layout.addWidget(hinweis)

            auswahl = QgsProjectionSelectionWidget(dialog)
            auswahl.setCrs(
                QgsCoordinateReferenceSystem("EPSG:31467")
            )
            layout.addWidget(auswahl)

            merken = QCheckBox("Für künftige Läufe merken", dialog)
            merken.setChecked(True)
            layout.addWidget(merken)

            button = QDialogButtonBox(
                QDialogButtonBox.Ok | QDialogButtonBox.Cancel,
                parent=dialog
            )
            button.accepted.connect(dialog.accept)
            button.rejected.connect(dialog.reject)
            layout.addWidget(button)

            dialog.resize(420, 200)

            if dialog.exec_() != QDialog.Accepted:
                raise Exception("Vorgang abgebrochen")

            ziel_crs = auswahl.crs()

            if merken.isChecked() and ziel_crs.isValid():
                settings.setValue(
                    "PhoToPlanImporter/crs", ziel_crs.authid()
                )

        if not ziel_crs.isValid():
            raise Exception("Kein gültiges Koordinatensystem gewählt")

        return ziel_crs

    def prk_fragen(self, startordner):

        QMessageBox.information(
            None,
            "Passpunkte",
            "Wählen Sie die passende PRK-Datei für das Orthobild aus "
            "oder drücken Sie 'Abbrechen', um ohne Passpunkte "
            "fortzufahren."
        )

        prk_file, _ = QFileDialog.getOpenFileName(
            None,
            "PRK wählen (optional)",
            startordner,
            "*.prk"
        )

        if not prk_file:

            antwort = QMessageBox.question(
                None,
                "Ohne Passpunkte",
                "Möchten Sie ohne Passpunkte fortfahren?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes
            )

            if antwort == QMessageBox.No:
                raise Exception("Vorgang abgebrochen")

        return prk_file or None

    @staticmethod
    def datei_lesen(pfad):

        with open(
            pfad,
            "r",
            encoding="utf-8",
            errors="ignore"
        ) as f:
            return f.read()

    @staticmethod
    def ppb_lesen(txt):

        werte = {}

        for name, muster in PPB_MUSTER.items():

            treffer = re.search(muster, txt)

            if treffer is None:
                raise Exception(
                    "PPB ungültig: '{}' nicht gefunden. Bitte prüfen, "
                    "ob die Datei von PhoToPlan exportiert wurde."
                    .format(name)
                )

            werte[name] = treffer

        xachsen = re.findall(XACHSE_MUSTER, txt)

        if len(xachsen) < 2:
            raise Exception(
                "PPB ungültig: xAchse-Einträge unvollständig. Bitte "
                "prüfen, ob die Datei von PhoToPlan exportiert wurde."
            )

        yachsen = re.findall(YACHSE_MUSTER, txt)

        if len(yachsen) < 2:
            raise Exception(
                "PPB ungültig: yAchse-Einträge unvollständig. Bitte "
                "prüfen, ob die Datei von PhoToPlan exportiert wurde."
            )

        werte["xachsen"] = xachsen
        werte["yachsen"] = yachsen

        return werte

    @staticmethod
    def geometrie_berechnen(ppb):

        bild_zeilen = int(ppb["BildZeilen"].group(1))
        bild_spalten = int(ppb["BildSpalten"].group(1))

        bks_x = float(ppb["BKS Ursprung"].group(1))
        bks_y = float(ppb["BKS Ursprung"].group(2))

        bks_ax = float(ppb["xachsen"][0][0])
        bks_ay = float(ppb["xachsen"][0][1])

        laenge = math.sqrt(bks_ax * bks_ax + bks_ay * bks_ay)

        if laenge == 0:
            raise Exception("PPB ungültig: xAchse hat Länge null")

        bks_ax /= laenge
        bks_ay /= laenge

        img_x = float(ppb["BildPos Ursprung"].group(1))
        img_y = float(ppb["BildPos Ursprung"].group(2))
        img_z = float(ppb["BildPos Ursprung"].group(3))

        vx = float(ppb["xachsen"][1][0])
        vy = float(ppb["xachsen"][1][1])
        vz = float(ppb["yachsen"][1][2])

        bildbreite = math.sqrt(vx * vx + vy * vy)
        bildhoehe = abs(vz)

        if bild_zeilen == 0 or bild_spalten == 0:
            raise Exception(
                "PPB ungültig: BildZeilen/BildSpalten sind null"
            )

        pixel_x = bildbreite / bild_zeilen
        pixel_y = bildhoehe / bild_spalten

        dx = img_x - bks_x
        dy = img_y - bks_y

        position_x = dx * bks_ax + dy * bks_ay
        position_y = img_z

        return pixel_x, pixel_y, position_x, position_y, bildbreite, bildhoehe

    @staticmethod
    def worldfile_schreiben(
        img_file, pixel_x, pixel_y,
        position_x, position_y, bildhoehe
    ):

        xmin = position_x
        ymax = position_y + bildhoehe

        ext = os.path.splitext(img_file)[1].lower()

        if ext == ".png":
            worldfile = os.path.splitext(img_file)[0] + ".pgw"
        elif ext in (".jpg", ".jpeg"):
            worldfile = os.path.splitext(img_file)[0] + ".jgw"
        elif ext == ".bmp":
            worldfile = os.path.splitext(img_file)[0] + ".bpw"
        elif ext in (".gif", ".jp2", ".j2k"):
            worldfile = os.path.splitext(img_file)[0] + ".gfw"
        else:
            worldfile = os.path.splitext(img_file)[0] + ".tfw"

        with open(worldfile, "w") as f:
            f.write("{}\n".format(pixel_x))
            f.write("0.0\n")
            f.write("0.0\n")
            f.write("{}\n".format(-pixel_y))
            f.write("{}\n".format(xmin))
            f.write("{}\n".format(ymax))

        return worldfile

    @staticmethod
    def raster_laden(img_file, ziel_crs):

        raster_layer = QgsRasterLayer(
            img_file,
            os.path.basename(img_file)
        )

        if not raster_layer.isValid():
            raise Exception(
                "Orthobild konnte nicht geladen werden: " + img_file
            )

        raster_layer.setCrs(ziel_crs)

        QgsProject.instance().addMapLayer(raster_layer)

        renderer = raster_layer.renderer()

        if renderer:

            transparency = QgsRasterTransparency()

            white = (
                QgsRasterTransparency.TransparentThreeValuePixel()
            )

            white.red = 255
            white.green = 255
            white.blue = 255
            white.percentTransparent = 100

            transparency.setTransparentThreeValuePixelList([white])

            renderer.setRasterTransparency(transparency)

            raster_layer.triggerRepaint()

        return raster_layer

    @staticmethod
    def passpunkte_laden(prk_file, ziel_crs):

        prk = OrthoImportDialog.datei_lesen(prk_file)
        prk = prk.replace("<br>", "\n")

        layer = QgsVectorLayer(
            "Point?crs=" + ziel_crs.authid(),
            "Passpunkte",
            "memory"
        )

        provider = layer.dataProvider()

        provider.addAttributes([
            QgsField("Nr", QVariant.Int),
            QgsField("LM", QVariant.Double),
            QgsField("Hoehe", QVariant.Double)
        ])

        layer.updateFields()

        count = 0

        for line in prk.splitlines():

            if "unverändert" not in line:
                continue

            teile = line.split()

            if len(teile) < 7:
                continue

            try:
                nr = int(teile[0])
                lm = float(teile[2])
                hoehe = float(teile[3])
            except (ValueError, IndexError):
                continue

            feat = QgsFeature(layer.fields())

            feat["Nr"] = nr
            feat["LM"] = lm
            feat["Hoehe"] = hoehe

            feat.setGeometry(
                QgsGeometry.fromPointXY(
                    QgsPointXY(lm, hoehe)
                )
            )

            provider.addFeature(feat)

            count += 1

        layer.updateExtents()

        symbol = QgsMarkerSymbol.createSimple({
            "name": "x",
            "color": "255, 0, 255",
            "outline_color": "255, 0, 255",
            "outline_width": "0.5",
            "size": "2.5"
        })
        layer.setRenderer(QgsSingleSymbolRenderer(symbol))

        QgsProject.instance().addMapLayer(layer)

        return count

