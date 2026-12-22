"""Verify form validation, error reporting, and plugin startup with Qt mocks."""

import unittest
from unittest.mock import MagicMock, patch

import conftest
from clip_reproject import clip_reproject as plugin
from clip_reproject import clip_reproject_dialog as ui
from clip_reproject import error_handling as errors
from clip_reproject.processor import Processor


class TestDialog(unittest.TestCase):
    def test_empty_form_disables_button(self):
        dialog = ui.ClipReprojectDialog()
        dialog.ok_button.setEnabled.assert_called_with(False)
        message = "Укажите существующую папку SHP-файлов."
        dialog.validation_status.setText.assert_called_with(message)

    def test_refresh_and_accept(self):
        with patch.object(Processor, "validate") as validate:
            dialog = ui.ClipReprojectDialog()
            dialog.field_name.text.return_value = " NL_NAME_1 "
            dialog.field_value.text.return_value = " Кемеровская область "
            dialog.epsg_code.text.return_value = "20915"
            dialog.osm_path.filePath.return_value = " input "
            dialog.adm_shp.filePath.return_value = " boundary.shp "
            dialog.result_path.filePath.return_value = " output "
            dialog.show_results.isChecked.return_value = False
            params = dialog.parameters()
            self.assertEqual(params["field_name"], "NL_NAME_1")
            self.assertEqual(params["field_value"], "Кемеровская область")
            self.assertEqual(params["osm_folder"], "input")
            self.assertFalse(params["show_results"])
            dialog.schedule_validation()
            dialog.timer.start.assert_called()
            self.assertTrue(dialog.refresh_validation())
            dialog.ok_button.setEnabled.assert_called_with(True)
            dialog.showEvent(None)
            dialog.accept()
            self.assertTrue(dialog.accepted)
            dialog.accepted = False
            validate.side_effect = ValueError("Ошибка")
            dialog.accept()
            self.assertFalse(dialog.accepted)
            dialog.ok_button.setEnabled.assert_called_with(False)

    def test_unexpected_error_is_logged(self):
        with (
            patch.object(Processor, "validate", side_effect=RuntimeError("test error")),
            patch.object(ui, "log_message") as log,
        ):
            dialog = ui.ClipReprojectDialog()
            self.assertFalse(dialog.refresh_validation())
            self.assertIn("RuntimeError", log.call_args.args[0])


class TestErrorHandling(unittest.TestCase):
    def test_success(self):
        with patch.object(errors, "log_message") as log:
            self.assertEqual(errors.execute_with_feedback(None, lambda params: 1, {}), 1)
            self.assertEqual(log.call_count, 2)

    def test_value_error(self):
        operation = MagicMock(side_effect=ValueError("test"))
        with (
            patch.object(errors, "log_message") as log,
            patch.object(errors, "QMessageBox") as message,
        ):
            self.assertIsNone(errors.execute_with_feedback(None, operation, {}))
            message.warning.assert_called_once_with(None, "Ошибка данных", "test")
            self.assertIn("Traceback", log.call_args.args[0])
            self.assertEqual(log.call_args.args[1], conftest.qgis.core.Qgis.Warning)

    def test_unexpected_error(self):
        operation = MagicMock(side_effect=RuntimeError("test"))
        with (
            patch.object(errors, "log_message") as log,
            patch.object(errors, "QMessageBox") as message,
        ):
            self.assertIsNone(errors.execute_with_feedback(None, operation, {}))
            message.critical.assert_called_once()
            self.assertIn("RuntimeError", log.call_args.args[0])
            self.assertEqual(log.call_args.args[1], conftest.qgis.core.Qgis.Critical)

    def test_log(self):
        with patch.object(errors, "QgsMessageLog") as log:
            errors.log_message("test")
            log.logMessage.assert_called_once_with("test", "Clip Reproject", level=0)


class TestPlugin(unittest.TestCase):
    def setUp(self):
        self.iface = MagicMock()
        self.plugin = plugin.ClipReproject(self.iface)
        self.plugin.initGui()

    def test_menu_lifecycle(self):
        self.iface.addPluginToMenu.assert_called_once()
        self.iface.addToolBarIcon.assert_called_once()
        self.plugin.unload()
        self.iface.removePluginMenu.assert_called_once()
        self.iface.removeToolBarIcon.assert_called_once()

    def test_cancel_dialog(self):
        with patch.object(plugin, "ClipReprojectDialog") as dialog:
            dialog.return_value.exec_.return_value = False
            with patch.object(Processor, "process") as process:
                self.plugin.run()
                process.assert_not_called()

    def test_processing_completion(self):
        with (
            patch.object(plugin, "ClipReprojectDialog") as dialog,
            patch.object(plugin, "QProgressDialog") as progress,
            patch.object(Processor, "process", return_value=1) as process,
            patch.object(plugin, "QMessageBox") as message,
        ):
            dialog.return_value.exec_.return_value = True
            self.plugin.run()
            process.assert_called_once()
            progress.return_value.close.assert_called_once()
            message.information.assert_called_once()

    def test_processing_failure(self):
        with (
            patch.object(plugin, "ClipReprojectDialog") as dialog,
            patch.object(plugin, "QProgressDialog") as progress,
            patch.object(plugin, "execute_with_feedback", return_value=None),
            patch.object(plugin, "QMessageBox") as message,
        ):
            dialog.return_value.exec_.return_value = True
            self.plugin.run()
            progress.return_value.close.assert_called_once()
            message.information.assert_not_called()
