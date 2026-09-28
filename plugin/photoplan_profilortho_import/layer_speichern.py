"""Temporaere Layer dauerhaft speichern.

Schreibt alle Memory-Layer des Projekts in EIN GeoPackage, uebertraegt
Styling (Renderer) UND Beschriftung (Labeling) und ersetzt die
temporaren Layer an derselben Stelle im Layerstack. Damit bleiben
Striche, Ticks und Beschriftungen vollstaendig erhalten.
"""

import os
import re

from qgis.PyQt.QtWidgets import (
    QFileDialog,
    QMessageBox
)
from qgis.core import (
    QgsProject,
    QgsVectorFileWriter,
    QgsVectorLayer
)


def _temporaere_layer_sammeln():
    """Alle Memory-Vektorlayer des Projekts samt Gruppenzugehoerigkeit."""

    ergebnis = []
    root = QgsProject.instance().layerTreeRoot()

    for knoten in root.findLayers():
        layer = knoten.layer()
        if not isinstance(layer, QgsVectorLayer):
            continue
        if layer.providerType() != "memory":
            continue
        if layer.featureCount() == 0 and layer.extent().isEmpty():
            continue
        ergebnis.append((knoten, layer))

    return ergebnis


def _layername_bereinigen(name):
    """Layername fuer GeoPackage: nur zulaessige Zeichen."""

    bereinigt = re.sub(r"[^\w .-]", "_", name, flags=re.UNICODE)
    return bereinigt or "layer"


def _speichern_dialog(anzahl):
    """Dateiauswahl fuer das GeoPackage."""

    pfad, _ = QFileDialog.getSaveFileName(
        None,
        "GeoPackage speichern ({} temporäre Layer)".format(anzahl),
        "",
        "GeoPackage (*.gpkg)"
    )

    if not pfad:
        return None

    if not pfad.lower().endswith(".gpkg"):
        pfad += ".gpkg"

    return pfad


def _optionen_fuer(index, layer_name):
    """SaveVectorOptions: erste Layer neu, weitere angehaengt."""

    optionen = QgsVectorFileWriter.SaveVectorOptions()
    optionen.driverName = "GPKG"
    optionen.layerName = layer_name
    optionen.fileEncoding = "UTF-8"
    if index == 0:
        optionen.actionOnExistingFile = (
            QgsVectorFileWriter.CreateOrOverwriteFile
        )
    else:
        optionen.actionOnExistingFile = (
            QgsVectorFileWriter.CreateOrOverwriteLayer
        )
    return optionen


def _schreiben(layer, pfad, index):
    """Schreibt einen Layer ins GeoPackage. Rueckgabe: Fehlermeldung oder None."""

    layer_name = _layername_bereinigen(layer.name())
    optionen = _optionen_fuer(index, layer_name)

    try:
        fehler, meldung, _, _ = QgsVectorFileWriter.writeAsVectorFormatV3(
            layer, pfad, optionen
        )
    except TypeError:
        fehler, meldung, _, _ = QgsVectorFileWriter.writeAsVectorFormatV3(
            layer,
            pfad,
            QgsProject.instance().transformContext(),
            optionen
        )

    if fehler != QgsVectorFileWriter.NoError:
        return (
            "Layer '{}' konnte nicht gespeichert werden:\n{}".format(
                layer.name(), meldung
            )
        )
    return None


def _stil_uebertragen(quelle, ziel):
    """Renderer, Labeling, Transparenz und Mischmodus uebertragen."""

    ziel.setRenderer(quelle.renderer().clone())

    if quelle.labeling() is not None:
        ziel.setLabeling(quelle.labeling().clone())
        ziel.setLabelsEnabled(quelle.labelsEnabled())

    ziel.setOpacity(quelle.opacity())
    ziel.setBlendMode(quelle.blendMode())


def _ersetzen(knoten, layer, pfad):
    """Erzeugt den gespeicherten Layer und ersetzt den Memory-Layer."""

    layer_name = _layername_bereinigen(layer.name())
    ziel = QgsVectorLayer(
        "{}|layername='{}'".format(pfad, layer_name),
        layer.name(),
        "ogr"
    )

    if not ziel.isValid():
        raise Exception(
            "Gespeicherter Layer '{}' konnte nicht geladen "
            "werden.".format(layer.name())
        )

    _stil_uebertragen(layer, ziel)

    QgsProject.instance().addMapLayer(ziel, False)

    parent = knoten.parent()
    index = parent.children().index(knoten) if knoten in parent.children() \
        else len(parent.children())

    if hasattr(parent, "insertLayer"):
        parent.insertLayer(index, ziel)
    elif hasattr(parent, "insertChildNode"):
        from qgis.core import QgsLayerTreeLayer
        parent.insertChildNode(
            index,
            QgsLayerTreeLayer(ziel)
        )

    QgsProject.instance().removeMapLayer(layer.id())

    return ziel


def temporaere_layer_speichern(titel="Layer speichern"):
    """Speichert alle temporaren Layer als GeoPackage und ersetzt sie."""

    eintraege = _temporaere_layer_sammeln()

    if not eintraege:
        QMessageBox.information(
            None,
            titel,
            "Keine temporären Layer im Projekt gefunden."
        )
        return []

    pfad = _speichern_dialog(len(eintraege))
    if not pfad:
        return []

    ordner = os.path.dirname(pfad)
    if ordner and not os.path.isdir(ordner):
        QMessageBox.critical(
            None,
            titel,
            "Zielordner existiert nicht:\n{}".format(ordner)
        )
        return []

    gespeichert = []
    fehler = []

    for index, (knoten, layer) in enumerate(eintraege):
        meldung = _schreiben(layer, pfad, index)
        if meldung:
            fehler.append(meldung)
            continue
        try:
            _ersetzen(knoten, layer, pfad)
            gespeichert.append(layer.name())
        except Exception as ausnahme:
            fehler.append(str(ausnahme))

    if gespeichert:
        QMessageBox.information(
            None,
            titel,
            "{} Layer gespeichert in:\n{}\n\n"
            "Temporäre Layer wurden im Layerstack ersetzt "
            "(Styling und Beschriftung übernommen).".format(
                len(gespeichert), pfad
            )
        )

    if fehler:
        QMessageBox.warning(
            None,
            titel,
            "Fehler beim Speichern:\n\n" + "\n".join(fehler)
        )

    return gespeichert
