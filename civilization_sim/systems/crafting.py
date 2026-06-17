import copy
from typing import Optional

import config
from entities.character import Character
from entities.item import Item, BASE_ITEMS, BASE_RECIPES, FIRE_STARTER_COMBOS
from agents.crafting_agent import evaluate_crafting_combination
from agents.memory import WorldDatabase

# Mutable registries initialized from base data
ITEM_REGISTRY: dict[str, Item] = {}
RECIPE_REGISTRY: dict[str, str] = {}


def init_registries() -> None:
    """Initialize the mutable registries from BASE_ITEMS and BASE_RECIPES."""
    ITEM_REGISTRY.clear()
    RECIPE_REGISTRY.clear()
    for key, item in BASE_ITEMS.items():
        ITEM_REGISTRY[key] = copy.deepcopy(item)
    for key, val in BASE_RECIPES.items():
        RECIPE_REGISTRY[key] = val


def make_recipe_key(item1_id: str, item2_id: str) -> str:
    """Create an order-independent recipe key."""
    return "+".join(sorted([item1_id, item2_id]))


def try_craft_known(character: Character, item1_id: str,
                    item2_id: str) -> dict:
    """Try to craft using a known recipe.

    Returns {"success": bool, "result_item_id": str, "message": str, "new_discovery": bool}
    """
    recipe_key = make_recipe_key(item1_id, item2_id)
    result_id = RECIPE_REGISTRY.get(recipe_key)

    if not result_id:
        return {
            "success": False,
            "result_item_id": "",
            "message": f"No known recipe for {item1_id} + {item2_id}.",
            "new_discovery": False,
        }

    # Check character has both items
    if not character.has_item(item1_id):
        return {
            "success": False,
            "result_item_id": "",
            "message": f"{character.name} doesn't have {item1_id}.",
            "new_discovery": False,
        }
    if not character.has_item(item2_id):
        return {
            "success": False,
            "result_item_id": "",
            "message": f"{character.name} doesn't have {item2_id}.",
            "new_discovery": False,
        }

    # Check if recipe involves fire (special case: needs fire nearby)
    if "fire" in (item1_id, item2_id):
        return {
            "success": False,
            "result_item_id": "",
            "message": f"{character.name} needs fire nearby to cook.",
            "new_discovery": False,
        }

    # Remove ingredients, add result
    character.remove_item(item1_id)
    character.remove_item(item2_id)
    character.add_item(result_id)
    character.gain_skill_xp("crafting", 5.0)

    item_name = ITEM_REGISTRY[result_id].name if result_id in ITEM_REGISTRY else result_id
    return {
        "success": True,
        "result_item_id": result_id,
        "message": f"{character.name} crafts {item_name} from {item1_id} and {item2_id}.",
        "new_discovery": False,
    }


async def try_craft_with_agent(character: Character, item1_id: str,
                               item2_id: str, db: WorldDatabase,
                               time_engine) -> dict:
    """Try to craft, checking known recipes first, then asking LLM.

    Returns {"success": bool, "result_item_id": str, "message": str, "new_discovery": bool}
    """
    # Check known recipes first
    known_result = try_craft_known(character, item1_id, item2_id)
    if known_result["success"]:
        return known_result

    # Check character has both items
    if not character.has_item(item1_id):
        return {
            "success": False,
            "result_item_id": "",
            "message": f"{character.name} doesn't have {item1_id}.",
            "new_discovery": False,
        }
    if not character.has_item(item2_id):
        return {
            "success": False,
            "result_item_id": "",
            "message": f"{character.name} doesn't have {item2_id}.",
            "new_discovery": False,
        }

    # Ask the crafting agent
    recipe_key = make_recipe_key(item1_id, item2_id)

    # Check if already in RECIPE_REGISTRY from DB
    db_recipes = db.get_all_recipes()
    if recipe_key in db_recipes:
        result_id = db_recipes[recipe_key]
        RECIPE_REGISTRY[recipe_key] = result_id
        character.remove_item(item1_id)
        character.remove_item(item2_id)
        character.add_item(result_id)
        character.gain_skill_xp("crafting", 5.0)
        item_name = ITEM_REGISTRY[result_id].name if result_id in ITEM_REGISTRY else result_id
        return {
            "success": True,
            "result_item_id": result_id,
            "message": f"{character.name} crafts {item_name} from {item1_id} and {item2_id}.",
            "new_discovery": False,
        }

    result = await evaluate_crafting_combination(
        item1_id, item2_id, list(ITEM_REGISTRY.keys()), character.name
    )

    if result.get("success"):
        new_id = result.get("result_item_id", "")
        if not new_id:
            return {
                "success": False,
                "result_item_id": "",
                "message": "Crafting agent returned no item ID.",
                "new_discovery": False,
            }

        # Create new item
        new_item = Item(
            id=new_id,
            name=result.get("result_item_name", new_id),
            description=result.get("result_description", ""),
            category=result.get("category", "material"),
            is_edible=result.get("is_edible", False),
            nutrition=result.get("nutrition", 0.0),
            hydration=result.get("hydration", 0.0),
            is_tool=result.get("is_tool", False),
            tool_type=result.get("tool_type"),
            is_fuel=result.get("is_fuel", False),
            burn_duration_ticks=result.get("burn_duration_ticks", 0),
            is_wearable=result.get("is_wearable", False),
            warmth_rating=result.get("warmth_rating", 0.0),
            weight=result.get("weight", 1.0),
            discovered_by=character.name,
            discovered_on_day=time_engine.days + 1,
        )

        # Register and save
        ITEM_REGISTRY[new_id] = new_item
        RECIPE_REGISTRY[recipe_key] = new_id
        db.save_recipe(recipe_key, new_id, character.name, time_engine.years + 1)
        db.log_discovery(new_item, recipe_key, character.name, time_engine)

        character.remove_item(item1_id)
        character.remove_item(item2_id)
        character.add_item(new_id)
        character.gain_skill_xp("crafting", 10.0)

        if recipe_key not in character.known_recipes:
            character.known_recipes.append(recipe_key)

        return {
            "success": True,
            "result_item_id": new_id,
            "message": f"{character.name} discovers how to make {new_item.name}!",
            "new_discovery": True,
        }

    return {
        "success": False,
        "result_item_id": "",
        "message": f"Crafting {item1_id} + {item2_id} failed: {result.get('fail_reason', 'No reason given')}",
        "new_discovery": False,
    }


def try_start_fire(character: Character, fires: list[dict],
                   world_map) -> dict:
    """Attempt to start a fire. Returns result dict."""
    # Check for valid fire starter combos
    for combo in FIRE_STARTER_COMBOS:
        if character.has_item(combo[0]) and character.has_item(combo[1]):
            # Valid combo found
            # Check if tile is passable (can't start fire on water)
            tile = world_map.get_tile(character.x, character.y)
            if not tile or not tile.passable:
                return {
                    "success": False,
                    "message": f"{character.name} can't start a fire here.",
                }

            character.remove_item(combo[0])
            character.remove_item(combo[1])

            fires.append({
                "x": character.x,
                "y": character.y,
                "fuel_ticks": 500,
            })

            character.gain_skill_xp("fire_making", 5.0)

            if "fire cooks meat and provides warmth" not in character.known_facts:
                character.known_facts.append("fire cooks meat and provides warmth")

            return {
                "success": True,
                "message": f"{character.name} starts a fire using {combo[0]} and {combo[1]}!",
            }

    return {
        "success": False,
        "message": f"{character.name} doesn't have the right materials to start a fire.",
    }
