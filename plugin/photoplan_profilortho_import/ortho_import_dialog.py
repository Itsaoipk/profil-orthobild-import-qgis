import os

from qgis.PyQt.QtWidgets import (
    QAction,
    QFileDialog,
    QMessageBox
)
from qgis.core import (
    QgsProject
)


class OrthoImportDialog:

    def __init__(self, iface):
        self.iface = iface
        self.aktion = None
        self.aktion_rc = None

    def initGui(self):

        self.aktion = QAction(
            "RealityCapture-Orthobilder importieren",
            self.iface.mainWindow()
        )

        self.aktion.triggered.connect(self.run_rc)

        self.iface.addPluginToMenu(
            "Profil_Ortho_Import",
            self.aktion
        )

    def unload(self):

        if self.aktion:
            self.iface.removePluginMenu(
                "Profil_Ortho_Import",
                self.aktion
            )
        self.aktion = None

    def run_rc(self):
        try:
            from .rc_import import RcOrthoImporter, BILD_FILTER
            from .rc_profil_import import RcProfilImporter

            img_files, _ = QFileDialog.getOpenFileNames(
                None,
                "RealityCapture-Orthobilder w\u00e4hlen",
                "",
                BILD_FILTER
            )
            if not img_files:
                raise Exception("Keine Orthobilder gew\u00e4hlt.")

            csv_datei, _ = QFileDialog.getOpenFileName(
                None,
                "Tachy-Punkte waehlen (CSV oder Shapefile) - "
                "Abbrechen fuer Flaechen-Modus",
                os.path.dirname(img_files[0]),
                "Punkte (*.csv *.txt *.shp);;CSV (*.csv);;"
                "Shapefile (*.shp);;Text (*.txt);;Alle Dateien (*.*)"
            )

            if csv_datei:
                importer = RcProfilImporter(self.iface)
                importer.ausfuehren(img_files, csv_datei)
            else:
                importer = RcOrthoImporter(self.iface)
                importer.ausfuehren_mit_bildern(img_files)
        except Exception as fehler:
            QMessageBox.critical(
                None,
                "RealityCapture Ortho-Import",
                str(fehler)
            )
