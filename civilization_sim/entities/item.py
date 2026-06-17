from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Item:
    """Represents an item in the game world."""
    id: str
    name: str
    description: str
    category: str  # food, tool, material, fuel, clothing, medicine, weapon, building_material
    is_edible: bool = False
    nutrition: float = 0.0
    hydration: float = 0.0
    warmth_bonus: float = 0.0
    is_tool: bool = False
    tool_type: Optional[str] = None
    is_fuel: bool = False
    burn_duration_ticks: int = 0
    is_wearable: bool = False
    warmth_rating: float = 0.0
    weight: float = 1.0
    discovered_by: Optional[str] = None
    discovered_on_day: int = 0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "is_edible": self.is_edible,
            "nutrition": self.nutrition,
            "hydration": self.hydration,
            "warmth_bonus": self.warmth_bonus,
            "is_tool": self.is_tool,
            "tool_type": self.tool_type,
            "is_fuel": self.is_fuel,
            "burn_duration_ticks": self.burn_duration_ticks,
            "is_wearable": self.is_wearable,
            "warmth_rating": self.warmth_rating,
            "weight": self.weight,
            "discovered_by": self.discovered_by,
            "discovered_on_day": self.discovered_on_day,
        }


BASE_ITEMS: dict[str, Item] = {
    "rock": Item(
        id="rock", name="Rock", description="A fist-sized stone.",
        category="material", weight=2.0,
    ),
    "stick": Item(
        id="stick", name="Stick", description="A sturdy wooden stick.",
        category="material", is_fuel=True, burn_duration_ticks=50, weight=0.5,
    ),
    "wood_log": Item(
        id="wood_log", name="Wood Log", description="A thick log of wood.",
        category="material", is_fuel=True, burn_duration_ticks=200, weight=5.0,
    ),
    "raw_meat": Item(
        id="raw_meat", name="Raw Meat", description="Raw animal flesh.",
        category="food", is_edible=True, nutrition=15.0, hydration=-2.0, weight=1.0,
    ),
    "cooked_meat": Item(
        id="cooked_meat", name="Cooked Meat", description="Cooked, safe to eat.",
        category="food", is_edible=True, nutrition=35.0, hydration=5.0, warmth_bonus=10.0, weight=1.0,
    ),
    "berries": Item(
        id="berries", name="Berries", description="Wild, sweet berries.",
        category="food", is_edible=True, nutrition=8.0, hydration=10.0, weight=0.2,
    ),
    "water_cupped": Item(
        id="water_cupped", name="Cupped Water", description="Water held in cupped hands.",
        category="food", is_edible=True, nutrition=0.0, hydration=40.0, weight=0.1,
    ),
    "fur": Item(
        id="fur", name="Fur", description="Animal fur, warm and thick.",
        category="material", is_wearable=True, warmth_rating=15.0, weight=1.0,
    ),
    "bone": Item(
        id="bone", name="Bone", description="A sturdy animal bone.",
        category="material", weight=0.8,
    ),
    "flint": Item(
        id="flint", name="Flint", description="A sharp-edged flint stone.",
        category="tool", is_tool=True, tool_type="sharp", weight=0.5,
    ),
    "grass_bundle": Item(
        id="grass_bundle", name="Grass Bundle", description="Dried grass woven together.",
        category="material", is_fuel=True, burn_duration_ticks=40, weight=0.3,
    ),
    "mud": Item(
        id="mud", name="Mud", description="Wet, sticky clay-rich mud.",
        category="material", weight=2.0,
    ),
    "clay": Item(
        id="clay", name="Clay", description="Moldable clay for pottery.",
        category="material", weight=2.0,
    ),
    "crude_knife": Item(
        id="crude_knife", name="Crude Knife", description="A sharp flint tied to a stick.",
        category="tool", is_tool=True, tool_type="cutting", weight=0.5,
    ),
    "mud_brick": Item(
        id="mud_brick", name="Mud Brick", description="Sun-dried mud brick.",
        category="building_material", weight=4.0,
    ),
    "wood_plank": Item(
        id="wood_plank", name="Wood Plank", description="A flat plank of wood.",
        category="building_material", weight=3.0,
    ),
    "basic_blanket": Item(
        id="basic_blanket", name="Basic Blanket", description="A warm fur-and-grass blanket.",
        category="clothing", is_wearable=True, warmth_rating=20.0, weight=1.0,
    ),
    "shelter": Item(
        id="shelter", name="Shelter", description="A simple lean-to made of logs.",
        category="building_material", weight=10.0,
    ),
    # ── Phase 4-5 Items ────────────────────────────────────────────────
    "herb": Item(
        id="herb", name="Healing Herb", description="A medicinal plant that can treat wounds.",
        category="material", is_edible=False, nutrition=0.0, hydration=0.0, weight=0.5,
    ),
    "remedy": Item(
        id="remedy", name="Herbal Remedy", description="A poultice that speeds wound healing.",
        category="medicine", is_edible=True, nutrition=0.0, hydration=5.0, weight=0.3,
        discovered_by="", discovered_on_day=0,
    ),
    "trap": Item(
        id="trap", name="Simple Trap", description="A snare for catching small animals.",
        category="tool", is_tool=True, tool_type="trap", weight=2.0,
    ),
    "reed_basket": Item(
        id="reed_basket", name="Reed Basket", description="A woven basket for carrying items.",
        category="container", weight=1.0,
    ),
    "rope": Item(
        id="rope", name="Rope", description="Twisted fibers for binding things.",
        category="material", weight=1.0,
    ),
    "cactus_water": Item(
        id="cactus_water", name="Cactus Water", description="Refreshing water from a cactus.",
        category="food", is_edible=True, nutrition=0.0, hydration=15.0, weight=1.0,
    ),
    "mushroom_stew": Item(
        id="mushroom_stew", name="Mushroom Stew", description="A warm, nourishing stew.",
        category="food", is_edible=True, nutrition=15.0, hydration=5.0, weight=1.5,
    ),
    "raw_fish": Item(
        id="raw_fish", name="Raw Fish", description="A fresh fish, needs cooking.",
        category="food", is_edible=True, nutrition=5.0, hydration=2.0, weight=1.5,
    ),
    "cooked_fish": Item(
        id="cooked_fish", name="Cooked Fish", description="A delicious cooked fish.",
        category="food", is_edible=True, nutrition=12.0, hydration=0.0, weight=1.0,
    ),
}

BASE_RECIPES: dict[str, str] = {
    "rock+rock": "flint",
    "stick+flint": "crude_knife",
    "raw_meat+fire": "cooked_meat",
    "mud+grass_bundle": "mud_brick",
    "wood_log+flint": "wood_plank",
    "fur+grass_bundle": "basic_blanket",
    "wood_log+wood_log": "shelter",
    # Phase 4-5 recipes
    "herb+water": "remedy",
    "stick+stick": "trap",
    "reed+reed": "reed_basket",
    "stick+reed": "rope",
    "mushrooms+mushrooms": "mushroom_stew",
    "raw_fish+fire": "cooked_fish",
}

FIRE_STARTER_COMBOS: list[list[str]] = [
    ["stick", "stick"],
    ["flint", "rock"],
    ["flint", "bone"],
]
