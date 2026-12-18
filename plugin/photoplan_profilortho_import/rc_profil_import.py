import math
import os
import re

from qgis.PyQt.QtCore import QSettings, Qt, QVariant
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QLabel,
    QMessageBox,
    QVBoxLayout
)
from qgis.core import (
    Qgis,
    QgsCoordinateReferenceSystem,
    QgsFeature,
    QgsField,
    QgsGeometry,
    QgsLayerTreeLayer,
    QgsMarkerSymbol,
    QgsPalLayerSettings,
    QgsPointXY,
    QgsProject,
    QgsRasterLayer,
    QgsRasterTransparency,
    QgsRectangle,
    QgsSingleSymbolRenderer,
    QgsSvgMarkerSymbolLayer,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsUnitTypes,
    QgsVectorFileWriter,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
    QgsWkbTypes
)
from qgis.gui import (
    QgsMapTool,
    QgsMapToolEmitPoint,
    QgsRubberBand,
    QgsVertexMarker
)

from .rc_import import RcOrthoImporter


class OrthoFeinjustageDrag(QgsMapTool):
    """Drag-Werkzeug fuer die Feinjustage: Verschieben per
    Gummiband-Drag (druecken -> ziehen -> loslassen), Drehen per
    Pivot-Drag (Drehpunkt anklicken, dann Referenzmarke an die
    Zielposition ziehen). Mit Live-Vorschau (QgsRubberBand)."""

    def __init__(self, canvas, verschiebe_rueckruf, dreh_rueckruf):
        QgsMapTool.__init__(self, canvas)
        self.verschiebe_rueckruf = verschiebe_rueckruf
        self.dreh_rueckruf = dreh_rueckruf
        self.modus = "verschieben"
        self.drag_aktiv = False
        self.start_punkt = None
        self.pivot = None
        self.band = None
        self.setCursor(Qt.CrossCursor)

    def band_erzeugen(self):
        if self.band is None:
            self.band = QgsRubberBand(
                self.canvas(), QgsWkbTypes.LineGeometry
            )
            self.band.setColor(QColor(255, 0, 0, 200))
            self.band.setWidth(2)
            self.band.setLineStyle(Qt.DashLine)
        return self.band

    def band_leeren(self):
        if self.band is not None:
            self.band.reset(QgsWkbTypes.LineGeometry)

    def band_entfernen(self):
        if self.band is not None:
            self.canvas().scene().removeItem(self.band)
            self.band = None

    def canvasPressEvent(self, event):
        punkt = self.toMapCoordinates(event.pos())
        self.drag_aktiv = True
        self.start_punkt = punkt
        if self.modus == "verschieben":
            self.band_erzeugen()
            self.band_leeren()
            self.band.addPoint(punkt)
        else:
            if self.pivot is None:
                self.pivot = punkt
                self.band_erzeugen()
                self.band_leeren()
                self.band.addPoint(punkt)
            else:
                self.band_leeren()
                self.band.addPoint(self.pivot)
                self.band.addPoint(punkt)

    def canvasMoveEvent(self, event):
        if not self.drag_aktiv or self.start_punkt is None:
            return
        punkt = self.toMapCoordinates(event.pos())
        if self.modus == "verschieben":
            self.band_leeren()
            self.band.addPoint(self.start_punkt)
            self.band.addPoint(punkt)
        elif self.pivot is not None:
            self.band_leeren()
            self.band.addPoint(self.pivot)
            self.band.addPoint(self.start_punkt)
            self.band.addPoint(punkt)

    def canvasReleaseEvent(self, event):
        if not self.drag_aktiv:
            return
        punkt = self.toMapCoordinates(event.pos())
        self.drag_aktiv = False
        try:
            if (
                self.modus == "verschieben"
                and self.start_punkt is not None
            ):
                self.verschiebe_rueckruf(self.start_punkt, punkt)
            elif self.modus == "drehen" and self.pivot is not None:
                self.dreh_rueckruf(self.pivot, self.start_punkt, punkt)
                self.pivot = None
        finally:
            self.band_leeren()
            self.start_punkt = None

    def deactivate(self):
        self.band_entfernen()
        self.drag_aktiv = False
        self.start_punkt = None
        self.pivot = None
        QgsMapTool.deactivate(self)


class OrthoFeinjustage:

    """Interaktive Ausrichtung des Orthobilds: verschieben per
    Gummischnur-Drag, bewusst OHNE Skalierung (wie das Georeferenzier-
    Werkzeug von QGIS, aber die Vermessungspunkte bleiben immer an
    ihrer exakten Position). Nach dem Import jederzeit wieder aufrufbar
    (Menueintrag), solange die QGIS-Sitzung laeuft."""

    @staticmethod
    def dreh_affin(px, py, theta):
        c, s = math.cos(theta), math.sin(theta)
        return (
            c, -s, px - c * px + s * py,
            s, c, py - s * px - c * py
        )

    @staticmethod
    def komponieren(outer, inner):
        a1, b1, c1, d1, e1, f1 = outer
        a2, b2, c2, d2, e2, f2 = inner
        return (
            a1 * a2 + b1 * d2,
            a1 * b2 + b1 * e2,
            a1 * c2 + b1 * f2 + c1,
            d1 * a2 + e1 * d2,
            d1 * b2 + e1 * e2,
            d1 * c2 + e1 * f2 + f1
        )

    @staticmethod
    def starten(
        importer, bilder, zustaende, abgeschlossen=None,
        zurueck_callback=None
    ):
        iface = importer.iface
        canvas = iface.mapCanvas() if iface else None
        if canvas is None or zustaende.get("transform") is None:
            QMessageBox.information(
                None,
                "Orthobild ausrichten",
                "Es liegt keine Ausrichtung vor (weniger als 2 Anker-"
                "Paare) - ein Ausrichten ist nicht moeglich."
            )
            if abgeschlossen:
                abgeschlossen()
            return None
        transform = zustaende["transform"]

        snapshot = {
            "affine": transform["affine"],
            "rotation_grad": transform.get("rotation_grad", 0.0),
            "vx": zustaende.get("vx", 0.0),
            "vy": zustaende.get("vy", 0.0),
            "fein_dreh": zustaende.get("fein_dreh", 0.0)
        }

        vorheriges_werkzeug = canvas.mapTool()

        dialog = QDialog(iface.mainWindow() if iface else None)
        dialog.setAttribute(Qt.WA_DeleteOnClose, True)
        dialog.setWindowFlags(
            dialog.windowFlags() | Qt.WindowStaysOnTopHint
        )
        dialog.setWindowTitle("Orthobild ausrichten")
        dialog.setModal(False)
        layout = QVBoxLayout(dialog)
        info = QLabel("")
        info.setWordWrap(True)
        layout.addWidget(info)
        status = QLabel("")
        status.setWordWrap(True)
        layout.addWidget(status)

        def status_aktualisieren():
            status.setText(
                "Aktuell: Verschiebung X {:+.1f} cm, Y {:+.1f} cm.\n"
                "Die Vermessungspunkte bleiben immer an ihrer exakten "
                "Position - nur das Orthobild wird angepasst.".format(
                    zustaende.get("vx", 0.0) * 100.0,
                    zustaende.get("vy", 0.0) * 100.0
                )
            )

        def neu_zeichnen():
            importer.orthobild_ersetzen(
                bilder, transform, zustaende,
                zustaende.get("vx", 0.0), zustaende.get("vy", 0.0)
            )
            status_aktualisieren()

        def info_aktualisieren():
            info.setText(
                "VERSCHIEBEN: Im Orthobild an einer Stelle DRUECKEN, "
                "mit gehaltener Taste an die Zielposition ZIEHEN "
                "(rote Gummischnur folgt dem Cursor) und LOSLASSEN - "
                "das Orthobild wandert genau um diese Strecke."
            )

        def ausnahme_anzeigen(titel, fehler):
            QMessageBox.critical(
                dialog, "Orthobild ausrichten",
                "{}: {}".format(titel, fehler)
            )

        def verschieben(von, zu):
            try:
                zustaende["vx"] = zustaende.get("vx", 0.0) + zu.x() - von.x()
                zustaende["vy"] = zustaende.get("vy", 0.0) + zu.y() - von.y()
                neu_zeichnen()
            except Exception as fehler:
                ausnahme_anzeigen("Verschieben fehlgeschlagen", fehler)

        def drehen(pivot, von, zu):
            try:
                w_von = math.atan2(
                    von.y() - pivot.y(), von.x() - pivot.x()
                )
                w_zu = math.atan2(
                    zu.y() - pivot.y(), zu.x() - pivot.x()
                )
                theta = w_zu - w_von
                if abs(theta) < 1e-9:
                    return
                transform["affine"] = OrthoFeinjustage.komponieren(
                    OrthoFeinjustage.dreh_affin(
                        pivot.x(), pivot.y(), theta
                    ),
                    transform["affine"]
                )
                transform["rotation_grad"] = (
                    transform.get("rotation_grad", 0.0)
                    + math.degrees(theta)
                )
                zustaende["fein_dreh"] = (
                    zustaende.get("fein_dreh", 0.0)
                    + math.degrees(theta)
                )
                neu_zeichnen()
            except Exception as fehler:
                ausnahme_anzeigen("Drehen fehlgeschlagen", fehler)

        werkzeug = OrthoFeinjustageDrag(canvas, verschieben, drehen)
        canvas.setMapTool(werkzeug)

        button = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel,
            parent=dialog
        )
        button.button(QDialogButtonBox.Ok).setText("Fertig")
        button.button(QDialogButtonBox.Cancel).setText("Zurueck")
        layout.addWidget(button)

        state = {"zurueck": False}

        def ok():
            dialog.close()

        def zurueck():
            state["zurueck"] = True
            transform["affine"] = snapshot["affine"]
            transform["rotation_grad"] = snapshot["rotation_grad"]
            zustaende["vx"] = snapshot["vx"]
            zustaende["vy"] = snapshot["vy"]
            zustaende["fein_dreh"] = snapshot["fein_dreh"]
            neu_zeichnen()
            dialog.close()
            if zurueck_callback:
                zurueck_callback()

        def geschlossen(*_args):
            try:
                canvas.setMapTool(vorheriges_werkzeug)
            except Exception:
                pass
            importer.dialog = None
            if abgeschlossen and not state["zurueck"]:
                abgeschlossen()

        button.accepted.connect(ok)
        button.rejected.connect(zurueck)
        dialog.finished.connect(geschlossen)
        dialog.resize(480, 200)
        status_aktualisieren()
        info_aktualisieren()
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        return dialog


class AnkerKlickWerkzeug(QgsMapToolEmitPoint):

    def __init__(self, canvas, klick_verarbeiten):
        QgsMapToolEmitPoint.__init__(self, canvas)
        self.klick_verarbeiten = klick_verarbeiten

    def canvasReleaseEvent(self, event):
        punkt = self.toMapCoordinates(event.pos())
        self.klick_verarbeiten(punkt)


class RcProfilImporter:

    GRUPPEN_NAME = "RC Profile"
    PP_LAYER_NAME = "Passpunkte"
    AUFMASS_LAYER_NAME = "Aufma\u00df Profil"
    NAGEL_LAYER_NAME = "Profiln\u00e4gel"
    PP_FARBE = "255, 0, 255"
    AUFMASS_FARBE = "0, 100, 255"
    NAGEL_MUSTER = re.compile(r"x(\d+)([A-Za-z])(?![0-9A-Za-z])", re.IGNORECASE)
    NAGEL_SVG_NAME = "profilnagel.svg"
    NAGEL_LABEL_GROESSE_M = 0.04

    @staticmethod
    def punkt_meta(nr, x, y, z):
        nagel = None
        m = RcProfilImporter.NAGEL_MUSTER.match(nr.strip())
        if m:
            nagel = m.group(1) + m.group(2).upper()
        return {
            "nr": nr,
            "x": x,
            "y": y,
            "z": z,
            "org_x": x,
            "org_y": y,
            "org_z": z,
            "nagel": nagel,
            "pp": nagel is None and "_PP_" in nr.upper()
        }

    def __init__(self, iface=None, layer_prefix=""):
        self.iface = iface
        self.dialog = None
        self.layer_prefix = layer_prefix.strip()

    def layer_name(self, name):
        if self.layer_prefix:
            return "{} {}".format(self.layer_prefix, name)
        return name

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

    z_feld_hinweis = None
    namen_hinweis = None

    def punkte_quelle_lesen(self, pfad):
        RcProfilImporter.namen_hinweis = None
        if pfad.lower().endswith(".shp"):
            return self.shapefile_lesen(pfad)
        return self.csv_lesen(pfad)

    @staticmethod
    def view_aus_shapefile(pfad):
        layer = QgsVectorLayer(pfad, "tachy_tmp_view", "ogr")
        if not layer.isValid():
            return None, None
        feld_namen = layer.fields().names()
        feld_view = None
        for name in feld_namen:
            if name.lower() == "view":
                feld_view = name
                break
        if feld_view is None:
            return None, None
        werte = []
        for feature in layer.getFeatures():
            wert = feature[feld_view]
            if wert is None:
                continue
            wert = str(wert).strip().upper()
            if wert in ("N", "E", "S", "W", "O") and wert not in werte:
                werte.append(wert)
        if not werte:
            return None, "fehlt"
        if len(werte) > 1:
            return None, "widerspruechlich"
        return werte[0], None

    @staticmethod
    def view_spiegelung(punkte, view):
        if view not in ("N", "E", "S", "W", "O"):
            return None
        n = len(punkte)
        if n < 2:
            return None
        mx = sum(p["x"] for p in punkte) / n
        my = sum(p["y"] for p in punkte) / n
        sxx = sum((p["x"] - mx) ** 2 for p in punkte)
        syy = sum((p["y"] - my) ** 2 for p in punkte)
        sxy = sum((p["x"] - mx) * (p["y"] - my) for p in punkte)
        if sxx + syy < 1e-12:
            return None
        theta = 0.5 * math.atan2(2 * sxy, sxx - syy)
        dx, dy = math.cos(theta), math.sin(theta)
        if dx < 0:
            dx, dy = -dx, -dy
        if abs(dx) < 1e-9 and abs(dy) < 1e-9:
            return None
        foto_v = {
            "N": (0.0, 1.0), "S": (0.0, -1.0),
            "E": (1.0, 0.0), "O": (1.0, 0.0),
            "W": (-1.0, 0.0)
        }[view]
        dot = foto_v[0] * dx + foto_v[1] * dy
        nx = foto_v[0] - dot * dx
        ny = foto_v[1] - dot * dy
        laenge = math.hypot(nx, ny)
        if laenge < 1e-6:
            return None
        blick = (-nx / laenge, -ny / laenge)
        foto_links = (-blick[1], blick[0])
        s = dx * foto_links[0] + dy * foto_links[1]
        if s > 0.2:
            return True
        if s < -0.2:
            return False
        return None

    @staticmethod
    def shapefile_lesen(pfad):
        layer = QgsVectorLayer(pfad, "tachy_tmp", "ogr")
        if not layer.isValid():
            raise Exception(
                "Das Shapefile konnte nicht geoeffnet werden: " + pfad
            )
        feld_namen = layer.fields().names()
        feld_z = None
        for kandidat in ("Z", "z_wert", "oHoehe", "eHoehe"):
            for name in feld_namen:
                if name.lower() == kandidat.lower():
                    feld_z = name
                    break
            if feld_z is not None:
                break
        feld_nr = None
        for name in feld_namen:
            klein = name.lower()
            if klein in (
                "punkt_id", "punktid", "p_nr", "punktnummer", "id",
                "point_no", "name", "punktname", "label", "nr"
            ):
                feld_nr = name
                break
        feld_nr_leer = False
        if feld_nr is not None:
            for feature in layer.getFeatures():
                wert = feature[feld_nr]
                if wert is not None and str(wert).strip() != "":
                    break
            else:
                feld_nr_leer = True
        if feld_z is None:
            raise Exception(
                "Im Shapefile wurde kein Hoehenfeld gefunden "
                "(erwartet: Z, oHoehe oder eHoehe)."
            )
        feld_org_z = None
        for name in feld_namen:
            if name.lower() == "org_z":
                feld_org_z = name
                break
        nummer_hint = 1
        namen_hintweis = None
        if feld_nr is None or feld_nr_leer:
            namen_hintweis = (
                "Hinweis: Die Attributtabelle enthaelt kein beschriftetes "
                "Punktnummern-Feld{}. Die Punkte wurden automatisch "
                "durchnummeriert (P_1, P_2, ...). Passpunkt- Kennungen "
                "( '_PP_' im Namen) koennen so nicht erkannt werden - "
                "im Anker-Fenster kannst du stattdessen beliebig 2-4 "
                "Punkte anklicken.".format(
                    " (Feld '{}' ist komplett leer)".format(feld_nr)
                    if feld_nr_leer else ""
                )
            )
        erste_zeile = next(iter(layer.getFeatures()), None)
        z_hinweis = None
        if erste_zeile is not None:
            try:
                z_probe = float(erste_zeile[feld_z])
            except (TypeError, ValueError):
                z_probe = None
            if z_probe is not None and z_probe > 100000.0:
                org_z_probe = None
                if feld_org_z is not None:
                    try:
                        org_z_probe = float(erste_zeile[feld_org_z])
                    except (TypeError, ValueError):
                        org_z_probe = None
                if org_z_probe is not None and org_z_probe <= 100000.0:
                    z_hinweis = (
                        "Hinweis: Das Hoehenfeld '{}' enthaelt Grosswerte "
                        "(bis {:.1f}, vermutlich Hochwerte, typisch fuer "
                        "transformierte profileAAR-Datensaetze wie '*_mod'). "
                        "Es wurde automatisch das Feld '{}' mit der "
                        "Original-Hoehe verwendet.".format(
                            feld_z, z_probe, feld_org_z
                        )
                    )
                    feld_z = feld_org_z
                else:
                    raise Exception(
                        "Im Hoehenfeld '{}' steht der Wert {:.1f} - das "
                        "sieht nach einer Koordinate (Rechts/Hoch) aus, "
                        "nicht nach einer Hoehe in m. Ein brauchbares "
                        "Feld 'org_z' (Original-Hoehe, profileAAR-Export) "
                        "wurde nicht gefunden. Bitte ein Feld mit der "
                        "echten Hoehe verwenden (Z, oHoehe, eHoehe oder "
                        "org_z). Vorsicht bei bereits transformierten "
                        "Datensaetzen (z. B. '*_mod')!".format(
                            feld_z, z_probe
                        )
                    )
        punkte = []
        for feature in layer.getFeatures():
            geom = feature.geometry()
            if geom is None or geom.isEmpty():
                continue
            punkt = geom.asPoint()
            nr = feature[feld_nr] if feld_nr and not feld_nr_leer else ""
            if nr is None:
                nr = ""
            nr = str(nr).strip() or "P_{}".format(nummer_hint)
            nummer_hint += 1
            z_wert = float(feature[feld_z])
            if z_wert > 100000.0:
                raise Exception(
                    "Im Hoehenfeld '{}' steht der Wert {:.1f} - das "
                    "sieht nach einer Koordinate (Rechts/Hoch) aus, "
                    "nicht nach einer Hoehe in m. Bitte ein Feld mit "
                    "der echten Hoehe verwenden (Z, oHoehe oder "
                    "eHoehe). Vorsicht bei bereits transformierten "
                    "Datensaetzen (z. B. '*_mod')!".format(
                        feld_z, z_wert
                    )
                )
            punkte.append(RcProfilImporter.punkt_meta(
                nr, punkt.x(), punkt.y(), z_wert
            ))
        layer = None
        RcProfilImporter.z_feld_hinweis = z_hinweis
        RcProfilImporter.namen_hinweis = namen_hintweis
        return punkte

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
                punkte.append(RcProfilImporter.punkt_meta(
                    teile[0], x, y, z
                ))
        return punkte

    @staticmethod
    def profileaar_export_erkannt(pfad):
        if not pfad.lower().endswith(".shp"):
            return False
        layer = QgsVectorLayer(pfad, "tachy_tmp_guard", "ogr")
        if not layer.isValid():
            return False
        namen = [n.lower() for n in layer.fields().names()]
        layer = None
        kern = ("x", "y", "z", "org_z", "distance", "was_used", "point_no")
        return all(n in namen for n in kern)

    def ausfuehren(self, img_files, csv_datei):
        if self.profileaar_export_erkannt(csv_datei):
            raise Exception(
                "profileAAR-Export erkannt (Schema x/y/z/org_z/distance/"
                "was_used/point_no, z. B. '*_mod'). Diese Datei wurde von "
                "profileAAR bereits in die Profilansicht transformiert. "
                "Der Import wuerde ein zweites Mal kippen - Abstaende "
                "waeren verzerrt (nachgemessen: bis 12 cm Abweichung). "
                "Bitte das Original-Vermessungs-Shapefile verwenden "
                "(vorbereitet wie fuer profileAAR: mit View-Feld N/E/S/W)."
            )
        alle_punkte = self.punkte_quelle_lesen(csv_datei)
        if not alle_punkte:
            raise Exception(
                "Die Punktquelle enthaelt keine verwertbaren Punkte "
                "(CSV: P_Nr,X,Y,Z / Shapefile: Punktgeometrie + Z)."
            )
        view = None
        view_hinweis = None
        if csv_datei.lower().endswith(".shp"):
            view, view_fehler = self.view_aus_shapefile(csv_datei)
            if view_fehler == "widerspruechlich":
                view_hinweis = (
                    "View-Feld: Widerspruch! Das Shapefile enthaelt "
                    "mehrere View-Werte (N/E/S/W) - die Ansichtsrichtung "
                    "muss fuer ein Profil einheitlich sein. Die "
                    "Ansicht kann nicht automatisch bestimmt werden, "
                    "der Klick-Anker entscheidet (wie bisher)."
                )
            elif view_fehler == "fehlt":
                view_hinweis = (
                    "View-Feld: vorhanden aber leer - die "
                    "Ansichtsrichtung kann nicht automatisch bestimmt "
                    "werden, der Klick-Anker entscheidet (wie bisher)."
                )
        punkte, ausreisser = self.ausreisser_filtern(alle_punkte)
        if not punkte:
            raise Exception(
                "Nach der Ausreisser-Filterung bleibt kein Punkt "
                "uebrig. Bitte die Punktquelle pruefen."
            )

        if not any(p.get("pp") for p in punkte):
            antwort = QMessageBox.question(
                None,
                "RealityCapture Profil-Import",
                "In der Punktquelle wurde kein Passpunkt erkannt "
                "(Kennung '_PP_' in der Punktnummer fehlt - typisch, "
                "wenn die Attributtabelle nicht beschriftet ist).\n\n"
                "Fortsetzen im Fallback-Modus? Dann gelten ALLE Punkte "
                "als Anker-Kandidaten: Du klickst im Anker-Fenster "
                "beliebige 2-4 gut verteilte Punkte an und ordnest sie "
                "im Orthobild zu. Nicht angeklickte Punkte landen im "
                "Layer '{}'.\n\n".format(
                    self.layer_name(self.AUFMASS_LAYER_NAME)
                )
                + "Mit 'Yes' fortfahren, mit 'No' abbrechen.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            if antwort != QMessageBox.Yes:
                raise Exception(
                    "Abgebrochen: Keine Passpunkte gefunden "
                    "(Punktnummer mit '_PP_'). Der Anker-Modus "
                    "benoetigt mindestens 2 Passpunkte."
                )
            for p in punkte:
                p["pp"] = True
            self.alle_punkte_anker = True
        else:
            self.alle_punkte_anker = False

        bilder = []
        for img_file in img_files:
            worldfile = RcOrthoImporter.worldfile_finden(img_file)
            if worldfile is None:
                raise Exception(
                    "Keine Worldfile gefunden f\u00fcr "
                    + os.path.basename(img_file)
                    + ". Die Worldfile muss neben dem Orthobild liegen "
                    "und gleich heissen (z. B. Ortho.tif + Ortho.tfw)."
                )
            pixel_x, pixel_y, _origin_x, _origin_y, rotation = (
                self.worldfile_lesen(worldfile)
            )
            crs = self.crs_fuer(img_file)
            bilder.append({
                "img_file": img_file,
                "pixel_x": pixel_x,
                "pixel_y": pixel_y,
                "crs": crs,
                "rotation": rotation
            })

        rotationen = [abs(b["rotation"]) for b in bilder]
        if rotationen and max(rotationen) > 10.0:
            antwort = QMessageBox.question(
                None,
                "RealityCapture Profil-Import",
                "Die Worldfile enthaelt eine kraeftige Rotation "
                "(maximal {:+.2f} Grad). Das kann auf einen "
                "Export-Mix (Worldfile passt nicht zum Orthobild) "
                "hindeuten.\n\n"
                "Der Anker-Modus gleicht eine Rotation automatisch "
                "aus - Fortsetzen ist moeglich.\n\n"
                "Mit 'Yes' fortfahren, mit 'No' abbrechen.".format(
                    max(b["rotation"] for b in bilder)
                ),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            if antwort != QMessageBox.Yes:
                raise Exception(
                    "Abgebrochen: Die Worldfile-Rotation (ueber "
                    "10 Grad) wurde nicht bestaetigt. Bitte pruefen, "
                    "ob Worldfile und Orthobild zusammenpassen."
                )

        grundhoehe_standard = min(p["z"] for p in punkte)
        tiefster = min(punkte, key=lambda p: p["z"])

        rotation_hinweis = max(
            (abs(b["rotation"]), b["rotation"]) for b in bilder
        )[1]

        dialog = QDialog(
            self.iface.mainWindow() if self.iface else None
        )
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

        if view is not None:
            layout.addWidget(QLabel(
                "Blickrichtung (View-Feld): {}\n"
                "Die Punkt-Reihe wird automatisch an die "
                "Foto-Ansicht angepasst (falls noetig gespiegelt), "
                "BEVOR das Bild verankert wird.".format(view)
            ))
        elif view_hinweis is not None:
            layout.addWidget(QLabel(view_hinweis))

        if abs(rotation_hinweis) >= 0.05:
            layout.addWidget(QLabel(
                "Worldfile-Rotation: {:+.2f} Grad\n"
                "(Die Reconstruction Region steht nicht achsparallel "
                "im UTM-Raster - RC schreibt die Box-Neigung in die "
                "Worldfile. Harmlos: Der Anker-Modus gleicht die "
                "Neigung beim Ausrichten automatisch aus.)".format(
                    rotation_hinweis
                )
            ))

        layout.addWidget(QLabel(
            "Danach: ANKER-MODUS (wie Georeferenzieren).\n"
            "1. Klick: Passpunkt im Punkt-Layer anklicken\n"
            "   (wird automatisch erkannt/snappt).\n"
            "2. Klick: Stelle im Orthobild anklicken, wo der\n"
            "   Passpunkt liegen soll.\n"
            "Ab 3 Paaren: 'Ausrichten' - das Orthobild wird exakt\n"
            "an die Vermessungspunkte angepasst (Rotation, Massstab,\n"
            "ggf. Spiegelung). Punktkoordinaten bleiben unveraendert."
        ))

        button = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel,
            parent=dialog
        )
        button.accepted.connect(dialog.accept)
        button.rejected.connect(dialog.reject)
        layout.addWidget(button)
        dialog.resize(480, 320)

        if dialog.exec_() != QDialog.Accepted:
            raise Exception("Vorgang abgebrochen")

        grundhoehe = spin_grundhoehe.value()

        xmin = 0.0
        for bild in bilder:
            bild["xmin"] = xmin
            bild["breite"] = self.bildbreite(
                bild["img_file"], bild["pixel_x"]
            )
            bild["hoehe_m"] = self.bildhoehe(
                bild["img_file"], bild["pixel_y"]
            )
            xmin += bild["breite"]
        bildbreite_gesamt = xmin
        bildhoehe_gesamt = max(b["hoehe_m"] for b in bilder)

        spiegel_vorab = self.view_spiegelung(punkte, view) if view else None

        if spiegel_vorab is not None:
            punkte = self.punkte_lr_spiegeln(punkte, spiegel_vorab)

        basis_punkte = self.stationierung_schaetzen(punkte)
        laenge = max(p["stationierung"] for p in basis_punkte)

        erste_crs = bilder[0]["crs"]

        profil_layer = []
        for bild in bilder:
            profil_layer.append(self.profil_layer_erzeugen(
                bild["img_file"], bild["pixel_x"], bild["pixel_y"],
                bild["xmin"], grundhoehe, bild["crs"]
            ))

        if (
            QgsProject.instance().crs().isValid() is False
            or QgsProject.instance().crs().authid()
            != erste_crs.authid()
        ):
            QgsProject.instance().setCrs(erste_crs)

        zustaende = {
            "grundhoehe": grundhoehe,
            "laenge": laenge,
            "punkt_ordner": os.path.dirname(csv_datei) if csv_datei else None,
            "vx": 0.0,
            "vy": 0.0,
            "anker": [],
            "transform": None,
            "view": view,
            "spiegel_vorab": spiegel_vorab,
            "profil_layer": list(profil_layer)
        }

        self.punkte_aktualisieren(
            basis_punkte, zustaende, erste_crs
        )
        self.auf_profil_zoomen(profil_layer)

        if self.iface is None:
            raise Exception(
                "Der Anker-Modus benoetigt die QGIS-Kartenansicht, "
                "sie ist hier aber nicht verfuegbar."
            )
        self.anker_starten(basis_punkte, bilder, zustaende, erste_crs)

    def anker_starten(self, basis_punkte, bilder, zustaende, crs):
        canvas = self.iface.mapCanvas()
        pp_punkte = [p for p in basis_punkte if p.get("pp")]
        if not pp_punkte:
            raise Exception(
                "Keine Passpunkte gefunden - der Anker-Modus "
                "benoetigt Passpunkte im Punkt-Layer."
            )

        vorheriges_werkzeug = canvas.mapTool()

        self.anker_dialog = QDialog(self.iface.mainWindow())
        dialog = self.anker_dialog
        dialog.setWindowFlags(
            dialog.windowFlags() | Qt.WindowStaysOnTopHint
        )
        dialog.setWindowTitle("Anker: Passpunkte zuordnen")
        dialog.setModal(False)
        layout = QVBoxLayout(dialog)
        info = QLabel("")
        info.setWordWrap(True)
        layout.addWidget(info)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel,
            parent=dialog
        )
        buttons.button(QDialogButtonBox.Ok).setText("Ausrichten")
        buttons.button(QDialogButtonBox.Ok).setEnabled(False)
        buttons.button(QDialogButtonBox.Cancel).setText("Abbrechen")

        layout.addWidget(buttons)

        paare = []
        phase = {"schritt": "passpunkt"}
        gewaehlt = {"nr": None}
        marker = []

        view = zustaende.get("view")
        spiegel_vorab = zustaende.get("spiegel_vorab")
        pp_kollinear = self.kollinearitaet_pruefen(pp_punkte)

        def marker_entfernen():
            while marker:
                canvas.scene().removeItem(marker.pop())

        def info_aktualisieren():
            if phase["schritt"] == "bezugspunkt":
                info.setText(
                    "Passpunkt '{}' gewaehlt.\n"
                    "Klicke jetzt die Stelle im Orthobild an, an der "
                    "dieser Passpunkt liegen soll.".format(gewaehlt["nr"])
                )
            else:
                text = (
                    "{}. Paar: Klicke einen Passpunkt im Punkt-Layer an "
                    "(es wird automatisch auf den naechsten Passpunkt "
                    "gesnappt).\n"
                    "Zugeordnete Paare: {}.".format(
                        len(paare) + 1, len(paare)
                    )
                )
                if len(paare) >= 3:
                    text += (
                        "\nWeitere Paare moeglich - oder 'Ausrichten' "
                        "klicken."
                    )
                if view is not None and spiegel_vorab is not None:
                    text += (
                        "\nBlickrichtung (View-Feld): {} - die "
                        "Punkt-Reihe wurde automatisch an die Foto-Ansicht "
                        "angepasst{}.".format(
                            view,
                            " (links/rechts gespiegelt)"
                            if spiegel_vorab else ""
                        )
                    )
                if pp_kollinear:
                    text += (
                        "\nWARNUNG: Die Passpunkte liegen fast auf "
                        "einer Geraden - die Spiegelungs-Erkennung "
                        "aus den Klicks kann mehrdeutig sein. "
                        "Bei unerwartetem Ergebnis Passpunkte anklicken, "
                        "die weiter auseinander liegen (verschiedene "
                        "Hoehen), oder das View-Feld im Shapefile "
                        "pflegen."
                    )
                info.setText(text)

        def klick_verarbeiten(punkt):
            if phase["schritt"] == "passpunkt":
                toleranz = max(
                    canvas.mapUnitsPerPixel() * 15.0, 0.001
                )
                bester = None
                beste_dist = toleranz
                for p in pp_punkte:
                    if any(
                        paar["nr"] == p["nr"] for paar in paare
                    ):
                        continue
                    dist = math.hypot(
                        punkt.x() - p["stationierung"],
                        punkt.y() - p["z"]
                    )
                    if dist < beste_dist:
                        beste_dist = dist
                        bester = p
                if bester is None:
                    info.setText(
                        "Kein Passpunkt in der Naehe gefunden.\n"
                        "Bitte naeher zoomen und direkt auf oder neben "
                        "einen Passpunkt klicken."
                    )
                    return
                gewaehlt["nr"] = bester["nr"]
                phase["schritt"] = "bezugspunkt"
                m = QgsVertexMarker(canvas)
                m.setCenter(
                    QgsPointXY(bester["stationierung"], bester["z"])
                )
                m.setColor(QColor(255, 0, 0))
                m.setIconSize(8)
                m.setPenWidth(2)
                marker.append(m)
                info_aktualisieren()
            else:
                paare.append({
                    "nr": gewaehlt["nr"],
                    "x": punkt.x(),
                    "y": punkt.y()
                })
                m = QgsVertexMarker(canvas)
                m.setCenter(punkt)
                m.setColor(QColor(0, 120, 255))
                m.setIconType(QgsVertexMarker.ICON_CROSS)
                m.setIconSize(10)
                m.setPenWidth(2)
                marker.append(m)
                gewaehlt["nr"] = None
                phase["schritt"] = "passpunkt"
                if len(paare) >= 3:
                    buttons.button(QDialogButtonBox.Ok).setEnabled(True)
                info_aktualisieren()

        self.anker_werkzeug = AnkerKlickWerkzeug(
            canvas, klick_verarbeiten
        )
        canvas.setMapTool(self.anker_werkzeug)

        def fertig():
            if len(paare) < 2:
                return
            zustaende["anker"] = list(paare)
            zustaende["vx"] = 0.0
            zustaende["vy"] = 0.0
            if getattr(self, "alle_punkte_anker", False):
                geklickt = {paar["nr"] for paar in paare}
                for p in basis_punkte:
                    p["pp"] = p["nr"] in geklickt

            transform_bild = self.bild_an_punkte_fitten(
                basis_punkte, paare, bilder, zustaende["grundhoehe"]
            )
            zustaende["transform"] = transform_bild

            if transform_bild is not None:
                self.orthobild_ersetzen(
                    bilder, transform_bild, zustaende
                )

            self.punkte_aktualisieren(basis_punkte, zustaende, crs)

            marker_entfernen()
            canvas.setMapTool(vorheriges_werkzeug)
            self.anker_werkzeug = None
            buttons.button(QDialogButtonBox.Ok).setEnabled(False)
            buttons.button(QDialogButtonBox.Cancel).setEnabled(False)
            dialog.close()

            parent = self.iface.mainWindow()

            def abgeschlossen():
                self.meldung_zeigen(bilder, basis_punkte, zustaende)

            def zurueck_neu():
                self.anker_starten(basis_punkte, bilder, zustaende, crs)

            self.dialog = OrthoFeinjustage.starten(
                self, bilder, zustaende, abgeschlossen, zurueck_neu
            )

        def abbrechen():
            marker_entfernen()
            canvas.setMapTool(vorheriges_werkzeug)
            self.anker_werkzeug = None
            dialog.close()

        buttons.accepted.connect(fertig)
        buttons.rejected.connect(abbrechen)
        dialog.resize(480, 240)
        info_aktualisieren()
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    @staticmethod
    def aehnlichkeit_fitten(quelle, ziel):
        n = len(quelle)
        if n < 2:
            return None
        mqx = sum(p[0] for p in quelle) / n
        mqy = sum(p[1] for p in quelle) / n
        zqx = sum(p[0] for p in ziel) / n
        zqy = sum(p[1] for p in ziel) / n

        a_sum = 0.0
        b_sum = 0.0
        p_norm = 0.0
        for (px, py), (zx, zy) in zip(quelle, ziel):
            cx = px - mqx
            cy = py - mqy
            dx_ = zx - zqx
            dy_ = zy - zqy
            a_sum += dx_ * cx + dy_ * cy
            b_sum += dy_ * cx - dx_ * cy
            p_norm += cx * cx + cy * cy
        if p_norm < 1e-12:
            return None
        theta = math.atan2(b_sum, a_sum)
        skala = math.sqrt(a_sum * a_sum + b_sum * b_sum) / p_norm
        if skala < 1e-12:
            return None
        cos_t = math.cos(theta)
        sin_t = math.sin(theta)
        rx = cos_t * (skala * mqx) - sin_t * (skala * mqy)
        ry = sin_t * (skala * mqx) + cos_t * (skala * mqy)
        tx = zqx - rx
        ty = zqy - ry

        fehler = 0.0
        for (px, py), (zx, zy) in zip(quelle, ziel):
            ax = cos_t * (skala * px) - sin_t * (skala * py) + tx
            ay = sin_t * (skala * px) + cos_t * (skala * py) + ty
            fehler += (zx - ax) ** 2 + (zy - ay) ** 2
        rms = math.sqrt(fehler / n)
        return (theta, skala, tx, ty, rms)

    def bild_an_punkte_fitten(
        self, basis_punkte, paare, bilder, grundhoehe
    ):
        quelle_pp = {p["nr"]: p for p in basis_punkte}
        src = []
        dst = []
        for klick in paare:
            punkt = quelle_pp.get(klick["nr"])
            if punkt is None:
                continue
            src.append((klick["x"], klick["y"]))
            dst.append((punkt["stationierung"], punkt["z"]))
        if len(src) < 2:
            return None

        breite_gesamt = sum(b["breite"] for b in bilder)
        hoehe_gesamt = max(b["hoehe_m"] for b in bilder)
        k_ou = 2.0 * grundhoehe + hoehe_gesamt

        def affine_aus_fit(transform):
            theta, skala, tx, ty, _rms = transform
            c = math.cos(theta) * skala
            s = math.sin(theta) * skala
            return (c, -s, tx, s, c, ty)

        def komponieren(outer, inner):
            a1, b1, c1, d1, e1, f1 = outer
            a2, b2, c2, d2, e2, f2 = inner
            return (
                a1 * a2 + b1 * d2,
                a1 * b2 + b1 * e2,
                a1 * c2 + b1 * f2 + c1,
                d1 * a2 + e1 * d2,
                d1 * b2 + e1 * e2,
                d1 * c2 + e1 * f2 + f1
            )

        normal_fit = self.aehnlichkeit_fitten(src, dst)
        if normal_fit is None:
            return None
        theta_n, skala_n, _tx, _ty, rms_n = normal_fit
        beste = {
            "affine": affine_aus_fit(normal_fit),
            "rms": rms_n,
            "rotation_grad": math.degrees(theta_n),
            "skala": skala_n,
            "spiegel": None
        }

        if len(src) < 3:
            return beste

        lr_quelle = [(breite_gesamt - x, y) for x, y in src]
        lr_fit = self.aehnlichkeit_fitten(lr_quelle, dst)
        if lr_fit is not None:
            theta_l, skala_l, _tx, _ty, rms_l = lr_fit
            if rms_l < beste["rms"] - 0.02:
                beste = {
                    "affine": komponieren(
                        affine_aus_fit(lr_fit),
                        (-1.0, 0.0, breite_gesamt, 0.0, 1.0, 0.0)
                    ),
                    "rms": rms_l,
                    "rotation_grad": math.degrees(theta_l),
                    "skala": skala_l,
                    "spiegel": "gespiegelt"
                }

        ou_quelle = [(x, k_ou - y) for x, y in src]
        ou_fit = self.aehnlichkeit_fitten(ou_quelle, dst)
        if ou_fit is not None:
            theta_o, skala_o, _tx, _ty, rms_o = ou_fit
            if rms_o < beste["rms"] - 0.02:
                beste = {
                    "affine": komponiere(
                        affine_aus_fit(ou_fit),
                        (1.0, 0.0, 0.0, 0.0, -1.0, k_ou)
                    ),
                    "rms": rms_o,
                    "rotation_grad": math.degrees(theta_o),
                    "skala": skala_o,
                    "spiegel": "gespiegelt"
                }

        return beste

    def orthobild_ersetzen(
        self, bilder, transform, zustaende, vx=0.0, vy=0.0
    ):
        affine = transform["affine"]
        a, b, c, d, e, f = affine
        grundhoehe = zustaende["grundhoehe"]

        alte_layer = list(zustaende.get("profil_layer", []))
        for layer in alte_layer:
            QgsProject.instance().removeMapLayer(layer.id())

        neue_layer = []
        for bild in bilder:
            pixel_x = bild["pixel_x"]
            pixel_y = bild["pixel_y"]
            x0 = bild["xmin"]
            oben = grundhoehe + bild["hoehe_m"]
            gt = (
                a * x0 + b * oben + c + vx,
                a * pixel_x,
                -b * pixel_y,
                d * x0 + e * oben + f + vy,
                d * pixel_x,
                -e * pixel_y
            )
            layer = self.profil_layer_erzeugen(
                bild["img_file"], pixel_x, pixel_y,
                bild["xmin"], grundhoehe, bild["crs"], gt
            )
            neue_layer.append(layer)
        zustaende["profil_layer"] = neue_layer

    @staticmethod
    def punkte_lr_spiegeln(punkte, spiegeln):
        if not spiegeln:
            return punkte
        n = len(punkte)
        mx = sum(p["x"] for p in punkte) / n
        my = sum(p["y"] for p in punkte) / n
        sxx = sum((p["x"] - mx) ** 2 for p in punkte)
        syy = sum((p["y"] - my) ** 2 for p in punkte)
        sxy = sum((p["x"] - mx) * (p["y"] - my) for p in punkte)
        theta = 0.5 * math.atan2(2 * sxy, sxx - syy)
        dx, dy = math.cos(theta), math.sin(theta)
        if dx < 0:
            dx, dy = -dx, -dy
        return [
            dict(
                RcProfilImporter.punkt_meta(p["nr"], 0.0, 0.0, p["z"]),
                x=p["x"] - 2.0 * (p["x"] - mx) * dx * dx
                    - 2.0 * (p["y"] - my) * dx * dy,
                y=p["y"] - 2.0 * (p["x"] - mx) * dx * dy
                    - 2.0 * (p["y"] - my) * dy * dy,
                org_x=p.get("org_x", p["x"]),
                org_y=p.get("org_y", p["y"]),
                org_z=p.get("org_z", p["z"])
            )
            for p in punkte
        ]

    @staticmethod
    def kollinearitaet_pruefen(punkte):
        if len(punkte) < 3:
            return False
        xs = [p["stationierung"] for p in punkte]
        zs = [p["z"] for p in punkte]
        bereich = max(xs) - min(xs)
        if bereich < 1e-9:
            return True
        sx = sum(xs) / len(xs)
        sz = sum(zs) / len(zs)
        sxx = sum((x - sx) ** 2 for x in xs)
        sxz = sum((x - sx) * (z - sz) for x, z in zip(xs, zs))
        if sxx < 1e-12:
            return True
        steigung = sxz / sxx
        max_abst = max(
            abs(z - (sz + steigung * (x - sx)))
            for x, z in zip(xs, zs)
        )
        return max_abst < 0.05

    def punkte_aktualisieren(self, basis_punkte, zustaende, crs):
        effektive = [
            {
                "nr": punkt["nr"],
                "stationierung": punkt["stationierung"],
                "z": punkt["z"],
                "pp": punkt.get("pp", False),
                "nagel": punkt.get("nagel"),
                "org_x": punkt.get("org_x"),
                "org_y": punkt.get("org_y"),
                "org_z": punkt.get("org_z")
            }
            for punkt in basis_punkte
        ]
        self.profil_punkt_layer_erzeugen(effektive, crs)

    @staticmethod
    def stationierung_schaetzen(punkte):
        n = len(punkte)
        mx = sum(p["x"] for p in punkte) / n
        my = sum(p["y"] for p in punkte) / n
        sxx = sum((p["x"] - mx) ** 2 for p in punkte)
        syy = sum((p["y"] - my) ** 2 for p in punkte)
        sxy = sum((p["x"] - mx) * (p["y"] - my) for p in punkte)
        theta = 0.5 * math.atan2(2 * sxy, sxx - syy)
        dx, dy = math.cos(theta), math.sin(theta)
        if dx < 0:
            dx, dy = -dx, -dy
        rohwerte = [
            (p["x"] - mx) * dx + (p["y"] - my) * dy for p in punkte
        ]
        minimum = min(rohwerte)
        return [
            {
                "nr": p["nr"],
                "stationierung": roh - minimum,
                "z": p["z"],
                "pp": p.get("pp", False),
                "nagel": p.get("nagel"),
                "org_x": p.get("org_x", p["x"]),
                "org_y": p.get("org_y", p["y"]),
                "org_z": p.get("org_z", p["z"])
            }
            for p, roh in zip(punkte, rohwerte)
        ]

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
            if math.hypot(p["x"] - med_x, p["y"] - med_y) > schwell:
                ausreisser.append(p)
            else:
                gute.append(p)
        if not gute:
            return list(punkte), []
        return gute, ausreisser

    def auf_profil_zoomen(self, profil_layer):
        if self.iface is None:
            return
        ausdehnung = None
        for layer in profil_layer:
            if ausdehnung is None:
                ausdehnung = QgsRectangle(layer.extent())
            else:
                ausdehnung.combineExtentWith(layer.extent())
        for name in (
            self.layer_name(self.PP_LAYER_NAME),
            self.layer_name(self.AUFMASS_LAYER_NAME)
        ):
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
        rotation_grad = math.degrees(math.atan2(b, a))
        return pixel_x, pixel_y, zahlen[4], zahlen[5], rotation_grad

    @staticmethod
    def bildhoehe(img_file, pixel_y):
        from osgeo import gdal

        src = gdal.Open(img_file)
        if src is None:
            return pixel_y
        zeilen = src.RasterYSize
        src = None
        return zeilen * pixel_y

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
        for name in (
            self.layer_name(self.PP_LAYER_NAME),
            self.layer_name(self.AUFMASS_LAYER_NAME),
            self.layer_name(self.NAGEL_LAYER_NAME)
        ):
            for alter_layer in QgsProject.instance().mapLayersByName(name):
                QgsProject.instance().removeMapLayer(alter_layer.id())
        naegel = [
            p for p in profil_punkte if p.get("nagel")
        ]
        passpunkte = [
            p for p in profil_punkte
            if p.get("pp", False) and not p.get("nagel")
        ]
        aufmass = [
            p for p in profil_punkte
            if not p.get("pp", False) and not p.get("nagel")
        ]
        erstellt = []
        for name, punkte, farbe in (
            (
                self.layer_name(self.AUFMASS_LAYER_NAME),
                aufmass,
                self.AUFMASS_FARBE
            ),
            (
                self.layer_name(self.PP_LAYER_NAME),
                passpunkte,
                self.PP_FARBE
            )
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
            symbol = QgsMarkerSymbol.createSimple({
                "name": "x",
                "color": farbe,
                "outline_color": farbe,
                "outline_width": "0.5",
                "size": "2.5"
            })
            layer.setRenderer(QgsSingleSymbolRenderer(symbol))
            root = QgsProject.instance().layerTreeRoot()
            gruppe = root.findGroup(self.GRUPPEN_NAME)
            if gruppe is None:
                gruppe = root.addGroup(self.GRUPPEN_NAME)
            QgsProject.instance().addMapLayer(layer, False)
            gruppe.insertChildNode(0, QgsLayerTreeLayer(layer))
            erstellt.append(layer)

        if naegel:
            layer = QgsVectorLayer(
                "Point?crs=" + crs.authid(),
                self.layer_name(self.NAGEL_LAYER_NAME),
                "memory"
            )
            provider = layer.dataProvider()
            provider.addAttributes([
                QgsField("P_Nr", QVariant.String),
                QgsField("Nagel", QVariant.String),
                QgsField("Stationierung", QVariant.Double),
                QgsField("Z", QVariant.Double),
                QgsField("OrgX", QVariant.Double),
                QgsField("OrgY", QVariant.Double),
                QgsField("OrgZ", QVariant.Double)
            ])
            layer.updateFields()
            for punkt in naegel:
                feat = QgsFeature(layer.fields())
                feat["P_Nr"] = punkt["nr"]
                feat["Nagel"] = punkt["nagel"]
                feat["Stationierung"] = punkt["stationierung"]
                feat["Z"] = punkt["z"]
                feat["OrgX"] = punkt.get("org_x")
                feat["OrgY"] = punkt.get("org_y")
                feat["OrgZ"] = punkt.get("org_z")
                feat.setGeometry(
                    QgsGeometry.fromPointXY(
                        QgsPointXY(punkt["stationierung"], punkt["z"])
                    )
                )
                provider.addFeature(feat)
            layer.updateExtents()

            svg_pfad = QSettings().value(
                "profil_ortho_import/profilnagel_svg", ""
            )
            if not svg_pfad or not os.path.exists(str(svg_pfad)):
                svg_pfad = os.path.join(
                    os.path.dirname(os.path.abspath(__file__)),
                    self.NAGEL_SVG_NAME
                )
            if os.path.exists(svg_pfad):
                symbol = QgsMarkerSymbol()
                svg_layer = QgsSvgMarkerSymbolLayer(svg_pfad)
                svg_layer.setSize(5.0)
                svg_layer.setSizeUnit(QgsUnitTypes.RenderMillimeters)
                svg_layer.setFillColor(QColor(0, 176, 80))
                svg_layer.setStrokeColor(QColor(0, 176, 80))
                symbol.changeSymbolLayer(0, svg_layer)
            else:
                symbol = QgsMarkerSymbol.createSimple({
                    "name": "x",
                    "color": "0, 176, 80",
                    "outline_color": "0, 176, 80",
                    "outline_width": "0.8",
                    "size": "5"
                })
            layer.setRenderer(QgsSingleSymbolRenderer(symbol))

            label_ausdruck = (
                '"Nagel" || \'\\n\' || '
                '\'x: \' || round("OrgX", 3) || \'\\n\' || '
                '\'y: \' || round("OrgY", 3) || \'\\n\' || '
                '\'z: \' || round("OrgZ", 3)'
            )
            label_settings = QgsPalLayerSettings()
            label_settings.isExpression = True
            label_settings.fieldName = label_ausdruck
            label_settings.placement = QgsPalLayerSettings.AroundPoint
            label_settings.quadOffset = QgsPalLayerSettings.QuadrantAbove
            if hasattr(Qgis, "LabelMultiLineAlignment"):
                label_settings.multilineAlign = (
                    Qgis.LabelMultiLineAlignment.Left
                )
            else:
                label_settings.multilineAlign = (
                    QgsPalLayerSettings.MultilineLeft
                )
            label_settings.xOffset = 0.0
            label_settings.yOffset = QSettings().value(
                "profil_ortho_import/nagel_label_y_offset", -0.3,
                type=float
            )
            label_settings.offsetUnits = QgsUnitTypes.RenderMapUnits
            text_format = QgsTextFormat()
            text_format.setSize(self.NAGEL_LABEL_GROESSE_M)
            text_format.setSizeUnit(QgsUnitTypes.RenderMapUnits)
            puffer = QgsTextBufferSettings()
            puffer.setEnabled(True)
            puffer.setSize(1.0)
            puffer.setSizeUnit(QgsUnitTypes.RenderMillimeters)
            puffer.setColor(QColor(255, 255, 255))
            text_format.setBuffer(puffer)
            label_settings.setFormat(text_format)
            layer.setLabeling(QgsVectorLayerSimpleLabeling(label_settings))
            layer.setLabelsEnabled(True)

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
        stationierung, grundhoehe, crs, geo_transform=None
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
        if geo_transform is None:
            vrt.SetGeoTransform((
                stationierung,
                pixel_x,
                0.0,
                grundhoehe + hoehe_m,
                0.0,
                -pixel_y
            ))
        else:
            vrt.SetGeoTransform(geo_transform)
        vrt.FlushCache()
                # v2.36: SRS hart + SourceFilename absolut
        from osgeo import osr
        sr = osr.SpatialReference()
        if crs is not None and crs.isValid():
            sr.SetFromUserInput(crs.authid())
        else:
            sr.ImportFromEPSG(25832)
        vrt.SetSpatialRef(sr)
        vrt.FlushCache()
        vrt = None
        src = None
        import re as _re
        with open(vrt_pfad, "r", encoding="utf-8") as fh:
            xml = fh.read()
        abs_src = os.path.abspath(img_file).replace("&", "&amp;").replace("<", "&lt;")
        xml = xml.replace('relativeToVRT="1"', 'relativeToVRT="0"')
        xml = _re.sub(r"<SourceFilename[^>]*>[^<]*</SourceFilename>",
                      lambda m: '<SourceFilename relativeToVRT="0">%s</SourceFilename>' % abs_src, xml)
        with open(vrt_pfad, "w", encoding="utf-8") as fh:
            fh.write(xml)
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

    def meldung_zeigen(self, bilder, basis_punkte, zustaende):
        speicher_hinweis = (
            "Hinweis: Layer bleiben als Temporaerlayer im Projekt - "
            "Speichern auf Wunsch mit dem TempLayerSaver-Plugin.\n"
        )
        transform = zustaende.get("transform")
        z_hinweis = RcProfilImporter.z_feld_hinweis
        anker = zustaende.get("anker", [])
        msg = (
            "RealityCapture Profil-Import fuer QGIS, Version {}\n\n".format(
                self.plugin_version()
            )
            + "Orthobilder: {}\n".format(len(bilder))
            + "Vermessungspunkte: {}\n".format(len(basis_punkte))
            + "Passpunkte: {}\n\n".format(
                sum(1 for p in basis_punkte if p.get("pp"))
            )
            + "Ausrichtung:\n"
            "ANKER-MODUS: {} Passpunkt(e) direkt im Orthobild "
            "angeklickt. Rotation und Massstab wurden aus den "
            "Klicks berechnet.".format(len(anker))
        )
        if transform is not None:
            msg += (
                "\n  Rotation: {:+.2f} Grad\n"
                "  Massstab: {:.4f}\n"
                "  Anker-Restfehler (RMS): {:.1f} cm".format(
                    transform["rotation_grad"],
                    transform["skala"],
                    transform["rms"] * 100
                )
            )
            if transform["rms"] > 0.02:
                msg += (
                    "\n  HINWEIS: Restfehler > 2 cm - bitte "
                    "Anker-Klicks pruefen (Plausibilitaetspruefung "
                    "nach profileAAR)."
                )
        view = zustaende.get("view")
        spiegel_vorab = zustaende.get("spiegel_vorab")
        if view is not None:
            msg += "\nBlickrichtung (View-Feld): {}".format(view)
            if spiegel_vorab is not None:
                msg += (
                    " - Punkt-Reihe automatisch an die Foto-Ansicht "
                    "angepasst (links/rechts {}) VOR dem Verankern.".format(
                        "gespiegelt"
                        if spiegel_vorab else "unveraendert"
                    )
                )
        msg += (
            "\nOrthobild-Ausrichtung: {}".format(
                transform.get("spiegel")
                if transform is not None and transform.get("spiegel")
                else "normal"
            )
            + "\nPunkt-Koordinaten: unveraendert "
            "(X = Stationierung, Y = Hoehe).\n"
            + "\nGrundhoehe: {:.3f} m\n".format(zustaende["grundhoehe"])
            + "Worldfile-Rotation (groesste): {:+.2f} Grad\n".format(
                max(b["rotation"] for b in bilder)
            )
            + "Feinnachjustage (nur Orthobild verschoben/gedreht, "
            "Punkte fest): X {:.0f} cm, Y {:.0f} cm, "
            "Drehung {:+.2f} Grad\n".format(
                zustaende["vx"] * 100,
                zustaende["vy"] * 100,
                zustaende.get("fein_dreh", 0.0)
            )
            + "Layer: '{}' + '{}' + '{}' liegen ueber dem Orthobild.\n".format(
                self.layer_name(self.PP_LAYER_NAME),
                self.layer_name(self.AUFMASS_LAYER_NAME),
                self.layer_name(self.NAGEL_LAYER_NAME)
            )
            + speicher_hinweis
            + (z_hinweis + "\n" if z_hinweis else "")
            + (RcProfilImporter.namen_hinweis + "\n"
               if RcProfilImporter.namen_hinweis else "")
            + "Hinweis: Das Profil liegt als Pseudo-Koordinaten "
            "im Kartenbild. Das Koordinatenraster-Plugin "
            "laeuft dort wie gewohnt drueber."
        )
        QMessageBox.information(
            None,
            "RealityCapture Profil-Import",
            msg
        )
