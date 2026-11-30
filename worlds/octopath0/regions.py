from BaseClasses import Region

from .items import FLATLANDS_ACCESS_NAME, WOODLANDS_ACCESS_NAME


FROSTLANDS_ROUTE_REGIONS = (
    "Wishvale",
    "Wishvale Trail",
    "Cerulean Caverns",
    "West Emberglow Wilds",
)

FROSTLANDS_ROUTE_EXITS = (
    ("Menu", "Wishvale"),
    ("Wishvale", "Wishvale Trail"),
    ("Wishvale Trail", "Wishvale"),
    ("Wishvale Trail", "Cerulean Caverns"),
    ("Cerulean Caverns", "Wishvale Trail"),
    ("Wishvale Trail", "West Emberglow Wilds"),
    ("West Emberglow Wilds", "Wishvale Trail"),
)

FLATLANDS_GATE_REGIONS = FROSTLANDS_ROUTE_REGIONS + (
    "North Theatropolis Plains",
)

EARLY_BRANCHES_REGIONS = FLATLANDS_GATE_REGIONS + (
    "Valore Trail",
)


def create_test_regions(world, location_type):
    menu = Region("Menu", world.player, world.multiworld)
    world.multiworld.regions.append(menu)
    for area, name, ap_id, _ in world.test_chests:
        region = Region(area, world.player, world.multiworld)
        world.multiworld.regions.append(region)
        region.locations.append(location_type(world.player, name, ap_id, region))
        menu.connect(region)


def create_frostlands_route_regions(world, location_type):
    regions = {"Menu": Region("Menu", world.player, world.multiworld)}
    world.multiworld.regions.append(regions["Menu"])

    for region_name in FROSTLANDS_ROUTE_REGIONS:
        region = Region(region_name, world.player, world.multiworld)
        regions[region_name] = region
        world.multiworld.regions.append(region)

    for area, name, ap_id, _ in world.test_chests:
        if area not in regions:
            raise KeyError(f"Chest area {area!r} is not part of the M3 Frostlands route.")
        region = regions[area]
        region.locations.append(location_type(world.player, name, ap_id, region))

    for source, target in FROSTLANDS_ROUTE_EXITS:
        regions[source].connect(regions[target], f"{source} -> {target}")


def create_flatlands_gate_regions(world, location_type):
    regions = {"Menu": Region("Menu", world.player, world.multiworld)}
    world.multiworld.regions.append(regions["Menu"])

    for region_name in FLATLANDS_GATE_REGIONS:
        region = Region(region_name, world.player, world.multiworld)
        regions[region_name] = region
        world.multiworld.regions.append(region)

    for area, name, ap_id, _ in world.test_chests:
        if area not in regions:
            raise KeyError(f"Chest area {area!r} is not part of the M4 Flatlands gate route.")
        region = regions[area]
        region.locations.append(location_type(world.player, name, ap_id, region))

    for source, target in FROSTLANDS_ROUTE_EXITS:
        regions[source].connect(regions[target], f"{source} -> {target}")

    player = world.player
    regions["Wishvale Trail"].connect(
        regions["North Theatropolis Plains"],
        "Wishvale Trail -> North Theatropolis Plains",
        rule=lambda state: state.has(FLATLANDS_ACCESS_NAME, player),
    )
    regions["North Theatropolis Plains"].connect(
        regions["Wishvale Trail"],
        "North Theatropolis Plains -> Wishvale Trail",
    )


def create_early_branches_regions(world, location_type):
    regions = {"Menu": Region("Menu", world.player, world.multiworld)}
    world.multiworld.regions.append(regions["Menu"])

    for region_name in EARLY_BRANCHES_REGIONS:
        region = Region(region_name, world.player, world.multiworld)
        regions[region_name] = region
        world.multiworld.regions.append(region)

    for area, name, ap_id, _ in world.test_chests:
        if area not in regions:
            raise KeyError(f"Chest area {area!r} is not part of the M4 Early Branches route.")
        region = regions[area]
        region.locations.append(location_type(world.player, name, ap_id, region))

    for source, target in FROSTLANDS_ROUTE_EXITS:
        regions[source].connect(regions[target], f"{source} -> {target}")

    player = world.player
    regions["Wishvale Trail"].connect(
        regions["North Theatropolis Plains"],
        "Wishvale Trail -> North Theatropolis Plains",
        rule=lambda state: state.has(FLATLANDS_ACCESS_NAME, player),
    )
    regions["North Theatropolis Plains"].connect(
        regions["Wishvale Trail"],
        "North Theatropolis Plains -> Wishvale Trail",
    )
    regions["West Emberglow Wilds"].connect(
        regions["Valore Trail"],
        "West Emberglow Wilds -> Valore Trail",
        rule=lambda state: state.has(WOODLANDS_ACCESS_NAME, player),
    )
    regions["Valore Trail"].connect(
        regions["West Emberglow Wilds"],
        "Valore Trail -> West Emberglow Wilds",
    )
