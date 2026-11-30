ITEM_NAME = "Small Shield"
ITEM_ID = 10_110_001
GAME_ITEM_ID = 110001

HEALING_GRAPE_NAME = "Healing Grape"
HEALING_GRAPE_ID = 10_051_904
HEALING_GRAPE_GAME_ID = 51904

INSPIRITING_PLUM_NAME = "Inspiriting Plum"
INSPIRITING_PLUM_ID = 10_051_907
INSPIRITING_PLUM_GAME_ID = 51907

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
}

FROSTLANDS_ROUTE_ITEM_NAMES = (
    ITEM_NAME,
    HEALING_GRAPE_NAME,
    INSPIRITING_PLUM_NAME,
)

item_name_to_id = {name: spec["ap_item_id"] for name, spec in ITEM_SPECS.items()}
