from dataclasses import dataclass, field
from typing import Optional
from collections import defaultdict

import config
from entities.item import Item
from systems.personality import PersonalityTraits
from systems.memory_stream import MemoryStream
from systems.reflection import ReflectionSystem, Reflection


@dataclass
class Skill:
    """A character skill with level and XP tracking."""
    name: str
    level: float = 0.0
    xp: float = 0.0
    specialties: dict[str, float] = field(default_factory=dict)


@dataclass
class Relationship:
    """A relationship between two characters."""
    character_name: str
    bond_type: str = "friend"
    affection: float = 50.0


class Character:
    """Represents one human in the simulation."""

    LIFE_STAGES = config.LIFE_STAGE_RANGES

    def __init__(self, name: str, sex: str, x: int, y: int, age_years: int = 18):
        self.name: str = name
        self.sex: str = sex
        self.x: int = x
        self.y: int = y
        self.age_years: int = age_years
        self.age_days: int = 0
        self.is_alive: bool = True
        self.is_pregnant: bool = False
        self.pregnancy_days: int = 0

        # Needs — start at 70% of max
        self.hunger: float = config.MAX_HUNGER * 0.7
        self.thirst: float = config.MAX_THIRST * 0.7
        self.energy: float = config.MAX_ENERGY * 0.7
        self.warmth: float = config.MAX_WARMTH * 0.7
        self.social: float = config.MAX_SOCIAL * 0.7
        self.personality: PersonalityTraits = PersonalityTraits.random()

        # Inventory: list of {"item_id": str, "quantity": int}
        self.inventory: list[dict] = []

        # Equipped items: slot_name -> item_id
        self.equipped: dict[str, str] = {}

        # Skills
        self.skills: dict[str, Skill] = {
            name: Skill(name=name) for name in (
                "foraging", "hunting", "crafting", "building",
                "farming", "medicine", "cooking", "social", "fire_making",
            )
        }

        # Knowledge
        self.known_recipes: list[str] = []
        self.known_facts: list[str] = []

        # Memory stream — importance-weighted with retrieval
        self.memory_stream: MemoryStream = MemoryStream()

        # Reflection system — LLM-driven synthesis of memories into beliefs
        self.reflection_system: ReflectionSystem = ReflectionSystem()

        # Agent observation — what this character has seen others do
        self._observations: list[dict] = []

        # Evolving identity — lifetime action tracking for trait shifts
        self._lifetime_action_counts: dict[str, int] = defaultdict(int)

        # Cooperation — pending cooperation request
        self.cooperation_request: str | None = None   # action to cooperate on
        self.cooperation_partner: str | None = None    # who proposed the cooperation

        # Social contagion — opinions about other characters and shared beliefs
        self.opinions: dict[str, dict] = {}  # name -> {affection_belief, skill_belief, trust}
        self.shared_beliefs: list[str] = []   # cultural beliefs adopted through social contagion

        # Action stats: {action_name: [successes, failures]} for LLM learning feedback
        self._action_stats: dict[str, list[int]] = {}

        # Relationships
        self.relationships: list[Relationship] = []

        # State
        self.current_action: str = "idle"
        self.last_thought: str = ""
        self.mood: str = "neutral"
        self._think_counter: int = 0

        # Daily plan — actions intended for today, set by LLM at dawn
        self.current_plan: list[str] = []
        self.plan_progress: int = 0
        self.last_plan_day: int = -1

        # Tribe membership
        self.tribe_name: str | None = None
        self.tribe_role: str = "member"
        self.specialization: str = ""  # hunter, gatherer, crafter, healer, builder

        # Health (Phase 4)
        self.wounds: list[dict] = []  # [{"type": str, "severity": str, "ticks_remaining": int, "cause": str}]
        self.is_sick: bool = False
        self.sick_ticks: int = 0

        # Physical traits (Phase 4)
        self.height: float = 1.0
        self.build: str = "average"
        self.hair_color: str = "brown"
        self.title: str = ""

        # Reputation (Phase 4)
        self.reputation: dict[str, float] = {}  # character_name -> score (-100 to 100)

        # AI tier (Phase 7)
        self.ai_tier: int = 1

        # Weather modifiers (Phase 3 - set by weather manager)
        self._weather_warmth_mult: float = 1.0
        self._weather_thirst_mult: float = 1.0
        self._weather_movement_mult: float = 1.0
        self._weather_visibility_mult: float = 1.0

        # Health modifiers (set by health manager)
        self._wound_energy_penalty: float = 0.0

    def decay_needs(self, is_night: bool, is_winter: bool, near_fire: bool) -> None:
        """Apply per-tick need decay. Called each tick. Life stage modifies rates."""
        stage = self.life_stage

        hunger_decay = config.HUNGER_DECAY
        if stage == "infant":
            hunger_decay *= config.INFANT_HUNGER_DECAY_MULT  # growing fast

        thirst_decay = config.THIRST_DECAY * self._weather_thirst_mult

        energy_decay = config.ENERGY_DECAY
        if is_night and self.current_action != "sleep":
            energy_decay *= 2.0
        if stage == "elder":
            energy_decay *= config.ELDER_ENERGY_DECAY_MULT
        energy_decay += self._wound_energy_penalty

        warmth_decay = config.WARMTH_DECAY * self._weather_warmth_mult
        if is_winter:
            warmth_decay *= 2.0
        if stage == "elder":
            warmth_decay *= config.ELDER_WARMTH_DECAY_MULT
        if near_fire:
            self.warmth = min(config.MAX_WARMTH, self.warmth + 1.0)

        # Sick multiplier amplifies need decay
        if self.is_sick:
            hunger_decay *= config.HEALTH_SICK_NEED_MULT
            thirst_decay *= config.HEALTH_SICK_NEED_MULT
            energy_decay *= config.HEALTH_SICK_NEED_MULT

        self.hunger = max(0.0, self.hunger - hunger_decay)
        self.thirst = max(0.0, self.thirst - thirst_decay)
        self.energy = max(0.0, self.energy - energy_decay)
        self.warmth = max(0.0, self.warmth - warmth_decay)
        self.social = max(0.0, self.social - config.SOCIAL_DECAY)

    def critical_need(self) -> Optional[str]:
        """Return the name of the most urgent need below critical threshold, or None."""
        if self.thirst <= config.THIRST_CRITICAL:
            return "thirst"
        if self.hunger <= config.HUNGER_CRITICAL:
            return "hunger"
        if self.warmth <= config.WARMTH_CRITICAL:
            return "warmth"
        if self.energy <= config.ENERGY_CRITICAL:
            return "energy"
        if self.social <= config.SOCIAL_LOW:
            return "social"
        return None

    def is_in_danger(self) -> bool:
        """True if any need is below critical threshold."""
        return self.critical_need() is not None

    @property
    def life_stage(self) -> str:
        """Return the current life stage based on age_years.

        Stages: infant(0-2), child(3-8), adolescent(9-14), adult(15-45), elder(46+)
        """
        for stage, (lo, hi) in self.LIFE_STAGES.items():
            if lo <= self.age_years <= hi:
                return stage
        return "elder"

    def has_item(self, item_id: str, qty: int = 1) -> bool:
        """Check if character has at least qty of item_id."""
        for entry in self.inventory:
            if entry["item_id"] == item_id and entry["quantity"] >= qty:
                return True
        return False

    def add_item(self, item_id: str, quantity: int = 1) -> None:
        """Add item(s) to inventory. Stacks if item_id already present."""
        for entry in self.inventory:
            if entry["item_id"] == item_id:
                entry["quantity"] += quantity
                return
        self.inventory.append({"item_id": item_id, "quantity": quantity})

    def remove_item(self, item_id: str, quantity: int = 1) -> bool:
        """Remove item(s) from inventory. Returns False if not enough."""
        for i, entry in enumerate(self.inventory):
            if entry["item_id"] == item_id:
                if entry["quantity"] < quantity:
                    return False
                entry["quantity"] -= quantity
                if entry["quantity"] <= 0:
                    self.inventory.pop(i)
                return True
        return False

    def remember(self, event: str, tick: int = 0) -> None:
        """Add an event to the memory stream with auto-tagging."""
        self.memory_stream.add(event, tick)

    def record_action_result(self, action: str, success: bool) -> None:
        """Track success/failure of an action for learning feedback."""
        if action not in self._action_stats:
            self._action_stats[action] = [0, 0]
        if success:
            self._action_stats[action][0] += 1
        else:
            self._action_stats[action][1] += 1

    def gain_skill_xp(self, skill_name: str, xp: float) -> None:
        """Add XP to a skill, leveling up when threshold reached."""
        skill = self.skills.get(skill_name)
        if not skill:
            return
        skill.xp += xp
        # Level up when XP reaches (level + 1) * 10
        while skill.xp >= (skill.level + 1) * 10.0:
            skill.xp -= (skill.level + 1) * 10.0
            skill.level += 1.0
        # Check for specialty unlocks after leveling
        self.unlock_specialty(skill_name)

    def unlock_specialty(self, skill_name: str) -> str | None:
        """Unlock a specialty when a skill reaches level 3 or 5. Returns specialty name or None."""
        skill = self.skills.get(skill_name)
        if not skill:
            return None
        available = config.SKILL_SPECIALTIES.get(skill_name, [])
        if not available:
            return None
        # Level 3: unlock first available specialty
        if skill.level >= 3 and len(skill.specialties) == 0:
            specialty = available[0]
            skill.specialties[specialty] = 1.0
            return specialty
        # Level 5: unlock second available specialty
        if skill.level >= 5 and len(skill.specialties) == 1 and len(available) > 1:
            specialty = available[1]
            skill.specialties[specialty] = 1.0
            return specialty
        return None

    def observe(self, other_name: str, action: str, location: tuple,
                detail: str = "", tick: int = 0) -> None:
        """Observe another character's action and store it as a memory.

        This is the agent observation mechanism from the Generative Agents
        paper. Characters build social knowledge by watching what others do.
        """
        obs = {
            "who": other_name,
            "action": action,
            "location": location,
            "detail": detail,
            "tick": tick,
        }
        self._observations.append(obs)

        # Cap observations buffer
        if len(self._observations) > 50:
            self._observations = self._observations[-50:]

        # Form memory from observation
        memory_text = f"observed: {other_name} {action}"
        if detail:
            memory_text += f" — {detail}"
        self.memory_stream.add(memory_text, tick, tags=["social", "observation"])

        # Update opinion about the observed character
        self._update_opinion_from_observation(other_name, action, detail)

    def _update_opinion_from_observation(self, name: str, action: str, detail: str) -> None:
        """Update opinion about a character based on observed action."""
        if name not in self.opinions:
            self.opinions[name] = {
                "skill_belief": "unknown",
                "trust": 50.0,
                "observed_actions": [],
            }

        opinion = self.opinions[name]
        opinion["observed_actions"].append(action)

        # Skill inference from observed actions
        if "hunt" in action and "kills" in detail:
            opinion["skill_belief"] = "skilled hunter"
        elif "craft" in action:
            opinion["skill_belief"] = "capable crafter"
        elif "gather" in action:
            opinion["skill_belief"] = "reliable gatherer"
        elif "make_fire" in action:
            opinion["skill_belief"] = "fire keeper"
        elif "talk" in action:
            opinion["skill_belief"] = "social"

        # Trust adjustment
        if any(w in detail.lower() for w in ["share", "help", "give", "kind", "teach"]):
            opinion["trust"] = min(100.0, opinion["trust"] + 5.0)
        elif any(w in detail.lower() for w in ["attack", "hoard", "steal", "threat"]):
            opinion["trust"] = max(0.0, opinion["trust"] - 10.0)

    def track_lifetime_action(self, action: str) -> None:
        """Track an action for evolving identity.

        Called every time the character performs an action.
        Accumulated counts drive personality shifts and specialization.
        """
        base = action.split(" ")[0]  # "gather_wood" -> "gather"
        self._lifetime_action_counts[base] += 1

    def evolve_personality(self) -> list[str]:
        """Evolve personality traits based on lifetime actions.

        Returns list of changes made (for logging). Characters who
        repeatedly perform certain actions see their personality
        shift to match their behavior over time.

        Threshold: ~50 actions of a type to start shifting traits.
        """
        changes = []
        total = sum(self._lifetime_action_counts.values())
        if total < 20:
            return changes  # too early to tell

        p = self.personality

        # Gather/farm → increased conscientiousness
        gather_total = self._lifetime_action_counts.get("gather", 0)
        if gather_total > 50 and p.conscientiousness < 0.9:
            p.conscientiousness += 0.02
            changes.append("conscientiousness+")

        # Hunt → increased openness (to new hunting grounds) and assertiveness
        hunt_total = self._lifetime_action_counts.get("hunt", 0)
        if hunt_total > 30 and p.openness < 0.9:
            p.openness += 0.01
            changes.append("openness+")
        if hunt_total > 50 and p.agreeableness > 0.2:
            p.agreeableness -= 0.01
            changes.append("agreeableness-")

        # Talk/social → increased extraversion
        talk_total = self._lifetime_action_counts.get("talk", 0)
        if talk_total > 40 and p.extraversion < 0.9:
            p.extraversion += 0.02
            changes.append("extraversion+")

        # Craft → increased conscientiousness
        craft_total = self._lifetime_action_counts.get("craft", 0)
        if craft_total > 30 and p.conscientiousness < 0.9:
            p.conscientiousness += 0.01
            changes.append("conscientiousness+")

        # Explore → increased openness
        explore_total = self._lifetime_action_counts.get("explore", 0)
        if explore_total > 30 and p.openness < 0.9:
            p.openness += 0.02
            changes.append("openness+")

        # Frequent danger encounters → increased neuroticism
        danger_memories = sum(1 for m in self.memory_stream.memories
                             if "danger" in m.tags)
        if danger_memories > 10 and p.neuroticism < 0.9:
            p.neuroticism += 0.01
            changes.append("neuroticism+")

        # Clamp all traits
        for attr in ("openness", "conscientiousness", "extraversion",
                     "agreeableness", "neuroticism"):
            setattr(p, attr, max(0.05, min(0.95, getattr(p, attr))))

        # Detect specialization
        if not self.specialization and total > 100:
            best = max(self._lifetime_action_counts, key=self._lifetime_action_counts.get)
            ratio = self._lifetime_action_counts[best] / total
            specializations = {
                "gather": ("gatherer", "foraging"),
                "hunt": ("hunter", "hunting"),
                "craft": ("crafter", "crafting"),
                "build": ("builder", "building"),
                "talk": ("diplomat", "social"),
                "cook": ("cook", "cooking"),
                "heal": ("healer", "medicine"),
            }
            if best in specializations and ratio > 0.25:
                self.specialization = specializations[best][0]
                changes.append(f"specialization:{self.specialization}")

        return changes

    def propose_cooperation(self, partner_name: str, action: str) -> None:
        """Propose cooperation with another character."""
        self.cooperation_request = action
        self.cooperation_partner = partner_name

    def clear_cooperation(self) -> None:
        """Clear pending cooperation state."""
        self.cooperation_request = None
        self.cooperation_partner = None

    def adopt_belief(self, belief: str) -> bool:
        """Adopt a shared belief through social contagion. Returns True if new."""
        if belief not in self.shared_beliefs:
            self.shared_beliefs.append(belief)
            return True
        return False

    def get_opinion_of(self, name: str) -> dict:
        """Get opinion about another character."""
        return self.opinions.get(name, {
            "skill_belief": "unknown",
            "trust": 50.0,
            "observed_actions": [],
        })

    def get_state_summary(self, world_context: str = "") -> str:
        """Format all relevant state into a compact string for LLM consumption."""
        parts = []

        # Full needs line — always present so the LLM sees exact values
        parts.append(
            f"Hunger:{self.hunger:.0f} "
            f"Thirst:{self.thirst:.0f} "
            f"Energy:{self.energy:.0f} "
            f"Warmth:{self.warmth:.0f} "
            f"Social:{self.social:.0f}"
        )

        parts.append(f"Name: {self.name}")
        parts.append(f"Sex: {self.sex}")
        parts.append(f"Age: {self.age_years} years")
        parts.append(f"Mood: {self.mood}")

        # Health status
        if self.wounds:
            parts.append(f"Health: wounded ({len(self.wounds)} wounds)")
        elif self.is_sick:
            parts.append("Health: sick")
        else:
            parts.append("Health: healthy")

        parts.append(f"Current action: {self.current_action}")

        # Alerts for needs below 60 — emphasises urgent needs
        low_needs = []
        if self.hunger < 60:
            low_needs.append(f"hunger={self.hunger:.0f}")
        if self.thirst < 60:
            low_needs.append(f"thirst={self.thirst:.0f}")
        if self.energy < 60:
            low_needs.append(f"energy={self.energy:.0f}")
        if self.warmth < 60:
            low_needs.append(f"warmth={self.warmth:.0f}")
        if self.social < 60:
            low_needs.append(f"social={self.social:.0f}")
        if low_needs:
            parts.append("Low Needs: " + ", ".join(low_needs))

        # Inventory
        inv_strs = [f"{e['item_id']}x{e['quantity']}" for e in self.inventory]
        if inv_strs:
            parts.append("Inventory: " + ", ".join(inv_strs))

        # Known recipes (first 10)
        if self.known_recipes:
            parts.append("Recipes: " + ", ".join(self.known_recipes[:10]))

        # Skills (only those above level 0)
        active_skills = []
        all_specialties = {}
        for s in self.skills.values():
            if s.level > 0:
                entry = f"{s.name}={s.level:.0f}"
                if s.specialties:
                    spec_str = ",".join(s.specialties)
                    entry += f"[{spec_str}]"
                active_skills.append(entry)
            if s.specialties:
                all_specialties.update(s.specialties)
        if active_skills:
            parts.append("Skills: " + ", ".join(active_skills))
        if all_specialties:
            spec_line = ", ".join(f"{spec}={lvl:.0f}" for spec, lvl in all_specialties.items())
            parts.append(f"Specialties: {spec_line}")

        mem_summary = self.memory_stream.to_summary(10)
        if mem_summary:
            parts.append(mem_summary)

        personality_desc = self.personality.describe()
        if personality_desc:
            parts.append(f"Personality: {personality_desc}")

        # Specialization — emerged from experience
        if self.specialization:
            parts.append(f"Specialization: {self.specialization}")

        # Reflections — high-level beliefs from experience synthesis
        refl_context = self.reflection_system.get_context_for_llm(6)
        if refl_context:
            parts.append(refl_context)

        # Opinions about other characters
        if self.opinions:
            opinion_strs = []
            for name, op in sorted(self.opinions.items()):
                if op.get("observed_actions") and len(op["observed_actions"]) >= 3:
                    opinion_strs.append(
                        f"{name}({op.get('skill_belief','?')},trust={op.get('trust',50):.0f})"
                    )
            if opinion_strs:
                parts.append("Opinions: " + ", ".join(opinion_strs[:6]))

        # Cooperation state
        if self.cooperation_request and self.cooperation_partner:
            parts.append(
                f"Cooperation: proposed {self.cooperation_request} with {self.cooperation_partner}"
            )

        # Shared beliefs from social contagion
        if self.shared_beliefs:
            parts.append("Culture: " + " | ".join(self.shared_beliefs[:5]))

        if self.title:
            parts.append(f"Title: {self.title}")

        # Relationships — critical for social decision-making
        if self.relationships:
            rel_strs = []
            for r in self.relationships:
                rel_strs.append(f"{r.character_name}({r.bond_type},affection={r.affection:.0f})")
            parts.append("Relationships: " + ", ".join(rel_strs))

        # Action success tracking for LLM learning
        if self._action_stats:
            stats_parts = []
            for act, (s, f) in sorted(self._action_stats.items()):
                if s + f >= 2:  # only show actions tried at least twice
                    bar = "✓" * min(s, 5) + "✗" * min(f, 5)
                    stats_parts.append(f"{act}={bar}")
            if stats_parts:
                parts.append("Actions: " + " ".join(stats_parts))

        if world_context:
            parts.append(f"World: {world_context}")

        return "\n".join(parts)
