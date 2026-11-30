ITEM_NAME = "Small Shield"
ITEM_ID = 10_110_001
GAME_ITEM_ID = 110001

HEALING_GRAPE_NAME = "Healing Grape"
HEALING_GRAPE_ID = 10_051_904
HEALING_GRAPE_GAME_ID = 51904

INSPIRITING_PLUM_NAME = "Inspiriting Plum"
INSPIRITING_PLUM_ID = 10_051_907
INSPIRITING_PLUM_GAME_ID = 51907

# M4 Slice 1: Flatlands Region Access (virtual game_item_id -> SaveDataGameVariable 900000180 = 1)
FLATLANDS_ACCESS_NAME = "Flatlands Region Access"
FLATLANDS_ACCESS_ID = 10_900_001
FLATLANDS_ACCESS_GAME_ID = 900001

# M4 Slice 2: Woodlands Region Access (virtual game_item_id -> SaveDataGameVariable 900000181 = 1)
WOODLANDS_ACCESS_NAME = "Woodlands Region Access"
WOODLANDS_ACCESS_ID = 10_900_002
WOODLANDS_ACCESS_GAME_ID = 900002

ITEM_SPECS = {
    ITEM_NAME: {
        "ap_item_id": ITEM_ID,
        "game_item_id": GAME_ITEM_ID,
        "quantity": 1,
        "progression": True,
    },
    HEALING_GRAPE_NAME: {
        "ap_item_id": HEALING_GRAPE_ID,
        "game_item_id": HEALING_GRAPE_GAME_ID,
        "quantity": 1,
        "progression": False,
    },
    INSPIRITING_PLUM_NAME: {
        "ap_item_id": INSPIRITING_PLUM_ID,
        "game_item_id": INSPIRITING_PLUM_GAME_ID,
        "quantity": 1,
        "progression": False,
    },
    FLATLANDS_ACCESS_NAME: {
        "ap_item_id": FLATLANDS_ACCESS_ID,
        "game_item_id": FLATLANDS_ACCESS_GAME_ID,
        "quantity": 1,
        "progression": True,
    },
    WOODLANDS_ACCESS_NAME: {
        "ap_item_id": WOODLANDS_ACCESS_ID,
        "game_item_id": WOODLANDS_ACCESS_GAME_ID,
        "quantity": 1,
        "progression": True,
    },
}

FROSTLANDS_ROUTE_ITEM_NAMES = (
    ITEM_NAME,
    HEALING_GRAPE_NAME,
    INSPIRITING_PLUM_NAME,
)

FLATLANDS_GATE_ITEM_NAMES = (
    FLATLANDS_ACCESS_NAME,
    ITEM_NAME,
    HEALING_GRAPE_NAME,
    INSPIRITING_PLUM_NAME,
)

EARLY_BRANCHES_ITEM_NAMES = (
    FLATLANDS_ACCESS_NAME,
    WOODLANDS_ACCESS_NAME,
    ITEM_NAME,
    HEALING_GRAPE_NAME,
    INSPIRITING_PLUM_NAME,
)

item_name_to_id = {name: spec["ap_item_id"] for name, spec in ITEM_SPECS.items()}
