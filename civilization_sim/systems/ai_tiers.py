"""
AI Tier system — manages character AI tier assignment, promotion, and think interval control.

Config constants needed in config.py:

    TIER1_THINK_INTERVAL         = 30     # Tier 1: think every 30 ticks
    TIER2_THINK_INTERVAL         = 120    # Tier 2: think every 120 ticks
    TIER2_LLM_INTERVAL           = 4      # Tier 2: call LLM every Nth think cycle
    TIER1_MAX_BIRTHS             = 5      # first N births start as Tier 1
    TIER_PROMOTION_RECIPE_COUNT  = 5      # recipes needed for Tier 2 -> 1 promotion
    TIER_PROMOTION_ELDER_AGE     = 40     # age needed for Tier 2 -> 1 promotion
"""

import config
from entities.character import Character


class AITierManager:
    """Manages character AI tier assignment, promotion, and think interval control.

    Tier 1: full LLM decision-making (expensive).  Think every ~30 ticks.
    Tier 2: limited AI (fallback/rule-based).  Think every ~120 ticks,
            LLM call only every Nth think cycle.

    Tick this once per simulation tick to process all living characters.
    """

    def __init__(self) -> None:
        self._tier1_count: int = 0   # how many Tier 1 characters exist
        self._birth_counter: int = 0  # total births processed for tier assignment

    # ── Tick ──────────────────────────────────────────────────────────

    def tick(self, characters: list[Character], time_engine) -> None:
        """Check tier promotions for all alive characters each tick."""
        for char in characters:
            if not char.is_alive:
                continue
            self._check_promotion(char)

    # ── Tier Assignment ───────────────────────────────────────────────

    def assign_initial_tier(self, character: Character,
                            is_starting: bool = False) -> None:
        """Set the initial AI tier for a new character.

        Args:
            character: The character to assign a tier to.
            is_starting: True for characters spawned at game start.
        """
        if is_starting:
            character.ai_tier = 1
            self._tier1_count += 1
        elif self._birth_counter <= config.TIER1_MAX_BIRTHS:
            # First N births are Tier 1 to seed the population with
            # interesting, fully-simulated characters
            character.ai_tier = 1
            self._tier1_count += 1
        else:
            # All subsequent births and storyteller strangers are Tier 2
            character.ai_tier = 2

    def register_birth(self, character: Character) -> None:
        """Register a newborn character, assign its initial tier.

        Increments the birth counter so later births receive Tier 2.
        """
        self._birth_counter += 1
        self.assign_initial_tier(character, is_starting=False)

    # ── Promotion ─────────────────────────────────────────────────────

    def _check_promotion(self, character: Character) -> None:
        """Promote Tier 2 -> Tier 1 if any eligibility criterion is met.

        Once a character reaches Tier 1 they never demote.
        """
        if character.ai_tier == 1:
            return

        if character.tribe_role in ("chief", "shaman"):
            self._promote(character)
        elif len(character.known_recipes) >= config.TIER_PROMOTION_RECIPE_COUNT:
            self._promote(character)
        elif character.age_years >= config.TIER_PROMOTION_ELDER_AGE:
            self._promote(character)
        elif self._has_survived_disaster(character):
            self._promote(character)

    def _promote(self, character: Character) -> None:
        """Elevate a character from Tier 2 to Tier 1."""
        character.ai_tier = 1
        self._tier1_count += 1

    @staticmethod
    def _has_survived_disaster(character: Character) -> bool:
        """Check whether the character has memories tagged ``"danger"``
        or ``"disaster"``, indicating survival of a significant threat."""
        memories = character.memory_stream.retrieve(
            query_tags=["danger", "disaster"], limit=1
        )
        return len(memories) > 0

    # ── Think Interval Control ────────────────────────────────────────

    @staticmethod
    def get_think_interval(character: Character) -> int:
        """Return the think interval (in ticks) for the character's tier.

        Tier 1 thinks frequently for responsive LLM-driven behaviour.
        Tier 2 thinks less often to save compute.
        """
        if character.ai_tier == 1:
            return config.TIER1_THINK_INTERVAL
        return config.TIER2_THINK_INTERVAL

    @staticmethod
    def should_skip_llm(character: Character) -> bool:
        """Return True when the character should use fallback AI instead
        of an LLM call this think cycle.

        Tier 1 characters always get LLM attention.
        Tier 2 characters only call the LLM every ``TIER2_LLM_INTERVAL``-th
        think cycle; the remaining cycles use the cheaper fallback policy.
        """
        if character.ai_tier == 1:
            return False
        # Tier 2: skip LLM on most cycles, only call every Nth cycle
        return character._think_counter % config.TIER2_LLM_INTERVAL != 0
