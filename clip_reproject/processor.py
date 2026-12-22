"""Validation and geoprocessing for Clip Reproject."""

import os
import tempfile

import processing
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsExpression,
    QgsProcessingFeedback,
    QgsProject,
    QgsVectorLayer,
    QgsWkbTypes,
)


class Processor:
    """Validate form data and run the QGIS geoprocessing pipeline."""

    @staticmethod
    def validate(params, create_output=False):
        """Check source files, polygon selection, CRS, and output permissions.

        Args:
            params: Dictionary of paths, field name, field value, and EPSG code.
            create_output: Create the output directory when starting processing.

        Returns:
            Boundary layer, input path/layer pairs, target CRS, and output path.

        Raises:
            ValueError: If any required parameter or input layer is invalid.
        """
        osm = params["osm_folder"].strip()
        adm = params["adm_file"].strip()
        field = params["field_name"].strip()
        value = params["field_value"].strip()
        output = params["output_folder"].strip()
        if not os.path.isdir(osm):
            raise ValueError("Укажите существующую папку SHP-файлов.")
        paths = sorted(
            os.path.join(osm, name)
            for name in os.listdir(osm)
            if name.lower().endswith(".shp") and os.path.isfile(os.path.join(osm, name))
        )
        if not paths:
            raise ValueError("В папке нет SHP-файлов.")
        if not os.path.isfile(adm):
            raise ValueError("Файл административных границ не найден.")
        boundary = QgsVectorLayer(adm, "boundary", "ogr")
        if not boundary.isValid():
            raise ValueError("Не удалось открыть слой границ.")
        if boundary.geometryType() != QgsWkbTypes.PolygonGeometry:
            raise ValueError("Слой границ должен быть полигональным.")
        if not boundary.crs().isValid():
            raise ValueError("Система координат границ не определена.")
        if not field or field not in [f.name() for f in boundary.fields()]:
            raise ValueError("Укажите существующее поле слоя границ.")
        if not value:
            raise ValueError("Введите значение атрибута.")
        expression = (
            QgsExpression.quotedColumnRef(field) + " = " + QgsExpression.quotedString(value)
        )
        boundary.selectByExpression(expression)
        if boundary.selectedFeatureCount() != 1:
            raise ValueError("По атрибуту должен быть выбран ровно один объект.")
        try:
            epsg = int(params["epsg_text"])
            if not 0 < epsg <= 2147483647:
                raise ValueError()
        except (ValueError, OverflowError) as error:
            raise ValueError("EPSG должен быть положительным целым числом.") from error
        crs = QgsCoordinateReferenceSystem.fromEpsgId(epsg)
        if not crs.isValid():
            raise ValueError("Некорректный EPSG-код.")
        layers = []
        for path in paths:
            layer = QgsVectorLayer(path, os.path.basename(path), "ogr")
            if not layer.isValid():
                raise ValueError(f"Не удалось открыть {os.path.basename(path)}.")
            if not layer.crs().isValid() or layer.crs() != boundary.crs():
                raise ValueError(f"CRS не совпадает с границами: {os.path.basename(path)}.")
            layers.append((path, layer))
        if not output:
            raise ValueError("Укажите папку результата.")
        output = os.path.abspath(output)
        probe = output
        while not os.path.exists(probe):
            probe = os.path.dirname(probe)
        if not os.path.isdir(probe):
            raise ValueError("Путь результата указывает на файл.")
        try:
            if create_output:
                os.makedirs(output, exist_ok=True)
                probe = output
            with tempfile.NamedTemporaryFile(dir=probe):
                pass
        except OSError as error:
            raise ValueError("Папка результата недоступна для записи.") from error
        return boundary, layers, crs, output

    @staticmethod
    def process(params, progress=None):
        """Clip and reproject each input layer, saving the result in GeoPackage.

        Args:
            params: Validated form parameters, including the show-results flag.
            progress: Optional QProgressDialog used to report overall progress.

        Returns:
            Number of successfully processed input layers.

        Raises:
            ValueError: If input validation or result opening fails.
            Exception: If a QGIS processing algorithm fails.
        """
        boundary, layers, crs, output = Processor.validate(params, create_output=True)
        total = 1 + 2 * len(layers)
        step = 0

        def run(algorithm, arguments):
            nonlocal step
            feedback = QgsProcessingFeedback()
            if progress is not None:
                feedback.progressChanged.connect(
                    lambda p: progress.setValue(int((step + p / 100) * 100 / total))
                )
            result = processing.run(algorithm, arguments, feedback=feedback)
            step += 1
            if progress is not None:
                progress.setValue(int(step * 100 / total))
            return result["OUTPUT"]

        selected = run(
            "native:saveselectedfeatures",
            {
                "INPUT": boundary,
                "OUTPUT": "TEMPORARY_OUTPUT",
            },
        )
        for path, layer in layers:
            base = os.path.splitext(os.path.basename(path))[0]
            final = os.path.join(output, f"{base}_gsk2011.gpkg")
            Processor._remove_project_layers(final)
            clipped = run(
                "native:clip",
                {
                    "INPUT": layer,
                    "OVERLAY": selected,
                    "OUTPUT": "TEMPORARY_OUTPUT",
                },
            )
            run(
                "native:reprojectlayer",
                {
                    "INPUT": clipped,
                    "TARGET_CRS": crs,
                    "OUTPUT": final,
                },
            )
            result = QgsVectorLayer(final, f"{base}_gsk2011", "ogr")
            if not result.isValid():
                raise ValueError(f"Не удалось открыть результат: {base}.")
            if params.get("show_results", True):
                QgsProject.instance().addMapLayer(result)
        return len(layers)

    @staticmethod
    def _remove_project_layers(path):
        target = os.path.normcase(os.path.abspath(path))
        project = QgsProject.instance()
        ids = [
            key
            for key, layer in project.mapLayers().items()
            if os.path.normcase(os.path.abspath(layer.source().split("|")[0])) == target
        ]
        if ids:
            project.removeMapLayers(ids)
