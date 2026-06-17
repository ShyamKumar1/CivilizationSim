"""Reputation system — physical traits, titles, reputation tracking, and social consequences.

Characters earn/lose reputation through their actions toward others.
Titles are awarded at skill/age milestones. Physical traits determine
appearance and are inherited from parents.
"""

import random

import config

# ── Config values required (define in config.py) ──────────────────────
# Reputation delta constants
# REP_SHARE_FOOD = 10
# REP_HEAL = 20
# REP_HUNT_TRIBE = 5
# REP_HOARD_FOOD = -15
# REP_ATTACK = -50
#
# Title milestone thresholds
# REP_ELDER_AGE = 50
# REP_BRAVE_HUNT_SKILL = 3.0
# REP_WISE_RECIPES = 3
# REP_HEALER_MEDICINE_SKILL = 2.0
#
# Social isolation threshold
# REP_ISOLATION_THRESHOLD = -30


REPUTATION_DELTAS: dict[str, float] = {
    "share_food": config.REP_SHARE_FOOD,
    "heal_someone": config.REP_HEAL,
    "hunt_for_tribe": config.REP_HUNT_TRIBE,
    "hoard_food": config.REP_HOARD_FOOD,
    "attack_member": config.REP_ATTACK,
}


def generate_physical_traits(parents: list | None = None) -> dict:
    """Generate physical traits for a character.

    Returns ``{"height": float, "build": str, "hair_color": str}``.

    *Height* is sampled from a gaussian centred on 1.0 (std 0.2) and
    clamped to [0.7, 1.3].  *Build* and *hair_color* are random picks
    from their respective pools.

    When *parents* (list of exactly 2 dicts) is provided, traits are
    blended: height is averaged, hair is inherited from one random
    parent, and build is inherited from one random parent.
    """
    possible_builds = ["slight", "average", "stocky"]
    possible_hair = ["black", "brown", "red", "blonde"]

    if parents and len(parents) >= 2:
        p0, p1 = parents[0], parents[1]
        height = (p0.get("height", 1.0) + p1.get("height", 1.0)) / 2.0
        hair_color = random.choice(
            [p0.get("hair_color", "brown"), p1.get("hair_color", "brown")]
        )
        build = random.choice(
            [p0.get("build", "average"), p1.get("build", "average")]
        )
    else:
        height = random.gauss(1.0, 0.2)
        hair_color = random.choice(possible_hair)
        build = random.choice(possible_builds)

    height = max(0.7, min(1.3, height))
    return {"height": height, "build": build, "hair_color": hair_color}


def check_title_milestones(character) -> str | None:
    """Check and assign a new title if a milestone is reached.

    Titles are evaluated in priority order (first match wins):

    +-----------------+----------------------------------+
    | Title           | Milestone                        |
    +-----------------+----------------------------------+
    | ``the Elder``   | age years >= 50                  |
    | ``the Brave``   | hunting skill level >= 3.0       |
    | ``the Wise``    | 3+ known recipes                 |
    | ``the Healer``  | medicine skill level >= 2.0      |
    +-----------------+----------------------------------+

    Sets ``character.title`` and returns the new title string, or
    ``None`` if no new milestone was reached.
    """
    if not getattr(character, "is_alive", True):
        return None

    current_title = getattr(character, "title", None)

    # the Elder — age >= 50
    if character.age_years >= config.REP_ELDER_AGE:
        title = "the Elder"
        if current_title != title:
            character.title = title
            return title

    # the Brave — hunting skill >= 3.0
    hunting = character.skills.get("hunting")
    if hunting and hunting.level >= config.REP_BRAVE_HUNT_SKILL:
        title = "the Brave"
        if current_title != title:
            character.title = title
            return title

    # the Wise — 3+ known_recipes
    if len(getattr(character, "known_recipes", [])) >= config.REP_WISE_RECIPES:
        title = "the Wise"
        if current_title != title:
            character.title = title
            return title

    # the Healer — medicine skill >= 2.0
    medicine = character.skills.get("medicine")
    if medicine and medicine.level >= config.REP_HEALER_MEDICINE_SKILL:
        title = "the Healer"
        if current_title != title:
            character.title = title
            return title

    return None


class ReputationManager:
    """Tracks reputation relationships and social consequences.

    Reputation is stored per-character as a ``reputation`` dict
    (``other_name -> score``) clamped to [-100, 100].  Deeply negative
    reputations cause relationship affection to decay each tick.
    """

    def __init__(self) -> None:
        pass

    def tick(self, characters: list, time_engine) -> None:
        """Run per-tick reputation updates.

        1. Check title milestones for every living character.
        2. Decay relationship affection when reputation toward someone
           falls below ``REP_ISOLATION_THRESHOLD``.
        """
        for character in characters:
            if not getattr(character, "is_alive", True):
                continue

            # ── Title milestones ──────────────────────────────────────
            new_title = check_title_milestones(character)
            if new_title:
                try:
                    from renderer.hud import add_event

                    add_event(
                        f"{character.name} is now known as "
                        f"{character.name} {new_title}!"
                    )
                except ImportError:
                    pass

            # ── Reputation-based relationship decay ───────────────────
            reputation: dict[str, float] = getattr(character, "reputation", {})
            for target_name, score in reputation.items():
                if score < config.REP_ISOLATION_THRESHOLD:
                    for rel in getattr(character, "relationships", []):
                        if rel.character_name == target_name:
                            rel.affection = max(0.0, rel.affection - 0.1)
                            break

    def change_reputation(
        self, actor, target_name: str, delta: float
    ) -> None:
        """Change *actor*'s reputation toward *target_name* by *delta*.

        The internal score is clamped to [-100, 100].  If the absolute
        change exceeds 10, an event is pushed to the HUD event log.
        """
        if not hasattr(actor, "reputation"):
            actor.reputation = {}
        rep: dict[str, float] = actor.reputation

        old = rep.get(target_name, 0.0)
        new = max(-100.0, min(100.0, old + delta))
        rep[target_name] = new

        if abs(delta) > 10:
            direction = "improves" if delta > 0 else "worsens"
            try:
                from renderer.hud import add_event

                add_event(
                    f"{actor.name}'s reputation toward {target_name} "
                    f"{direction} by {abs(delta):.0f} points."
                )
            except ImportError:
                pass

    def get_reputation(self, character, target_name: str) -> float:
        """Return reputation score toward *target_name*, or 0.0."""
        rep: dict[str, float] = getattr(character, "reputation", {})
        return rep.get(target_name, 0.0)
