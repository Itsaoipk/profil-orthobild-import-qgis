import os
import re

from qgis.PyQt.QtCore import QSettings
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QLabel,
    QMessageBox,
    QVBoxLayout
)
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsProject,
    QgsRasterLayer,
    QgsRasterTransparency
)
from qgis.gui import QgsProjectionSelectionWidget

WORLDFILE_ENDUNGEN = (".tfw", ".jgw", ".pgw", ".bpw", ".gfw", ".wld")

BILD_FILTER = (
    "RealityCapture-Orthobilder "
    "(*.tif *.tiff *.png *.jpg *.jpeg *.bmp *.gif *.jp2 *.j2k)"
)


class RcOrthoImporter:

    EINSTELLUNG_CRS = "RcOrthoImporter/crs"
    GRUPPEN_NAME = "RealityCapture Orthobilder"
    STANDARD_CRS = "EPSG:25832"

    def __init__(self, iface=None):
        self.iface = iface

    def ausfuehren_mit_bildern(self, dateien):
        if not dateien:
            raise Exception("Keine Orthobilder gewählt.")

        worldfiles = {}
        fehlend = []
        for datei in dateien:
            worldfile = self.worldfile_finden(datei)
            if worldfile is None:
                fehlend.append(datei)
            else:
                worldfiles[datei] = worldfile

        if fehlend:
            raise Exception(
                "Keine Worldfile gefunden für:\n\n"
                + "\n".join(
                    " - " + os.path.basename(d) for d in fehlend
                )
                + "\n\nDie Worldfile muss neben dem Orthobild liegen und "
                "gleich heissen (z. B. Ortho.tif + Ortho.tfw)."
            )

        crs = self.crs_ermitteln(dateien)

        root = QgsProject.instance().layerTreeRoot()
        gruppe = root.addGroup(self.GRUPPEN_NAME)

        geladen = []
        for datei in dateien:
            layer = self.raster_laden(datei, crs)
            QgsProject.instance().addMapLayer(layer, False)
            gruppe.addLayer(layer)
            geladen.append(layer)

        if (
            QgsProject.instance().crs().isValid() is False
            or QgsProject.instance().crs().authid() != crs.authid()
        ):
            QgsProject.instance().setCrs(crs)

        if self.iface is not None and geladen:
            self.iface.setActiveLayer(geladen[0])
            self.iface.mapCanvas().zoomToFullExtent()

        self.meldung_zeigen(dateien, worldfiles, crs)

    @staticmethod
    def worldfile_finden(img_file):
        basis = os.path.splitext(img_file)[0]
        for endung in WORLDFILE_ENDUNGEN:
            kandidat = basis + endung
            if os.path.isfile(kandidat):
                return kandidat
        return None

    @staticmethod
    def rsortho_finden(img_file):
        basis_ohne_endung = os.path.splitext(img_file)[0]
        kandidat = basis_ohne_endung + ".rsortho"
        if os.path.isfile(kandidat):
            return kandidat
        ordner = os.path.dirname(img_file) or "."
        for name in sorted(os.listdir(ordner)):
            if not name.lower().endswith(".rsortho"):
                continue
            if name.lower() == os.path.basename(basis_ohne_endung).lower() + ".rsortho":
                continue
            kandidat = os.path.join(ordner, name)
            if "ortho_projection" in name.lower():
                return kandidat
        for name in sorted(os.listdir(ordner)):
            if not name.lower().endswith(".rsortho"):
                continue
            if "ortho_projection" in name.lower():
                continue
            return os.path.join(ordner, name)
        return None

    def crs_ermitteln(self, dateien):
        for datei in dateien:
            rsortho = self.rsortho_finden(datei)
            if rsortho is None:
                continue
            authid = self.epsg_aus_rsortho(rsortho)
            if authid:
                crs = QgsCoordinateReferenceSystem(authid)
                if crs.isValid():
                    QSettings().setValue(self.EINSTELLUNG_CRS, authid)
                    return crs

        settings = QSettings()
        letztes = settings.value(self.EINSTELLUNG_CRS, "", type=str)
        if letztes:
            crs = QgsCoordinateReferenceSystem(letztes)
            if crs.isValid():
                antwort = QMessageBox.question(
                    None,
                    "Koordinatensystem",
                    "Keine .rsortho-Datei gefunden.\n\n"
                    "Zuletzt verwendetes CRS erneut verwenden?\n\n"
                    + letztes,
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.Yes
                )
                if antwort == QMessageBox.Yes:
                    return crs

        return self.crs_fragen()

    @staticmethod
    def epsg_aus_rsortho(rsortho_datei):
        try:
            with open(
                rsortho_datei, "r", encoding="utf-8", errors="ignore"
            ) as f:
                txt = f.read()
        except OSError:
            return None
        treffer = re.search(r"epsg:\s*(\d+)", txt, re.IGNORECASE)
        if treffer is None:
            return None
        return "EPSG:" + treffer.group(1)

    def crs_fragen(self):
        dialog = QDialog(None)
        dialog.setWindowTitle("Koordinatensystem wählen")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(
            "In welchem Koordinatensystem liegen die Orthobilder?\n"
            "(Standard: ETRS89 / UTM 32N, EPSG:25832)"
        ))
        auswahl = QgsProjectionSelectionWidget(dialog)
        auswahl.setCrs(
            QgsCoordinateReferenceSystem(self.STANDARD_CRS)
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
        dialog.resize(420, 220)

        if dialog.exec_() != QDialog.Accepted:
            raise Exception("Vorgang abgebrochen")

        ziel_crs = auswahl.crs()
        if not ziel_crs.isValid():
            raise Exception("Kein gültiges Koordinatensystem gewählt")

        if merken.isChecked():
            QSettings().setValue(
                self.EINSTELLUNG_CRS, ziel_crs.authid()
            )
        return ziel_crs

    @staticmethod
    def raster_laden(img_file, ziel_crs):
        layer_name = os.path.basename(img_file)
        if os.path.splitext(img_file)[1].lower() in (".tif", ".tiff"):
            layer_name = os.path.splitext(layer_name)[0][:5]

        raster_layer = QgsRasterLayer(
            img_file,
            layer_name
        )
        if not raster_layer.isValid():
            raise Exception(
                "Orthobild konnte nicht geladen werden: " + img_file
            )
        raster_layer.setCrs(ziel_crs)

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

    def meldung_zeigen(self, dateien, worldfiles, crs):
        zeilen = []
        for datei in dateien:
            rsortho = self.rsortho_finden(datei)
            herkunft = (
                "CRS aus .rsortho" if rsortho
                else "CRS gemerkt/gewählt"
            )
            zeilen.append(
                "{}\n  Worldfile: {}\n  {}".format(
                    os.path.basename(datei),
                    os.path.basename(worldfiles[datei]),
                    herkunft
                )
            )

        msg = (
            "RealityCapture Ortho-Import für QGIS, Version 2.6\n\n"
            "Importierte Orthobilder: {}\n\n".format(len(dateien))
            + "\n".join(zeilen)
            + "\n\nKBS: {}\n".format(crs.authid())
            + "Layergruppe: {}\n".format(self.GRUPPEN_NAME)
            + "Weisse Bereiche werden transparent dargestellt."
        )

        QMessageBox.information(
            None,
            "RealityCapture Ortho-Import",
            msg
        )
