"""
Health system — wound healing, sickness progression, treatment, and wound-based mortality.

Config constants needed in config.py:

    HEALTH_WOUND_MINOR              = 50
    HEALTH_WOUND_MODERATE           = 200
    HEALTH_WOUND_SEVERE             = 500
    HEALTH_MODERATE_ENERGY_PENALTY  = 0.20   # 20% max-energy reduction
    HEALTH_SEVERE_ENERGY_PENALTY    = 0.40   # 40% max-energy reduction
    HEALTH_TREATMENT_REDUCTION      = 0.50   # 50% wound-time reduction on treat
    HEALTH_TREATMENT_SKILL_MIN      = 2.0    # minimum medicine level to treat
    HEALTH_SICK_DURATION            = 200    # default sickness length in ticks
    HEALTH_SICK_NEED_MULT           = 3.0    # need-decay multiplier while sick
    HEALTH_DEATH_RISK_THRESHOLD     = 500    # severe wound age (ticks) before
                                             #   mortality check starts
"""

import random

import config
from entities.character import Character

try:
    from renderer.hud import add_event
except ImportError:
    def add_event(message: str) -> None:
        pass


# Convenience aliases (all values come from config — no hardcoded numbers)
MINOR: int = config.HEALTH_WOUND_MINOR
MODERATE: int = config.HEALTH_WOUND_MODERATE
SEVERE: int = config.HEALTH_WOUND_SEVERE


class HealthManager:
    """Manages wound healing, sickness progression, treatment, and wound-based mortality.

    Tick this once per simulation tick to process all living characters.
    """

    def __init__(self) -> None:
        pass

    # ── Tick ──────────────────────────────────────────────────────────

    def tick(self, characters: list[Character], time_engine) -> None:
        """Process health for all living characters each tick."""
        current_tick: int = time_engine.total_ticks
        for char in characters:
            if not char.is_alive:
                continue
            self._heal_wounds(char, current_tick)
            self._progress_sickness(char)

    # ── Wound Healing ─────────────────────────────────────────────────

    def _heal_wounds(self, char: Character, current_tick: int) -> None:
        """Decrement wound timers; remove healed wounds; check for fatal wounds.

        Heal rate is doubled when the character is resting or sleeping.
        Severe wounds that have been active beyond the death-risk threshold
        have a 5 % per-tick chance to kill the character.
        """
        healed: list[dict] = []

        for wound in char.wounds:
            # --- Heal rate ---
            if char.current_action in ("sleep", "rest"):
                wound["ticks_remaining"] -= 2
            else:
                wound["ticks_remaining"] -= 1

            # --- Death risk from severe wounds ---
            if wound["severity"] == "severe":
                inflicted_tick = wound.get("inflicted_tick")
                if inflicted_tick is not None:
                    ticks_active = current_tick - inflicted_tick
                    if ticks_active > config.HEALTH_DEATH_RISK_THRESHOLD:
                        if random.random() < 0.05:
                            char.is_alive = False
                            add_event(
                                f"{char.name} succumbs to a severe "
                                f"{wound['type']} wound."
                            )
                            return  # character is dead; stop processing

            # --- Wound fully healed ---
            if wound["ticks_remaining"] <= 0:
                healed.append(wound)
                add_event(f"{char.name}'s {wound['type']} wound has healed.")

        for wound in healed:
            char.wounds.remove(wound)

    # ── Sickness Progression ──────────────────────────────────────────

    def _progress_sickness(self, char: Character) -> None:
        """Decrement sickness timer; recover when it expires."""
        if not char.is_sick:
            return
        char.sick_ticks -= 1
        if char.sick_ticks <= 0:
            char.is_sick = False
            char.sick_ticks = 0
            add_event(f"{char.name} has recovered from sickness.")

    # ── Public Helpers (called from main.py execute_action) ───────────

    def inflict_wound(self, char: Character, wound_type: str,
                      severity: str, cause: str,
                      current_tick: int = 0) -> None:
        """Add a wound to a character with duration based on severity.

        Args:
            char: Target character.
            wound_type: e.g. ``"laceration"``, ``"bite"``, ``"burn"``.
            severity: ``"minor"``, ``"moderate"``, or ``"severe"``.
            cause: Description of what caused the wound.
            current_tick: Simulation tick when wound was inflicted
                (required for death-risk tracking). Pass 0 (default) to
                disable mortality checks for this wound.
        """
        # --- Duration from severity ---
        severity_map: dict[str, int] = {
            "minor": config.HEALTH_WOUND_MINOR,
            "moderate": config.HEALTH_WOUND_MODERATE,
            "severe": config.HEALTH_WOUND_SEVERE,
        }
        ticks: int = severity_map.get(severity, config.HEALTH_WOUND_MINOR)

        # --- Build wound record ---
        wound: dict = {
            "type": wound_type,
            "severity": severity,
            "ticks_remaining": ticks,
            "cause": cause,
        }
        if current_tick > 0:
            wound["inflicted_tick"] = current_tick

        char.wounds.append(wound)
        add_event(
            f"{char.name} suffers a {severity} {wound_type} from {cause}."
        )

        # --- Energy penalty ---
        if severity == "moderate":
            char._wound_energy_penalty = config.HEALTH_MODERATE_ENERGY_PENALTY
        elif severity == "severe":
            char._wound_energy_penalty = config.HEALTH_SEVERE_ENERGY_PENALTY
        # Minor wounds do not alter the energy penalty.

    def inflict_sickness(self, char: Character, cause: str,
                         duration: int | None = None) -> None:
        """Make a character sick.

        Args:
            char: Target character.
            cause: Description of the sickness source.
            duration: How many ticks the sickness lasts.
                Defaults to ``HEALTH_SICK_DURATION`` from config.
        """
        if duration is None:
            duration = config.HEALTH_SICK_DURATION
        char.is_sick = True
        char.sick_ticks = duration
        add_event(f"{char.name} falls sick from {cause}.")

    def treat_wound(self, treater: Character, patient: Character) -> bool:
        """Treat a patient's wounds.

        Requires the treater to have a ``medicine`` skill level at or above
        ``HEALTH_TREATMENT_SKILL_MIN``.  When successful, the remaining
        duration of every wound on the patient is reduced by
        ``HEALTH_TREATMENT_REDUCTION`` (50 % by default).

        Returns:
            ``True`` if treatment was applied, ``False`` if the treater's
            medicine skill is too low.
        """
        med_skill = treater.skills.get("medicine")
        if med_skill is None or med_skill.level < config.HEALTH_TREATMENT_SKILL_MIN:
            return False

        reduction: float = config.HEALTH_TREATMENT_REDUCTION
        for wound in patient.wounds:
            remaining: int = wound["ticks_remaining"]
            wound["ticks_remaining"] = int(remaining * (1.0 - reduction))

        add_event(f"{treater.name} treats {patient.name}'s wounds.")
        return True

    @staticmethod
    def is_injured(char: Character) -> bool:
        """Return ``True`` if *char* has any active wounds."""
        return len(char.wounds) > 0
