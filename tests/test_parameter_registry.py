import unittest

from device.parameter_registry import ParameterError, ParameterRegistry


class ParameterRegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry = ParameterRegistry()

    def test_schema_contains_current_value(self):
        item = next(item for item in self.registry.schema() if item["key"] == "edge.canny_range")
        self.assertEqual([70, 160], item["current_value"])

    def test_every_parameter_explains_its_use(self):
        missing = [item["key"] for item in self.registry.schema() if not item["description"].strip()]
        self.assertEqual([], missing)

    def test_default_pipeline_uses_direct_qvga(self):
        values = self.registry.values()
        self.assertEqual((320, 240), (values["camera.width"], values["camera.height"]))
        self.assertFalse(values["resize.enabled"])
        self.assertFalse(values["gaussian.enabled"])

    def test_valid_update_changes_revision(self):
        original = self.registry.revision
        values = self.registry.update({"edge.canny_range": [55, 145]})
        self.assertEqual([55, 145], values["edge.canny_range"])
        self.assertEqual(original + 1, self.registry.revision)

    def test_update_is_atomic(self):
        before = self.registry.values()
        with self.assertRaises(ParameterError):
            self.registry.update({"edge.canny_range": [20, 100], "unknown.key": 3})
        self.assertEqual(before, self.registry.values())

    def test_rejects_bool_as_int(self):
        with self.assertRaises(ParameterError):
            self.registry.update({"camera.fps": True})

    def test_rejects_reversed_range(self):
        with self.assertRaises(ParameterError):
            self.registry.update({"binary.gray_range": [200, 10]})

    def test_rejects_roi_outside_frame_when_enabled(self):
        with self.assertRaises(ParameterError):
            self.registry.update({"roi.enabled": True, "roi.rect": [600, 400, 100, 100]})


if __name__ == "__main__":
    unittest.main()
