from qgis.PyQt.QtWidgets import QFileDialog, QMessageBox
from qgis.core import (
    QgsProject,
    QgsVectorLayer,
    QgsField,
    QgsFeature,
    QgsGeometry,
    QgsPointXY,
    QgsRasterLayer,
    QgsRasterTransparency
)
from qgis.PyQt.QtCore import QVariant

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
    "*.tif *.tiff *.png"
)

if not img_file:
    raise Exception("Kein Orthobild gewählt")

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

if raster_layer.isValid():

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
        "Point",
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
        except:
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
PhoToPlan ProfilImporter V1.1

Position X = {position_x:.4f}
Position Y = {position_y:.4f}

Breite = {bildbreite:.4f}
Hoehe  = {bildhoehe:.4f}

Pixel X = {pixel_x:.10f}
Pixel Y = {pixel_y:.10f}

Passpunkte = {count}

Weiße Bereiche werden transparent dargestellt.
"""

QMessageBox.information(
    None,
    "PhoToPlan ProfilImporter V1.1",
    msg
)