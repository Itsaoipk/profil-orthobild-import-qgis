# Plugin-Installation: PhoToPlan Ortho-Import (v2.2)

## Installieren

1. Repo als ZIP herunterladen (grüner „<> Code"-Button → Download ZIP) und entpacken
2. Den Ordner `plugin/photoplan_ortho_import` in das QGIS-Plugin-Verzeichnis kopieren:
   - **Windows:** `C:\Users\<NUTZER>\AppData\Roaming\QGIS\QGIS3\profiles\default\python\plugins\`
   - Schneller Weg: In QGIS-Menü **Erweiterungen → Plugins installieren/verwalten** → Reiter „Installiert aus ZIP" ist hier nicht nötig; alternativ mit dem Plugin **„Plugin Reinstaller"** – am einfachsten ist aber das direkte Kopieren in den Ordner oben.
3. QGIS neu starten (oder Plugin über den Plugin-Manager aktivieren)
4. Prüfen: **Erweiterungen → Plugins installieren/verwalten → Installiert** → „PhoToPlan Ortho-Import" muss aktiviert (Haken) sein
5. Aufrufen: Menü **Erweiterungen → PhoToPlan Ortho-Import → Import starten**

## Benutzen

1. Orthobild wählen (`.tif`/`.tiff`/`.png`)
2. Koordinatensystem bestätigen (voreingestellt EPSG:31467 / GK Zone 3, mit Merkfunktion)
3. PPB-Datei wählen
4. PRK-Datei wählen (optional, Abbrechen überspringt den Passpunkt-Import)

Ergebnis: georeferenzierter Rasterlayer mit weißer Transparenz, Worldfile neben dem Bild, optional Passpunkte als Punktlayer, Projekt-CRS wird gesetzt.

## Aktualisieren

1. Neue ZIP herunterladen
2. Im Plugin-Verzeichnis den alten Ordner `photoplan_ortho_import` löschen
3. Neuen Ordner hineinkopieren
4. QGIS neu starten

## Fehlermeldung

Tritt ein Fehler auf, erscheint ein Dialog mit der Meldung – bitte Wortlaut an den Entwickler weitergeben (oder im Repo als Issue beschreiben: https://github.com/Itsaoipk/asbuilt-orthobild-import-qgis/issues).
