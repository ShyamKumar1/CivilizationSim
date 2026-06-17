"""Economy system — barter, resource pooling, specialization, and wealth.

Tribe members automatically share food with hungry tribe-mates.
Characters can trade items when socializing. Specializations emerge
from skill development. Item values provide a basis for fair trade.
"""

import random

import config


class EconomyManager:
    def __init__(self):
        pass

    def tick(self, characters: list, time_engine) -> None:
        self._share_food(characters)

    def _share_food(self, characters: list) -> None:
        food_items = ["berries", "cooked_meat", "raw_meat"]
        tribes_processed: set[str] = set()

        for hungry in characters:
            if not hungry.is_alive:
                continue
            if hungry.hunger > config.ECONOMY_SHARE_HUNGER_THRESHOLD:
                continue
            if not hungry.tribe_name:
                continue
            if hungry.tribe_name in tribes_processed:
                continue
            tribes_processed.add(hungry.tribe_name)

            tribe_members = [c for c in characters
                           if c.is_alive and c.tribe_name == hungry.tribe_name]

            for member in tribe_members:
                if member.hunger <= config.ECONOMY_SHARE_HUNGER_THRESHOLD:
                    for donor in tribe_members:
                        if donor.name == member.name:
                            continue
                        for food_id in food_items:
                            if donor.has_item(food_id, 1) and donor.hunger > 50:
                                donor.remove_item(food_id, 1)
                                member.add_item(food_id, 1)
                                break

    def trade(self, char_a, char_b) -> str | None:
        inv_a = [e for e in char_a.inventory if e["quantity"] >= 2]
        inv_b = [e for e in char_b.inventory if e["quantity"] >= 2]
        if not inv_a or not inv_b:
            return None

        a_item = random.choice(inv_a)["item_id"]
        b_item = random.choice(inv_b)["item_id"]

        a_val = self.get_value(a_item)
        b_val = self.get_value(b_item)
        if a_val <= 0 or b_val <= 0:
            return None
        if 0.5 <= a_val / b_val <= 2.0:
            char_a.remove_item(a_item, 1)
            char_b.add_item(a_item, 1)
            char_b.remove_item(b_item, 1)
            char_a.add_item(b_item, 1)
            return f"{char_a.name} trades {a_item} for {b_item} with {char_b.name}"
        return None

    def get_value(self, item_id: str) -> float:
        return config.ECONOMY_BASE_ITEM_VALUES.get(item_id, 0.5)

    def calculate_wealth(self, character) -> float:
        return sum(self.get_value(e["item_id"]) * e["quantity"]
                   for e in character.inventory)

    def assign_specialization(self, character) -> str:
        skills = character.skills
        best = max(skills.values(), key=lambda s: s.level)
        if best.level >= 1.0:
            role_map = {
                "hunting": "hunter", "foraging": "gatherer",
                "crafting": "crafter", "building": "builder",
                "cooking": "cook", "medicine": "healer",
                "fire_making": "firekeeper", "social": "speaker",
            }
            spec = role_map.get(best.name, "member")
            character.specialization = spec
            if character.tribe_role == "member":
                character.tribe_role = spec
            return spec
        return ""
