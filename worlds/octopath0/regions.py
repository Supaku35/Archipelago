from BaseClasses import Region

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
