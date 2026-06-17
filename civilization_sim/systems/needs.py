from typing import Optional

import config
from engine.world import WorldMap
from entities.character import Character
from agents.memory import WorldDatabase


def process_eat(character: Character, item_id: str,
                item_registry: dict) -> str:
    """Eat an item from inventory. Returns result message."""
    item = item_registry.get(item_id)
    if not item:
        return f"{character.name} tries to eat {item_id} but it doesn't exist."
    if not item.is_edible:
        return f"{character.name} tries to eat {item.name} but it isn't food."
    if not character.remove_item(item_id):
        return f"{character.name} has no {item.name} to eat."

    character.hunger = min(config.MAX_HUNGER, character.hunger + item.nutrition)
    character.thirst = min(config.MAX_THIRST, character.thirst + item.hydration)
    character.warmth = min(config.MAX_WARMTH, character.warmth + item.warmth_bonus)
    # Food provides energy (calories). Even raw food gives some energy.
    energy_from_food = item.nutrition * 0.15
    character.energy = min(config.MAX_ENERGY, character.energy + energy_from_food)
    character.gain_skill_xp("cooking", 1.0)
    return f"{character.name} eats {item.name}. Hunger: {character.hunger:.0f}/100 Energy: +{energy_from_food:.0f}"


def process_drink(character: Character, world_map: WorldMap) -> str:
    """Drink from a water source within 2 tiles. Returns result message."""
    for dx in range(-2, 3):
        for dy in range(-2, 3):
            if abs(dx) + abs(dy) <= 2:
                tile = world_map.get_tile(character.x + dx, character.y + dy)
                if tile and tile.type == "water":
                    character.thirst = min(config.MAX_THIRST, character.thirst + 50.0)
                    return f"{character.name} drinks from the water. Thirst restored."
    return f"{character.name} searches for water but finds none nearby."


def process_sleep(character: Character) -> str:
    """Rest and restore energy. Returns result message."""
    character.energy = min(config.MAX_ENERGY, character.energy + 5.0)
    return f"{character.name} rests. Energy: {character.energy:.0f}/100"


def check_survival(character: Character, time_engine,
                   db: WorldDatabase) -> bool:
    """Check if character survives this tick. Returns True if alive."""
    if character.hunger <= 0:
        character.is_alive = False
        db.log_event("death", f"{character.name} has starved to death.",
                     character.name, time_engine)
        return False
    if character.thirst <= 0:
        character.is_alive = False
        db.log_event("death", f"{character.name} has died of thirst.",
                     character.name, time_engine)
        return False
    if character.age_years > 65 and character.energy < 5:
        character.is_alive = False
        db.log_event("death",
                     f"{character.name} has died of old age.",
                     character.name, time_engine)
        return False
    return True
