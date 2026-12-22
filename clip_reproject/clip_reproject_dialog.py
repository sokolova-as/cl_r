# -*- coding: utf-8 -*-
"""Dialog and live input validation."""

import os

from qgis.PyQt import QtWidgets, uic
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtGui import QIntValidator

from .error_handling import log_message
from .processor import Processor

FORM_CLASS, _ = uic.loadUiType(
    os.path.join(os.path.dirname(__file__), "clip_reproject_dialog_base.ui"),
    from_imports=True,
    import_from="clip_reproject",
)


class ClipReprojectDialog(QtWidgets.QDialog, FORM_CLASS):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setupUi(self)
        self.epsg_code.setValidator(QIntValidator(1, 2147483647, self))
        self.ok_button = self.button_box.button(QtWidgets.QDialogButtonBox.Ok)
        self.ok_button.setText("Запустить")
        self.button_box.button(QtWidgets.QDialogButtonBox.Cancel).setText("Отмена")
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(350)
        self.timer.timeout.connect(self.refresh_validation)
        for widget in (self.osm_path, self.adm_shp, self.result_path):
            widget.fileChanged.connect(self.schedule_validation)
        for widget in (self.field_name, self.field_value, self.epsg_code):
            widget.textChanged.connect(self.schedule_validation)
        self.refresh_validation()

    def parameters(self):
        return {
            "osm_folder": self.osm_path.filePath().strip(),
            "adm_file": self.adm_shp.filePath().strip(),
            "field_name": self.field_name.text().strip(),
            "field_value": self.field_value.text().strip(),
            "epsg_text": self.epsg_code.text().strip(),
            "output_folder": self.result_path.filePath().strip(),
            "show_results": self.show_results.isChecked(),
        }

    def schedule_validation(self, *_):
        self.ok_button.setEnabled(False)
        self.validation_status.setText("Проверка данных…")
        self.timer.start()

    def validate_inputs(self):
        try:
            Processor.validate(self.parameters())
        except ValueError as error:
            return str(error)
        except Exception:
            import traceback

            log_message(traceback.format_exc())
            return "Ошибка проверки данных. См. журнал Clip Reproject."
        return ""

    def refresh_validation(self):
        error = self.validate_inputs()
        self.ok_button.setEnabled(not error)
        self.validation_status.setText(error or "Данные проверены. Можно начать обработку.")
        return not error

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_validation()

    def accept(self):
        if self.refresh_validation():
            super().accept()
