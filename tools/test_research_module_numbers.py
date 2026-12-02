import unittest
import xml.etree.ElementTree as ET

from export_research_loadout import export_module_kind


class ModuleNumbersTest(unittest.TestCase):
    def test_last_inline_occurrence_matches_the_vehicle_resolver(self):
        root = ET.fromstring("<v><engines><Engine><power>450</power><power>0</power></Engine></engines></v>")
        rows = export_module_kind(root, "engines", None, {}, {}, "usa",
                                  ids_map={"Engine": 1}, shared_map={})
        self.assertEqual(rows[0]["stats"]["power"], 0.0)

    def test_inline_zero_missing_and_shared_values_in_exported_module(self):
        root = ET.fromstring("<vehicle><engines><Engine><power>0</power></Engine></engines></vehicle>")
        shared = ET.fromstring("<Engine><power>450</power><weight>300</weight></Engine>")
        rows = export_module_kind(root, "engines", None, {}, {}, "germany",
                                  ids_map={"Engine": 7}, shared_map={"Engine": shared})
        self.assertEqual(rows[0]["stats"]["power"], 0.0)
        self.assertEqual(rows[0]["stats"]["weight"], 300.0)
        self.assertIsNone(rows[0]["stats"]["fireStartingChance"])

    def test_fixed_turret_keeps_zero_weight_without_shared_definition(self):
        root = ET.fromstring("<vehicle><turrets0><StuGIII_0><weight>0</weight></StuGIII_0></turrets0></vehicle>")
        rows = export_module_kind(root, "turrets", None, {}, {}, "germany",
                                  ids_map={"StuGIII_0": 1}, shared_map={})
        self.assertEqual(rows[0]["stats"]["weight"], 0.0)


if __name__ == "__main__":
    unittest.main()
