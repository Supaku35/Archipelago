import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from generated_room import GeneratedRoom
from two_chest_profiles import REVISED_SLOT_DATA


FROSTLANDS_SLOT_DATA = {
    "prototype_schema": 3,
    "prototype_goal": "receive_two_small_shields",
    "locations": [
        {"name": "Wishvale Trail - West Stump Chest", "ap_location_id": 50001, "game_treasure_id": 70115},
        {"name": "Cerulean Caverns - Southwest Cliff Chest", "ap_location_id": 50002, "game_treasure_id": 70117},
        {"name": "West Emberglow Wilds - Southeast of Save Chest", "ap_location_id": 50003, "game_treasure_id": 1090},
        {"name": "West Emberglow Wilds - Western Chest", "ap_location_id": 50004, "game_treasure_id": 1092},
    ],
    "items": [
        {"name": "Small Shield", "ap_item_id": 91001, "game_item_id": 110001, "quantity": 1},
        {"name": "Healing Grape", "ap_item_id": 91002, "game_item_id": 51904, "quantity": 1},
        {"name": "Inspiriting Plum", "ap_item_id": 91003, "game_item_id": 51907, "quantity": 1},
    ],
}


class GeneratedMappingTests(unittest.TestCase):
    def setUp(self):
        self.room = GeneratedRoom("01234", "OT0TwoChest")
        self.slot = copy.deepcopy(REVISED_SLOT_DATA)
        # AP IDs are supplied by the generated room. The game IDs stay stable.
        for i, row in enumerate(self.slot["locations"]):
            row["ap_location_id"] = 40000 + i
        self.slot["items"][0]["ap_item_id"] = 90000
        self.package = {
            "location_name_to_id": {r["name"]: r["ap_location_id"] for r in self.slot["locations"]},
            "item_name_to_id": {"Small Shield": 90000},
        }

    def test_room_mappings_and_conflicting_package(self):
        self.room.validate_slot(self.slot, self.package)
        self.package["item_name_to_id"]["Small Shield"] = 90001
        with self.assertRaises(RuntimeError):
            self.room.validate_slot(self.slot, self.package)

    def test_reject_unsupported_schema_unsafe_grants_and_swapped_treasures(self):
        for key, value in (("prototype_schema", True), ("prototype_schema", 3),
                           ("prototype_schema", 4), ("prototype_schema", 5), ("prototype_schema", 6), ("prototype_goal", "other")):
            with self.assertRaises(RuntimeError):
                self.room.validate_slot(dict(self.slot, **{key: value}), self.package)
        for key, value in (("game_item_id", 110000), ("quantity", True), ("quantity", 2)):
            slot = copy.deepcopy(self.slot)
            slot["items"][0][key] = value
            with self.assertRaises(RuntimeError):
                self.room.validate_slot(slot, self.package)
        self.slot["locations"][0]["game_treasure_id"] = 70115
        with self.assertRaises(RuntimeError):
            self.room.validate_slot(self.slot, self.package)

    def test_frostlands_schema_three_mappings(self):
        room = GeneratedRoom("113001", "OT0Frostlands")
        slot = copy.deepcopy(FROSTLANDS_SLOT_DATA)
        package = {
            "location_name_to_id": {r["name"]: r["ap_location_id"] for r in slot["locations"]},
            "item_name_to_id": {i["name"]: i["ap_item_id"] for i in slot["items"]},
        }
        room.validate_slot(slot, package)

        bad_item = copy.deepcopy(slot)
        bad_item["items"][1]["game_item_id"] = 99999
        with self.assertRaises(RuntimeError):
            room.validate_slot(bad_item, package)

        bad_chest = copy.deepcopy(slot)
        bad_chest["locations"][3]["game_treasure_id"] = 70328
        with self.assertRaises(RuntimeError):
            room.validate_slot(bad_chest, package)

    def test_flatlands_schema_four_multiworld_slot(self):
        room = GeneratedRoom("114001", "OT0FlatlandsP2")
        slot = {
            "prototype_schema": 4,
            "prototype_goal": "enter_flatlands_and_receive_two_small_shields",
            "locations": [
                {"name": "Wishvale Trail - West Stump Chest", "ap_location_id": 50001, "game_treasure_id": 70115},
                {"name": "Cerulean Caverns - Southwest Cliff Chest", "ap_location_id": 50002, "game_treasure_id": 70117},
                {"name": "West Emberglow Wilds - Southeast of Save Chest", "ap_location_id": 50003, "game_treasure_id": 1090},
                {"name": "West Emberglow Wilds - Western Chest", "ap_location_id": 50004, "game_treasure_id": 1092},
                {"name": "North Theatropolis Plains - Center Fenced Chest", "ap_location_id": 50005, "game_treasure_id": 2072},
            ],
            "items": [
                {"name": "Flatlands Region Access", "ap_item_id": 91000, "game_item_id": 900001, "quantity": 1},
                {"name": "Small Shield", "ap_item_id": 91001, "game_item_id": 110001, "quantity": 1},
                {"name": "Healing Grape", "ap_item_id": 91002, "game_item_id": 51904, "quantity": 1},
                {"name": "Inspiriting Plum", "ap_item_id": 91003, "game_item_id": 51907, "quantity": 1},
            ],
        }
        package = {
            "location_name_to_id": {r["name"]: r["ap_location_id"] for r in slot["locations"]},
            "item_name_to_id": {i["name"]: i["ap_item_id"] for i in slot["items"]},
        }
        room.validate_slot(slot, package, slot=2, slot_info={"1": {"name": "P1"}, "2": {"name": "OT0FlatlandsP2"}})
        self.assertEqual(room.slot, 2)
        self.assertTrue(room.is_multiworld)

    def test_early_branches_schema_five_multiworld_slot(self):
        room = GeneratedRoom("12345", "OT0BranchesP2")
        slot = {
            "prototype_schema": 5,
            "prototype_goal": "enter_flatlands_and_woodlands_and_receive_two_small_shields",
            "locations": [
                {"name": "Wishvale Trail - West Stump Chest", "ap_location_id": 50001, "game_treasure_id": 70115},
                {"name": "Cerulean Caverns - Southwest Cliff Chest", "ap_location_id": 50002, "game_treasure_id": 70117},
                {"name": "West Emberglow Wilds - Southeast of Save Chest", "ap_location_id": 50003, "game_treasure_id": 1090},
                {"name": "West Emberglow Wilds - Western Chest", "ap_location_id": 50004, "game_treasure_id": 1092},
                {"name": "North Theatropolis Plains - Center Fenced Chest", "ap_location_id": 50005, "game_treasure_id": 2072},
                {"name": "Valore Trail - West by Supplies Chest", "ap_location_id": 50006, "game_treasure_id": 80},
            ],
            "items": [
                {"name": "Flatlands Region Access", "ap_item_id": 60000, "game_item_id": 900001, "quantity": 1},
                {"name": "Woodlands Region Access", "ap_item_id": 60004, "game_item_id": 900002, "quantity": 1},
                {"name": "Small Shield", "ap_item_id": 60001, "game_item_id": 110001, "quantity": 1},
                {"name": "Healing Grape", "ap_item_id": 60002, "game_item_id": 51904, "quantity": 1},
                {"name": "Inspiriting Plum", "ap_item_id": 60003, "game_item_id": 51907, "quantity": 1},
            ],
        }
        package = {
            "location_name_to_id": {row["name"]: row["ap_location_id"] for row in slot["locations"]},
            "item_name_to_id": {row["name"]: row["ap_item_id"] for row in slot["items"]},
        }
        room.validate_slot(slot, package, slot=2, slot_info={"1": {"name": "OT0BranchesP1"}, "2": {"name": "OT0BranchesP2"}})
        self.assertEqual(room.slot, 2)
        self.assertTrue(room.is_multiworld)
