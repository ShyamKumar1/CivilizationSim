"""Personality trait system using the OCEAN (Big Five) model.

Each character has a unique personality that influences their decision-making.
The fallback survival AI and LLM system prompt both reference personality keywords
to produce trait-consistent behavior.
"""

from dataclasses import dataclass
import random


@dataclass
class PersonalityTraits:
    """Big Five personality traits, each 0.0 (low) to 1.0 (high).

    These traits influence character behavior across all systems:
    - openness: curiosity, creativity, exploration drive
    - conscientiousness: diligence, planning, organization, stockpiling
    - extraversion: social drive, talkativeness, relationship initiation
    - agreeableness: cooperation, trust, helpfulness, sharing
    - neuroticism: anxiety, fear response, stress sensitivity, hoarding
    """
    openness: float = 0.5
    conscientiousness: float = 0.5
    extraversion: float = 0.5
    agreeableness: float = 0.5
    neuroticism: float = 0.5

    @staticmethod
    def random() -> 'PersonalityTraits':
        """Generate random traits using Gaussian distribution centered at 0.5.

        Uses sigma=0.15 so ~68% of traits fall in [0.35, 0.65], giving
        meaningful variation without extreme personalities being common.
        """
        def gauss():
            return max(0.0, min(1.0, random.gauss(0.5, 0.15)))
        return PersonalityTraits(
            openness=gauss(),
            conscientiousness=gauss(),
            extraversion=gauss(),
            agreeableness=gauss(),
            neuroticism=gauss(),
        )

    def to_dict(self) -> dict:
        """Serialize traits to a plain dictionary."""
        return {
            "openness": self.openness,
            "conscientiousness": self.conscientiousness,
            "extraversion": self.extraversion,
            "agreeableness": self.agreeableness,
            "neuroticism": self.neuroticism,
        }

    def describe(self) -> str:
        """Return a natural-language description of the personality.

        Each trait maps to a human-readable adjective. Trait keywords
        like 'extraverted' and 'anxious' are used by the fallback survival
        AI to detect personality-driven behavior thresholds.
        """
        adjectives = []

        # Openness
        if self.openness >= 0.7:
            adjectives.append("curious")
        elif self.openness <= 0.3:
            adjectives.append("cautious")
        else:
            adjectives.append("observant")

        # Conscientiousness
        if self.conscientiousness >= 0.7:
            adjectives.append("diligent")
        elif self.conscientiousness <= 0.3:
            adjectives.append("easygoing")
        else:
            adjectives.append("steady")

        # Extraversion — uses 'extraverted' keyword for fallback AI parsing
        if self.extraversion >= 0.65:
            adjectives.append("extraverted")
        elif self.extraversion <= 0.35:
            adjectives.append("reserved")
        else:
            adjectives.append("balanced")

        # Agreeableness
        if self.agreeableness >= 0.7:
            adjectives.append("cooperative")
        elif self.agreeableness <= 0.3:
            adjectives.append("assertive")
        else:
            adjectives.append("pragmatic")

        # Neuroticism — uses 'anxious' keyword for fallback AI parsing
        if self.neuroticism >= 0.65:
            adjectives.append("anxious")
        elif self.neuroticism <= 0.35:
            adjectives.append("calm")
        else:
            adjectives.append("steady")

        return ", ".join(adjectives)
