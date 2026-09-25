# asbuilt-orthobild-import-qgis

QGIS-Plugin **Profil_Ortho_Import** mit zwei Zweigen: Import von RealityCapture-
Orthobildern als senkrechte Profile (X = Stationierung, Y = Höhe) inklusive
Vermessungspunkten **und** der PhoToPlan/AutoCAD-Import (PPB/PRK).

## Inhalt

| Pfad | Beschreibung |
|------|--------------|
| `v1/`, `v2/` | Alte PhoToPlan-Skripte (Archiv, nicht weiterentwickelt) |
| `plugin/` | **QGIS-Plugin „Profil_Ortho_Import“** (Version 2.28) – Installation siehe `plugin/README_PLUGIN.md` |
| Testdaten | Beispiel-Datensatz Profil 5 AB (RC-Ortho + Vermessungs-Shapefile) für Tests |

## Voraussetzungen

- QGIS 3.x (Desktop)
- PhoToPlan-Projektdatei (`.ppb`) mit `BildZeilen`, `BildSpalten`, `BKS`, `BildPos`, `xAchse`/`yAchse`
- Orthobild als TIFF/TIF, PNG, JPG/JPEG, BMP, GIF oder JPEG2000
- Optional: Protokolldatei (`.prk`) mit Passpunkten

## Bedienung (QGIS)

Das Skript ist für die **QGIS-Python-Konsole** bzw. **Processing-Toolbox → Skripte** gedacht.

1. In QGIS öffnen: **Erweiterungen → Python-Konsole** (oder Processing-Toolbox → Scripts → Add Script from File)
2. Das Skript aus `v2/PhoToPlan_OrthoImporter_QGIS.py` ausführen
3. Dialoge nacheinander abarbeiten:
   - **Orthobild** wählen (`.tif`/`.tiff`/`.png`)
   - **Koordinatensystem** bestätigen (voreingestellt: EPSG:31467 / GK Zone 3; wird gemerkt)
   - **PPB-Datei** wählen (`.ppb`)
   - **PRK-Datei** wählen – **optional**, Abbrechen überspringt den Passpunkt-Import
4. Ergebnis:
   - Rasterlayer des Orthobilds (weiße Bereiche werden transparent dargestellt)
   - Worldfile neben dem Bild gespeichert (`.tfw` bei TIFF, `.pgw` bei PNG)
   - Passpunkte als Punktlayer "Passpunkte" mit Attributen Nr, LM, Hoehe

## Was das Skript macht

- Liest `BildZeilen`/`BildSpalten` (Bildauflösung in Pixel) aus der PPB
- Berechnet die Bildposition im lokalen Koordinatensystem (BKS) aus `Ursprung` und `xAchse`/`yAchse`
- Schreibt ein Worldfile mit Pixelgröße (aus Bildbreite/Höhe) und Position
- Legt den Rasterlayer an und setzt Weiß (RGB 255,255,255) auf 100 % Transparenz
- Parst die PRK und erzeugt einen Memory-Punktlayer der Passpunkte

## Fehlerbehandlung

- Ohne Orthobild oder PPB bricht das Skript mit einer Meldung ab
- Bei nicht geparsten PPB-Schlüsseln (z. B. `BildZeilen` fehlt) kann `re.search(...).group(1)` fehlschlagen – bitte prüfen, ob die PPB von PhoToPlan exportiert wurde
- Wird bei der Passpunkt-Zeile `int`/`float` ungültig, wird die Zeile übersprungen

## Entwicklung

Verbesserungen laufen über diesen Arbeitsablauf:

1. Du beschreibst den Wunsch/den Fehler hier im Chat
2. Änderungen werden auf einem Branch entwickelt
3. Nach Prüfung werden sie in den `main`-Branch übernommen
4. Du ziehst dir das Ergebnis mit `git pull` bzw. GitHub Desktop

## Versionierung

- **v1.1 (STABLE)** – Erstversion mit worldfilebasierter Georeferenzierung und Passpunkt-Import (PRK war Pflicht)
- **v2** – Verbesserte Nutzerführung: Orthobild zuerst, PPB-Startordner, PRK optional mit Rückfrage
- **v2.1** – CRS-Auswahl mit Merkfunktion (voreingestellt EPSG:31467 / GK Zone 3), behebt falschen Maßstab durch EPSG:4326-Fallback; robuste Fehlermeldungen bei ungültiger PPB; Umbenennung in „PhoToPlan Ortho-Import für QGIS“
- **v2.2 (Plugin)** – Gleiche Funktion als QGIS-Plugin mit Menüeintrag unter „Erweiterungen“ (ohne Icon), saubere Klassenstruktur, Fehlerdialog statt Absturz; das Konsolen-Skript in `v2/` bleibt parallel nutzbar
- **v2.5 (Plugin)** – Vollständiger Rasterformat-Support: BMP (.bpw), GIF und JPEG2000 (.gfw) zusätzlich zu TIFF/PNG/JPG – Plugin und Konsolen-Skript
- **v2.4 (Plugin)** – JPG/JPEG-Support: Dateifilter erweitert, Worldfile .jgw für JPG-Bilder (Plugin und Konsolen-Skript)
- **v2.3 (Plugin)** – Menüeintrag-Fix (initGui erzeugt jetzt den Eintrag „Profil-Ortho-Import starten“), Umbenennung in „PhoToPlan Profil-Ortho-Import“ zur Abgrenzung vom geplanten Flächen-Orthofoto-Import (Archäologie)
- **v2.6 (Plugin)** – RealityCapture-Import: zweiter Menüeintrag „RealityCapture-Orthobilder importieren" für den neuen Grabungs-Workflow. Das Plugin liest das CRS automatisch aus der .rsortho-Datei (z. B. epsg:25832 – ETRS89/UTM 32N), sucht die Worldfile selbst (.tif/.tfw, .jpg/.jgw, .png/.pgw, .bmp/.bpw, .gif/.jp2/.gfw) und unterstützt Mehrfachauswahl. Alle Bilder landen in einer Layergruppe „RealityCapture Orthobilder", weiß wird transparent. Fallback: gemerktes CRS bzw. EPSG:25832 als Standard.

## Struktur: Profil_Ortho_Import (ab v2.19)

```
Profil_Ortho_Import
├─ PhoToPlan/Asbuilt (PPB/PRK)
└─ RealityCapture (.rsortho + Worldfile + Vermessung)
```

- **PhoToPlan/Asbuilt:** Menueeintrag "Profil-Ortho-Import starten (PhoToPlan/Asbuilt)". Import mit automatischer Georeferenzierung aus der PPB-Datei, optionalem Passpunkt-Import aus der PRK, CRS-Auswahl mit Merkfunktion (voreingestellt EPSG:31467 / GK Zone 3).
- **RealityCapture:** Menueeintrag "RealityCapture-Orthobilder importieren". Worldfile und CRS (.rsortho) werden automatisch erkannt. Mit Punktquelle (CSV/Shapefile) folgt der Profil-Modus mit Anker-Ausrichtung, ohne Punktquelle der Flaechen-Modus (UTM-Koordinaten).

- **v2.8 (Plugin)** – RealityCapture-**Profil-Modus**: dritter Menüeintrag „RealityCapture-Profil importieren (Tachy)". Senkrechte RC-Orthobilder werden als echte Profile gelegt: X = laufende Meter (Stationierung ab 0), Y = absolute Höhe (mNHN). Die Tachy-CSV (Format `P_Nr,X,Y,Z`) wird automatisch in einen Punkt-Layer importiert, die Grundhöhe daraus abgeleitet (tiefster Punkt, im Dialog überschreibbar), und die Punktlage wird per Hauptachsen-Projektion auf die Profil-Achse projiziert (Häkchen zum Spiegeln). Das Profil entsteht als GDAL-VRT neben dem Original – keine Bildkopie, die RC-Worldfile bleibt unangetastet. Danach läuft das Koordinatenraster-Plugin wie gewohnt darüber.

- **v2.9 (Plugin)** – QVariant-Importfehler behoben (`QVariant` kommt aus `qgis.PyQt.QtCore`, nicht `qgis.core`) und Menü aufgeräumt: nur noch **zwei Einträge** unter Profil_Ortho_Import – „Profil-Ortho-Import starten (PhoToPlan/Asbuilt)" und „RealityCapture-Orthobilder importieren". Der RC-Eintrag fragt zuerst die Orthobilder ab, dann die Tachy-CSV (Worldfile und .rsortho werden automatisch mitgenommen); **Abbrechen bei der CSV = Flächen-Modus** (Import wie gehabt mit UTM-Koordinaten).

- **v2.10 (Plugin)** – Live-Nachjustage für den RC-Profil-Modus (nach dem Vorbild des Koordinatenraster-Plugins): Nach dem Import fragt „Liegen die Tachy-Punkte richtig auf dem Profilbild?" – bei „Nein" öffnet sich das Steuerkreuz (◀▲▼▶, 1 Klick = 1 cm, gedrückt halten = wiederholt), die Tachy-Punkte werden live relativ zum Profilbild verschoben, inkl. Spiegel-Häkchen. Abbrechen stellt den Urzustand wieder her. Abschluss-Meldung mit Diagnose: UTM-Bereich der Tachy-Punkte, Worldfile-Ursprung und Warnung, falls die Worldfile kilometerweit von den Punkten entfernt liegt (Export-Mix-Vermutung).

- **v2.11 (Plugin)** – RC-Profil-Modus, runde 2: (1) UTM-Punkt-Layer entfernt – die Tachy-Punkte landen nur noch als „Tachy-Punkte (Profil)" auf Stationierung/Höhe, niemand landet mehr versehentlich bei den Rechts-/Hochwerten. (2) Die Karte zoomt sofort auf das Profil, BEV Dialogfragen kommen – die Prüfung „passen Punkte und Bild zusammen?" ist jetzt ohne Fenster-Wegklicken möglich. (3) Die Ja/Nein-Abfrage ist weg: Das Justier-Steuerkreuz öffnet sich nach dem Import direkt, nicht-modal (Karte bleibt frei bedienbar, zoomen/verschieben möglich). Passt alles: einfach „OK" – Abschlussmeldung mit Diagnose. Abbrechen stellt den Ausgangszustand wieder her.

- **v2.12 (Plugin)** – RC-Profil-Modus: **automatische exakte X-Platzierung**. Wenn Worldfile und Tachy-CSV zum selben RealityCapture-Export gehören (Plausibilitätsprüfung über die UTM-Ostwerte), sitzt jeder Passpunkt per Ostwert exakt an seiner Bildposition – kein Schätzen, keine Spiegel-Rätsel, die Richtung ergibt sich aus den Koordinaten. Mehrere Bilder ordnen sich automatisch nebeneinander an. Passt die Worldfile nicht zu den Punkten (z. B. Export-Mix), greift die bisherige Punktketten-Schätzung und die Diagnose warnt mit dem Abstand. Die Idee der Koordinaten-basierten Profil-Transformation folgt dem Ansatz von profileAAR (ISAAKiel, Mennenga/Schmütz/Rinne 2023, DOI 10.5281/zenodo.8228250).
- **v2.13 (Plugin)** – RC-Profil-Modus: **Verankerung über die rsortho-Rekonstruktions-Box**. Deine Diagnose war richtig: Die Orthoansicht wird in RealityCapture an zwei Stellen bestimmt – durch die Rekonstruktions-Box (in der .rsortho gespeichert: Mittelpunkt `centre` und Breite `widthHeightDepth`) und durch die Worldfile. Bei einem Export-Mix ist die Worldfile unbrauchbar (23 km daneben), die Box passt aber exakt zu den Tachy-Punkten. v2.13 liest die Box direkt aus der .rsortho und verankert die Stationierung darüber: Plausibilitätsprüfung (Box-Mitte max. 50 m von den Punkten entfernt), Projektion jedes Tachy-Punkts auf die PCA-Hauptachse der Punktkette, Stationierung 0 = linke Bildkante. Kaskade: rsortho-Box → Worldfile-UTM (wie v2.12) → Punktketten-Schätzung mit km-Warnung. Die Abschlussmeldung zeigt die verwendete Verankerung samt Box-Diagnose.
- **v2.14 (Plugin)** – RC-Profil-Modus: **Ausreisser-Filter fuer die Tachy-CSV**. Ein einziger Punkt mit Kilometer-Abstand (Fehlmessung oder Punkt eines anderen Profils in der CSV) sabotierte bisher alles: Box-Plausibilitaetspruefung (Mittelwert weggezogen -> "EXAKT" fiel auf "Schaetzung" zurueck), PCA-Hauptachse (kippt komplett) und Grundhoehe (min z!). v2.14 filtert solche Punkte vor der Verankerung automatisch (Median-basiert: Punkte weiter als das 5-Fache des medianen Punktabstands bzw. min. 5 m vom Median-Zentrum entfernt werden ignoriert). Die Abschlussmeldung zeigt die Anzahl ignorierter Punkte, die Diagnose nur noch die gueltigen Punkte. Zusaetzlich: **Tachy-Punkte liegen im Layerstack jetzt ueber dem Orthobild** (Punkt-Layer wird erst nach den Bild-Layern erzeugt).
- **v2.15 (Plugin)** – RC-Profil-Modus: **Robustere .rsortho-Suche**. Bisher musste die .rsortho exakt genauso heissen wie das Orthobild (Bild.tiff -> Bild.rsortho) - wurde das Bild umbenannt oder die .rsortho anders benannt, wurde die Rekonstruktions-Box gar nicht gefunden und die Verankerung fiel stillschweigend auf die Schaetzung zurueck. v2.15 sucht nun kaskadiert: (1) gleicher Name wie das Bild, (2) beliebige .rsortho im Ordner, bevorzugt mit "ortho_projection" im Namen, (3) sonst die erste .rsortho im Ordner. Die Abschlussmeldung meldet jetzt auch, wenn KEINE Box gefunden wurde ("rsortho-Box: NICHT GEFUNDEN"), damit dieser Fall nie wieder unbemerkt bleibt.
- **v2.16 (Plugin)** – RC-Profil-Modus: **Punkt-Layer bleibt zuverlaessig ueber dem Orthobild**. v2.14 hatte die Erzeugungsreihenfolge getauscht, aber der Punkt-Layer wird bei jeder Pfeiltasten-Betaetigung (Live-Nachjustage) neu erzeugt und landete dabei immer wieder UNTER dem Bild im Layerstack - manuelle Justage war so kaum moeglich. v2.16 haengt den Punkt-Layer bei jeder Erzeugung mit insertChildNode(0, ...) an Position 1 der Layergruppe ein: Er bleibt jetzt permanent oben, egal wie oft die Punkte live neu gezeichnet werden.
- **v2.17 (Plugin)** – RC-Profil-Modus: **Shapefile-Support + Vollvermessung als Punktquelle**. Neben der CSV akzeptiert das Plugin jetzt direkt das vermessene Shapefile der Grabung (Punkt-Layer mit Z/eHoehe-Attribut, z. B. aus der Tachy-Software): Die Original-UTM-Geometrie wird gelesen (keine vorverdrehten CSV-Koordinaten mehr noetig). Alle vermessenen Punkte landen auf dem Profilbild, aufgeteilt in zwei Layer nach Nutzerwunsch: **"Einmessung (Profil)"** (alle Punkte ohne _PP_ im Namen: Profilumriss, Stratigraphie, Befunde - als Ausgraeber erkennt man am Bildkontext, was was ist) und **"Passpunkte (Profil)"** (Punkte mit _PP_ im Namen). Die Grundhoehe wird jetzt aus ALLEN Punkten bestimmt (tiefster vermessener Punkt = Profilboden statt tiefster Passpunkt) - der Y-Versatz schrumpft damit auf den echten Bildrand-Rest. Dateiauswahl im RC-Dialog nimmt .shp und .csv entgegen.
- **v2.18 (Plugin)** – RC-Profil-Modus: **Hoehenfeld-Prioritaet im Shapefile gefixt**. v2.17 erkannte als Hoehenfeld das erste passende Attribut - bei Grabungs-Shapefiles mit mehreren Hoehenspalten (eHoehe = Konstante/Kennung, oHoehe = echte Hoehe, Z = echte Hoehe) traf das eHoehe: Alle Punkte lagen auf 1.000 m Hoehe als "Perlenschnur" unter dem Profilbild. v2.18 waehlt mit klarer Prioritaet: Z / z_wert -> oHoehe -> eHoehe (letzter Fallback). Zusaetzlich liest die Abschlussmeldung die Plugin-Version jetzt aus der metadata.txt (die Angabe war versehentlich hardkodiert und zeigte "2.14").
- **v2.19 (Plugin)** – RC-Profil-Modus: **Anker-Modus – die Punkte folgen deinen Klicks**. Die automatische Verankerung (rsortho-Box/Worldfile) scheiterte an der Praxis: Die RC-Rekonstruktions-Box steht nicht in der Wandebene (Verkantung ~3.5 Grad, Massstab ~3 % daneben), Worldfile-Exporte koennen kilometerweit danebenliegen. v2.19 dreht den Spiess um: Du klickst 2-4 Passpunkte (Punktnummer mit `_PP_`) **direkt im Orthobild an**, das Plugin berechnet daraus Rotation + Massstab + Verschiebung (Aehnlichkeits-Transformation, Plausibilitaetspruefung nach profileAAR-Vorbild) und richtet **alle** Vermessungspunkte exakt danach aus. Der Anker-Restfehler (RMS) wird angezeigt (> 2 cm = Warnhinweis). Spiegelung bleibt bewusst als manuelles Haekchen im Justierfenster (deterministisch statt geraten). Weitere Aenderungen: (1) **Layer-Trennung**: Passpunkte (`_PP_` im Namen) -> Layer **Passpunkte**, alle uebrigen Vermessungspunkte (Profilraender, Stratigraphie, Befunde) -> Layer **Aufmass Profil** – beide immer ueber dem Orthobild. (2) **Bereinigung**: Die gescheiterte rsortho-Box-/Worldfile-Verankerung (v2.12-v2.18-Kaskade) wurde entfernt – vom Anker-Modus abgeloest. Der PhoToPlan/AutoCAD-Zweig (PPB/PRK) bleibt als eigener Menueeintrag vollstaendig erhalten. (3) Guard gegen transformierte Derivate: Enthaelt das Hoehenfeld einen Grosswert (> 100000, sieht nach Rechts/Hoch aus), bricht der Import mit klarer Meldung ab statt Unsinn zu zeichnen (Schutz vor `*_mod`-Datensaetzen).
- **v2.21 (Plugin)** – RC-Profil-Modus: **Anker-Modus wie QGIS-Georeferenzierung**. Die Nummern-Dropdown-Abfrage ('Welcher Passpunkt ist dran?') ist weg. Stattdessen der vertraute Georeferencer-Workflow: 1. Klick auf den Passpunkt im Punkt-Layer (automatisches Snapping auf den naechsten Passpunkt), 2. Klick auf die zugehoerige Stelle im Orthobild – visualisiert durch rote (Passpunkt) und blaue (Ziel) Kreuz-Marker. Ab 3 Paaren wird 'Ausrichten' aktiv, weitere Paare verbessern das Ergebnis. Danach wie gehabt Feinjustage-Dialog und Abschlussdiagnose mit RMS.
- **v2.22 (Plugin)** – Zwei Fixes: (1) **QColor-Importfehler behoben** – `QColor` kommt aus `qgis.PyQt.QtGui`, nicht `QtCore` (gleiche Falle wie damals `QVariant`); der Anker-Modus brach beim Erzeugen der Marker ab. (2) **Menue-Eintraege verkuerzt** (Nutzerwunsch): unter Erweiterungen → Profil_Ortho_Import heisst es jetzt nur noch "AutoCad/AsBuilt" und "RealityCapture".
- **v2.23 (Plugin)** – **Anker-Modus repariert: Klicks kamen nie an**. Ursache war der klassische PyQt-Besitzfehler: Das Klick-Werkzeug (QgsMapTool) war nur eine lokale Variable – Python raeumte es nach dem Methodenende auf, QGIS deaktivierte es still, jedes Klicken war nur noch Karten-Schieben. Symptome: kein Snapping, 'Ausrichten' blieb ausgegraut, Enter traf den Abbrechen-Button. Das Werkzeug (und der Anker-Dialog) haengen jetzt am Plugin-Objekt und ueberleben bis zum Abschluss; beim Beenden/Abbrechen wird das vorherige Karten-Werkzeug sauber wiederhergestellt und die Referenz freigegeben.
- **v2.24 (Plugin)** – Anker-Modus: (1) **Spiegelungs-Erkennung** – ist das Orthobild spiegelverkehrt zu den Vermessungspunkten, berechnet das Plugin beim Ausrichten beide Varianten (normal/gespiegelt) und waehlt automatisch die mit dem kleineren Restfehler; die Abschlussmeldung teilt die getroffene Entscheidung mit. (2) **Anker-Dialog bleibt sichtbar** – er haengt jetzt am Hauptfenster und bleibt immer oben, der 'Ausrichten'-Button verschwindet nicht mehr hinter QGIS nach dem ersten Karten-Klick.
- **v2.25 (Plugin)** – Hotfix: `NameError: name 'laenge' is not defined` beim 'Ausrichten' behoben – die Spiegel-Erkennung aus v2.24 griff auf eine Variable zu, die im Anker-Dialog nicht existiert; die Profillaenge wird jetzt korrekt aus `zustaende['laenge']` gelesen.
- **v2.29 (Plugin)** – **Worldfile-Rotation ist kein Abbruchgrund mehr.** Analyse des Fehlerfalls (Testdaten `Testdaten/Rotation-Fehler Worldfile/`): RC schreibt die Neigung der Reconstruction Region als Rotation in die Worldfile – bei dem neuen Profil-5-Export stand die Box mit −1,87° Roll im UTM-Raster, die Worldfile enthielt exakt diese +1,87° in Zeile 2/3. Der bisherige Rotation-Check ("Zeile 2/3 sind nicht null") brach den Import deshalb ab, obwohl RC korrekt arbeitete und der Anker-Modus die Neigung ohnehin automatisch ausgleicht (Pixelgrößen werden über den Hypotenuse-Weg aus den rotierten Zeilen bestimmt, die Rotation des Fits gleicht die Box-Neigung aus). v2.29: Kleine Rotationen (< 10°) laufen durch – der Parameter-Dialog informiert über die gemessene Worldfile-Rotation ("Harmlos: Der Anker-Modus gleicht die Neigung aus"), die Abschlussdiagnose zeigt die größte Rotation aller Bilder. Nur bei grotesken Winkeln (> 10°, Hinweis auf falsches Bild/Export-Mix) bricht der Import weiterhin mit klarer Meldung ab. Verifiziert mit den echten Testdaten: neue TFW (Rotation +1,8652°) läuft durch, alte projection_4 (achsparallel, 0°) verhält sich unveraendert.
- **v2.28 (Plugin)** – **View-Feld-Semantik nach profileAAR: Automatische links/rechts-Anpassung der Punkt-Reihe VOR dem Verankern.** Recherche in Code und Handbuch von profileAAR (ISAAKiel, DOI 10.5281/zenodo.8228250) ergab: Das View-Feld ist der Standort des Beobachters ("view from ..."), N/E und S/W bilden 180-Grad-Paare, und die Ansichtsrichtung legt deterministisch fest, in welche Richtung die Punktkette im exportierten Profil läuft. v2.28 liest das View-Feld (N/E/S/W/O) aus dem Vermessungs-Shapefile, berechnet die Blickrichtung des Beobachters relativ zur Profil-Achse (PCA-Hauptachse) und spiegelt die Punkt-Reihe (Stationierung s -> Laenge - s) falls die Kette foto-inkonform läuft – Höhen (z) bleiben unberührt. Danach wird wie gehabt per Anker-Klick verankert; der Anker-Dialog zeigt die View-Info und warnt bei kollinearen Passpunkten (Spiegelungs-Erkennung aus Klicks kann mehrdeutig sein). Fällt das View-Feld weg oder fehlt (CSV, fremde Shapefiles), entscheidet wie bisher der Klick-Anker allein – nichts verschlechtert sich. Verifiziert mit allen 5 Test-Profilen im Repo: Profil 5 (View=E) und 6/8/9 (E/N/E/E) werden korrekt gespiegelt (der Benutzertest an Profil 5 bewies die Notwendigkeit), Profil 7 (View=W) bleibt unveraendert – die Regel ist selektiv, nicht pauschal. Zusätzlich erkennt v2.28 das ID-Feld `PunktID` (ohne Unterstrich, wie in Profil 6–8).
- **v2.27 (Plugin)** – **Paradigmenwechsel: Das Orthobild wird an die Vermessungspunkte gefittet – nie umgekehrt.** Der Workflow-Fehler aller Vorgängerversionen war die Richtung: Die Punkte wurden ins Bild-Koordinatensystem transformiert, was bei Chiralitäts-Abweichung zur berüchtigten 180°-Kopfüber-Lösung führte (Spiegelung ≡ 180°-Drehung bei kollinearen Punkten) und die Höhenachse brach. v2.27 dreht den Fit um: Nach dem Ankern werden die Klick-Positionen als QUELLE und die echten Punkt-Koordinaten (Stationierung, mNHN-Höhe) als ZIEL interpretiert – das Orthobild wird per vollem affinem GeoTransform im VRT (Rotation, Maßstab, Versatz UND ggf. Spiegelung) exakt auf die Punkte gelegt. Die automatische Spiegelungs-Erkennung prüft alle Varianten (normal / links-rechts / oben-unten) und wählt die mit dem kleinsten RMS – dank der echten 2D-Verteilung der Passpunkte (PP_02 weicht 0,43 m von der Kette ab) ist die Unterscheidung eindeutig, mit deinen Testdaten verifiziert (RMS 2–4 mm richtig vs. 29 cm falsch). Die Spiegel-Häkchen aus v2.26 sind komplett entfernt – keine Rätsel mehr. Die Feinnachjustage verschiebt nur noch das ORTHOBILD (die Punkte bleiben unangetastet), Punkt-Layer werden bei jedem Update sauber ersetzt statt sich zu stapeln. X = Laufende Meter und Y = Höhe (mNHN) sind damit zu 100 % garantierbar, die fertigen Pläne sind vergleichbar wegen der Stratigrafie. Die rsortho-Box-Orientierung wurde geprüft und VERWORFEN als Verankerungsquelle (Achsen in der Datei nicht konsistent dekodierbar, ~66° neben der Wandrichtung).
- **v2.26 (Plugin)** – Punkt-Spiegelung vor dem Ankern (nur Vermessungspunkte, Orthobild unangetastet), zwei Häkchen links/rechts und oben/unten im Parameter-Dialog – übergangsweise nach Nutzerwiderlegung der Bild-Spiegelung (lesbare Passpunktmarker-Nummern beweisen: Bild korrekt). Mit v2.27 durch die automatische Erkennung aus den Anker-Klicks ersetzt.
- **v2.20 (Plugin)** – RC-Profil-Modus: **Hoehenfeld-Prioritaet wiederhergestellt (Regression aus v2.19 behoben)**. Beim Neubau fuer den Anker-Modus war die v2.18-Prioritaet verloren gegangen: Das Plugin wahlte das erste passende Hoehenfeld in Dateireihenfolge – bei Grabungs-Shapefiles traf das `eHoehe` (Konstante 1.00), alle Punkte lagen als Perlschnur auf einer Hoehenlinie. v2.20 waehlt wieder mit klarer Prioritaet: `Z` / `z_wert` -> `oHoehe` -> `eHoehe` (letzter Fallback). Mit den Testdaten verifiziert: `Z` (110.462 m) wird gewaehlt, nicht `eHoehe` (1.00).
