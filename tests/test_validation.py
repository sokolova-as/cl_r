"""Reject invalid paths, fields, geometries, coordinate systems and output folders."""

from unittest.mock import patch

from clip_reproject import processor
from clip_reproject.processor import Processor
from test_processor import ProcessorCase


class TestValidation(ProcessorCase):
    def assert_invalid(self, message):
        with self.assertRaisesRegex(ValueError, message):
            Processor.validate(self.params)

    def test_missing_folder(self):
        self.params["osm_folder"] = str(self.osm / "missing")
        self.assert_invalid("существующую папку")

    def test_empty_folder(self):
        self.road.unlink()
        self.assert_invalid("нет SHP")

    def test_missing_boundary(self):
        self.boundary_path.unlink()
        self.assert_invalid("не найден")

    def test_non_polygon_boundary(self):
        self.admin.geometryType.return_value = 1
        self.assert_invalid("полигональным")

    def test_invalid_boundary_crs(self):
        self.crs.isValid.return_value = False
        self.assert_invalid("координат границ")

    def test_unknown_field(self):
        self.params["field_name"] = "missing"
        self.assert_invalid("существующее поле")

    def test_empty_field(self):
        self.params["field_name"] = ""
        self.assert_invalid("существующее поле")

    def test_empty_value(self):
        self.params["field_value"] = " "
        self.assert_invalid("значение атрибута")

    def test_invalid_epsg_strings(self):
        for text in ("abc", "", "1.5", "-1", "0", "99999999999"):
            with self.subTest(text=text):
                self.vector.side_effect = [self.admin, self.source]
                self.params["epsg_text"] = text
                self.assert_invalid("положительным целым числом")

    def test_unknown_epsg(self):
        self.target.isValid.return_value = False
        self.assert_invalid("Некорректный EPSG")

    def test_invalid_input_layer(self):
        self.source.isValid.return_value = False
        self.assert_invalid("Не удалось открыть roads.shp")

    def test_mismatched_crs(self):
        other = self.source.crs.return_value = type(self.crs)()
        other.isValid.return_value = True
        self.assert_invalid("CRS не совпадает")

    def test_empty_output(self):
        self.params["output_folder"] = ""
        self.assert_invalid("Укажите папку результата")

    def test_output_is_file(self):
        self.output.touch()
        self.assert_invalid("указывает на файл")

    def test_output_permission_error(self):
        with patch.object(processor.tempfile, "NamedTemporaryFile", side_effect=PermissionError):
            self.assert_invalid("недоступна для записи")

    def test_output_created(self):
        Processor.validate(self.params, create_output=True)
        self.assertTrue(self.output.is_dir())
