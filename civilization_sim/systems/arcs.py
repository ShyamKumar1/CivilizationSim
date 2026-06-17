"""Narrative Arc Manager — detects and progresses character-driven story arcs.

Each tick the manager inspects every living character for arc triggers:

- **Rags to Riches**: A character rises to a leadership role (chief/shaman).
- **Redemption**: A character's reputation plummets then recovers.
- **Rivalry**: Two characters compete for the same tribe role.
- **Mentor**: An expert teaches a novice within proximity.
- **Tragedy**: A beloved character dies.

Arc stages progress every ``ARC_STAGE_DURATION`` (200) ticks through
beginning → middle → climax → resolution. Completed arcs are moved to
``_completed`` for post-simulation review.
"""

from dataclasses import dataclass, field
from typing import Any

import config

try:
    from renderer.hud import add_event
except ImportError:
    def add_event(message: str) -> None:
        pass


# ── Config dependencies (define in config.py) ──────────────────────────
# ARC_RAGS_TO_RICHES_TRIGGER = "chief"
# ARC_REDEMPTION_LOW = -50
# ARC_REDEMPTION_HIGH = 50
# ARC_RIVALRY_AFFECTION_MAX = 20
# ARC_MENTOR_SKILL_HIGH = 5
# ARC_MENTOR_SKILL_LOW = 1
# ARC_TRAGEDY_REP_MIN = 80
# ARC_STAGE_DURATION = 200

STAGE_ORDER = ["beginning", "middle", "climax", "resolution"]


@dataclass
class Arc:
    """A narrative arc tracking a character's story through stages.

    Attributes:
        type: Arc type identifier (e.g. ``"rags_to_riches"``).
        character_name: Primary character name (or combined for rivalry).
        stage: Current story stage (beginning/middle/climax/resolution).
        started_tick: Simulation tick when the arc was first detected.
        chapters: Milestone records — each is a dict with tick, stage,
            description, and optional arc-specific metadata.
    """
    type: str
    character_name: str
    stage: str = "beginning"
    started_tick: int = 0
    chapters: list = field(default_factory=list)

    def advance_stage(self, new_stage: str, chronicle,
                      time_engine, description: str) -> None:
        """Transition to *new_stage* and record the milestone."""
        self.stage = new_stage
        chapter: dict[str, Any] = {
            "tick": time_engine.total_ticks,
            "stage": new_stage,
            "description": description,
        }
        self.chapters.append(chapter)
        chronicle.record(
            tick=time_engine.total_ticks,
            year=time_engine.years + 1,
            event_type=f"arc_{self.type}",
            description=description,
            importance=0.8,
            characters=[self.character_name],
        )
        add_event(description)


class ArcManager:
    """Detects, tracks, and progresses narrative arcs for characters.

    Tick this once per simulation tick alongside other managers:

        manager.tick(characters, time_engine, chronicle)
    """

    def __init__(self) -> None:
        self._arcs: list[Arc] = []
        self._completed: list[Arc] = []

        # Per-character tracking — detects state transitions
        self._prev_roles: dict[str, str] = {}
        self._prev_reputation: dict[str, dict[str, float]] = {}
        self._prev_alive: set[str] = set()

        # Dedup: one active arc per type per character
        self._arcs_per_character: dict[str, list[str]] = {}

        # Rivalry dedup: (char_a, char_b, role) -> Arc
        self._rivalry_pairs: dict[tuple[str, str, str], Arc] = {}

    # ── Public API ────────────────────────────────────────────────────

    def tick(self, characters: list, time_engine, chronicle) -> None:
        """Run arc detection and progression for all characters."""
        current_tick = time_engine.total_ticks

        # Build lookup maps for this tick
        living_names = {c.name for c in characters
                        if getattr(c, "is_alive", True)}
        living: dict[str, Any] = {c.name: c for c in characters
                                  if getattr(c, "is_alive", True)}
        all_chars: dict[str, Any] = {c.name: c for c in characters}

        # ── Phase 1: Detect new arcs ──────────────────────────────────
        for character in characters:
            if not getattr(character, "is_alive", True):
                continue
            self._detect_rags_to_riches(
                character, current_tick, chronicle, time_engine)
            self._detect_redemption(
                character, current_tick, chronicle, time_engine)

        self._detect_rivalry(
            characters, current_tick, chronicle, time_engine)
        self._detect_mentor(
            characters, current_tick, chronicle, time_engine)
        self._detect_tragedy(
            characters, current_tick, chronicle, time_engine,
            living_names)

        # ── Phase 2: Progress existing arcs ───────────────────────────
        self._progress_arcs(time_engine, chronicle, all_chars, living)

        # ── Phase 3: Update tracking state ────────────────────────────
        self._update_tracking(characters, living_names)

    def get_active_arcs(self,
                        character_name: str | None = None) -> list[Arc]:
        """Return active arcs, optionally filtered by character."""
        if character_name:
            return [a for a in self._arcs
                    if a.character_name == character_name]
        return list(self._arcs)

    def get_completed_arcs(self,
                           character_name: str | None = None) -> list[Arc]:
        """Return completed arcs, optionally filtered by character."""
        if character_name:
            return [a for a in self._completed
                    if a.character_name == character_name]
        return list(self._completed)

    # ── Arc Detection — Rags to Riches ────────────────────────────────

    def _detect_rags_to_riches(self, character, current_tick: int,
                               chronicle, time_engine) -> None:
        """Start arc when a character rises to a leadership role."""
        name = character.name
        prev_role = self._prev_roles.get(name)
        current_role = getattr(character, "tribe_role", "member")

        if (prev_role != current_role
                and current_role == config.ARC_RAGS_TO_RICHES_TRIGGER):
            if self._has_active_arc(name, "rags_to_riches"):
                return
            arc = Arc(
                type="rags_to_riches",
                character_name=name,
                stage="beginning",
                started_tick=current_tick,
            )
            self._arcs.append(arc)
            self._add_arc_to_character(name, "rags_to_riches")
            desc = f"{name} rises to become {current_role} of the tribe."
            chronicle.record(
                tick=current_tick,
                year=time_engine.years + 1,
                event_type="arc_rags_to_riches",
                description=desc,
                importance=0.9,
                characters=[name],
            )
            add_event(desc)

    # ── Arc Detection — Redemption ────────────────────────────────────

    def _detect_redemption(self, character, current_tick: int,
                           chronicle, time_engine) -> None:
        """Start a redemption arc when reputation plummets."""
        name = character.name
        reputation: dict[str, float] = getattr(character, "reputation", {})
        prev_rep = self._prev_reputation.get(name, {})

        for target, score in reputation.items():
            prev_score = prev_rep.get(target, 0.0)
            arc_key = f"redemption:{target}"

            # Drop below threshold — begin arc
            if (score <= config.ARC_REDEMPTION_LOW
                    and prev_score > config.ARC_REDEMPTION_LOW):
                if self._has_active_arc(name, arc_key):
                    continue
                arc = Arc(
                    type="redemption",
                    character_name=name,
                    stage="beginning",
                    started_tick=current_tick,
                )
                # Store the target in first chapter as metadata
                arc.chapters.append({
                    "target": target,
                    "stage": "beginning",
                    "tick": current_tick,
                })
                self._arcs.append(arc)
                self._add_arc_to_character(name, arc_key)
                desc = (f"{name}'s reputation toward {target} plummets "
                        f"— a redemption arc begins.")
                chronicle.record(
                    tick=current_tick,
                    year=time_engine.years + 1,
                    event_type="arc_redemption",
                    description=desc,
                    importance=0.85,
                    characters=[name, target],
                )
                add_event(desc)

            # Rise above high threshold — redemption climax
            if (score >= config.ARC_REDEMPTION_HIGH
                    and prev_score < config.ARC_REDEMPTION_HIGH):
                for arc in self._arcs:
                    if (arc.type != "redemption"
                            or arc.character_name != name
                            or not arc.chapters):
                        continue
                    meta = arc.chapters[0]
                    if meta.get("target") != target:
                        continue
                    if arc.stage == "beginning":
                        arc.advance_stage(
                            "climax", chronicle, time_engine,
                            f"{name} makes amends with {target} "
                            f"— reputation soars!")
                    break

    # ── Arc Detection — Rivalry ───────────────────────────────────────

    def _detect_rivalry(self, characters, current_tick: int,
                        chronicle, time_engine) -> None:
        """Start a rivalry arc when two characters want the same role."""
        # Group living characters by tribe
        tribes: dict[str, list] = {}
        for c in characters:
            if not getattr(c, "is_alive", True):
                continue
            tribe = getattr(c, "tribe_name", None)
            if tribe:
                tribes.setdefault(tribe, []).append(c)

        for members in tribes.values():
            # Group candidates by desired role
            role_candidates: dict[str, list] = {}
            for member in members:
                role = getattr(member, "tribe_role", "member")
                role_candidates.setdefault(role, []).append(member)

            for role, candidates in role_candidates.items():
                if len(candidates) < 2:
                    continue
                for i in range(len(candidates)):
                    for j in range(i + 1, len(candidates)):
                        a, b = candidates[i], candidates[j]
                        affection = self._get_affection(a, b)
                        if (affection is not None
                                and affection < config.ARC_RIVALRY_AFFECTION_MAX):
                            self._create_rivalry_arc(
                                a, b, role, current_tick, chronicle, time_engine)

    def _create_rivalry_arc(self, a, b, role: str, current_tick: int,
                            chronicle, time_engine) -> None:
        """Create a rivalry arc for a pair of characters."""
        pair_key = tuple(sorted([a.name, b.name]))
        full_key = (pair_key[0], pair_key[1], role)
        if full_key in self._rivalry_pairs:
            return
        if (self._has_active_arc(a.name, "rivalry")
                or self._has_active_arc(b.name, "rivalry")):
            return

        arc = Arc(
            type="rivalry",
            character_name=f"{a.name} & {b.name}",
            stage="beginning",
            started_tick=current_tick,
        )
        arc.chapters.append({
            "a": a.name, "b": b.name, "role": role,
            "tick": current_tick,
        })
        self._arcs.append(arc)
        self._rivalry_pairs[full_key] = arc
        self._add_arc_to_character(a.name, "rivalry")
        self._add_arc_to_character(b.name, "rivalry")
        desc = (f"Rivalry kindles between {a.name} and {b.name} "
                f"over the role of {role}.")
        chronicle.record(
            tick=current_tick,
            year=time_engine.years + 1,
            event_type="arc_rivalry",
            description=desc,
            importance=0.8,
            characters=[a.name, b.name],
        )
        add_event(desc)

    # ── Arc Detection — Mentor ────────────────────────────────────────

    def _detect_mentor(self, characters, current_tick: int,
                       chronicle, time_engine) -> None:
        """Start a mentor arc when an expert is near a novice."""
        living = [c for c in characters
                  if getattr(c, "is_alive", True)]

        for mentor in living:
            if self._has_active_arc(mentor.name, "mentor"):
                continue

            # Find skills where mentor excels
            mentor_skills = {
                name: skill.level
                for name, skill in mentor.skills.items()
                if skill.level >= config.ARC_MENTOR_SKILL_HIGH
            }
            if not mentor_skills:
                continue

            for mentee in living:
                if mentee.name == mentor.name:
                    continue
                if self._has_active_arc(mentee.name, "mentor"):
                    continue

                # Check proximity (within 5 tiles Manhattan distance)
                dx = abs(mentor.x - mentee.x)
                dy = abs(mentor.y - mentee.y)
                if dx + dy > 5:
                    continue

                # Check for a skill gap
                for skill_name, _ in mentor_skills.items():
                    mentee_skill = mentee.skills.get(skill_name)
                    if (mentee_skill is not None
                            and mentee_skill.level
                            <= config.ARC_MENTOR_SKILL_LOW):
                        self._create_mentor_arc(
                            mentor, mentee, skill_name,
                            current_tick, chronicle, time_engine)
                        break  # one mentor arc per character

    def _create_mentor_arc(self, mentor, mentee, skill_name: str,
                           current_tick: int, chronicle,
                           time_engine) -> None:
        """Create a mentor arc linking mentor and mentee."""
        arc = Arc(
            type="mentor",
            character_name=mentor.name,
            stage="beginning",
            started_tick=current_tick,
        )
        arc.chapters.append({
            "mentor": mentor.name,
            "mentee": mentee.name,
            "skill": skill_name,
            "tick": current_tick,
        })
        self._arcs.append(arc)
        self._add_arc_to_character(mentor.name, "mentor")
        self._add_arc_to_character(mentee.name, "mentor")
        desc = (f"{mentor.name} begins teaching {skill_name} "
                f"to {mentee.name}.")
        chronicle.record(
            tick=current_tick,
            year=time_engine.years + 1,
            event_type="arc_mentor",
            description=desc,
            importance=0.75,
            characters=[mentor.name, mentee.name],
        )
        add_event(desc)

    # ── Arc Detection — Tragedy ───────────────────────────────────────

    def _detect_tragedy(self, characters, current_tick: int,
                        chronicle, time_engine,
                        living_names: set[str]) -> None:
        """Record a tragedy when a beloved character dies."""
        for character in characters:
            name = character.name
            if getattr(character, "is_alive", True):
                continue
            # Only process characters who were alive last tick
            if name not in self._prev_alive:
                continue
            if name in living_names:
                continue  # still alive
            if self._has_active_arc(name, "tragedy"):
                continue

            # Check reputation — was this character beloved?
            reputation: dict[str, float] = getattr(
                character, "reputation", {})
            max_rep = max(reputation.values()) if reputation else 0.0
            if max_rep >= config.ARC_TRAGEDY_REP_MIN:
                arc = Arc(
                    type="tragedy",
                    character_name=name,
                    stage="resolution",
                    started_tick=current_tick,
                )
                arc.chapters.append({
                    "max_reputation": max_rep,
                    "tick": current_tick,
                })
                self._arcs.append(arc)
                self._completed.append(arc)
                self._add_arc_to_character(name, "tragedy")
                desc = f"The tribe mourns {name} — a beloved figure lost."
                chronicle.record(
                    tick=current_tick,
                    year=time_engine.years + 1,
                    event_type="arc_tragedy",
                    description=desc,
                    importance=0.95,
                    characters=[name],
                )
                add_event(desc)

    # ── Arc Progression ───────────────────────────────────────────────

    def _progress_arcs(self, time_engine, chronicle,
                       all_chars: dict, living: dict) -> None:
        """Advance active arcs through their stages each tick."""
        current_tick = time_engine.total_ticks
        to_complete: list[Arc] = []

        for arc in self._arcs:
            ticks_active = current_tick - arc.started_tick
            try:
                stage_index = STAGE_ORDER.index(arc.stage)
            except ValueError:
                continue

            # Already at final stage
            if stage_index >= len(STAGE_ORDER) - 1:
                continue

            # Not enough ticks elapsed for next stage
            ticks_needed = (stage_index + 1) * config.ARC_STAGE_DURATION
            if ticks_active < ticks_needed:
                continue

            next_stage = STAGE_ORDER[stage_index + 1]

            if arc.type == "rags_to_riches":
                self._advance_rags_to_riches(
                    arc, next_stage, chronicle, time_engine,
                    all_chars, living)

            elif arc.type == "redemption":
                self._advance_redemption(
                    arc, next_stage, chronicle, time_engine,
                    all_chars, living)

            elif arc.type == "rivalry":
                self._advance_rivalry(
                    arc, next_stage, chronicle, time_engine,
                    all_chars, living)

            elif arc.type == "mentor":
                self._advance_mentor(
                    arc, next_stage, chronicle, time_engine,
                    all_chars, living)

            elif arc.type == "tragedy":
                # Tragedy is already at resolution; no further progression
                continue

            # Check if arc just reached resolution
            if arc.stage == "resolution":
                to_complete.append(arc)

        # Move completed arcs out of active list
        for arc in to_complete:
            if arc in self._arcs:
                self._arcs.remove(arc)
                self._completed.append(arc)

    def _advance_rags_to_riches(self, arc: Arc, next_stage: str,
                                chronicle, time_engine,
                                all_chars: dict, living: dict) -> None:
        """Progress rags-to-riches: verify the character still holds the role."""
        name = arc.character_name
        character = all_chars.get(name)
        if (character and getattr(character, "is_alive", True)
                and getattr(character, "tribe_role", "member")
                == config.ARC_RAGS_TO_RICHES_TRIGGER):
            arc.advance_stage(
                next_stage, chronicle, time_engine,
                f"{name}'s leadership grows — entering the "
                f"{next_stage} of their rise.")
        else:
            # Lost the role — arc ends early
            arc.advance_stage(
                "resolution", chronicle, time_engine,
                f"{name} is no longer "
                f"{config.ARC_RAGS_TO_RICHES_TRIGGER} "
                f"— their rise comes to an end.")

    def _advance_redemption(self, arc: Arc, next_stage: str,
                            chronicle, time_engine,
                            all_chars: dict, living: dict) -> None:
        """Progress redemption: check if reputation target was redeemed."""
        name = arc.character_name
        # Retrieve the target from the first chapter's metadata
        if arc.chapters and "target" in arc.chapters[0]:
            target = arc.chapters[0]["target"]
        else:
            arc.advance_stage(
                next_stage, chronicle, time_engine,
                f"{name}'s redemption arc continues into {next_stage}.")
            return

        character = all_chars.get(name)
        if (character and getattr(character, "is_alive", True)):
            rep = getattr(character, "reputation", {}).get(target, 0.0)
            if rep >= config.ARC_REDEMPTION_HIGH:
                arc.advance_stage(
                    next_stage, chronicle, time_engine,
                    f"{name} continues to heal their relationship "
                    f"with {target} — entering {next_stage}.")
            else:
                arc.advance_stage(
                    next_stage, chronicle, time_engine,
                    f"{name}'s redemption arc endures — "
                    f"entering {next_stage}.")
        else:
            arc.advance_stage(
                "resolution", chronicle, time_engine,
                f"{name}'s redemption arc ends unresolved.")

    def _advance_rivalry(self, arc: Arc, next_stage: str,
                         chronicle, time_engine,
                         all_chars: dict, living: dict) -> None:
        """Progress rivalry: check if both characters are still alive."""
        meta = arc.chapters[0] if arc.chapters else {}
        a_name = meta.get("a", "")
        b_name = meta.get("b", "")

        a = all_chars.get(a_name)
        b = all_chars.get(b_name)
        if (a and getattr(a, "is_alive", True)
                and b and getattr(b, "is_alive", True)):
            arc.advance_stage(
                next_stage, chronicle, time_engine,
                f"The rivalry between {a_name} and {b_name} "
                f"intensifies — entering {next_stage}.")
        else:
            # One rival died — arc concludes
            arc.advance_stage(
                "resolution", chronicle, time_engine,
                f"The rivalry between {a_name} and {b_name} ends.")

    def _advance_mentor(self, arc: Arc, next_stage: str,
                        chronicle, time_engine,
                        all_chars: dict, living: dict) -> None:
        """Progress mentor: check if both mentor and mentee survive."""
        meta = arc.chapters[0] if arc.chapters else {}
        mentor_name = meta.get("mentor", arc.character_name)
        mentee_name = meta.get("mentee", "")
        skill_name = meta.get("skill", "a skill")

        mentor = all_chars.get(mentor_name)
        mentee = all_chars.get(mentee_name)

        if (mentor and getattr(mentor, "is_alive", True)
                and mentee and getattr(mentee, "is_alive", True)):
            arc.advance_stage(
                next_stage, chronicle, time_engine,
                f"{mentor_name} continues teaching {skill_name} "
                f"to {mentee_name} — entering {next_stage}.")
        else:
            arc.advance_stage(
                "resolution", chronicle, time_engine,
                f"The mentorship between {mentor_name} "
                f"and {mentee_name} concludes.")

    # ── Tracking State ────────────────────────────────────────────────

    def _update_tracking(self, characters,
                         living_names: set[str]) -> None:
        """Snapshot per-character state for delta detection next tick."""
        for character in characters:
            name = character.name
            self._prev_roles[name] = getattr(
                character, "tribe_role", "member")
            self._prev_reputation[name] = dict(
                getattr(character, "reputation", {}))
        self._prev_alive = living_names

    def _has_active_arc(self, character_name: str,
                        arc_type: str) -> bool:
        """Check if *character_name* already has an active *arc_type*."""
        existing = self._arcs_per_character.get(character_name, [])
        return arc_type in existing

    def _add_arc_to_character(self, character_name: str,
                              arc_type: str) -> None:
        """Record that *character_name* has an active *arc_type*."""
        if character_name not in self._arcs_per_character:
            self._arcs_per_character[character_name] = []
        if arc_type not in self._arcs_per_character[character_name]:
            self._arcs_per_character[character_name].append(arc_type)

    @staticmethod
    def _get_affection(char_a, char_b) -> float | None:
        """Return affection from *char_a* toward *char_b*, or ``None``."""
        for rel in getattr(char_a, "relationships", []):
            if rel.character_name == char_b.name:
                return rel.affection
        return None
