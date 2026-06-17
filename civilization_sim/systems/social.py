import random
from typing import Optional

import config
from entities.character import Character, Relationship
from agents.memory import WorldDatabase


def _get_relationship(char: Character, other_name: str) -> Optional[Relationship]:
    """Find relationship with another character by name."""
    for rel in char.relationships:
        if rel.character_name == other_name:
            return rel
    return None


def _update_relationship(char: Character, other_name: str, delta: float) -> None:
    """Update affection towards another character, creating relationship if needed."""
    rel = _get_relationship(char, other_name)
    if rel:
        rel.affection = max(0.0, min(100.0, rel.affection + delta))
    else:
        char.relationships.append(
            Relationship(character_name=other_name, bond_type="friend", affection=50.0 + delta)
        )


def process_talk(char_a: Character, char_b: Character,
                 time_engine, db: WorldDatabase) -> str:
    """Two characters talk, share social needs, knowledge, beliefs, and opinions.

    This implements social contagion from the Generative Agents paper:
    ideas, discoveries, and opinions spread through conversation.
    """
    # Social need restoration
    char_a.social = min(config.MAX_SOCIAL, char_a.social + 15.0)
    char_b.social = min(config.MAX_SOCIAL, char_b.social + 15.0)

    # Social skill XP
    char_a.gain_skill_xp("social", 2.0)
    char_b.gain_skill_xp("social", 2.0)

    # Affection increase
    _update_relationship(char_a, char_b.name, 2.0)
    _update_relationship(char_b, char_a.name, 2.0)

    # Share knowledge: each character shares up to 3 recipes the other doesn't know
    shared_a_to_b = []
    for recipe in char_a.known_recipes:
        if recipe not in char_b.known_recipes and len(shared_a_to_b) < 3:
            char_b.known_recipes.append(recipe)
            shared_a_to_b.append(recipe)

    shared_b_to_a = []
    for recipe in char_b.known_recipes:
        if recipe not in char_a.known_recipes and len(shared_b_to_a) < 3:
            char_a.known_recipes.append(recipe)
            shared_b_to_a.append(recipe)

    # Also share facts bidirectionally
    for fact in char_a.known_facts:
        if fact not in char_b.known_facts:
            char_b.known_facts.append(fact)
    for fact in char_b.known_facts:
        if fact not in char_a.known_facts:
            char_a.known_facts.append(fact)

    # ---- SOCIAL CONTAGION: Share beliefs and opinions ----
    belief_transfers = []

    # Share reflections (beliefs) — up to 2 per conversation
    for ref in char_a.reflection_system.reflections[-3:]:
        belief = ref.content
        if belief not in char_b.shared_beliefs and len(belief_transfers) < 2:
            char_b.adopt_belief(belief)
            belief_transfers.append(f"{char_a.name}'s belief: '{belief[:40]}...'")

    for ref in char_b.reflection_system.reflections[-3:]:
        belief = ref.content
        if belief not in char_a.shared_beliefs and len(belief_transfers) < 4:
            char_a.adopt_belief(belief)
            belief_transfers.append(f"{char_b.name}'s belief: '{belief[:40]}...'")

    # Share opinions about mutual acquaintances
    mutual_names = set(char_a.opinions.keys()) & set(char_b.opinions.keys())
    for name in list(mutual_names)[:3]:
        opinion_a = char_a.get_opinion_of(name)
        opinion_b = char_b.get_opinion_of(name)
        # Trust converges toward the average (social influence)
        avg_trust = (opinion_a["trust"] + opinion_b["trust"]) / 2
        if name in char_a.opinions:
            char_a.opinions[name]["trust"] = char_a.opinions[name]["trust"] * 0.7 + avg_trust * 0.3
        if name in char_b.opinions:
            char_b.opinions[name]["trust"] = char_b.opinions[name]["trust"] * 0.7 + avg_trust * 0.3

    # Track lifetime actions for identity evolution
    char_a.track_lifetime_action("talk")
    char_b.track_lifetime_action("talk")

    message = f"{char_a.name} talks with {char_b.name}."
    if shared_a_to_b:
        message += f" {char_a.name} teaches: {', '.join(shared_a_to_b)}."
    if shared_b_to_a:
        message += f" {char_b.name} teaches: {', '.join(shared_b_to_a)}."
    if belief_transfers:
        message += f" Beliefs shared: {'; '.join(belief_transfers[:2])}."
    return message


def try_reproduce(char_a: Character, char_b: Character,
                  time_engine, db: WorldDatabase) -> dict:
    """Attempt reproduction between two characters.

    Returns {"success": bool, "message": str}.
    """
    # Validate sexes are different
    if char_a.sex == char_b.sex:
        return {"success": False, "message": f"{char_a.name} and {char_b.name} are the same sex."}

    # Determine female character
    female = char_a if char_a.sex == "female" else char_b
    male = char_b if char_a.sex == "female" else char_a

    # Female must not already be pregnant
    if female.is_pregnant:
        return {"success": False, "message": f"{female.name} is already pregnant."}

    # Age check: female 14-45
    if female.age_years < 14 or female.age_years > 45:
        return {"success": False, "message": f"{female.name} is not of reproductive age."}

    # Both must have energy and food
    if female.energy <= config.ENERGY_CRITICAL or male.energy <= config.ENERGY_CRITICAL:
        return {"success": False, "message": "Too exhausted to mate."}
    if female.hunger <= config.HUNGER_CRITICAL or male.hunger <= config.HUNGER_CRITICAL:
        return {"success": False, "message": "Too hungry to mate."}

    # Affection-based chance (higher affection = higher chance, max 40%)
    rel = _get_relationship(female, male.name)
    affection = rel.affection if rel else 50.0
    base_chance = min(0.4, 0.1 + (affection / 100.0) * 0.3)

    if random.random() < base_chance:
        female.is_pregnant = True
        female.pregnancy_days = 0
        _update_relationship(female, male.name, 10.0)
        _update_relationship(male, female.name, 10.0)
        db.log_event("pregnancy", f"{female.name} is now pregnant by {male.name}.",
                     female.name, time_engine)
        return {"success": True, "message": f"{female.name} is now pregnant!"}

    return {"success": False, "message": "No conception this time."}


def process_pregnancy(female: Character, time_engine,
                      db: WorldDatabase) -> dict:
    """Advance pregnancy by one day. Returns birth dict on birth."""
    if not female.is_pregnant:
        return {}

    female.pregnancy_days += 1
    pregnancy_days_total = 280

    if female.pregnancy_days >= pregnancy_days_total:
        female.is_pregnant = False
        female.pregnancy_days = 0

        # Create baby
        baby = Character(
            name=f"{female.name}_child_{time_engine.days}",
            sex=random.choice(["male", "female"]),
            x=female.x,
            y=female.y,
            age_years=0,
        )

        # Inherit knowledge from mother (up to 5 random recipes + all facts)
        mother_recipes = list(female.known_recipes)
        for recipe in random.sample(mother_recipes, min(5, len(mother_recipes))):
            if recipe not in baby.known_recipes:
                baby.known_recipes.append(recipe)
        baby.known_facts = list(female.known_facts)

        # Add parental relationship
        female.relationships.append(
            Relationship(character_name=baby.name, bond_type="child", affection=80.0)
        )

        db.log_event("birth",
                     f"{female.name} gives birth to {baby.name} ({baby.sex}).",
                     female.name, time_engine)

        return {"birth": True, "baby": baby,
                "message": f"{female.name} gives birth to {baby.name}!"}

    return {}
