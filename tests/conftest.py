"""Install QGIS and Qt substitutes before importing the plugin."""

import sys
from types import ModuleType
from unittest.mock import MagicMock


def mock_module(name, attributes):
    """Provide explicit mock attributes for an imported module."""
    module = ModuleType(name)
    for attribute in attributes:
        setattr(module, attribute, MagicMock(name=attribute))
    sys.modules[name] = module
    return module


qgis = mock_module("qgis", [])
qgis.core = mock_module(
    "qgis.core",
    [
        "Qgis",
        "QgsCoordinateReferenceSystem",
        "QgsExpression",
        "QgsMessageLog",
        "QgsProcessingFeedback",
        "QgsProject",
        "QgsSettings",
        "QgsVectorLayer",
        "QgsWkbTypes",
    ],
)
qgis.core.QgsWkbTypes.PolygonGeometry = 2
qgis.core.Qgis.Info = 0
qgis.core.Qgis.Warning = 1
qgis.core.Qgis.Critical = 2
qgis.core.QgsSettings.return_value.value.return_value = "ru"
qgis.core.QgsExpression.quotedColumnRef.side_effect = lambda field: f'"{field}"'


def quote_string(value):
    """Simulate QGIS quoting for string literals."""
    return "'" + value.replace("'", "''") + "'"


qgis.core.QgsExpression.quotedString.side_effect = quote_string
qgis.gui = mock_module("qgis.gui", ["QgsFileWidget"])
processing = mock_module("processing", ["run"])
qgis.PyQt = mock_module("qgis.PyQt", [])
qgis.PyQt.QtCore = mock_module(
    "qgis.PyQt.QtCore", ["QCoreApplication", "QLocale", "Qt", "QTranslator", "QTimer"]
)
qgis.PyQt.QtCore.QCoreApplication.translate.side_effect = lambda context, text: text
qgis.PyQt.QtGui = mock_module("qgis.PyQt.QtGui", ["QIcon", "QIntValidator"])
qgis.PyQt.QtWidgets = mock_module(
    "qgis.PyQt.QtWidgets", ["QAction", "QMessageBox", "QProgressDialog", "QDialogButtonBox"]
)
qgis.PyQt.uic = mock_module("qgis.PyQt.uic", ["loadUiType"])


class MockDialog:
    """Replace the Qt base class with an object that records acceptance."""

    def __init__(self, parent=None):
        self.parent = parent
        self.accepted = False

    def accept(self):
        self.accepted = True

    def showEvent(self, event):
        pass


class MockForm:
    """Provide the named widgets used by ClipReprojectDialog."""

    def setupUi(self, dialog):
        for name in (
            "osm_path",
            "adm_shp",
            "field_name",
            "field_value",
            "epsg_code",
            "result_path",
            "show_results",
            "button_box",
            "validation_status",
        ):
            setattr(dialog, name, MagicMock(name=name))
        for widget in (dialog.osm_path, dialog.adm_shp, dialog.result_path):
            widget.filePath.return_value = ""
        for widget in (dialog.field_name, dialog.field_value, dialog.epsg_code):
            widget.text.return_value = ""


qgis.PyQt.QtWidgets.QDialog = MockDialog
qgis.PyQt.uic.loadUiType.return_value = (MockForm, object)
