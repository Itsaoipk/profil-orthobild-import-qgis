# Plugin-Installation: PhoToPlan Profil-Ortho-Import (v2.5)

## Installieren

1. Repo als ZIP herunterladen (grüner „<> Code"-Button → Download ZIP) und entpacken
2. Den Ordner `plugin/photoplan_profilortho_import` in das QGIS-Plugin-Verzeichnis kopieren:
   - **Windows:** `C:\Users\<NUTZER>\AppData\Roaming\QGIS\QGIS3\profiles\default\python\plugins\`
3. QGIS neu starten
4. Prüfen: **Erweiterungen → Plugins installieren/verwalten → Installiert** → „PhoToPlan Profil-Ortho-Import" muss aktiviert (Haken) sein
5. Aufrufen: Menü **Erweiterungen → PhoToPlan Ortho-Import → Profil-Ortho-Import starten**

## Benutzen

1. Orthobild wählen (`.tif`/`.tiff`/`.png`/`.jpg`/`.jpeg`/`.bmp`/`.gif`/`.jp2`/`.j2k`)
2. Koordinatensystem bestätigen (voreingestellt EPSG:31467 / GK Zone 3, mit Merkfunktion)
3. PPB-Datei wählen
4. PRK-Datei wählen (optional, Abbrechen überspringt den Passpunkt-Import)

Ergebnis: georeferenzierter Rasterlayer mit weißer Transparenz, Worldfile neben dem Bild, optional Passpunkte als Punktlayer, Projekt-CRS wird gesetzt.

Beim RealityCapture-Profilimport kann ein Präfix für die Layer **Profilnägel**, **Aufmaß Profil** und **Passpunkte** eingegeben werden. Als Vorschlag wird der Name des ersten Orthobilds verwendet; so bleiben die Layer mehrerer Profile im selben Projekt unterscheidbar. Leere Eingabe behält die bisherigen Layernamen bei.

## Aktualisieren

1. Neue ZIP herunterladen
2. Im Plugin-Verzeichnis den alten Ordner `photoplan_profilortho_import` löschen
3. Neuen Ordner hineinkopieren
4. QGIS neu starten

**Wichtig nach der Umbenennung:** Falls vorher `photoplan_ortho_import` installiert war, diesen alten Ordner im Plugin-Verzeichnis löschen, sonst existieren zwei Plugins mit ähnlichem Namen.

## Abgrenzung

Dieses Plugin importiert **Profil-Orthobilder** (Längsprofile). Für den Import von **Flächen-Orthofotos** (z. B. archäologische Ausgrabungen) ist ein separates Plugin geplant (`photoplan_flaechenortho_import`).

## Fehlermeldung

Tritt ein Fehler auf, erscheint ein Dialog mit der Meldung – bitte Wortlaut an den Entwickler weitergeben (oder im Repo als Issue beschreiben: https://github.com/Itsaoipk/asbuilt-orthobild-import-qgis/issues).
