import math
import os

from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QLabel,
    QMessageBox,
    QVBoxLayout
)
from qgis.core import (
    QgsFeature,
    QgsField,
    QgsGeometry,
    QgsPointXY,
    QgsProject,
    QgsRasterLayer,
    QgsRasterTransparency,
    QgsVectorLayer,
    QVariant
)

from .rc_import import RcOrthoImporter


class RcProfilImporter:

    GRUPPEN_NAME = "RC Profile"
    GRUPPEN_NAME_PUNKTE = "RC Tachy-Punkte"

    def __init__(self, iface=None):
        self.iface = iface
        self.basis = RcOrthoImporter(iface)

    def ausfuehren(self):
        img_file = self.bild_waehlen()
        worldfile = RcOrthoImporter.worldfile_finden(img_file)
        if worldfile is None:
            raise Exception(
                "Keine Worldfile gefunden. Die Worldfile muss neben dem "
                "Orthobild liegen und gleich heissen "
                "(z. B. Ortho.tif + Ortho.tfw)."
            )
        pixel_x, pixel_y = self.worldfile_lesen(worldfile)

        csv_datei = self.csv_waehlen(os.path.dirname(img_file))
        punkte = self.csv_lesen(csv_datei)
        if not punkte:
            raise Exception(
                "Die CSV enthaelt keine verwertbaren Punkte "
                "(Erwartet: P_Nr,X,Y,Z)."
            )

        grundhoehe, stationierung, spiegeln = self.parameter_fragen(
            punkte, pixel_x, pixel_y
        )

        profil_punkte = self.punkte_projizieren(punkte, spiegeln)

        crs = self.crs_fuer(img_file)

        self.punkt_layer_erzeugen(punkte, crs, csv_datei)
        self.profil_punkt_layer_erzeugen(profil_punkte, crs)
        layer = self.profil_layer_erzeugen(
            img_file, pixel_x, pixel_y, stationierung, grundhoehe, crs
        )

        if (
            QgsProject.instance().crs().isValid() is False
            or QgsProject.instance().crs().authid() != crs.authid()
        ):
            QgsProject.instance().setCrs(crs)

        if self.iface is not None and layer is not None:
            self.iface.setActiveLayer(layer)
            self.iface.zoomToActiveLayer()

        self.meldung_zeigen(
            img_file, punkte, profil_punkte,
            grundhoehe, stationierung, crs
        )

    def bild_waehlen(self):
        img_file, _ = QFileDialog.getOpenFileName(
            None,
            "RealityCapture-Profilbild wählen",
            "",
            RcOrthoImporter.BILD_FILTER if hasattr(
                RcOrthoImporter, "BILD_FILTER"
            ) else "*.tif *.tiff *.png *.jpg *.jpeg *.bmp *.gif *.jp2 *.j2k"
        )
        if not img_file:
            raise Exception("Kein Orthobild gewählt.")
        return img_file

    def csv_waehlen(self, startordner):
        csv_datei, _ = QFileDialog.getOpenFileName(
            None,
            "Tachy-Punkte wählen (CSV)",
            startordner,
            "CSV (*.csv);;Text (*.txt);;Alle Dateien (*.*)"
        )
        if not csv_datei:
            raise Exception("Keine CSV gewählt.")
        return csv_datei

    @staticmethod
    def worldfile_lesen(worldfile):
        with open(worldfile, "r", encoding="utf-8", errors="ignore") as f:
            zahlen = []
            for zeile in f:
                zeile = zeile.strip()
                if not zeile:
                    continue
                try:
                    zahlen.append(float(zeile))
                except ValueError:
                    continue
        if len(zahlen) < 6:
            raise Exception(
                "Worldfile ungueltig: weniger als 6 Zahlenwerte gefunden."
            )
        pixel_x = abs(zahlen[0])
        pixel_y = abs(zahlen[3])
        if pixel_x <= 0 or pixel_y <= 0:
            raise Exception("Worldfile ungueltig: Pixelgroesse ist null.")
        return pixel_x, pixel_y

    @staticmethod
    def csv_lesen(pfad):
        punkte = []
        with open(pfad, "r", encoding="utf-8", errors="ignore") as f:
            for zeile in f:
                teile = [t.strip() for t in zeile.strip().split(",")]
                if len(teile) < 4:
                    continue
                try:
                    x = float(teile[1])
                    y = float(teile[2])
                    z = float(teile[3])
                except ValueError:
                    continue
                punkte.append({
                    "nr": teile[0],
                    "x": x,
                    "y": y,
                    "z": z
                })
        return punkte

    def parameter_fragen(self, punkte, pixel_x, pixel_y):
        grundhoehe_standard = min(p["z"] for p in punkte)
        tiefster = min(punkte, key=lambda p: p["z"])

        dialog = QDialog(None)
        dialog.setWindowTitle("Profil-Parameter")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(
            "Grundhoehe (Unterkante des Profils):\n"
            "Voreinstellung: tiefster Tachy-Punkt "
            "({} mit z = {:.3f} m)".format(
                tiefster["nr"] or "--", grundhoehe_standard
            )
        ))
        spin_grundhoehe = QDoubleSpinBox(dialog)
        spin_grundhoehe.setRange(-1000.0, 10000.0)
        spin_grundhoehe.setDecimals(3)
        spin_grundhoehe.setSingleStep(0.01)
        spin_grundhoehe.setValue(grundhoehe_standard)
        spin_grundhoehe.setSuffix(" m")
        layout.addWidget(spin_grundhoehe)

        layout.addWidget(QLabel(
            "Stationierung der linken Bildkante "
            "(0 = Zaehlung beginnt am linken Rand):"
        ))
        spin_stationierung = QDoubleSpinBox(dialog)
        spin_stationierung.setRange(-1000.0, 10000.0)
        spin_stationierung.setDecimals(2)
        spin_stationierung.setSingleStep(0.1)
        spin_stationierung.setValue(0.0)
        spin_stationierung.setSuffix(" m")
        layout.addWidget(spin_stationierung)

        spiegeln = QCheckBox(
            "Punkt-Stationierung spiegeln "
            "(falls die Tachy-Punkte seitenverkehrt liegen)", dialog
        )
        spiegeln.setChecked(False)
        layout.addWidget(spiegeln)

        button = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel,
            parent=dialog
        )
        button.accepted.connect(dialog.accept)
        button.rejected.connect(dialog.reject)
        layout.addWidget(button)
        dialog.resize(440, 300)

        if dialog.exec_() != QDialog.Accepted:
            raise Exception("Vorgang abgebrochen")

        return (
            spin_grundhoehe.value(),
            spin_stationierung.value(),
            spiegeln.isChecked()
        )

    @staticmethod
    def punkte_projizieren(punkte, spiegeln):
        n = len(punkte)
        mx = sum(p["x"] for p in punkte) / n
        my = sum(p["y"] for p in punkte) / n
        sxx = sum((p["x"] - mx) ** 2 for p in punkte)
        syy = sum((p["y"] - my) ** 2 for p in punkte)
        sxy = sum(
            (p["x"] - mx) * (p["y"] - my) for p in punkte
        )
        theta = 0.5 * math.atan2(2 * sxy, sxx - syy)
        dx = math.cos(theta)
        dy = math.sin(theta)

        rohwerte = [
            (p["x"] - mx) * dx + (p["y"] - my) * dy for p in punkte
        ]
        minimum = min(rohwerte)
        maximum = max(rohwerte)

        ergebnis = []
        for punkt, roh in zip(punkte, rohwerte):
            if spiegeln:
                s = maximum - roh
            else:
                s = roh - minimum
            ergebnis.append({
                "nr": punkt["nr"],
                "stationierung": s,
                "z": punkt["z"]
            })
        return ergebnis

    def crs_fuer(self, img_file):
        rsortho = RcOrthoImporter.rsortho_finden(img_file)
        if rsortho:
            authid = RcOrthoImporter.epsg_aus_rsortho(rsortho)
            if authid:
                from qgis.core import QgsCoordinateReferenceSystem
                crs = QgsCoordinateReferenceSystem(authid)
                if crs.isValid():
                    return crs
        projekt = QgsProject.instance().crs()
        if projekt.isValid():
            return projekt
        return RcOrthoImporter(self.iface).crs_fragen()

    def punkt_layer_erzeugen(self, punkte, crs, csv_datei):
        layer = QgsVectorLayer(
            "Point?crs=" + crs.authid(),
            "Tachy-Punkte ({})".format(
                os.path.splitext(os.path.basename(csv_datei))[0]
            ),
            "memory"
        )
        provider = layer.dataProvider()
        provider.addAttributes([
            QgsField("P_Nr", QVariant.String),
            QgsField("X", QVariant.Double),
            QgsField("Y", QVariant.Double),
            QgsField("Z", QVariant.Double)
        ])
        layer.updateFields()
        for punkt in punkte:
            feat = QgsFeature(layer.fields())
            feat["P_Nr"] = punkt["nr"]
            feat["X"] = punkt["x"]
            feat["Y"] = punkt["y"]
            feat["Z"] = punkt["z"]
            feat.setGeometry(
                QgsGeometry.fromPointXY(
                    QgsPointXY(punkt["x"], punkt["y"])
                )
            )
            provider.addFeature(feat)
        layer.updateExtents()
        root = QgsProject.instance().layerTreeRoot()
        gruppe = root.findGroup(self.GRUPPEN_NAME_PUNKTE)
        if gruppe is None:
            gruppe = root.addGroup(self.GRUPPEN_NAME_PUNKTE)
        QgsProject.instance().addMapLayer(layer, False)
        gruppe.addLayer(layer)
        return layer

    def profil_punkt_layer_erzeugen(self, profil_punkte, crs):
        layer = QgsVectorLayer(
            "Point?crs=" + crs.authid(),
            "Tachy-Punkte (Profil)",
            "memory"
        )
        provider = layer.dataProvider()
        provider.addAttributes([
            QgsField("P_Nr", QVariant.String),
            QgsField("Stationierung", QVariant.Double),
            QgsField("Z", QVariant.Double)
        ])
        layer.updateFields()
        for punkt in profil_punkte:
            feat = QgsFeature(layer.fields())
            feat["P_Nr"] = punkt["nr"]
            feat["Stationierung"] = punkt["stationierung"]
            feat["Z"] = punkt["z"]
            feat.setGeometry(
                QgsGeometry.fromPointXY(
                    QgsPointXY(punkt["stationierung"], punkt["z"])
                )
            )
            provider.addFeature(feat)
        layer.updateExtents()
        root = QgsProject.instance().layerTreeRoot()
        gruppe = root.findGroup(self.GRUPPEN_NAME)
        if gruppe is None:
            gruppe = root.addGroup(self.GRUPPEN_NAME)
        QgsProject.instance().addMapLayer(layer, False)
        gruppe.addLayer(layer)
        return layer

    def profil_layer_erzeugen(
        self, img_file, pixel_x, pixel_y,
        stationierung, grundhoehe, crs
    ):
        from osgeo import gdal

        src = gdal.Open(img_file)
        if src is None:
            raise Exception(
                "Orthobild konnte nicht geoeffnet werden: " + img_file
            )
        breite_px = src.RasterXSize
        hoehe_px = src.RasterYSize

        vrt_pfad = os.path.splitext(img_file)[0] + "_profil.vrt"
        if os.path.isfile(vrt_pfad):
            os.remove(vrt_pfad)
        aux = vrt_pfad + ".aux.xml"
        if os.path.isfile(aux):
            os.remove(aux)

        treiber = gdal.GetDriverByName("VRT")
        vrt = treiber.CreateCopy(vrt_pfad, src)
        hoehe_m = hoehe_px * pixel_y
        vrt.SetGeoTransform((
            stationierung,
            pixel_x,
            0.0,
            grundhoehe + hoehe_m,
            0.0,
            -pixel_y
        ))
        vrt.FlushCache()
        vrt = None
        src = None

        layer = QgsRasterLayer(
            vrt_pfad,
            os.path.splitext(os.path.basename(img_file))[0] + " (Profil)"
        )
        if not layer.isValid():
            raise Exception(
                "Profil-Layer konnte nicht erzeugt werden: " + vrt_pfad
            )
        layer.setCrs(crs)

        renderer = layer.renderer()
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
            layer.triggerRepaint()

        root = QgsProject.instance().layerTreeRoot()
        gruppe = root.findGroup(self.GRUPPEN_NAME)
        if gruppe is None:
            gruppe = root.addGroup(self.GRUPPEN_NAME)
        QgsProject.instance().addMapLayer(layer, False)
        gruppe.addLayer(layer)
        return layer

    def meldung_zeigen(
        self, img_file, punkte, profil_punkte,
        grundhoehe, stationierung, crs
    ):
        msg = (
            "RealityCapture Profil-Import fuer QGIS, Version 2.8\n\n"
            "Orthobild: {}\n".format(os.path.basename(img_file))
            + "Tachy-Punkte: {}\n\n".format(len(punkte))
            + "Grundhoehe: {:.3f} m\n".format(grundhoehe)
            + "Stationierung links: {:.2f} m\n\n".format(stationierung)
            + "Erzeugte Layer:\n"
            "- Profilbild (X = laufende Meter, Y = Hoehe)\n"
            "- Tachy-Punkte (Profil): Punkte auf Stationierung/Hoehe\n"
            "- Tachy-Punkte (Original): UTM-Koordinaten\n\n"
            + "KBS: {}\n".format(crs.authid())
            + "Hinweis: Das Profil liegt als Pseudo-Koordinaten "
            "im Kartenbild. Das Koordinatenraster-Plugin "
            "laeuft dort wie gewohnt drueber."
        )
        QMessageBox.information(
            None,
            "RealityCapture Profil-Import",
            msg
        )
