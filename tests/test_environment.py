"""Smoke test for the mocked QGIS environment."""

import unittest

import conftest
from clip_reproject.processor import Processor


class TestEnvironment(unittest.TestCase):
    def test_module_imports_without_qgis(self):
        self.assertTrue(callable(Processor.validate))
        self.assertEqual(conftest.qgis.core.QgsWkbTypes.PolygonGeometry, 2)
