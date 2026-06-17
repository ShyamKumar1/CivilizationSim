"""Culture system — memes, traditions, taboos, and oral stories.

Ideas spread between characters through proximity and social interaction.
Repeated behaviors become traditions. Negative experiences create taboos.
Significant tribe memories become oral stories.
"""

from dataclasses import dataclass
import random

import config


@dataclass
class Meme:
    content: str
    originator: str
    spread_count: int = 0
    tick_created: int = 0


class CultureManager:
    def __init__(self):
        self.memes: dict[str, list[Meme]] = {}       # tribe_name -> memes
        self.taboos: dict[str, list[str]] = {}        # tribe_name -> taboos
        self.tradition_counts: dict[str, dict[str, int]] = {}  # tribe -> {action: count}

    def tick(self, characters: list, time_engine) -> None:
        for tribe_name in list(self.memes.keys()):
            members = [c for c in characters
                      if c.is_alive and c.tribe_name == tribe_name]
            if len(members) < 2:
                continue
            self._spread_memes(tribe_name, members, time_engine)

    def _spread_memes(self, tribe_name: str, members: list, time_engine) -> None:
        tribe_memes = self.memes.get(tribe_name, [])
        if not tribe_memes:
            return

        for meme in list(tribe_memes):
            if time_engine.total_ticks - meme.tick_created > config.CULTURE_MEME_LIFESPAN:
                tribe_memes.remove(meme)
                continue

            for a in members:
                if meme.content in [m2.content for m2 in tribe_memes if m2.originator == a.name]:
                    continue
                for b in members:
                    if b.name == a.name:
                        continue
                    if abs(a.x - b.x) <= config.CULTURE_SPREAD_RANGE and abs(a.y - b.y) <= config.CULTURE_SPREAD_RANGE:
                        if random.random() < 0.02:
                            meme.spread_count += 1
                            self._create_meme(tribe_name, meme.content, a.name, time_engine)
                            break

        self.memes[tribe_name] = tribe_memes

    def _create_meme(self, tribe_name: str, content: str, originator: str,
                     tick: int) -> Meme:
        meme = Meme(content=content, originator=originator, tick_created=tick)
        if tribe_name not in self.memes:
            self.memes[tribe_name] = []
        self.memes[tribe_name].append(meme)
        return meme

    def create_meme_from_event(self, tribe_name: str, content: str,
                               originator: str, tick: int) -> None:
        existing = [m.content for m in self.memes.get(tribe_name, [])]
        if content not in existing:
            self._create_meme(tribe_name, content, originator, tick)

    def record_tradition(self, tribe_name: str, action: str) -> str | None:
        if tribe_name not in self.tradition_counts:
            self.tradition_counts[tribe_name] = {}
        counts = self.tradition_counts[tribe_name]
        counts[action] = counts.get(action, 0) + 1
        if counts[action] >= config.CULTURE_TRADITION_THRESHOLD:
            tradition = f"tradition of {action}"
            self.create_meme_from_event(tribe_name, tradition, "", 0)
            return tradition
        return None

    def create_taboo(self, tribe_name: str, taboo: str) -> None:
        if tribe_name not in self.taboos:
            self.taboos[tribe_name] = []
        if taboo not in self.taboos[tribe_name]:
            self.taboos[tribe_name].append(taboo)
            self.create_meme_from_event(tribe_name, f"taboo: {taboo}", "", 0)

    def get_tribe_stories(self, tribe_name: str) -> list[str]:
        return [m.content for m in self.memes.get(tribe_name, [])
                if m.spread_count >= 2]
