"""Tribe system — group formation, shared knowledge, and leadership roles.

Characters who spend significant time near each other form tribes.
Tribes pool knowledge (recipes spread to all members) and develop
leadership roles based on age, skills, and personality.
"""

from dataclasses import dataclass, field
import random

import config


@dataclass
class Tribe:
    name: str
    members: list[str] = field(default_factory=list)
    founded_tick: int = 0
    shared_knowledge: list[str] = field(default_factory=list)
    roles: dict[str, str] = field(default_factory=dict)  # name -> role


class TribeManager:
    def __init__(self):
        self.tribes: list[Tribe] = []
        self._proximity_ticks: dict[tuple, int] = {}

    def get_tribe(self, character) -> Tribe | None:
        if not character.tribe_name:
            return None
        for t in self.tribes:
            if t.name == character.tribe_name:
                return t
        return None

    def tick(self, characters: list, time_engine) -> None:
        living = [c for c in characters if c.is_alive]
        if len(living) < config.TRIBE_FORMATION_MIN_MEMBERS:
            return

        self._check_formation(living, time_engine)
        self._share_knowledge(characters, time_engine)

    def _check_formation(self, living: list, time_engine) -> None:
        untribed = [c for c in living if not c.tribe_name]
        if len(untribed) < config.TRIBE_FORMATION_MIN_MEMBERS:
            return

        for i in range(len(untribed)):
            a = untribed[i]
            nearby = [a]
            for j in range(i + 1, len(untribed)):
                b = untribed[j]
                if abs(a.x - b.x) <= config.TRIBE_PROXIMITY_RANGE and abs(a.y - b.y) <= config.TRIBE_PROXIMITY_RANGE:
                    nearby.append(b)

            if len(nearby) >= config.TRIBE_FORMATION_MIN_MEMBERS:
                key = tuple(sorted(c.name for c in nearby))
                self._proximity_ticks[key] = self._proximity_ticks.get(key, 0) + 1
                if self._proximity_ticks[key] >= config.TRIBE_FORMATION_TICKS:
                    self._form_tribe(nearby, time_engine)
                    del self._proximity_ticks[key]

    def _form_tribe(self, members: list, time_engine) -> None:
        prefixes = ["Red", "Black", "Stone", "River", "Wolf", "Sun", "Fire",
                    "Moon", "Earth", "Sky", "Deep", "High", "Wind", "Bear", "Elk"]
        suffixes = ["Clan", "Tribe", "Folk", "People", "Band", "Kin"]
        name = f"{random.choice(prefixes)} {random.choice(suffixes)}"

        tribe = Tribe(name=name, members=[c.name for c in members],
                     founded_tick=time_engine.total_ticks)
        self.tribes.append(tribe)

        for c in members:
            c.tribe_name = name
            c.tribe_role = "member"

        self._assign_roles(tribe, members)
        self._share_all_knowledge(tribe, members)

    def _assign_roles(self, tribe: Tribe, characters: list) -> None:
        elders = [c for c in characters if c.age_years >= config.GOVERNANCE_ELDER_MIN_AGE]
        if elders:
            chief = max(elders, key=lambda c: c.skills["social"].level)
            chief.tribe_role = "chief"
            tribe.roles[chief.name] = "chief"

        for c in characters:
            if c.tribe_role != "chief":
                self._assign_specialization(c)

    def _assign_specialization(self, character) -> None:
        skills = character.skills
        best = max(skills.values(), key=lambda s: s.level)
        if best.level >= 1.0:
            role_map = {
                "hunting": "hunter", "foraging": "gatherer",
                "crafting": "crafter", "building": "builder",
                "cooking": "cook", "medicine": "healer",
                "fire_making": "firekeeper", "social": "speaker",
            }
            character.tribe_role = role_map.get(best.name, "member")
            character.specialization = character.tribe_role

    def _share_knowledge(self, characters: list, time_engine) -> None:
        if time_engine.total_ticks % config.TRIBE_KNOWLEDGE_SHARE_TICKS != 0:
            return
        for tribe in self.tribes:
            members = [c for c in characters if c.is_alive and c.tribe_name == tribe.name]
            if not members:
                continue
            for c in members:
                for recipe in c.known_recipes:
                    if recipe not in tribe.shared_knowledge:
                        tribe.shared_knowledge.append(recipe)
            for c in members:
                for recipe in tribe.shared_knowledge:
                    if recipe not in c.known_recipes:
                        c.known_recipes.append(recipe)

    def _share_all_knowledge(self, tribe: Tribe, members: list) -> None:
        for c in members:
            for recipe in c.known_recipes:
                if recipe not in tribe.shared_knowledge:
                    tribe.shared_knowledge.append(recipe)
        for c in members:
            for recipe in tribe.shared_knowledge:
                if recipe not in c.known_recipes:
                    c.known_recipes.append(recipe)
