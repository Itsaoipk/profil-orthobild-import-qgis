# KONTEXT.md – Projektgedächtnis

> Diese Datei sichert den Stand und die offenen Punkte über Sitzungsgrenzen hinweg.
> Falls eine Sitzung abbricht ("Session expired"): Diese Datei lesen und weitermachen.

## Stand (Stand: nach PR #15, v2.13 im main)

### Repo 1: asbuilt-orthobild-import-qgis (dieses Repo)
Plugin `Profil_Ortho_Import` (Ordnername bleibt `photoplan_profilortho_import`), Version **2.13**.

Struktur:
```
                    ┌── AutoCAD/Asbuilt (PhoToPlan, PPB/PRK)
                    │
Profil_Ortho_Import ┤
                    │
                    └── RealityCapture (.rsortho + Worldfile)
```

- **Zweig 1 – PhoToPlan/Asbuilt**: PPB → Worldfile, X = Stationierung, Y = Höhe (z aus BKS), PRK-Passpunkte optional. Stabil seit v2.5.
- **Zweig 2 – RealityCapture**: Zwei Modi:
  - **Flächen-Modus**: RC-Bild wählen, bei CSV-Abfrage *Abbrechen* → Import mit UTM-Koordinaten (EPSG aus .rsortho, Fallback 25832).
  - **Profil-Modus (Tachy)**: RC-Bild(er) + Tachy-CSV (`P_Nr,X,Y,Z`, EPSG:25832) → VRT mit X = Stationierung ab 0, Y = mNHN. Grundhöhe = tiefster Tachy-Punkt (überschreibbar).

### Verankerungs-Kaskade im RC-Profil-Modus (v2.13)
1. **rsortho-Rekonstruktions-Box** (primär): Mittelpunkt `centre` + Breite `widthHeightDepth` aus der .rsortho. Plausibilität: Box-Mitte < 50 m von Tachy-Punkten. Bei Nutzerdaten: Box 0,21 m von den Punkten, Worldfile 23,2 km daneben (Export-Mix!) → Box ist Gold, Worldfile Schrott.
2. **Worldfile-UTM** (wie v2.12): Wenn Worldfile und CSV zusammenpassen → exakte X-Platzierung per Ostwert.
3. **Punktketten-Schätzung** (Fallback): mit km-Warnung + Steuerkreuz-Live-Nachjustage (◀▲▼▶, 1 Klick = 1 cm, nicht-modal).

Jeder Tachy-Punkt wird auf die PCA-Hauptachse der Punktkette projiziert. Stationierung 0 = linke Bildkante. Nachjustage-Steuerkreuz nach dem Import (muss man ggf. nutzen für Y, da Grundhöhe = tiefster Punkt eine Annahme ist).

### Repo 2: profil-koordinatenraster-qgis
Plugin `ProfilKoordinatensystem`, Version **2.1.2** (main, alles gemergt).
- Ablauf: Orthobilder anhaken → Raster automatisch auf sichtbarer Ausdehnung (Weißrand via GDAL, Geo-Mapping über QGIS-Layer-Ausdehnung!) → "Passt so?" → Live-Nachjustage mit Steuerkreuz + xmin/xmax/ymin/ymax-Felder (1-cm-Schritte).
- Wichtige Lehre: BMP hat keine Georeferenz im Dateikörper, GDAL kennt die .bpw nicht → Koordinaten immer aus QGIS-Layer-Ausdehnung mappen.

## Wichtige Nutzerdaten (Referenz-Beispiel)
- Tachy-CSV: `P_Nr,X,Y,Z`, z. B. `PR_5_PP_21,476934.939,5474883.940,110.287` (7 Punkte, Profil PR_5)
- .rsortho: `centre 476934.19 5474883.94`, `widthHeightDepth 2.326 1.434 2.603`, CRS `epsg:25832`
- Worldfile des Beispiel-Datensatzes: Ursprung `453842.43/5476847.05` – **Export-Mix**, 23,2 km weg
- RC rendert achsparallel (Worldfile-Zeilen 2/3 = 0); Asbuilt-BKS hatte dagegen eine Drehung (Achs-Normalisierung nötig)

## Geplante / offene Themen (Reihenfolge nach Nutzer-Priorität, soweit bekannt)
1. **v2.13 testen**: Gleicher Datensatz (`2026_0391_SFModel_Pr5_AB_Ortho_projection_1.tiff` + CSV) → Erwartung: "AUTOMATISCH EXAKT (rsortho-Box)" im Report, Passpunkte sitzen ohne X-Justage. Y ggf. wenige cm justieren (Grundhöhen-Annahme).
2. **Box-Orientierung (yawPitchRoll)**: Nutzer-Box ist ~13,8° gedreht; v2.13 projiziert auf die Punkte-Achse, nicht der Box-Orientierung. Falls Bild/Punkte verdreht erscheinen → hier ansetzen.
3. **Flächen-Orthofoto-Import** (`photoplan_flaechenortho_import`, Archäologie-Grabungsfläche): wartet auf Beispieldaten des Nutzers.
4. **Flächen-Koordinatenraster**: Architektur vorbereitet (RasterZeichner-Muster), Zukunftsmusik.
5. **Batch-Import mehrerer Profile aus einer CSV**: Punktnummern kodieren Profil (`PR_5_PP_21` → Profil 5), lässt sich aus dem Namen parsen (profileAAR bräuchte dafür ein eigenes Feld).
6. Kleinkram: Toolbar-Flackern beim Live-Neuzeichnen (Layer unsichtbar statt löschen), README_PLUGIN.md im Raster-Repo noch v1.1-Workflow, EPSG:31467-Verifikation (Alt-Workflow).

## Inspirations-Quelle (wissenschaftlich zitierbar)
- **profileAAR** (ISAAKiel, Mennenga/Schmütz/Rinne 2023, DOI 10.5281/zenodo.8228250): transformiert Profil-Passpunkte für die Entzerrung archäologischer Profilbilder. Davon übernommen/gelernt: PCA-/Regressions-Hauptachse, z → Profil-Y, Plausibilitätsprüfung (Abstände vor/nach Transformation), Blickrichtung (N/O/S/W) statt Spiegel-Häkchen. Unser Plugin geht darüber hinaus: platziert auch das RC-Bild automatisch (VRT), CRS aus .rsortho, keine Bildkopie.

## Gelernte Lektionen (nicht wiederholen!)
1. **QVariant** kommt aus `qgis.PyQt.QtCore`, nicht `qgis.core`.
2. **QgsRectangle**: `combineExtentWith`, nicht `combineWith` (QGIS-3-API).
3. Beim Aufräumen Methoden löschen → immer **AST-Check** (`self.*`-Aufrufe müssen definiert sein), py_compile reicht nicht.
4. **BMP/Worldfile**: GDAL kennt Worldfiles nicht → Koordinaten aus QGIS-Layer-Ausdehnung.
5. RC-Worldfile prüfen: Ursprung muss bei den Tachy-Punkten liegen, sonst Export-Mix (Kaskade greift dann auf rsortho-Box/Punktkette zurück).
6. Timing-Problem: Nutzer merged manchmal PRs, bevor letzte Fix-Commits gepusht sind → Commit-Anzahl im PR nennen und Folge-PRs einplanen.

## Workflow mit dem Nutzer
- Nutzer testet auf echtem QGIS (Windows, QGIS 3.4x LTR) mit echten Grabungsdaten, merged PRs selbst ("macht wie immer nur du 😉").
- Installation: PR mergen → Code → Download ZIP → Ordner `plugin/photoplan_profilortho_import` ins QGIS-Plugin-Verzeichnis ersetzen → QGIS-Neustart → Version im Plugin-Manager prüfen.
- Nutzer ist Archäologe, kein Programmierer – Erklärungen konkret und ohne Jargon; sein Praxiswissen (z. B. "hat das was mit BMP zu tun?") war mehrfach der entscheidende Hinweis.
