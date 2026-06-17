"""Religion system — beliefs, rituals, shamans, and origin stories.

Characters develop beliefs about natural phenomena. Rituals are performed
periodically (fire ceremonies, harvest festivals). The most spiritual
character becomes the tribe's shaman and leads ceremonies.
"""

from dataclasses import dataclass
import random

import config


@dataclass
class Belief:
    content: str
    deity: str  # fire, sun, moon, water, earth, spirits
    followers: int = 1
    tick_adopted: int = 0


class ReligionManager:
    def __init__(self):
        self.beliefs: dict[str, list[Belief]] = {}  # tribe_name -> beliefs
        self.shamans: dict[str, str] = {}            # tribe_name -> shaman_name
        self.next_ritual_tick: dict[str, int] = {}   # tribe_name -> tick

    def tick(self, characters: list, time_engine) -> None:
        for tribe_name in set(c.tribe_name for c in characters
                             if c.is_alive and c.tribe_name):
            members = [c for c in characters
                      if c.is_alive and c.tribe_name == tribe_name]
            if len(members) < 2:
                continue

            self._ensure_beliefs(tribe_name, members, time_engine)
            self._appoint_shaman(tribe_name, members)

            tick = time_engine.total_ticks
            if tribe_name not in self.next_ritual_tick:
                self.next_ritual_tick[tribe_name] = tick + config.RELIGION_RITUAL_INTERVAL
            if tick >= self.next_ritual_tick[tribe_name]:
                self._perform_ritual(tribe_name, members, tick)

    def _ensure_beliefs(self, tribe_name: str, members: list, time_engine) -> None:
        if tribe_name not in self.beliefs:
            self.beliefs[tribe_name] = []
        if not self.beliefs[tribe_name]:
            deities = ["Fire", "Sun", "Moon", "Earth", "Water", "Spirits of the Forest"]
            deity = random.choice(deities)
            belief = Belief(
                content=f"{deity} watches over the {tribe_name}",
                deity=deity.lower(),
                tick_adopted=time_engine.total_ticks,
            )
            self.beliefs[tribe_name].append(belief)

    def _appoint_shaman(self, tribe_name: str, members: list) -> None:
        if tribe_name in self.shamans:
            return
        candidates = [c for c in members
                     if c.skills.get("medicine") and c.skills["medicine"].level >= config.RELIGION_SHAMAN_SKILL_MIN]
        if not candidates:
            candidates = [c for c in members
                         if c.skills.get("social") and c.skills["social"].level >= config.RELIGION_SHAMAN_SKILL_MIN]
        if not candidates and members:
            candidates = [max(members, key=lambda c: c.age_years)]
        if candidates:
            shaman = candidates[0]
            self.shamans[tribe_name] = shaman.name
            shaman.tribe_role = "shaman"

    def _perform_ritual(self, tribe_name: str, members: list, tick: int) -> None:
        shaman_name = self.shamans.get(tribe_name)
        beliefs = self.beliefs.get(tribe_name, [])
        if not beliefs:
            return
        belief = random.choice(beliefs)
        belief.followers += 1
        self.next_ritual_tick[tribe_name] = tick + config.RELIGION_RITUAL_INTERVAL

        from renderer.hud import add_event
        leader = shaman_name or "an elder"
        add_event(f"The {tribe_name} performs a ritual honoring {belief.deity}, led by {leader}.")

    def spread_belief(self, tribe_name: str, content: str, deity: str, tick: int) -> None:
        if tribe_name not in self.beliefs:
            self.beliefs[tribe_name] = []
        existing = [b.content for b in self.beliefs[tribe_name]]
        if content not in existing:
            self.beliefs[tribe_name].append(
                Belief(content=content, deity=deity, tick_adopted=tick)
            )

    def get_tribe_beliefs(self, tribe_name: str) -> list[str]:
        return [f"{b.content} ({b.followers} followers)"
                for b in self.beliefs.get(tribe_name, [])]
