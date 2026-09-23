import math
import os

from qgis.PyQt.QtCore import QVariant, QTimer
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QGridLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout
)
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsFeature,
    QgsField,
    QgsGeometry,
    QgsPointXY,
    QgsProject,
    QgsRasterLayer,
    QgsRasterTransparency,
    QgsVectorLayer
)

from .rc_import import RcOrthoImporter


class ProfilNachjustageDialog:

    SCHRITT = 0.01

    @staticmethod
    def frage():
        antwort = QMessageBox.question(
            None,
            "Profil prüfen",
            "Liegen die Tachy-Punkte richtig auf dem Profilbild?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes
        )
        return antwort == QMessageBox.Yes

    @staticmethod
    def nachjustieren(geaendert):
        zustand = {"vx": 0.0, "vy": 0.0, "spiegeln": False}

        dialog = QDialog(None)
        dialog.setWindowTitle("Punkte auf dem Profil justieren")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(
            "Tachy-Punkte relativ zum Profilbild verschieben.\n"
            "Pfeile: 1 Klick = 1 cm (gedrückt halten = wiederholt)."
        ))

        spin_x = QDoubleSpinBox(dialog)
        spin_x.setRange(-1000.0, 1000.0)
        spin_x.setDecimals(2)
        spin_x.setSingleStep(1.0)
        spin_x.setSuffix(" cm")
        layout.addWidget(QLabel("Versatz X (Stationierung):"))
        layout.addWidget(spin_x)

        spin_y = QDoubleSpinBox(dialog)
        spin_y.setRange(-1000.0, 1000.0)
        spin_y.setDecimals(2)
        spin_y.setSingleStep(1.0)
        spin_y.setSuffix(" cm")
        layout.addWidget(QLabel("Versatz Y (Höhe):"))
        layout.addWidget(spin_y)

        spiegeln = QCheckBox(
            "Punkt-Reihe spiegeln (links/rechts tauschen)", dialog
        )
        layout.addWidget(spiegeln)

        kreuz = QGridLayout()
        pfeile = {}
        for name, zeichen in (
            ("links", "◀"), ("rechts", "▶"),
            ("oben", "▲"), ("unten", "▼")
        ):
            pfeil = QPushButton(zeichen)
            pfeil.setFixedSize(48, 36)
            pfeile[name] = pfeil
        kreuz.addWidget(pfeile["oben"], 0, 1)
        kreuz.addWidget(pfeile["links"], 1, 0)
        kreuz.addWidget(pfeile["rechts"], 1, 2)
        kreuz.addWidget(pfeile["unten"], 2, 1)
        layout.addLayout(kreuz)

        def ausloesen():
            spin_x.blockSignals(True)
            spin_x.setValue(zustand["vx"] * 100.0)
            spin_x.blockSignals(False)
            spin_y.blockSignals(True)
            spin_y.setValue(zustand["vy"] * 100.0)
            spin_y.blockSignals(False)
            spiegeln.blockSignals(True)
            spiegeln.setChecked(zustand["spiegeln"])
            spiegeln.blockSignals(False)
            geaendert(zustand["vx"], zustand["vy"], zustand["spiegeln"])

        def verschieben(dx, dy):
            zustand["vx"] = round(zustand["vx"] + dx, 4)
            zustand["vy"] = round(zustand["vy"] + dy, 4)
            ausloesen()

        def auto_wiederholung(pfeil, dx, dy):
            timer = QTimer(pfeil)
            timer.setInterval(100)

            def gedrückt():
                verschieben(dx, dy)
                timer.start()

            pfeil.pressed.connect(gedrückt)
            pfeil.released.connect(timer.stop)

        auto_wiederholung(pfeile["links"], -ProfilNachjustageDialog.SCHRITT, 0.0)
        auto_wiederholung(pfeile["rechts"], ProfilNachjustageDialog.SCHRITT, 0.0)
        auto_wiederholung(pfeile["oben"], 0.0, ProfilNachjustageDialog.SCHRITT)
        auto_wiederholung(pfeile["unten"], 0.0, -ProfilNachjustageDialog.SCHRITT)

        def x_geaendert(wert):
            zustand["vx"] = wert / 100.0
            geaendert(zustand["vx"], zustand["vy"], zustand["spiegeln"])

        def y_geaendert(wert):
            zustand["vy"] = wert / 100.0
            geaendert(zustand["vx"], zustand["vy"], zustand["spiegeln"])

        def spiegeln_geaendert(an):
            zustand["spiegeln"] = an
            geaendert(zustand["vx"], zustand["vy"], zustand["spiegeln"])

        spin_x.valueChanged.connect(x_geaendert)
        spin_y.valueChanged.connect(y_geaendert)
        spiegeln.toggled.connect(spiegeln_geaendert)

        button = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel,
            parent=dialog
        )
        button.accepted.connect(dialog.accept)
        button.rejected.connect(dialog.reject)
        layout.addWidget(button)
        dialog.resize(360, 380)

        if dialog.exec_() != QDialog.Accepted:
            zustand["vx"] = 0.0
            zustand["vy"] = 0.0
            zustand["spiegeln"] = False
            geaendert(0.0, 0.0, False)
            return 0.0, 0.0, False

        return zustand["vx"], zustand["vy"], zustand["spiegeln"]


class RcProfilImporter:

    GRUPPEN_NAME = "RC Profile"
    GRUPPEN_NAME_PUNKTE = "RC Tachy-Punkte"
    PUNKT_LAYER_NAME = "Tachy-Punkte (Profil)"

    def __init__(self, iface=None):
        self.iface = iface

    def ausfuehren(self, img_files, csv_datei):
        punkte = self.csv_lesen(csv_datei)
        if not punkte:
            raise Exception(
                "Die CSV enthaelt keine verwertbaren Punkte "
                "(Erwartet: P_Nr,X,Y,Z)."
            )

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

        button = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel,
            parent=dialog
        )
        button.accepted.connect(dialog.accept)
        button.rejected.connect(dialog.reject)
        layout.addWidget(button)
        dialog.resize(440, 260)

        if dialog.exec_() != QDialog.Accepted:
            raise Exception("Vorgang abgebrochen")

        grundhoehe = spin_grundhoehe.value()
        stationierung = spin_stationierung.value()

        profil_punkte = self.punkte_projizieren(punkte, False)
        laenge = max(p["stationierung"] for p in profil_punkte)

        erste_crs = None
        erste_worldfile = None
        profil_layer = []
        for img_file in img_files:
            worldfile = RcOrthoImporter.worldfile_finden(img_file)
            if worldfile is None:
                raise Exception(
                    "Keine Worldfile gefunden für "
                    + os.path.basename(img_file)
                    + ". Die Worldfile muss neben dem Orthobild liegen "
                    "und gleich heissen (z. B. Ortho.tif + Ortho.tfw)."
                )
            pixel_x, pixel_y, origin_x, origin_y = (
                self.worldfile_lesen(worldfile)
            )
            if erste_worldfile is None:
                erste_worldfile = (origin_x, origin_y)
            crs = self.crs_fuer(img_file)
            if erste_crs is None:
                erste_crs = crs
                self.punkt_layer_erzeugen(punkte, crs, csv_datei)
                self.profil_punkt_layer_erzeugen(
                    profil_punkte, crs
                )
            profil_layer.append(self.profil_layer_erzeugen(
                img_file, pixel_x, pixel_y,
                stationierung, grundhoehe, crs
            ))

        if (
            QgsProject.instance().crs().isValid() is False
            or QgsProject.instance().crs().authid()
            != erste_crs.authid()
        ):
            QgsProject.instance().setCrs(erste_crs)

        if self.iface is not None and profil_layer:
            self.iface.setActiveLayer(profil_layer[0])
            self.iface.zoomToActiveLayer()

        final = {"vx": 0.0, "vy": 0.0, "spiegeln": False}

        def geaendert(vx, vy, spiegeln):
            final["vx"] = vx
            final["vy"] = vy
            final["spiegeln"] = spiegeln
            self.profil_punkte_erneuern(
                profil_punkte, laenge, vx, vy, spiegeln, erste_crs
            )

        if not ProfilNachjustageDialog.frage():
            ProfilNachjustageDialog.nachjustieren(geaendert)

        self.meldung_zeigen(
            img_files, punkte, profil_punkte, laenge,
            grundhoehe, stationierung, erste_crs,
            erste_worldfile, final
        )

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
        a, b, c, d = zahlen[0], zahlen[1], zahlen[2], zahlen[3]
        pixel_x = math.hypot(a, b)
        pixel_y = math.hypot(c, d)
        if pixel_x <= 0 or pixel_y <= 0:
            raise Exception("Worldfile ungueltig: Pixelgroesse ist null.")
        if abs(b) > 1e-12 or abs(c) > 1e-12:
            raise Exception(
                "Die Worldfile enthaelt eine Rotation "
                "(Zeile 2/3 sind nicht null). RC-Profilbilder "
                "sind achsparallel – bitte pruefen, ob Worldfile "
                "und Orthobild zusammenpassen."
            )
        return pixel_x, pixel_y, zahlen[4], zahlen[5]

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

    def profil_punkte_erneuern(
        self, profil_punkte, laenge, vx, vy, spiegeln, crs
    ):
        for layer in QgsProject.instance().mapLayersByName(
            self.PUNKT_LAYER_NAME
        ):
            QgsProject.instance().removeMapLayer(layer.id())

        effektive = []
        for punkt in profil_punkte:
            if spiegeln:
                s = laenge - punkt["stationierung"]
            else:
                s = punkt["stationierung"]
            effektive.append({
                "nr": punkt["nr"],
                "stationierung": s + vx,
                "z": punkt["z"] + vy
            })
        self.profil_punkt_layer_erzeugen(effektive, crs)

    def crs_fuer(self, img_file):
        rsortho = RcOrthoImporter.rsortho_finden(img_file)
        if rsortho:
            authid = RcOrthoImporter.epsg_aus_rsortho(rsortho)
            if authid:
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
            self.PUNKT_LAYER_NAME,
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
        self, img_files, punkte, profil_punkte, laenge,
        grundhoehe, stationierung, crs, worldfile, final
    ):
        xs = [p["x"] for p in punkte]
        ys = [p["y"] for p in punkte]
        zs = [p["z"] for p in punkte]

        msg = (
            "RealityCapture Profil-Import fuer QGIS, Version 2.10\n\n"
            "Orthobilder: {}\n".format(len(img_files))
            + "Tachy-Punkte: {}\n\n".format(len(punkte))
            + "Grundhoehe: {:.3f} m\n".format(grundhoehe)
            + "Stationierung links: {:.2f} m\n".format(stationierung)
            + "Punktkette: {:.2f} m\n\n".format(laenge)
            + "Diagnose:\n"
            "Tachy UTM: X {:.2f} bis {:.2f}, Y {:.2f} bis {:.2f}\n".format(
                min(xs), max(xs), min(ys), max(ys)
            )
        )

        if worldfile is not None:
            mitte_x = (min(xs) + max(xs)) / 2
            mitte_y = (min(ys) + max(ys)) / 2
            abstand = math.hypot(
                worldfile[0] - mitte_x, worldfile[1] - mitte_y
            )
            msg += (
                "Worldfile-Ursprung: X {:.2f}, Y {:.2f}\n".format(
                    worldfile[0], worldfile[1]
                )
            )
            if abstand > 1000:
                msg += (
                    "WARNUNG: Worldfile liegt {:.1f} km von den "
                    "Tachy-Punkten entfernt - sie stammt vermutlich "
                    "von einem anderen Export!\n".format(abstand / 1000)
                )
            else:
                msg += (
                    "Worldfile liegt {:.2f} m neben den "
                    "Tachy-Punkten.\n".format(abstand)
                )

        msg += (
            "\nPunkt-Versatz: X {:.0f} cm, Y {:.0f} cm{}\n\n".format(
                final["vx"] * 100, final["vy"] * 100,
                ", gespiegelt" if final["spiegeln"] else ""
            )
            + "Hinweis: Das Profil liegt als Pseudo-Koordinaten "
            "im Kartenbild. Das Koordinatenraster-Plugin "
            "laeuft dort wie gewohnt drueber."
        )
        QMessageBox.information(
            None,
            "RealityCapture Profil-Import",
            msg
        )
