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
    QgsLayerTreeLayer,
    QgsPointXY,
    QgsProject,
    QgsRasterLayer,
    QgsRasterTransparency,
    QgsRectangle,
    QgsVectorLayer
)

from .rc_import import RcOrthoImporter


class ProfilNachjustageDialog:

    SCHRITT = 0.01

    @staticmethod
    def nachjustieren(geaendert, abgeschlossen, parent=None):

        zustand = {"vx": 0.0, "vy": 0.0, "spiegeln": False}

        dialog = QDialog(parent)
        dialog.setWindowTitle("Punkte auf dem Profil justieren")
        dialog.setModal(False)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(
            "Karte frei bedienbar (zoomen/verschieben), "
            "während dieses Fenster offen ist.\n"
            "Tachy-Punkte relativ zum Profilbild verschieben.\n"
            "Pfeile: 1 Klick = 1 cm (gedrückt halten = wiederholt).\n"
            "Passt alles: einfach 'OK' klicken."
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

        def ok():
            dialog.close()
            abgeschlossen()

        def abbrechen():
            zustand["vx"] = 0.0
            zustand["vy"] = 0.0
            zustand["spiegeln"] = False
            geaendert(0.0, 0.0, False)
            dialog.close()
            abgeschlossen()

        button.accepted.connect(ok)
        button.rejected.connect(abbrechen)
        layout.addWidget(button)
        dialog.resize(380, 400)

        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        return dialog


class RcProfilImporter:

    GRUPPEN_NAME = "RC Profile"
    PUNKT_LAYER_NAME = "Passpunkte (Profil)"
    EINMESSUNG_LAYER_NAME = "Einmessung (Profil)"

    def __init__(self, iface=None):
        self.iface = iface
        self.dialog = None

    def punkte_quelle_lesen(self, pfad):
        if pfad.lower().endswith(".shp"):
            return self.shapefile_lesen(pfad)
        return self.csv_lesen(pfad)

    @staticmethod
    def plugin_version():
        try:
            metadata = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "metadata.txt"
            )
            with open(metadata, "r", encoding="utf-8") as f:
                for zeile in f:
                    if zeile.strip().lower().startswith("version="):
                        return zeile.strip().split("=", 1)[1].strip()
        except OSError:
            pass
        return "unbekannt"

    @staticmethod
    def shapefile_lesen(pfad):
        layer = QgsVectorLayer(pfad, "tachy_tmp", "ogr")
        if not layer.isValid():
            raise Exception(
                "Das Shapefile konnte nicht geoeffnet werden: " + pfad
            )
        feld_z = None
        feld_nr = None
        for name in layer.fields().names():
            klein = name.lower()
            if klein in ("z", "z_wert"):
                feld_z = name
            if feld_nr is None and klein in (
                "punkt_id", "p_nr", "punktnummer", "id"
            ):
                feld_nr = name
        if feld_z is None:
            for name in layer.fields().names():
                if name.lower() == "ohoehe":
                    feld_z = name
                    break
        if feld_z is None:
            for name in layer.fields().names():
                if name.lower() == "ehoehe":
                    feld_z = name
                    break
        if feld_z is None:
            raise Exception(
                "Im Shapefile wurde kein Hoehenfeld gefunden "
                "(erwartet: Z, oHoehe oder eHoehe)."
            )
        punkte = []
        for feature in layer.getFeatures():
            geom = feature.geometry()
            if geom is None or geom.isEmpty():
                continue
            punkt = geom.asPoint()
            nr = feature[feld_nr] if feld_nr else ""
            if nr is None:
                nr = ""
            punkte.append({
                "nr": str(nr),
                "x": punkt.x(),
                "y": punkt.y(),
                "z": float(feature[feld_z]),
                "pp": "_PP_" in str(nr).upper()
            })
        layer = None
        return punkte

    def ausfuehren(self, img_files, csv_datei):
        alle_punkte = self.punkte_quelle_lesen(csv_datei)
        if not alle_punkte:
            raise Exception(
                "Die Punktquelle enthaelt keine verwertbaren Punkte "
                "(CSV: P_Nr,X,Y,Z / Shapefile: Punktgeometrie + Z)."
            )
        punkte, ausreisser = self.ausreisser_filtern(alle_punkte)
        if not punkte:
            raise Exception(
                "Nach der Ausreisser-Filterung bleibt kein Punkt "
                "uebrig. Bitte die Tachy-CSV pruefen."
            )
        if len(ausreisser) == 1:
            print_log = (
                "1 Punkt als Ausreisser ignoriert: {}".format(
                    ", ".join(p["nr"] for p in ausreisser)
                )
            )
        elif ausreisser:
            print_log = (
                "{} Punkte als Ausreisser ignoriert: {}".format(
                    len(ausreisser),
                    ", ".join(p["nr"] for p in ausreisser)
                )
            )
        else:
            print_log = ""
        self.ausreisser_text = print_log

        bilder = []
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
            breite_m = self.bildbreite(img_file, pixel_x)
            box = self.rsortho_box_lesen(img_file)
            crs = self.crs_fuer(img_file)
            bilder.append({
                "img_file": img_file,
                "pixel_x": pixel_x,
                "pixel_y": pixel_y,
                "origin_x": origin_x,
                "origin_y": origin_y,
                "breite_m": breite_m,
                "box": box,
                "crs": crs
            })

        erste = bilder[0]
        modus, profil_punkte, anker_text, achse = (
            self.verankerung_bestimmen(punkte, erste)
        )
        auto = modus in ("box", "worldfile")

        grundhoehe_standard = min(p["z"] for p in punkte)
        tiefster = min(punkte, key=lambda p: p["z"])

        dialog = QDialog(None)
        dialog.setWindowTitle("Profil-Parameter")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(
            "Grundhoehe (Unterkante des Profils):\n"
            "Voreinstellung: tiefster vermessener Punkt "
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

        if auto:
            layout.addWidget(QLabel(
                "X-Platzierung: AUTOMATISCH exakt über die "
                "(rsortho-Box oder Worldfile).\nStationierung 0 = linke "
                "Bildkante. Globaler Versatz meist 0:"
            ))
        else:
            layout.addWidget(QLabel(
                "X-Platzierung: Schaetzung ueber die Punktkette "
                "(Worldfile passt NICHT zu den Punkten!).\n"
                "Stationierung der linken Bildkante "
                "(0 = Zaehlung am linken Rand):"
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
        dialog.resize(470, 320)

        if dialog.exec_() != QDialog.Accepted:
            raise Exception("Vorgang abgebrochen")

        grundhoehe = spin_grundhoehe.value()
        versatz = spin_stationierung.value()

        if auto:
            for bild in bilder:
                bild["xmin"] = (bild["origin_x"] - erste["origin_x"]) + versatz
        else:
            for bild in bilder:
                bild["xmin"] = versatz

        laenge = max(p["stationierung"] for p in profil_punkte)
        for punkt in profil_punkte:
            punkt["stationierung"] += versatz

        erste_crs = erste["crs"]

        profil_layer = []
        for bild in bilder:
            profil_layer.append(self.profil_layer_erzeugen(
                bild["img_file"], bild["pixel_x"], bild["pixel_y"],
                bild["xmin"], grundhoehe, bild["crs"]
            ))

        self.profil_punkt_layer_erzeugen(profil_punkte, erste_crs)

        if (
            QgsProject.instance().crs().isValid() is False
            or QgsProject.instance().crs().authid()
            != erste_crs.authid()
        ):
            QgsProject.instance().setCrs(erste_crs)

        self.auf_profil_zoomen(profil_layer)

        final = {"vx": 0.0, "vy": 0.0, "spiegeln": False}

        def geaendert(vx, vy, spiegeln):
            final["vx"] = vx
            final["vy"] = vy
            final["spiegeln"] = spiegeln
            self.profil_punkte_erneuern(
                profil_punkte, laenge, vx, vy, spiegeln, erste_crs
            )

        def abgeschlossen():
            self.meldung_zeigen(
                bilder, punkte, alle_punkte, profil_punkte, laenge,
                grundhoehe, versatz, erste_crs,
                auto, anker_text, final
            )

        parent = None
        if self.iface is not None:
            parent = self.iface.mainWindow()
        self.dialog = ProfilNachjustageDialog.nachjustieren(
            geaendert, abgeschlossen, parent
        )

    def ausreisser_filtern(self, punkte):
        if len(punkte) < 3:
            return list(punkte), []

        xs = sorted(p["x"] for p in punkte)
        ys = sorted(p["y"] for p in punkte)

        def median(werte):
            n = len(werte)
            mitte = n // 2
            if n % 2 == 1:
                return werte[mitte]
            return (werte[mitte - 1] + werte[mitte]) / 2.0

        med_x = median(xs)
        med_y = median(ys)

        abst = sorted(
            math.hypot(p["x"] - med_x, p["y"] - med_y)
            for p in punkte
        )
        med_abst = median(abst)
        schwell = max(med_abst * 5.0, 5.0)

        gute = []
        ausreisser = []
        for p in punkte:
            if (
                math.hypot(p["x"] - med_x, p["y"] - med_y) > schwell
            ):
                ausreisser.append(p)
            else:
                gute.append(p)
        if not gute:
            return list(punkte), []
        return gute, ausreisser

    def verankerung_bestimmen(self, punkte, erste):
        dx, dy = self.achse_berechnen(punkte)
        if dx < 0:
            dx, dy = -dx, -dy

        box = erste.get("box")
        if box is not None:
            mitte_x = sum(p["x"] for p in punkte) / len(punkte)
            mitte_y = sum(p["y"] for p in punkte) / len(punkte)
            box_abstand = math.hypot(
                box["cx"] - mitte_x, box["cy"] - mitte_y
            )
            if box_abstand < 50.0:
                profil_punkte = [
                    {
                        "nr": p["nr"],
                        "stationierung": (
                            (p["x"] - box["cx"]) * dx
                            + (p["y"] - box["cy"]) * dy
                            + box["w"] / 2
                        ),
                        "z": p["z"]
                    }
                    for p in punkte
                ]
                anker_text = (
                    "AUTOMATISCH EXAKT (rsortho-Box): Die "
                    "Rekonstruktions-Box aus der .rsortho passt zu "
                    "den Tachy-Punkten (Abstand {abstand:.2f} m). "
                    "Jeder Punkt wird per Projektion auf die "
                    "Wandachse exakt platziert. Punkte "
                    "seitenverkehrt: 'spiegeln' im Justierfenster."
                ).format(abstand=box_abstand)
                return "box", profil_punkte, anker_text, (dx, dy)

        if abs(dx) >= abs(dy):
            bild_x_min = erste["origin_x"]
            bild_x_max = erste["origin_x"] + erste["breite_m"]
            xs = [p["x"] for p in punkte]
            toleranz = erste["breite_m"] + 2.0
            if (
                max(xs) < bild_x_max + toleranz
                and min(xs) > bild_x_min - toleranz
            ):
                profil_punkte = [
                    {
                        "nr": p["nr"],
                        "stationierung": p["x"] - bild_x_min,
                        "z": p["z"]
                    }
                    for p in punkte
                ]
                anker_text = (
                    "AUTOMATISCH EXAKT (Worldfile): Worldfile-UTM und "
                    "Tachy-Punkte passen zusammen. Jeder Punkt sitzt "
                    "per Ostwert exakt an seiner Bildposition."
                )
                return "worldfile", profil_punkte, anker_text, (dx, dy)

        profil_punkte = self.punkte_projizieren(punkte, False)
        abstand = self.worldfile_punktabstand(punkte, erste)
        if abstand > 1000:
            abstand_text = "{:.1f} km".format(abstand / 1000)
        else:
            abstand_text = "{:.2f} m".format(abstand)
        anker_text = (
            "SCHAETZUNG (Punktkette): Weder die rsortho-Box noch "
            "die Worldfile passen zu den Tachy-Punkten "
            "(Worldfile-Abstand: {}). Automatische exakte "
            "Platzierung NICHT moeglich - bitte mit dem Steuerkreuz "
            "und 'spiegeln' nachjustieren.".format(abstand_text)
        )
        return "kette", profil_punkte, anker_text, (dx, dy)

    @staticmethod
    def rsortho_box_lesen(img_file):
        import re

        rsortho = RcOrthoImporter.rsortho_finden(img_file)
        if rsortho is None:
            return None
        try:
            with open(
                rsortho, "r", encoding="utf-8", errors="ignore"
            ) as f:
                txt = f.read()
        except OSError:
            return None

        centre = re.search(
            r"<centre>\s*([-\d.eE+]+)\s+([-\d.eE+]+)"
            r"\s+([-\d.eE+]+)\s*</centre>",
            txt
        )
        whd = re.search(
            r"<widthHeightDepth>\s*([-\d.eE+]+)\s+([-\d.eE+]+)"
            r"\s+([-\d.eE+]+)\s*</widthHeightDepth>",
            txt
        )
        if centre is None or whd is None:
            return None

        try:
            cx = float(centre.group(1))
            cy = float(centre.group(2))
            w = float(whd.group(1))
        except ValueError:
            return None

        if w <= 0:
            return None
        return {"cx": cx, "cy": cy, "w": w}


    @staticmethod
    def worldfile_punktabstand(punkte, erste):
        mitte_x = sum(p["x"] for p in punkte) / len(punkte)
        mitte_y = sum(p["y"] for p in punkte) / len(punkte)
        bild_mitte_x = erste["origin_x"] + erste["breite_m"] / 2
        return math.hypot(
            bild_mitte_x - mitte_x, erste["origin_y"] - mitte_y
        )

    @staticmethod
    def achse_berechnen(punkte):
        n = len(punkte)
        mx = sum(p["x"] for p in punkte) / n
        my = sum(p["y"] for p in punkte) / n
        sxx = sum((p["x"] - mx) ** 2 for p in punkte)
        syy = sum((p["y"] - my) ** 2 for p in punkte)
        sxy = sum(
            (p["x"] - mx) * (p["y"] - my) for p in punkte
        )
        theta = 0.5 * math.atan2(2 * sxy, sxx - syy)
        return math.cos(theta), math.sin(theta)

    @staticmethod
    def bildbreite(img_file, pixel_x):
        from osgeo import gdal

        src = gdal.Open(img_file)
        if src is None:
            raise Exception(
                "Orthobild konnte nicht geoeffnet werden: " + img_file
            )
        breite_m = src.RasterXSize * pixel_x
        src = None
        return breite_m

    def auf_profil_zoomen(self, profil_layer):
        if self.iface is None:
            return
        ausdehnung = None
        for layer in profil_layer:
            if ausdehnung is None:
                ausdehnung = QgsRectangle(layer.extent())
            else:
                ausdehnung.combineExtentWith(layer.extent())
        for name in (self.PUNKT_LAYER_NAME, self.EINMESSUNG_LAYER_NAME):
            for layer in QgsProject.instance().mapLayersByName(name):
                if ausdehnung is None:
                    ausdehnung = QgsRectangle(layer.extent())
                else:
                    ausdehnung.combineExtentWith(layer.extent())
        if ausdehnung is not None and not ausdehnung.isEmpty():
            canvas = self.iface.mapCanvas()
            canvas.setExtent(ausdehnung)
            canvas.refresh()
        if profil_layer:
            self.iface.setActiveLayer(profil_layer[0])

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
                    "z": z,
                    "pp": "_PP_" in teile[0].upper()
                })
        return punkte

    @staticmethod
    def punkte_projizieren(punkte, spiegeln):
        dx, dy = RcProfilImporter.achse_berechnen(punkte)
        n = len(punkte)
        mx = sum(p["x"] for p in punkte) / n
        my = sum(p["y"] for p in punkte) / n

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
        for name in (self.PUNKT_LAYER_NAME, self.EINMESSUNG_LAYER_NAME):
            for layer in QgsProject.instance().mapLayersByName(name):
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
                "z": punkt["z"] + vy,
                "pp": punkt.get("pp", False)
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

    def profil_punkt_layer_erzeugen(self, profil_punkte, crs):
        passpunkte = [
            p for p in profil_punkte if p.get("pp", False)
        ]
        einmessung = [
            p for p in profil_punkte if not p.get("pp", False)
        ]
        erstellt = []
        for name, punkte in (
            (self.EINMESSUNG_LAYER_NAME, einmessung),
            (self.PUNKT_LAYER_NAME, passpunkte)
        ):
            if not punkte:
                continue
            layer = QgsVectorLayer(
                "Point?crs=" + crs.authid(),
                name,
                "memory"
            )
            provider = layer.dataProvider()
            provider.addAttributes([
                QgsField("P_Nr", QVariant.String),
                QgsField("Stationierung", QVariant.Double),
                QgsField("Z", QVariant.Double)
            ])
            layer.updateFields()
            for punkt in punkte:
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
            gruppe.insertChildNode(0, QgsLayerTreeLayer(layer))
            erstellt.append(layer)
        return erstellt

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
        self, bilder, punkte, alle_punkte, profil_punkte, laenge,
        grundhoehe, versatz, crs, auto, anker_text, final
    ):
        xs = [p["x"] for p in punkte]
        ys = [p["y"] for p in punkte]
        zs = [p["z"] for p in punkte]
        stationen = [p["stationierung"] for p in profil_punkte]

        msg = (
            "RealityCapture Profil-Import fuer QGIS, Version {}\n\n".format(
                self.plugin_version()
            )
            + "Orthobilder: {}\n".format(len(bilder))
            + "Tachy-Punkte: {}".format(len(punkte))
        )
        if len(alle_punkte) != len(punkte):
            msg += " ({} ignoriert als Ausreisser)".format(
                len(alle_punkte) - len(punkte)
            )
        msg += (
            "\n\nX-Verankerung:\n{}\n\n".format(anker_text)
            + "Grundhoehe: {:.3f} m\n".format(grundhoehe)
            + "Stations-Versatz: {:.2f} m\n".format(versatz)
            + "Punktkette: {:.2f} m (Stationierung {:.2f} bis {:.2f})\n\n".format(
                laenge, min(stationen), max(stationen)
            )
            + "Diagnose:\n"
            "Tachy UTM (gueltig): X {:.2f} bis {:.2f}, "
            "Y {:.2f} bis {:.2f}, "
            "Z {:.3f} bis {:.3f}\n".format(
                min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)
            )
        )

        erste = bilder[0]
        msg += (
            "Worldfile 1: Ursprung X {:.2f}, Y {:.2f}, "
            "Bildbreite {:.2f} m\n".format(
                erste["origin_x"], erste["origin_y"], erste["breite_m"]
            )
        )
        if erste.get("box") is not None:
            msg += (
                "rsortho-Box: Mitte X {:.2f}, Y {:.2f}, "
                "Breite {:.3f} m\n".format(
                    erste["box"]["cx"], erste["box"]["cy"],
                    erste["box"]["w"]
                )
            )
        else:
            msg += (
                "rsortho-Box: NICHT GEFUNDEN - keine passende "
                ".rsortho neben dem Orthobild (gleicher Name wie das Bild "
                "oder 'ortho_projection' im Dateinamen).\n"
            )

        for bild in bilder:
            msg += "Bild: xmin = {:.2f} m ({})\n".format(
                bild["xmin"],
                os.path.basename(bild["img_file"])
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
