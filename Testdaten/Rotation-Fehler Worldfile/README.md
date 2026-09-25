# Testdaten: Rotation-Fehler Worldfile

Fehlermeldung (RC-Profil-Modus, v2.28):

> Die Worldfile enthaelt eine Rotation (Zeile 2/3 sind nicht null).
> RC-Profilbilder sind achsparallel - bitte pruefen, ob Worldfile
> und Orthobild zusammenpassen.

## Was hier abgelegt werden soll

Alle Dateien des **einen** Imports, bei dem die Meldung kam:

- das Orthobild (.tiff oder .jpg/.png/.bmp)
- die zugehoerige Worldfile (.tfw/.jgw/.pgw/.bpw)
- die .rsortho, falls vorhanden
- das Vermessungs-Shapefile bzw. die CSV, falls der Profil-Modus benutzt wurde
- optional: Screenshot der QGIS-Layerliste zum Zeitpunkt des Fehlers

Bitte alles aus **einem** Export/Ordner - nicht mischen, sonst
veraendert man das Symptom (siehe 23-km-Export-Mix-Faelle).

## Was der Fehler bedeutet

Zeile 2 und 3 einer Worldfile enthalten die Rotationsanteile der
Pixel-Achsen. Der RC-Profil-Import erwartet achsparallele Bilder
(Zeile 2/3 = 0). Eine gedrehte Worldfile bedeutet meistens:

- ein "global"-Export statt des Wand-Orthos wurde gewaehlt, oder
- Worldfile und Orthobild gehoeren zu verschiedenen Exporten.

Sobald hier ein vollstaendiger Satz liegt, wird der Fall analysiert
und entschieden: Meldung gerechtfertigt (Datenproblem) oder der
Check zu streng (Plugin-Fix).
