# KONTEXT.md – Projektgedächtnis

> Diese Datei sichert den Stand und die offenen Punkte über Sitzungsgrenzen hinweg.
> Falls eine Sitzung abbricht ("Session expired"): Diese Datei lesen und weitermachen.

## Stand (Stand: v2.35 im PR, Fenster-Fallen im Anker- + Feinjustage-Dialog gefixt; v2.34 in PR #45)

**v2.35 = Nutzerwunsch-Problem: 'Circle-Gefangen' zwischen Anker- und Feinjustage-Fenster, beide nicht richtig weg zu kriegen:**
- Fix 1: fertig() (Ausrichten) schliesst den Anker-Dialog jetzt (dialog.close + Buttons deaktiviert). Vorher blieb das Fenster offen, weitere Kartenklicks sammelten weiter PP-Paare -> man 'kreiste' zwischen den Fenstern.
- Fix 2: Feinjustage - Cancel/Esc/X schliesst jetzt NUR (button.rejected -> dialog.close). 'Zuruecksetzen (Justage verwerfen)' ist ein separater PushButton - kein versehentliches Verwerfen mehr beim Schliessen.
- Fix 3: Feinjustage-Dialog mit WA_DeleteOnClose -> keine Zombie-Instanz; geschlossen() mit try/except um canvas.setMapTool (Canvas kann bei QGIS-Bedarf weg sein).
- Fix 4: Anker-Dialog hat jetzt Toggle 'Karte bedienen (Zoom/Pan)' (QgsMapToolPan) - Karte zoomen/verschieben ohne PP-Paar-Klicks; fuer PP-Klicken wieder ausschalten.


**v2.34 = Nutzerwunsch-Problem: Feinjustage-Fenster erschien, aber 'es tut sich nichts' - kein sichtbares Feedback, keine Verschiebung:**
- Ursache: Klick-Werkzeug (nur canvasReleaseEvent) ohne Vorschau; stille Ausnahmen blieben unsichtbar.
- NEU OrthoFeinjustageDrag (QgsMapTool mit canvasPressEvent/MoveEvent/ReleaseEvent): Verschieben per Gummiband-Drag (druecken -> rote Gummischnur folgt dem Cursor -> loslassen wendet an). Drehen: 1. Klick = Drehpunkt, 2. Drag = Referenzmarke an Ziel ziehen (Gummiband Pivot->Start->Cursor, reine Drehung).
- Fehler in Rueckrufen werden jetzt als QMessageBox sichtbar (vorher stille Exception).
- Lifecycle-Fix: importer.dialog = None im finished-Handler, damit die Menue-Nachjustage nach Dialog-Ende wieder startet.
- Version 2.33 -> 2.34.


**v2.33 = Nutzerwunsch: interaktives Feinjustage-Werkzeug statt Spinbox-Dialog + Nachjustage nach abgeschlossenem Import:**
- NEU `OrthoFeinjustage` (ersetzt ProfilNachjustageDialog komplett): Interaktives Werkzeug wie QGIS-Georeferenzieren, aber OHNE Skalierung und Punkte bleiben fix.
  - Modus VERSCHIEBEN: 2 Klicks (von -> nach), addiert auf vx/vy.
  - Modus DREHEN: 3 Klicks (Drehpunkt, Referenzmarke im Bild, Zielpunkt) -> reine Drehung um den Pivot (Affine-Komposition, Massstab unveraendert), zaehlt in zustaende['fein_dreh'].
  - Modus KARTE BEDIENEN: Zoom/Pan zwischendurch (QgsMapToolPan).
  - 'Zuruecksetzen' stellt Snapshot beim Oeffnen wieder her; 'Fertig' uebernimmt.
  - Live-Status: Verschiebung X/Y in cm + Fein-Drehung in Grad.
- NACHJUSTAGE: RcProfilImporter.letzte_sitzung speichert bilder/basis_punkte/zustaende nach dem Import; neuer Menueeintrag 'Feinjustage Orthobild (letzter Import)' (ortho_import_dialog.py, aktion_feinjustage + run_feinjustage) oeffnet das Werkzeug erneut - kein Bildimport noetig. Gueltig fuer die QGIS-Sitzung.
- Abschlussmeldung zeigt jetzt auch die Fein-Drehung und den Nachjustage-Menuepfad.
- Verifiziert: Dreh-Affine haelt Pivot fix, 3-Klick-Drehung trifft Ziel exakt (1e-12), Skalierung bleibt erhalten.


**v2.32 = Nutzerwunsch-Problem: Shapefile, dessen Attributtabelle keine beschrifteten Passpunkte enthaelt, fuehrte zum Abbruch ('Keine Passpunkte gefunden (_PP_)'):**
- Ursache: PP-Erkennung lief ausschliesslich ueber '_PP_' in der Punktnummer; fehlendes/leeres Nummernfeld -> alle nr leer -> Exception.
- Fix 1 (breitere Felderkennung): Nummernfeld-Kandidaten erweitert um 'name', 'punktname', 'label', 'nr'; ist das Feld komplett leer, wird es ignoriert.
- Fix 2 (Auto-Nummerierung): Ohne brauchbares Nummernfeld werden Punkte automatisch durchnummeriert (P_1, P_2, ...), Hinweis in der Abschlussmeldung (namen_hinweis, analog z_feld_hinweis).
- Fix 3 (Fallback-Anker-Modus): Ohne '_PP_'-Kennung fragt der Import nach ('Yes' = fortfahren): ALLE Punkte werden Anker-Kandidaten, Nutzer klickt 2-4 beliebige Punkte an. Nach dem Ausrichten zaehlen NUR die geklickten Punkte als 'Passpunkte' (Layer-Trennung via geklickt-Set in fertig()), der Rest landet in 'Aufmass Profil'.


**v2.31 = Nutzerwunsch: Temporaere Punkt-Layer als Shapefile sichern - NACHSCHAERFUNG: Ordner-Auswahl-Dialog statt automatischem Speichern (Nutzer wollte nicht, dass ungefragt in den Ordner der Punktquelle geschrieben wird):**

- punkt_layer_speichern() in meldung_zeigen() vor der Abschlussmeldung: Ordner-Auswahl-Dialog (QFileDialog.getExistingDirectory, Parent = Hauptfenster), Vorschlag = Ordner der Punktquelle. Nutzer entscheidet, wo 'Passpunkte' + 'Aufmass Profil' als SHP landen (writeAsVectorFormatV3, ESRI Shapefile, UTF-8).
- Abbrechen im Dialog ist sicher: Layer bleiben als Temporaerlayer im Projekt, Hinweiszeile in der Abschlussmeldung.
- Vorhandene SHP + Sidecar-Dateien (.dbf/.shx/.prj/.cpg/.qix) werden vorher geloescht (sauberes Ueberschreiben) - nur im GEWAEHLTEN Ordner.
- Fehlerfall -> Warnzeile in der Abschlussmeldung statt Absturz; ohne Punktquelle (Flaechen-Modus) startet der Dialog im Projektordner.
- Gespeichert werden die finalen Koordinaten (nach Feinnachjustage).

**v2.30 = Nutzerwunsch: fixe Punkt-Farben und Dialog-Hierarchie:**
- Passpunkte immer GELB (255,215,0), Aufmass immer BLAU (0,120,255): QgsSingleSymbolRenderer mit QgsMarkerSymbol.createSimple direkt bei der Layer-Erzeugung in profil_punkt_layer_erzeugen - gilt automatisch auch fuer jede Neuerzeugung (Live-Nachjustage/Anker), da der Renderer mit dem Layer zusammen entsteht.
- Profil-Parameter-Dialog: QDialog(None) -> QDialog(iface.mainWindow()) als Parent, damit das QGIS-Hauptfenster nicht hinter dem ersten Dialog verschwindet. Anker- und Justier-Dialog hatten bereits mainWindow als Parent.


**v2.29 = Rotation-Check gelockert (Fehlerfall aus `Testdaten/Rotation-Fehler Worldfile/`):**
- Neue RC-Exports tragen die Box-Neigung als Rotation in der Worldfile (Beispiel Profil 5: Roll −1,865° → TFW-Zeile 2/3 ≠ 0, exakt +1,87° berechenbar). RC arbeitet korrekt, der alte Check brach zu Unrecht ab.
- v2.29: pixel_x/y weiterhin via hypot (rotationssicher), Rotation wird zurueckgegeben; < 10° → Info im Parameter-Dialog + Diagnosezeile in der Abschlussmeldung; > 10° → Abbruch (Export-Mix-Verdacht).
- Der Anker-Modus gleicht die Neigung automatisch aus (Fit-Rotation), keine Genauigkeitseinbusse.


### Repo 1: asbuilt-orthobild-import-qgis (dieses Repo)

Plugin `Profil_Ortho_Import` (Ordnername bleibt `photoplan_profilortho_import`), Version **2.28**.

**v2.28 = View-Feld-Semantik nach profileAAR (Recherche in Code + Handbuch, DOI 10.5281/zenodo.8228250):**
- View-Feld = Standort des Beobachters ("view from ..."), N/E und S/W sind 180-Grad-Paare. Die Ansichtsrichtung legt fest, wie die Punktkette im Profil laeuft.
- v2.28 liest View (N/E/S/W/O) aus dem Vermessungs-Shapefile, berechnet den Beobachter-Blick relativ zur PCA-Hauptachse und spiegelt die Punkt-Reihe (s -> L - s) falls foto-inkonform – VOR dem Ankern, z unberuehrt.
- Anker-Dialog zeigt View-Info, warnt bei kollinearen Passpunkten (klick-basierte Spiegelungserkennung mehrdeutig).
- Fallback: Ohne View-Feld (CSV, leere/widerspruechliche Werte) entscheidet der Klick-Anker wie bisher.
- Verifiziert an allen 5 Test-Profilen: Pr. 5 (E) flip, Pr. 6 (N) flip, Pr. 7 (W) kein flip, Pr. 8 (E) flip, Pr. 9 (E) flip; lr-Flip mathematisch exakt, z unveraendert. Kalibriert am Benutzertest (Profil 5: Spiegelung noetig, bewiesen).
- Zusaetzlich: ID-Feld `PunktID` (ohne Unterstrich) wird erkannt (Profil 6-8 nutzen es).

**v2.19 = kompletter Umbau auf den Anker-Modus:**

- **Anker-Modus statt automatischer Verankerung**: Nach dem Bild-Import klickt der Nutzer 2-4 Passpunkte (`_PP_` im Namen) direkt im Orthobild an (MapTool + Combo-Box "welcher PP ist dran"). Das Plugin berechnet daraus eine Ähnlichkeits-Transformation (Rotation + Maßstab + Verschiebung, kleinste Quadrate über zentrierte Koordinaten) und richtet ALLE Vermessungspunkte danach aus. Anker-Restfehler (RMS) wird als Plausibilitätsprüfung angezeigt (Warnung > 2 cm, nach profileAAR-Vorbild). Fit verifiziert: exakt bis 1e-15 m bei Idealklicks, 2.6 mm max. Abweichung bei 2-mm-Klickrauschen über alle 62 Punkte.
- **Spiegelung**: bewusst NICHT automatisiert – Häkchen im Justierfenster (deterministisch). Bei ≥3 Ankerpunkten unnötig, bei 2 der Notbehelf.
- **Layer-Trennung (Nutzerwunsch)**: `_PP_`-Punkte → Layer **"Passpunkte"**, alle übrigen (GR-Ränder, Stratigraphie, Befunde) → Layer **"Aufmaß Profil"**. Beide via `insertChildNode(0, ...)` immer über dem Orthobild.
- **Bereinigt entfernt**: Die gescheiterte rsortho-Box-/Worldfile-Verankerung (v2.12–v2.18-Kaskade) – vom Anker-Modus abgelöst. Der PhoToPlan/AutoCAD-Zweig (PPB/PRK) bleibt als eigener Menüeintrag vollständig erhalten (Nutzerwunsch, nach zwischenzeitlicher irrtümlicher Entfernung wiederhergestellt).
- **Guard gegen Derivate**: Höhenfeld-Wert > 100000 (sieht nach Rechts/Hoch aus) → Import bricht mit klarer Meldung ab (Schutz vor `*_mod`-Datensätzen, deren z-Feld den Hochwert enthält).

### Warum der Anker-Modus? (Forensik mit den Testdaten im Repo)

Die automatische Verankerung scheiterte aus zwei physischen Gründen (mit `2026_0391_SFModel_Pr5_AB_Ortho_projection_4.tiff` + `Profil_5_AB.shp` gemessen):

1. **Die RC-Box ist nicht in der Wandebene**: Bild-Oberkante +3.45° vs. vermessen −0.76°, Bild-Unterkante +1.08° vs. +1.38° (Unterkante passt, Oberkante kippt auseinander → perspektivische Verzerrung der Orthoprojektion auf die schief stehende Reconstruction Region). Maßstab ~3 % kürzer (Bildband 1.601 m vs. Vermessung 1.653 m). RC-seitiger Fix: Box an der Wandebene ausrichten (mit 4 Passpunkten) vor dem Export.
2. **Die CSV im Repo ist ein Derivat**: `Profil_5_AB_PP.csv` == Felder `neues x`/`neues y` aus `Profil_5_AB_mod` (um ~112° gedreht, Azimut 268° statt 156°). **Für Tests IMMER `Profil_5_AB.shp` nehmen, nie CSV/`_mod`!**

### Workflow v2.19 (Test-Schritte)

1. Plugin-Ordner ersetzen → QGIS-Neustart → Version 2.19 im Manager prüfen
2. Menü "Profil_Ortho_Import" → "RealityCapture-Orthobilder importieren" → Orthobild → `Profil_5_AB.shp`
3. Grundhöhe bestätigen (tiefster Punkt) → OK
4. **Anker-Fenster**: PP aus Combo wählen → im Bild auf die Marke klicken → nächster PP … → "Fertig (min. 2 Klicks)"
5. Justierfenster: Feinjustage (1-cm-Schritte, Spiegel-Häkchen falls nötig) → OK
6. Abschlussmeldung: Rotation/Maßstab/RMS prüfen (RMS > 2 cm = Klicks prüfen)

## Wichtige Nutzerdaten (Referenz-Beispiel, im Repo)

- `Profil_5_AB.shp`: 62 Punkte (27 GR-Randpunkte, 7 PP, 28 Stratigraphie), UTM 32N, Z-Feld echt
- `2026_0391_SFModel_Pr5_AB_Ortho_projection_4.tiff/.tfw/.rsortho`: Ortho 4578×2085 px, 0.43 mm/px; Worldfile 23 km daneben (Export-Mix), Box-Mitte passt zu den Punkten
- CRS: EPSG:25832

### Repo 2: profil-koordinatenraster-qgis

Plugin `ProfilKoordinatensystem`, Version **2.1.2** (main, alles gemergt).
- Ablauf: Orthobilder anhaken → Raster automatisch auf sichtbarer Ausdehnung (Weißrand via GDAL, Geo-Mapping über QGIS-Layer-Ausdehnung!) → Bestätigungsdialog mit roter Live-Vorschau (1-cm-Schritte).
- Wichtige Lehre: BMP hat keine Georeferenz im Dateikörper, GDAL kennt die .bpw nicht → Koordinaten immer aus QGIS-Layer-Ausdehnung mappen.

## Geplante / offene Themen

1. **v2.19 testen** (Anker-Modus) mit `Profil_5_AB.shp` – Erwartung: Punkte sitzen nach 2-4 Klicks exakt, RMS < 1 cm.
2. **RC-seitig**: Reconstruction Region an der Wandebene ausrichten (mit 4 Passpunkten), dann reduziert sich der Anker-Restfehler weiter.
3. **Flächen-Orthofoto-Import** (`photoplan_flaechenortho_import`): wartet auf Beispieldaten des Nutzers.
4. **Batch-Import mehrerer Profile**: Punktnummern kodieren Profil (`PR_5_PP_21` → Profil 5), aus dem Namen parsbar (profileAAR bräuchte ein eigenes Feld).

## Gelernte Lektionen (nicht wiederholen!)

1a. **QgsVectorFileWriter.writeAsVectorFormatV3** gibt je nach QGIS-Version ein Tupel mit 2 ODER 3 Werten zurueck (QGIS 3.44: (Fehlercode, Fehlermeldung, Dateiname)) - nie fest entpacken, immer per Index [0] auf den Fehlercode zugreifen.

1. **QVariant** kommt aus `qgis.PyQt.QtCore`, nicht `qgis.core`.
2. **QgsRectangle**: `combineExtentWith`, nicht `combineWith` (QGIS-3-API).
3. Beim Aufräumen Methoden löschen → immer **AST-Check** (`self.*`-Aufrufe müssen definiert sein; False Positives: geerbte Methoden wie `toMapCoordinates`, Instanz-Attribute), py_compile reicht nicht.
4. **BMP/Worldfile**: GDAL kennt Worldfiles nicht → Koordinaten aus QGIS-Layer-Ausdehnung.
5. **Ähnlichkeits-Fit**: Rotations-/Skalensummen Müssen mit zentrierten Koordinaten gerechnet werden – sonst verfälscht die Translation das Ergebnis (war in v2.19-Entwicklung ein Bug, von Tests gefunden).
6. **Transformierte Derivate erkennen**: CSV kann bereits einmal transformiert sein (`*_mod`) – dann steht im z-Feld ein Hochwert. Guard: > 100000 = Abbruch mit Meldung.
7. Timing-Problem: Nutzer merged manchmal PRs, bevor letzte Fix-Commits gepusht sind → Commit-Anzahl im PR nennen und Folge-PRs einplanen.

## Workflow mit dem Nutzer

- Nutzer testet auf echtem QGIS (Windows, QGIS 3.4x LTR) mit echten Grabungsdaten, merged PRs selbst.
- Installation: PR mergen → Code → Download ZIP → Ordner `plugin/photoplan_profilortho_import` ins QGIS-Plugin-Verzeichnis ersetzen → QGIS-Neustart → Version im Plugin-Manager prüfen.
- Nutzer ist Archäologe, kein Programmierer – Erklärungen konkret und ohne Jargon; sein Praxiswissen ("hat das was mit BMP zu tun?", "Reconstruction Region war verdreht") war mehrfach der entscheidende Hinweis.

## Inspirations-Quelle (wissenschaftlich zitierbar)

- **profileAAR** (ISAAKiel, Mennenga/Schmütz/Rinne 2023, DOI 10.5281/zenodo.8228250): transformiert Profil-Passpunkte für die Entzerrung archäologischer Profilbilder. Davon übernommen: Plausibilitätsprüfung (Restfehler vor/nach Transformation), Hauptachsen-Projektion. Unser Anker-Modus geht darüber hinaus: Nutzer-Klicks im Bild definieren die Wahrheit, Bild selbst wird per VRT platziert (keine Bildkopie).

## SESSION-REGEL (Dez 2026)
- **Bei 404/Flag (z. B. GitHub-Repo/API ploetzlich 404 trotz PAT):** SESSION-HANDOVER in der KONTEXT.md DES JEWEILS ARBEITENDEN REPOS aktualisieren (Stand, offene Punkte, naechste Schritte) und eine NEUE Sitzung starten - nicht in der kaputten Sitzung weiterdebuggen. (Regel eingefuehrt in profil-tafellayout-qgis- via PR #29; hier in allen Repos gespiegelt, damit die neue Sitzung sie findet, egal in welchem Repo gearbeitet wird.)

## SESSION-HANDOVER (Dez 2026, nach Profilnagel-Feature)

**Stand Ortho-Import (alle PRs #50-#59 gemerged, auf main):**
- Profilnagel-Erkennung per Regex `x(\d+)([A-Za-z])(?![0-9A-Za-z])` in P_Nr/Punkt_ID (z. B. `x4A` -> Nagel „4A`), gelockert (auch in laengeren Namen).
- Eigener Layer „Profilnägel“ (neben Passpunkte/Aufmass) mit Attributen `P_Nr, Nagel, Stationierung, Z, OrgX, OrgY, OrgZ` (Original-Koordinaten bleiben erhalten).
- Symbol: `profilnagel.svg` (offizielle LAD-Version, Kreuz im Kreis gruen #00ff00) gebundled im Plugin-Ordner; Override per QSettings `profil_ortho_import/profilnagel_svg` (z. B. P:-Pfad). Offizielle Datei liegt auch als `Profilnagel.svg` auf main (Repo-Root).
- Label: 4 Zeilen (`4A` / `x: …` / `y: …` / `z: …`), linksbuendig, Schrift 0.04 Karteneinheiten (RenderMapUnits, wie Achsenbeschriftung), weisser Puffer. **Keine Verbindungslinie** (Callout wurde entfernt, Nutzer zeichnet manuell).
- Label-Offset: QSettings `profil_ortho_import/nagel_label_y_offset`, Default **-0.3** (Karteneinheiten; negativ = nach oben, QGIS-Offset-y ist bildschirmorientiert). In Bedienfeld Beschriftung aenderbar, wird beim Neuaufbau des Memory-Layers auf Default zurueckgesetzt.
- Dezimalpunkt im Label: `round("OrgX", 3)` statt `format_number` (locale-Komma!).
- QGIS-Pitfalls: `multilineAlign` versionssicher via `hasattr(Qgis, "LabelMultiLineAlignment")` -> `Qgis.LabelMultiLineAlignment.Left`, sonst `QgsPalLayerSettings.MultilineLeft` (int 0 wird von neueren Versionen abgelehnt). SVG-Symbol als explizite `QgsSvgMarkerSymbolLayer` (createSimple-Pfad kann unsichtbar sein). HTML in Labels wird NICHT gerendert (Tags erscheinen roh) -> Klartext verwenden.

**Stand Tafellayout (profil-layout-qgis):**
- `naegel_anker(profil)` in tafel_logik.py liest aus dem Profilnaegel-Layer der Einzelprofil-.qgz: Mittelwert OrgX **und** OrgY, lokale x-Position, Nagel-Buchstabe (min = alphabetisch frueher). Symbolik/Beschriftung kommen unveraendert aus der .qgz (ProfilQuelle klont alle Vektorlayer).
- Kreuzschnitt (ablauf.py): Spiegelung **um den eigenen Nagel** (`spiegeln={name: loc}`, Nagel bleibt stehen, Ortho spiegelt via `_gt_shift` um dieselbe Achse), dann reine Translation: Nagel A links auf x=0, Nagel B rechts auf x=`math.hypot(dOrgX, dOrgY)`. 20-cm-Regel nur als Fallback ohne Nagel-OrgX. Regel „alphabetisch frueherer Buchstabe = linker Nagel“ wird als ACHTUNG geloggt.
- PR #52 (2D-hypot statt nur OrgX) war zuletzt offen — vor naechstem Push merg estado checken!

**Prozess-Regel (wichtig, mehrfach passiert):** Nutzer merged PRs manchmal, BEVOR der letzte Fix-Commit gepusht ist -> vor jedem Push `gh pr list --state open` pruefen; wenn PR schon gemerged, neuen Branch von aktuellem `main` + Cherry-Pick + neuer PR.

**Nächste Schritte:** Variante testen: gespiegeltes Profil 4BA rechts, AB rechts mit nur A-Nagel (Fallback 20 cm, wenn naegellos). Danach Sitzung schliessen.
