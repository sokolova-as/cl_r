"""Test the actual Processor.validate and Processor.process APIs."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import conftest
from clip_reproject import processor
from clip_reproject.processor import Processor


def make_layer(crs=None):
    """Create a valid polygon layer with one matching feature."""
    layer = MagicMock()
    layer.isValid.return_value = True
    layer.geometryType.return_value = conftest.qgis.core.QgsWkbTypes.PolygonGeometry
    layer.crs.return_value = crs if crs is not None else MagicMock()
    layer.crs.return_value.isValid.return_value = True
    field = MagicMock()
    field.name.return_value = "NL_NAME_1"
    layer.fields.return_value = [field]
    layer.selectedFeatureCount.return_value = 1
    return layer


class ProcessorCase(unittest.TestCase):
    """Provide real temporary paths and isolated QGIS mocks."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.osm = root / "input"
        self.osm.mkdir()
        self.road = self.osm / "roads.shp"
        self.road.touch()
        self.boundary_path = root / "boundary.shp"
        self.boundary_path.touch()
        self.output = root / "result"
        self.params = {
            "osm_folder": str(self.osm),
            "adm_file": str(self.boundary_path),
            "field_name": "NL_NAME_1",
            "field_value": "Кемеровская область",
            "epsg_text": "20915",
            "output_folder": str(self.output),
            "show_results": True,
        }
        self.crs = MagicMock()
        self.crs.isValid.return_value = True
        self.target = MagicMock()
        self.target.isValid.return_value = True
        self.admin = make_layer(self.crs)
        self.source = make_layer(self.crs)
        self.result = make_layer(self.target)
        vector = patch.object(processor, "QgsVectorLayer", side_effect=[self.admin, self.source])
        self.vector = vector.start()
        self.addCleanup(vector.stop)
        crs_factory = patch.object(processor, "QgsCoordinateReferenceSystem")
        self.factory = crs_factory.start()
        self.factory.fromEpsgId.return_value = self.target
        self.addCleanup(crs_factory.stop)


class TestProcessorLoadLayer(ProcessorCase):
    def test_valid_layer_returned(self):
        boundary, layers, crs, output = Processor.validate(self.params)
        self.assertIs(boundary, self.admin)
        self.assertEqual(layers, [(str(self.road), self.source)])
        self.assertIs(crs, self.target)
        self.assertEqual(output, str(self.output))
        self.assertFalse(self.output.exists())

    def test_invalid_layer_raises(self):
        self.admin.isValid.return_value = False
        with self.assertRaisesRegex(ValueError, "Не удалось открыть слой границ"):
            Processor.validate(self.params)


class TestProcessorSelectFeature(ProcessorCase):
    def test_exactly_one_selected(self):
        Processor.validate(self.params)
        expected = '"NL_NAME_1"' + " = 'Кемеровская область'"
        self.admin.selectByExpression.assert_called_once_with(expected)

    def test_zero_selected_raises(self):
        self.admin.selectedFeatureCount.return_value = 0
        with self.assertRaisesRegex(ValueError, "ровно один"):
            Processor.validate(self.params)

    def test_multiple_selected_raises(self):
        self.admin.selectedFeatureCount.return_value = 3
        with self.assertRaisesRegex(ValueError, "ровно один"):
            Processor.validate(self.params)


class TestProcessorClipAndReproject(ProcessorCase):
    def prepare_process(self, show_results=True, valid_result=True):
        self.params["show_results"] = show_results
        extra = self.osm / "buildings.shp"
        extra.touch()
        self.result.isValid.return_value = valid_result
        self.vector.side_effect = None
        self.vector.return_value = self.result
        layers = [(str(extra), self.source), (str(self.road), self.source)]
        validated = (self.admin, layers, self.target, str(self.output))
        return validated

    def test_calls_clip_then_reproject_for_each_file(self):
        validated = self.prepare_process()
        progress = MagicMock()
        feedback = MagicMock()
        project = MagicMock()
        project.mapLayers.return_value = {}
        with (
            patch.object(Processor, "validate", return_value=validated) as validate,
            patch.object(processor, "QgsProcessingFeedback", return_value=feedback),
            patch.object(processor, "QgsProject") as project_type,
            patch.object(processor.processing, "run") as run,
        ):
            project_type.instance.return_value = project

            def execute(algorithm, arguments, feedback):
                return {"OUTPUT": arguments["OUTPUT"]}

            run.side_effect = execute
            self.assertEqual(Processor.process(self.params, progress), 2)
            validate.assert_called_once_with(self.params, create_output=True)
            names = [entry.args[0] for entry in run.call_args_list]
            self.assertEqual(
                names,
                ["native:saveselectedfeatures", "native:clip", "native:reprojectlayer"]
                + ["native:clip", "native:reprojectlayer"],
            )
            self.assertEqual(
                run.call_args_list[2].args[1]["OUTPUT"],
                str(self.output / "buildings_gsk2011.gpkg"),
            )
            self.assertEqual(progress.setValue.call_args.args[0], 100)
            self.assertEqual(project.addMapLayer.call_count, 2)
            supplied = [entry.kwargs["feedback"] for entry in run.call_args_list]
            self.assertTrue(all(item is feedback for item in supplied))

    def test_unchecked_does_not_add_layer(self):
        validated = self.prepare_process(show_results=False)
        with (
            patch.object(Processor, "validate", return_value=validated),
            patch.object(Processor, "_remove_project_layers"),
            patch.object(processor, "QgsProject") as project,
            patch.object(processor.processing, "run", return_value={"OUTPUT": "memory:"}),
        ):
            self.assertEqual(Processor.process(self.params), 2)
            project.instance.return_value.addMapLayer.assert_not_called()

    def test_invalid_result_raises(self):
        validated = self.prepare_process(valid_result=False)
        with (
            patch.object(Processor, "validate", return_value=validated),
            patch.object(Processor, "_remove_project_layers"),
            patch.object(processor.processing, "run", return_value={"OUTPUT": "memory:"}),
        ):
            with self.assertRaisesRegex(ValueError, "Не удалось открыть результат"):
                Processor.process(self.params)

    def test_matching_project_layer_removed(self):
        target = self.output / "roads_gsk2011.gpkg"
        same = MagicMock()
        same.source.return_value = f"{target}|layername=roads"
        other = MagicMock()
        other.source.return_value = str(self.output / "other.gpkg")
        with patch.object(processor, "QgsProject") as project:
            instance = project.instance.return_value
            instance.mapLayers.return_value = {"same": same, "other": other}
            Processor._remove_project_layers(str(target))
            instance.removeMapLayers.assert_called_once_with(["same"])

    def test_processing_error_propagates(self):
        validated = self.prepare_process()
        with (
            patch.object(Processor, "validate", return_value=validated),
            patch.object(processor.processing, "run", side_effect=RuntimeError("test error")),
        ):
            with self.assertRaisesRegex(RuntimeError, "test error"):
                Processor.process(self.params)
