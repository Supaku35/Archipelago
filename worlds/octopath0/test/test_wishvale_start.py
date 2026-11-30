"""Offline save-builder checks. Set OT0_WISHVALE_REFERENCE to exercise the private fixture."""
import copy
import os
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

TOOL_DIR = Path(__file__).resolve().parents[1] / "tools"
with patch.object(sys, "path", [str(TOOL_DIR), *sys.path]):
    import build_wishvale_start as start


class SaveFormatTests(unittest.TestCase):
    def test_literal_block_boundaries(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "slot.sav"
            for size in (1, start.BLOCK - 1, start.BLOCK, start.BLOCK + 1, 2 * start.BLOCK + 7):
                with self.subTest(size=size):
                    payload = bytes(range(253)) * (size // 253 + 1)
                    path.write_bytes(start.stored(payload[:size]))
                    self.assertEqual(start.unpack_save(path), payload[:size])

    def test_serialized_names(self):
        for name in ("Wren", "Étoile", "凛"):
            data = start.pack_string(name)
            self.assertEqual(start.fstring(data, 0), (name, len(data)))
        with self.assertRaises(ValueError):
            start.fstring(struct.pack("<i", 6) + b"short", 0)

    def test_unverified_world(self):
        with self.assertRaisesRegex(ValueError, "pre-Stia"):
            start.build(b"wrong world", b"")


@unittest.skipUnless(os.getenv("OT0_WISHVALE_REFERENCE"), "requires the private local reference")
class WishvaleStartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        decoder = os.getenv("OT0_WISHVALE_DECODER")
        cls.world = start.unpack_save(Path(os.environ["OT0_WISHVALE_REFERENCE"]),
                                      Path(decoder) if decoder else None)

    def test_reference_candidate(self):
        prefix, baseline = start.document(self.world)
        after_prefix, after = start.document(start.build(self.world, self.world, "Wren"))
        self.assertEqual(prefix, after_prefix)
        changed = {k for k in after if baseline[k] != after[k]}
        self.assertEqual(changed, {"SaveDataPC", "SaveDataPCSkillBoard", "SaveNames"})
        pcs = start.records(after["SaveDataPC"], "PCMsdID")
        boards = start.records(after["SaveDataPCSkillBoard"], "PCMsdID")
        for ident in (start.HERO, start.STIA):
            self.assertEqual([start.integer(pcs[ident][k]) for k in ("Exp", "NowLv", "NowHp", "NowSp")],
                             [0, 1, 1, 0])
            self.assertEqual(start.integer(boards[ident]["NowJp"]), 0)
        names = start.fields(after["SaveNames"])
        self.assertEqual(start.fstring(names["MainCharacterName"].value, 0)[0], "Wren")

    def test_workshop_spawn_only_changes_the_four_location_fields(self):
        _, trail = start.document(start.build(self.world, self.world))
        _, town = start.document(start.build(self.world, self.world, outside_workshop=True))
        self.assertEqual({k for k in trail if trail[k] != town[k]}, {"SaveDataUser"})
        before, after = (start.fields(doc["SaveDataUser"]) for doc in (trail, town))
        self.assertEqual({k for k in before if before[k] != after[k]},
                         {"LastMapMsdID", "LastUniquePath", "LastPosition", "LastDirect"})
        for key, value in (("LastTownMapMsdID", 900002), ("LastMapMsdID", 900002),
                           ("LastUniquePath", 3), ("LastDirect", 0)):
            self.assertEqual(start.integer(after[key]), value)
        self.assertEqual(after["LastPosition"].value, struct.pack("<i3f", 3, -3995.36521, -1975.57263, 334.000152))

    def test_other_job_donor_and_binding_guard(self):
        prefix, donor = start.document(self.world)
        avatar = start.fields(donor["SaveDataMainCharacter"])
        start.set_int(avatar, "JobID", 1)
        start.set_int(avatar, "ReleasedJob", 2)
        donor["SaveDataMainCharacter"].value = start.encode_tags(avatar)
        equip = start.records(donor["SaveDataPCSetEquip"], "PCMsdID")
        gear = start.int_list(equip[901]["EquipWeaponMsdID"])
        bag = start.records(donor["SaveDataItem"], "ItemMsdID")
        for ident in gear:
            row = copy.deepcopy(bag[50290])
            start.set_int(row, "ItemMsdID", ident)
            start.set_int(row, "Num", 1)
            bag[ident] = row
        # Stia's armor and building materials must survive even if the donor lacks them.
        del bag[120000], bag[130069], bag[103001]
        donor["SaveDataItem"].value = start.encode_rows(bag)
        raw = prefix + start.encode_tags(donor) + bytes(4)
        _, candidate = start.document(start.build(self.world, raw))
        self.assertEqual(candidate["SaveDataMainCharacter"], donor["SaveDataMainCharacter"])
        merged = start.records(candidate["SaveDataItem"], "ItemMsdID")
        self.assertTrue(set(gear) <= merged.keys())
        # Only Stia uses this weapon with this job, despite two copies in the template.
        self.assertEqual(start.integer(merged[103001]["Num"]), 1)
        self.assertEqual(start.integer(merged[120000]["Num"]), 1)
        self.assertEqual(start.integer(merged[130069]["Num"]), 4)
        variables = start.records(donor["SaveDataGameVariable"], "GameVariableMtdID")
        marker = copy.deepcopy(next(iter(variables.values())))
        start.set_int(marker, "GameVariableMtdID", 900000100)
        variables[900000100] = marker
        donor["SaveDataGameVariable"].value = start.encode_rows(variables)
        with self.assertRaisesRegex(ValueError, "unbound"):
            start.build(self.world, prefix + start.encode_tags(donor) + bytes(4))

    def test_opening_character_with_no_game_variables(self):
        prefix, donor = start.document(self.world)
        expected = start.build(self.world, self.world, outside_workshop=True)
        variables = donor.pop("SaveDataGameVariable")
        def build_donor():
            return start.build(self.world, prefix + start.encode_tags(donor) + bytes(4), outside_workshop=True)

        self.assertEqual(build_donor(), expected)
        donor["SaveDataGameVariable"] = variables
        variables.value = start.encode_rows({})
        self.assertEqual(build_donor(), expected)
        variables.value = struct.pack("<i", -1)
        with self.assertRaisesRegex(ValueError, "Invalid row count"):
            build_donor()

    def test_job_two_can_equip_a_weapon_without_a_bag_row(self):
        prefix, donor = start.document(self.world)
        avatar = start.fields(donor["SaveDataMainCharacter"])
        start.set_int(avatar, "JobID", 2)
        start.set_int(avatar, "ReleasedJob", 1 << 2)
        donor["SaveDataMainCharacter"].value = start.encode_tags(avatar)
        equips = start.records(donor["SaveDataPCSetEquip"], "PCMsdID")
        # Reproduce the reported Makeshift Axe. Use a shared Handaxe in the
        # other slot to exercise both ownership cases in the same merge.
        equips[902]["EquipWeaponMsdID"].value = struct.pack("<3i", 2, 104000, 104001)
        donor["SaveDataPCSetEquip"].value = start.encode_rows(equips)
        bag = start.records(donor["SaveDataItem"], "ItemMsdID")
        self.assertNotIn(104000, bag)
        self.assertEqual(start.integer(bag[104001]["Num"]), 1)
        raw = prefix + start.encode_tags(donor) + bytes(4)
        _, result = start.document(start.build(self.world, raw, outside_workshop=True))
        merged = start.records(result["SaveDataItem"], "ItemMsdID")
        self.assertNotIn(104000, merged)
        self.assertEqual(start.integer(merged[104001]["Num"]), 2)
        equipped = start.records(result["SaveDataPCSetEquip"], "PCMsdID")
        self.assertEqual(equipped[902], equips[902])
        self.assertEqual(equipped[start.STIA], equips[start.STIA])

    def test_live_starter_restores_skipped_rewards_and_shared_equipment_once(self):
        prefix, donor = start.document(self.world)
        bag = start.records(donor["SaveDataItem"], "ItemMsdID")
        for ident in (99134, 101100, 130052, 150330, 110001, 120002, 130001, 107001, 103001):
            bag.pop(ident, None)
        donor["SaveDataItem"].value = start.encode_rows(bag)
        eq = start.records(donor["SaveDataPCSetEquip"], "PCMsdID")
        eq[908]["EquipWeaponMsdID"].value = struct.pack("<3i", 2, 0, 0)
        eq[908]["EquipArmorMsdID"].value = struct.pack("<4i", 3, 0, 0, 0)
        donor["SaveDataPCSetEquip"].value = start.encode_rows(eq)
        raw = prefix + start.encode_tags(donor) + bytes(4)
        kit = (8, 107001, 103001, 110001, 120002, 130001, 230, 48, 275, 51)
        result = start.build(self.world, raw, outside_workshop=True, starter=kit)
        _, doc = start.document(result)
        items = start.records(doc["SaveDataItem"], "ItemMsdID")
        for ident in (99134, 101100, 130052, 150330, 107001, 110001, 120002, 130001):
            self.assertEqual(start.integer(items[ident]["Num"]), 1)
        self.assertEqual(start.integer(items[103001]["Num"]), 2)
        outfits = start.records(doc["SaveDataPCSetEquip"], "PCMsdID")
        self.assertEqual(start.int_list(outfits[908]["EquipArmorMsdID"]), (120002, 130001, 110001))
        self.assertEqual(start.int_list(outfits[908]["EquipWeaponMsdID"]), (107001, 103001))
        pcs = start.records(doc["SaveDataPC"], "PCMsdID")
        for ident, values in ((900, (230, 48)), (40204, (275, 51))):
            self.assertEqual(tuple(start.integer(pcs[ident][k]) for k in ("NowHp", "NowSp")), values)
        self.assertEqual(doc["SaveNames"], donor["SaveNames"])
        self.assertEqual(start.build(self.world, result, outside_workshop=True, starter=kit), result)

    def test_live_starter_keeps_chosen_food_variant_and_builds_missing_job_item(self):
        prefix, donor = start.document(self.world)
        stock = start.records(donor["SaveDataItem"], "ItemMsdID")
        alternate = stock.pop(99134)
        start.set_int(alternate, "ItemMsdID", 99139)
        stock[99139] = alternate
        avatar = start.fields(donor["SaveDataMainCharacter"])
        start.set_int(avatar, "JobID", 6)
        start.set_int(avatar, "ReleasedJob", 1 << 6)
        donor["SaveDataMainCharacter"].value = start.encode_tags(avatar)
        donor["SaveDataItem"].value = start.encode_rows(stock)
        raw = prefix + start.encode_tags(donor) + bytes(4)
        kit = (6, 105001, 104001, 110001, 120001, 130002, 250, 45, 270, 50)
        _, doc = start.document(start.build(self.world, raw, outside_workshop=True, starter=kit))
        items = start.records(doc["SaveDataItem"], "ItemMsdID")
        self.assertNotIn(99134, items)
        self.assertEqual(start.integer(items[99139]["Num"]), 1)
        self.assertEqual(start.integer(items[105001]["ItemMsdID"]), 105001)
        self.assertEqual(start.integer(items[105001]["Num"]), 1)

    def test_existing_slot_survives_cli(self):
        with TemporaryDirectory() as directory:
            template = Path(directory) / "template.gvas"
            output = Path(directory) / "existing.sav"
            template.write_bytes(self.world)
            output.write_bytes(b"keep my slot")
            with patch.object(sys, "argv", ["build_wishvale_start", str(template), str(output)]):
                with self.assertRaises(FileExistsError):
                    start.main()
            self.assertEqual(output.read_bytes(), b"keep my slot")


if __name__ == "__main__":
    unittest.main()
