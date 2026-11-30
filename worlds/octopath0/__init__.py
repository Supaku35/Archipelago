from dataclasses import dataclass

from BaseClasses import Item, ItemClassification, Location
from Options import PerGameCommonOptions, Toggle
from worlds.AutoWorld import World

from .items import (
    EARLY_BRANCHES_ITEM_NAMES,
    FLATLANDS_ACCESS_NAME,
    FLATLANDS_GATE_ITEM_NAMES,
    FROSTLANDS_ROUTE_ITEM_NAMES,
    GAME_ITEM_ID,
    HEALING_GRAPE_NAME,
    INSPIRITING_PLUM_NAME,
    ITEM_ID,
    ITEM_NAME,
    ITEM_SPECS,
    WOODLANDS_ACCESS_NAME,
    item_name_to_id,
)
from .locations import (
    CHEST_BY_TREASURE,
    EARLY_BRANCHES_TEST_IDS,
    FLATLANDS_GATE_TEST_IDS,
    FROSTLANDS_ROUTE_TEST_IDS,
    TWO_CHEST_TEST_IDS,
    location_name_to_id,
)
from .regions import (
    create_early_branches_regions,
    create_flatlands_gate_regions,
    create_frostlands_route_regions,
    create_test_regions,
)


GAME_NAME = "Octopath Traveler 0"


class TwoChestTest(Toggle):
    """Include the Wishvale Trail chest and require both Small Shields for the test goal."""
    display_name = "Two-Chest Integration Test"


class FrostlandsRouteTest(Toggle):
    """Enable the M3 Frostlands route with directed exits, four chests, and filler items."""
    display_name = "Frostlands Route Integration Test"


class FlatlandsGateTest(Toggle):
    """Enable the M4 Flatlands gate test with North Theatropolis Plains behind Flatlands Region Access."""
    display_name = "Flatlands Gate Integration Test"


class EarlyBranchesTest(Toggle):
    """Enable the M4 Slice 2 early branches test with both Flatlands and Woodlands gated."""
    display_name = "Early Branches Integration Test"


@dataclass
class Octopath0Options(PerGameCommonOptions):
    two_chest_test: TwoChestTest
    frostlands_route_test: FrostlandsRouteTest
    flatlands_gate_test: FlatlandsGateTest
    early_branches_test: EarlyBranchesTest


class Octopath0Item(Item):
    game = GAME_NAME


class Octopath0Location(Location):
    game = GAME_NAME


class Octopath0World(World):
    """Chest integration prototype with two-chest, M3 Frostlands, and M4 region gate tests."""

    game = GAME_NAME

    options_dataclass = Octopath0Options
    options: Octopath0Options

    topology_present = True

    item_name_to_id = item_name_to_id
    location_name_to_id = location_name_to_id

    @property
    def test_chests(self):
        if self.options.early_branches_test:
            ids = EARLY_BRANCHES_TEST_IDS
        elif self.options.flatlands_gate_test:
            ids = FLATLANDS_GATE_TEST_IDS
        elif self.options.frostlands_route_test:
            ids = FROSTLANDS_ROUTE_TEST_IDS
        elif self.options.two_chest_test:
            ids = TWO_CHEST_TEST_IDS
        else:
            ids = (70117,)
        return tuple(CHEST_BY_TREASURE[tid] for tid in ids)

    def create_regions(self):
        if self.options.early_branches_test:
            create_early_branches_regions(self, Octopath0Location)
        elif self.options.flatlands_gate_test:
            create_flatlands_gate_regions(self, Octopath0Location)
        elif self.options.frostlands_route_test:
            create_frostlands_route_regions(self, Octopath0Location)
        else:
            create_test_regions(self, Octopath0Location)

    def create_item(self, name):
        if name not in ITEM_SPECS:
            raise KeyError(f"Unknown Octopath 0 prototype item: {name}")

        spec = ITEM_SPECS[name]
        classification = (
            ItemClassification.progression
            if spec["progression"]
            else ItemClassification.filler
        )
        return Octopath0Item(
            name,
            classification,
            spec["ap_item_id"],
            self.player,
        )

    def create_items(self):
        if self.options.early_branches_test:
            pool_names = (
                FLATLANDS_ACCESS_NAME,
                WOODLANDS_ACCESS_NAME,
                ITEM_NAME,
                ITEM_NAME,
                HEALING_GRAPE_NAME,
                INSPIRITING_PLUM_NAME,
            )
            for name in pool_names:
                self.multiworld.itempool.append(self.create_item(name))
            return

        if self.options.flatlands_gate_test:
            pool_names = (
                FLATLANDS_ACCESS_NAME,
                ITEM_NAME,
                ITEM_NAME,
                HEALING_GRAPE_NAME,
                INSPIRITING_PLUM_NAME,
            )
            for name in pool_names:
                self.multiworld.itempool.append(self.create_item(name))
            return

        if self.options.frostlands_route_test:
            pool_names = (
                ITEM_NAME,
                ITEM_NAME,
                HEALING_GRAPE_NAME,
                INSPIRITING_PLUM_NAME,
            )
            for name in pool_names:
                self.multiworld.itempool.append(self.create_item(name))
            return

        for _ in self.test_chests:
            self.multiworld.itempool.append(self.create_item(ITEM_NAME))

    def set_rules(self):
        # Generator goal only; this does not report a goal to a live server.
        if self.options.early_branches_test:
            self.multiworld.completion_condition[self.player] = (
                lambda state: (
                    state.has(FLATLANDS_ACCESS_NAME, self.player)
                    and state.has(WOODLANDS_ACCESS_NAME, self.player)
                    and state.has(ITEM_NAME, self.player, 2)
                )
            )
            return

        if self.options.flatlands_gate_test:
            self.multiworld.completion_condition[self.player] = (
                lambda state: (
                    state.has(FLATLANDS_ACCESS_NAME, self.player)
                    and state.has(ITEM_NAME, self.player, 2)
                )
            )
            return

        required_shields = 2 if self.options.frostlands_route_test else len(self.test_chests)
        self.multiworld.completion_condition[self.player] = (
            lambda state: state.has(ITEM_NAME, self.player, required_shields)
        )

    def get_filler_item_name(self):
        if (
            self.options.early_branches_test
            or self.options.flatlands_gate_test
            or self.options.frostlands_route_test
        ):
            return HEALING_GRAPE_NAME
        return ITEM_NAME

    def fill_slot_data(self):
        if self.options.early_branches_test:
            schema = 5
            goal = "enter_flatlands_and_woodlands_and_receive_two_small_shields"
            items = [
                {
                    "name": name,
                    "ap_item_id": ITEM_SPECS[name]["ap_item_id"],
                    "game_item_id": ITEM_SPECS[name]["game_item_id"],
                    "quantity": ITEM_SPECS[name]["quantity"],
                }
                for name in EARLY_BRANCHES_ITEM_NAMES
            ]
        elif self.options.flatlands_gate_test:
            schema = 4
            goal = "enter_flatlands_and_receive_two_small_shields"
            items = [
                {
                    "name": name,
                    "ap_item_id": ITEM_SPECS[name]["ap_item_id"],
                    "game_item_id": ITEM_SPECS[name]["game_item_id"],
                    "quantity": ITEM_SPECS[name]["quantity"],
                }
                for name in FLATLANDS_GATE_ITEM_NAMES
            ]
        elif self.options.frostlands_route_test:
            schema = 3
            goal = "receive_two_small_shields"
            items = [
                {
                    "name": name,
                    "ap_item_id": ITEM_SPECS[name]["ap_item_id"],
                    "game_item_id": ITEM_SPECS[name]["game_item_id"],
                    "quantity": ITEM_SPECS[name]["quantity"],
                }
                for name in FROSTLANDS_ROUTE_ITEM_NAMES
            ]
        else:
            schema = 2 if self.options.two_chest_test else 1
            goal = "receive_two_small_shields" if self.options.two_chest_test else "receive_small_shield"
            items = [{
                "name": ITEM_NAME,
                "ap_item_id": ITEM_ID,
                "game_item_id": GAME_ITEM_ID,
                "quantity": 1,
            }]

        return {
            "prototype_schema": schema,
            "prototype_goal": goal,
            "locations": [
                {"name": name, "ap_location_id": ap_id, "game_treasure_id": treasure_id}
                for _, name, ap_id, treasure_id in self.test_chests
            ],
            "items": items,
        }
