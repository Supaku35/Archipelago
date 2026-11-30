"""Bind a save, check a chest or deliver an item in a generated OT0 room."""
import argparse
import asyncio
import os
from pathlib import Path
import re
import runpy

from ap_connection import expect, verified_connection
from deliver_ap_item import run_cli as deliver
from save_binding import request_save_binding
from submit_two_chest import run as check_chest


SCHEMA_CONFIGS = {
    2: {
        "goal": "receive_two_small_shields",
        "treasures": {70115, 70117},
        "items": {
            "Small Shield": (110001, 1),
        },
    },
    3: {
        "goal": "receive_two_small_shields",
        "treasures": {70115, 70117, 1090, 1092},
        "items": {
            "Small Shield": (110001, 1),
            "Healing Grape": (51904, 1),
            "Inspiriting Plum": (51907, 1),
        },
    },
    4: {
        "goal": "enter_flatlands_and_receive_two_small_shields",
        "treasures": {70115, 70117, 1090, 1092, 2072},
        "items": {
            "Flatlands Region Access": (900001, 1),
            "Small Shield": (110001, 1),
            "Healing Grape": (51904, 1),
            "Inspiriting Plum": (51907, 1),
        },
    },
    5: {
        "goal": "enter_flatlands_and_woodlands_and_receive_two_small_shields",
        "treasures": {70115, 70117, 1090, 1092, 2072, 80},
        "items": {
            "Flatlands Region Access": (900001, 1),
            "Woodlands Region Access": (900002, 1),
            "Small Shield": (110001, 1),
            "Healing Grape": (51904, 1),
            "Inspiriting Plum": (51907, 1),
        },
    },
}

ALL_SUPPORTED_TREASURES = (70115, 70117, 1090, 1092, 2072, 80)


def package_id(row, field, catalog):
    value = row.get(field)
    if type(value) is not int or value <= 0:
        raise RuntimeError(f"Invalid {field}.")
    expect(f"Data-package mapping for {row['name']}", catalog.get(row["name"]), value)
    return value


class GeneratedRoom:
    def __init__(self, seed, player):
        if not re.fullmatch(r"[0-9]{1,64}", seed):
            raise ValueError("Use the numeric seed name printed by the server.")
        self.seed = seed
        self.player = player
        self.slot = 1
        self.is_multiworld = False
        self.slot_data = None
        world = Path(__file__).resolve().parents[1]
        self.chests = runpy.run_path(str(world / "locations.py"))["CHEST_BY_TREASURE"]

    def validate_slot(self, data, package, *, slot=1, slot_info=None):
        if not isinstance(data, dict):
            raise RuntimeError("Missing versioned slot data.")
        schema = data.get("prototype_schema")
        if type(schema) is not int or schema not in SCHEMA_CONFIGS:
            raise RuntimeError(f"Unsupported prototype schema: {schema!r}.")
        if schema in (2, 3) and slot_info is not None:
            expect("Solo player slots", list(slot_info), ["1"])
        self.slot = slot
        self.is_multiworld = bool(slot_info and len(slot_info) > 1)

        config = SCHEMA_CONFIGS[schema]
        expect("Prototype goal", data.get("prototype_goal"), config["goal"])

        expected_treasures = config["treasures"]
        locations = data.get("locations")
        if not isinstance(locations, list) or len(locations) != len(expected_treasures):
            raise RuntimeError(f"Expected {len(expected_treasures)} enabled chest rows.")
        treasures, ap_ids = set(), set()
        for row in locations:
            treasure = row.get("game_treasure_id") if isinstance(row, dict) else None
            if type(treasure) is not int or treasure not in expected_treasures:
                raise RuntimeError("Unsupported game treasure.")
            expect("Chest name for game treasure", row.get("name"), self.chests[treasure][1])
            ap_ids.add(package_id(row, "ap_location_id", package["location_name_to_id"]))
            treasures.add(treasure)
        if treasures != expected_treasures or len(ap_ids) != len(expected_treasures):
            raise RuntimeError("Duplicate or missing game treasure or AP location.")

        expected_items = config["items"]
        items = data.get("items")
        if not isinstance(items, list) or len(items) != len(expected_items):
            raise RuntimeError(f"Expected {len(expected_items)} supported item mapping(s).")
        seen_names, seen_ap_items = set(), set()
        for item in items:
            if not isinstance(item, dict):
                raise RuntimeError("Invalid item mapping entry.")
            name = item.get("name")
            if name not in expected_items or name in seen_names:
                raise RuntimeError(f"Unsupported or duplicate item mapping: {name!r}.")
            expected_game_id, expected_qty = expected_items[name]
            game_id = item.get("game_item_id")
            qty = item.get("quantity")
            if type(game_id) is not int or game_id != expected_game_id:
                raise RuntimeError(f"Unsupported game item ID for {name}: {game_id!r}.")
            if type(qty) is not int or qty != expected_qty:
                raise RuntimeError(f"Unsupported quantity for {name}: {qty!r}.")
            seen_ap_items.add(package_id(item, "ap_item_id", package["item_name_to_id"]))
            seen_names.add(name)
        if seen_names != set(expected_items) or len(seen_ap_items) != len(expected_items):
            raise RuntimeError("Incomplete or duplicate item mappings.")

        if self.slot_data is not None:
            expect("Slot data on reconnect", data, self.slot_data)

    async def verify(self, callback=None):
        async def capture(ws, checked, data):
            self.slot_data = data
            if callback is not None:
                await callback(ws, checked, data)
        return await verified_connection(self.seed, self.player, None, capture, validate_slot=self.validate_slot)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", required=True, help="Server seed name, including leading zeroes.")
    parser.add_argument("--player", default="OT0TwoChest")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("inspect")
    actions.add_parser("initialize")
    actions.add_parser("check").add_argument("treasure", choices=ALL_SUPPORTED_TREASURES, type=int)
    actions.add_parser("deliver")
    args = parser.parse_args(argv)
    room = GeneratedRoom(args.seed, args.player)
    if args.action == "deliver":
        return deliver([], room=room)
    if args.action == "check":
        folder = Path(os.environ["LOCALAPPDATA"]) / "OctopathArchipelagoBridge"
        asyncio.run(check_chest(args.treasure, folder, room=room))
    else:
        request_save_binding(args.action, room=room)
        for row in room.slot_data["locations"]:
            print(f"{row['name']}: treasure {row['game_treasure_id']} -> AP {row['ap_location_id']}")
        for item in room.slot_data["items"]:
            print(f"{item['name']}: AP {item['ap_item_id']} -> game {item['game_item_id']}, quantity {item['quantity']}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (Exception, KeyboardInterrupt) as exc:
        raise SystemExit(f"Stopped: {exc}. Ctrl+F3 disarms the bridge.")
