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
    QgsProject,
    QgsVectorLayer,
    QgsField,
    QgsFeature,
    QgsGeometry,
    QgsPointXY,
    QgsRasterLayer,
    QgsRasterTransparency,
    QgsCoordinateReferenceSystem
)
from qgis.gui import QgsProjectionSelectionWidget
from qgis.PyQt.QtCore import QSettings, QVariant

import math
import re
import os

# ------------------------------------------------
# Orthobild
# ------------------------------------------------

img_file, _ = QFileDialog.getOpenFileName(
    None,
    "Orthobild wählen",
    "",
    "*.tif *.tiff *.png *.jpg *.jpeg *.bmp *.gif *.jp2 *.j2k"
)

if not img_file:
    raise Exception("Kein Orthobild gewählt")

# ------------------------------------------------
# Koordinatensystem (CRS) wählen
# ------------------------------------------------

def crs_auswahl():

    dialog = QDialog(None)
    dialog.setWindowTitle("Koordinatensystem wählen")

    layout = QVBoxLayout(dialog)

    hinweis = QLabel(
        "In welchem Koordinatensystem liegt das Orthobild?\n"
        "(z. B. ETRS89 / UTM oder das Projektkoordinatensystem aus PhoToPlan)"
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

    return auswahl.crs(), merken.isChecked()

settings = QSettings()

letztes_crs_id = settings.value(
    "PhoToPlanImporter/crs", "", type=str
)

ziel_crs = None

if letztes_crs_id:

    gemerkt = QgsCoordinateReferenceSystem.fromOgcWmsCrs(letztes_crs_id)

    antwort = QMessageBox.question(
        None,
        "Koordinatensystem",
        f"Zuletzt verwendetes CRS erneut verwenden?\n\n{letztes_crs_id}",
        QMessageBox.Yes | QMessageBox.No,
        QMessageBox.Yes
    )

    if antwort == QMessageBox.Yes:
        ziel_crs = gemerkt

if ziel_crs is None or not ziel_crs.isValid():

    if ziel_crs is not None and not ziel_crs.isValid():
        QMessageBox.warning(
            None,
            "Koordinatensystem",
            "Das gespeicherte CRS war ungültig, bitte neu wählen."
        )

    ziel_crs, merken = crs_auswahl()

    if merken and ziel_crs.isValid():
        settings.setValue(
            "PhoToPlanImporter/crs",
            ziel_crs.authid()
        )

# ------------------------------------------------
# PPB
# ------------------------------------------------

ppb_file, _ = QFileDialog.getOpenFileName(
    None,
    "PPB wählen",
    "",
    "*.ppb"
)

if not ppb_file:
    raise Exception("Keine PPB gewählt")

# ------------------------------------------------
# PRK optional
# ------------------------------------------------

QMessageBox.information(
    None,
    "Passpunkte",
    "Wählen Sie die passende PRK-Datei für das Orthobild aus oder drücken Sie 'Abbrechen', um ohne Passpunkte fortzufahren."
)

prk_file, _ = QFileDialog.getOpenFileName(
    None,
    "PRK wählen (optional)",
    os.path.dirname(ppb_file),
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

    prk_file = None

# ------------------------------------------------
# PPB lesen
# ------------------------------------------------

with open(
    ppb_file,
    "r",
    encoding="utf-8",
    errors="ignore"
) as f:
    txt = f.read()

# ------------------------------------------------
# Bildgröße
# ------------------------------------------------

bild_zeilen = int(
    re.search(
        r"BildZeilen,(\d+)",
        txt
    ).group(1)
)

bild_spalten = int(
    re.search(
        r"BildSpalten,(\d+)",
        txt
    ).group(1)
)

# ------------------------------------------------
# BKS Ursprung
# ------------------------------------------------

bks = re.search(
    r"\{BKS,\{\{\{Ursprung,\{([^,]+),([^,]+),([^}]+)\}",
    txt
)

bks_x = float(bks.group(1))
bks_y = float(bks.group(2))

# ------------------------------------------------
# Achsen
# ------------------------------------------------

xachsen = re.findall(
    r"xAchse,\{([^,]+),([^,]+),([^}]+)\}",
    txt
)

bks_ax = float(xachsen[0][0])
bks_ay = float(xachsen[0][1])

laenge = math.sqrt(
    bks_ax * bks_ax +
    bks_ay * bks_ay
)

bks_ax /= laenge
bks_ay /= laenge

# ------------------------------------------------
# BildPos Ursprung
# ------------------------------------------------

bildpos = re.search(
    r"BildPos,\{\{\{Ursprung,\{([^,]+),([^,]+),([^}]+)\}",
    txt
)

img_x = float(bildpos.group(1))
img_y = float(bildpos.group(2))
img_z = float(bildpos.group(3))

# ------------------------------------------------
# BildPos Achsen
# ------------------------------------------------

vx = float(xachsen[1][0])
vy = float(xachsen[1][1])

yachsen = re.findall(
    r"yAchse,\{([^,]+),([^,]+),([^}]+)\}",
    txt
)

vz = float(yachsen[1][2])

# ------------------------------------------------
# Bildgröße
# ------------------------------------------------

bildbreite = math.sqrt(
    vx * vx +
    vy * vy
)

bildhoehe = abs(vz)

pixel_x = bildbreite / bild_zeilen
pixel_y = bildhoehe / bild_spalten

# ------------------------------------------------
# Bildposition im BKS
# ------------------------------------------------

dx = img_x - bks_x
dy = img_y - bks_y

position_x = (
    dx * bks_ax +
    dy * bks_ay
)

position_y = img_z

# ------------------------------------------------
# Worldfile
# ------------------------------------------------

xmin = position_x
ymax = position_y + bildhoehe

ext = os.path.splitext(
    img_file
)[1].lower()

if ext == ".png":
    worldfile = (
        os.path.splitext(img_file)[0]
        + ".pgw"
    )
elif ext in (".jpg", ".jpeg"):
    worldfile = (
        os.path.splitext(img_file)[0]
        + ".jgw"
    )
elif ext == ".bmp":
    worldfile = (
        os.path.splitext(img_file)[0]
        + ".bpw"
    )
elif ext in (".gif", ".jp2", ".j2k"):
    worldfile = (
        os.path.splitext(img_file)[0]
        + ".gfw"
    )
else:
    worldfile = (
        os.path.splitext(img_file)[0]
        + ".tfw"
    )

with open(worldfile, "w") as f:
    f.write(f"{pixel_x}\n")
    f.write("0.0\n")
    f.write("0.0\n")
    f.write(f"{-pixel_y}\n")
    f.write(f"{xmin}\n")
    f.write(f"{ymax}\n")

# ------------------------------------------------
# Raster laden
# ------------------------------------------------

raster_layer = QgsRasterLayer(
    img_file,
    os.path.basename(img_file)
)

if not raster_layer.isValid():
    raise Exception(
        "Orthobild konnte nicht geladen werden: "
        + img_file
    )

raster_layer.setCrs(ziel_crs)

QgsProject.instance().addMapLayer(
    raster_layer
)

renderer = raster_layer.renderer()

if renderer:

    transparency = QgsRasterTransparency()

    white = (
        QgsRasterTransparency.
        TransparentThreeValuePixel()
    )

    white.red = 255
    white.green = 255
    white.blue = 255
    white.percentTransparent = 100

    transparency.setTransparentThreeValuePixelList(
        [white]
    )

    renderer.setRasterTransparency(
        transparency
    )

    raster_layer.triggerRepaint()

if QgsProject.instance().crs().isValid() is False or QgsProject.instance().crs().authid() != ziel_crs.authid():

    QgsProject.instance().setCrs(ziel_crs)

# ------------------------------------------------
# Passpunkte optional laden
# ------------------------------------------------

count = 0

if prk_file:

    with open(
        prk_file,
        "r",
        encoding="utf-8",
        errors="ignore"
    ) as f:
        prk = f.read()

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

        feat = QgsFeature(
            layer.fields()
        )

        feat["Nr"] = nr
        feat["LM"] = lm
        feat["Hoehe"] = hoehe

        feat.setGeometry(
            QgsGeometry.fromPointXY(
                QgsPointXY(
                    lm,
                    hoehe
                )
            )
        )

        provider.addFeature(feat)

        count += 1

    layer.updateExtents()

    QgsProject.instance().addMapLayer(
        layer
    )

# ------------------------------------------------
# Meldung
# ------------------------------------------------

msg = f"""
PhoToPlan Ortho-Import für QGIS, Version 2.1

Position X = {position_x:.4f}
Position Y = {position_y:.4f}

Breite = {bildbreite:.4f}
Hoehe  = {bildhoehe:.4f}

Pixel X = {pixel_x:.10f}
Pixel Y = {pixel_y:.10f}

Passpunkte = {count}

Weisse Bereiche werden transparent dargestellt.
"""

QMessageBox.information(
    None,
    "PhoToPlan Ortho-Import für QGIS 2.1",
    msg
)