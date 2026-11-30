"""Exercise the player YAMLs through Generate.py and read the final server archives."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib

from Utils import restricted_loads


WORLD = Path(__file__).resolve().parents[1]
CAVERN = ("Cerulean Caverns - Southwest Cliff Chest", 10070117, 70117)
TRAIL = ("Wishvale Trail - West Stump Chest", 10070115, 70115)
WEW_SE = ("West Emberglow Wilds - Southeast of Save Chest", 10001090, 1090)
WEW_W = ("West Emberglow Wilds - Western Chest", 10001092, 1092)
NTP_CF = ("North Theatropolis Plains - Center Fenced Chest", 10002072, 2072)


class SeedGenerationTests(unittest.TestCase):
    def test_live_sender_matches_shipped_seed(self):
        # This fixture stays pinned when the generator's catalog evolves.
        with patch.object(sys, "path", [str(WORLD / "PythonSender"), *sys.path]):
            import submit_two_chest as sender

        for seed, expected_slot, digest in sender.PROFILES.values():
            with self.subTest(seed=seed), zipfile.ZipFile(WORLD / "test" / f"AP_{seed}.zip") as archive:
                data = restricted_loads(zlib.decompress(archive.read(f"AP_{seed}.archipelago")[1:]))
                self.assertEqual(data["seed_name"], seed)
                self.assertEqual(data["slot_info"][1].name, sender.PLAYER)
                self.assertEqual(json.loads(json.dumps(data["slot_data"][1])), expected_slot)
                self.assertEqual(set(data["locations"][1]), set(sender.location_map(expected_slot).values()))
                if digest:
                    catalog = data["datapackage"]["Octopath Traveler 0"]["location_name_to_id"]
                    self.assertEqual(len(catalog), 168)
                    serialized = json.dumps(catalog, sort_keys=True, separators=(",", ":")).encode()
                    self.assertEqual(hashlib.sha256(serialized).hexdigest(), digest)

    def test_player_presets(self):
        for player, rows, schema, goal in [
            ("OT0Prototype", [CAVERN], 1, "receive_small_shield"),
            ("OT0TwoChest", [CAVERN, TRAIL], 2, "receive_two_small_shields"),
        ]:
            with self.subTest(player=player), tempfile.TemporaryDirectory() as output:
                subprocess.run([
                    sys.executable, "Generate.py", "--seed", "70115",
                    "--player_files_path", str(WORLD / f"Players_{player}"),
                    "--outputpath", output, "--spoiler", "0",
                ], check=True, cwd=WORLD.parents[1],
                    env={**os.environ, "SKIP_REQUIREMENTS_UPDATE": "1"})
                archive, = Path(output).glob("*.zip")
                with zipfile.ZipFile(archive) as seed:
                    datafile, = [p for p in seed.namelist() if p.endswith(".archipelago")]
                    data = restricted_loads(zlib.decompress(seed.read(datafile)[1:]))
                self.assertEqual(data["slot_info"][1].name, player)
                self.assertEqual(data["locations"], {
                    1: {ap_id: (10110001, 1, 1) for _, ap_id, _ in rows}
                })
                self.assertEqual(data["slot_data"][1], {
                    "prototype_schema": schema,
                    "prototype_goal": goal,
                    "locations": tuple({"name": n, "ap_location_id": a, "game_treasure_id": t}
                                       for n, a, t in rows),
                    "items": ({"name": "Small Shield", "ap_item_id": 10110001,
                               "game_item_id": 110001, "quantity": 1},),
                })

    def test_frostlands_route_preset_and_directed_exits(self):
        rows = [TRAIL, CAVERN, WEW_SE, WEW_W]
        with tempfile.TemporaryDirectory() as output:
            subprocess.run([
                sys.executable, "Generate.py", "--seed", "113001",
                "--player_files_path", str(WORLD / "Players_OT0Frostlands"),
                "--outputpath", output, "--spoiler", "0",
            ], check=True, cwd=WORLD.parents[1],
                env={**os.environ, "SKIP_REQUIREMENTS_UPDATE": "1"})
            archive, = Path(output).glob("*.zip")
            with zipfile.ZipFile(archive) as seed:
                datafile, = [p for p in seed.namelist() if p.endswith(".archipelago")]
                data = restricted_loads(zlib.decompress(seed.read(datafile)[1:]))

        self.assertEqual(data["slot_info"][1].name, "OT0Frostlands")
        placements = data["locations"][1]
        self.assertEqual(set(placements), {ap_id for _, ap_id, _ in rows})
        # Nomos' Cabin Chest (10070328) must stay outside the seed for vanilla-reward testing.
        self.assertNotIn(10070328, placements)
        placed_items = sorted((item_id, flags) for item_id, player, flags in placements.values())
        self.assertEqual(placed_items, [
            (10051904, 0),
            (10051907, 0),
            (10110001, 1),
            (10110001, 1),
        ])
        self.assertEqual(data["slot_data"][1], {
            "prototype_schema": 3,
            "prototype_goal": "receive_two_small_shields",
            "locations": tuple({"name": n, "ap_location_id": a, "game_treasure_id": t}
                               for n, a, t in rows),
            "items": (
                {"name": "Small Shield", "ap_item_id": 10110001, "game_item_id": 110001, "quantity": 1},
                {"name": "Healing Grape", "ap_item_id": 10051904, "game_item_id": 51904, "quantity": 1},
                {"name": "Inspiriting Plum", "ap_item_id": 10051907, "game_item_id": 51907, "quantity": 1},
            ),
        })

    def test_frostlands_route_region_graph(self):
        from worlds.octopath0.regions import FROSTLANDS_ROUTE_EXITS, FROSTLANDS_ROUTE_REGIONS
        self.assertEqual(
            FROSTLANDS_ROUTE_REGIONS,
            ("Wishvale", "Wishvale Trail", "Cerulean Caverns", "West Emberglow Wilds"),
        )
        menu_exits = [dst for src, dst in FROSTLANDS_ROUTE_EXITS if src == "Menu"]
        self.assertEqual(menu_exits, ["Wishvale"])
        self.assertIn(("Wishvale", "Wishvale Trail"), FROSTLANDS_ROUTE_EXITS)
        self.assertIn(("Wishvale Trail", "Wishvale"), FROSTLANDS_ROUTE_EXITS)
        self.assertIn(("Wishvale Trail", "Cerulean Caverns"), FROSTLANDS_ROUTE_EXITS)
        self.assertIn(("Cerulean Caverns", "Wishvale Trail"), FROSTLANDS_ROUTE_EXITS)
        self.assertIn(("Wishvale Trail", "West Emberglow Wilds"), FROSTLANDS_ROUTE_EXITS)
        self.assertIn(("West Emberglow Wilds", "Wishvale Trail"), FROSTLANDS_ROUTE_EXITS)

    def test_flatlands_gate_preset_and_two_player_multiworld(self):
        with tempfile.TemporaryDirectory() as output:
            subprocess.run([
                sys.executable, "Generate.py", "--seed", "114001",
                "--player_files_path", str(WORLD / "Players_OT0Multiworld"),
                "--outputpath", output, "--spoiler", "0",
            ], check=True, cwd=WORLD.parents[1],
                env={**os.environ, "SKIP_REQUIREMENTS_UPDATE": "1"})
            archive, = Path(output).glob("*.zip")
            with zipfile.ZipFile(archive) as seed:
                datafile, = [p for p in seed.namelist() if p.endswith(".archipelago")]
                data = restricted_loads(zlib.decompress(seed.read(datafile)[1:]))

        self.assertEqual(sorted(data["slot_info"]), [1, 2])
        for slot in (1, 2):
            self.assertEqual(data["slot_data"][slot]["prototype_schema"], 4)
            self.assertEqual(
                data["slot_data"][slot]["prototype_goal"],
                "enter_flatlands_and_receive_two_small_shields",
            )
            self.assertEqual(len(data["locations"][slot]), 5)
            # Chest 2072 (10002072) is in North Theatropolis Plains, so progression logic
            # can never place Flatlands Region Access inside 2072 for the same slot.
            self.assertNotEqual(data["locations"][slot][10002072], (10900001, slot, 1))

    def test_early_branches_two_player_multiworld(self):
        with tempfile.TemporaryDirectory() as output:
            subprocess.run([
                sys.executable, "Generate.py", "--seed", "114002",
                "--player_files_path", str(WORLD / "Players_OT0EarlyBranches"),
                "--outputpath", output, "--spoiler", "0",
            ], check=True, cwd=WORLD.parents[1],
                env={**os.environ, "SKIP_REQUIREMENTS_UPDATE": "1"})
            archive, = Path(output).glob("*.zip")
            with zipfile.ZipFile(archive) as seed:
                datafile, = [p for p in seed.namelist() if p.endswith(".archipelago")]
                data = restricted_loads(zlib.decompress(seed.read(datafile)[1:]))

        self.assertEqual(sorted(data["slot_info"]), [1, 2])
        for slot in (1, 2):
            sd = data["slot_data"][slot]
            self.assertEqual(sd["prototype_schema"], 5)
            self.assertEqual(sd["prototype_goal"], "enter_flatlands_and_woodlands_and_receive_two_small_shields")
            self.assertEqual(len(sd["locations"]), 6)
            self.assertEqual(len(sd["items"]), 5)
            # Chest 2072 (Flatlands) cannot hold own Flatlands Region Access;
            # Chest 80 (Woodlands) cannot hold own Woodlands Region Access.
            self.assertNotEqual(data["locations"][slot][10002072], (10900001, slot, 1))
            self.assertNotEqual(data["locations"][slot][10000080], (10900002, slot, 1))
