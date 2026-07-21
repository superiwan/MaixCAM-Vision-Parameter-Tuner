import io
import json
import unittest
import zipfile

from device.config_exporter import export_zip, profile_json, python_config
from device.parameter_registry import ParameterRegistry
from device.state import TunerState


class ConfigExporterTests(unittest.TestCase):
    def setUp(self):
        self.registry = ParameterRegistry()
        self.state = TunerState(self.registry)
        self.state.publish({"processed": b"jpeg-placeholder"}, 25.0, {"total": 12.0}, {})

    def test_profile_is_valid_json(self):
        document = json.loads(profile_json(self.registry).decode("utf-8"))
        self.assertEqual(1, document["format_version"])
        self.assertEqual([70, 160], document["parameters"]["edge.canny_range"])

    def test_python_config_contains_known_constants(self):
        source = python_config(self.registry).decode("utf-8")
        self.assertIn("CAMERA_WIDTH = 320", source)
        self.assertIn("CANNY_THRESHOLDS = [70, 160]", source)

    def test_zip_contains_expected_files(self):
        with zipfile.ZipFile(io.BytesIO(export_zip(self.registry, self.state))) as archive:
            names = set(archive.namelist())
        self.assertTrue({"vision_profile.json", "vision_config.py", "apply_profile.py",
                         "pipeline_example.py", "profile_manifest.json", "preview.jpg"}.issubset(names))


if __name__ == "__main__":
    unittest.main()
