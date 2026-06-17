"""AI Storyteller — narrative event scheduler for the simulation.

Manages dramatic tension and introduces events (predators, storms, opportunities)
based on the overall state of the civilization. Three modes control event frequency
and severity: Builder (peaceful), Classic (balanced), Chaos (high drama).
"""

import random
from enum import Enum


class StorytellerMode(Enum):
    BUILDER = "builder"
    CLASSIC = "classic"
    CHAOS = "chaos"


# Events by category — each is (event_id, importance, description_template)
EVENTS = {
    "challenge": [
        ("wolf_pack", 0.7, "A pack of wolves has been spotted near the tribe!"),
        ("storm", 0.6, "A violent storm rolls in — winds howl and rain lashes the land."),
        ("drought", 0.75, "Water sources are drying up. The land grows parched."),
        ("earthquake", 0.85, "The ground trembles violently! Terrain shifts."),
    ],
    "opportunity": [
        ("bounty", 0.4, "Berries are in abundance this season — the bushes are heavy with fruit."),
        ("migration_herd", 0.5, "A herd of deer passes through the area — easy hunting!"),
        ("discovery", 0.6, "A character stumbles upon something unusual nearby."),
    ],
    "social": [
        ("stranger", 0.55, "A lone wanderer appears on the horizon — a potential tribe member."),
    ],
    "disaster": [
        ("wildfire", 0.75, "A wildfire spreads through the dry brush near the tribe!"),
        ("flood", 0.7, "Heavy rains cause the river to overflow — flooding spreads!"),
        ("plague", 0.85, "A mysterious illness sweeps through the tribe."),
        ("predator_attack", 0.8, "A wolf has been stalking the tribe — it attacks!"),
    ],
}

# Detailed descriptions for disaster events — used by main.py's _process_storyteller_event
# to implement the actual effects. The storyteller only returns the event_id.
#
# "wildfire":
#   - Spread: fire tiles ignite adjacent grass/tree tiles with a configurable
#     probability (DISASTER_WILDFIRE_SPREAD_CHANCE) per tick per fire tile.
#   - Effect: set a `wildfire_active` flag so the ecology system can check it.
#
# "flood":
#   - Duration: record flood_start_tick; flooding lasts DISASTER_FLOOD_DURATION ticks.
#   - Effect: mark water-adjacent tiles as temporarily flooded.
#
# "plague":
#   - Infection: DISASTER_PLAGUE_CHANCE of tribe members get sick via
#     health_manager.inflict_sickness().
#   - Duration: track a `plague_active` flag for DISASTER_PLAGUE_DURATION ticks.
#
# "predator_attack":
#   - Hunting: spawned wolves actively hunt the nearest character within
#     DISASTER_PREDATOR_ATTACK_RANGE tiles.


class Storyteller:
    """Manages dramatic tension and schedules narrative events.

    Tension rises when characters struggle and falls when they thrive.
    When tension crosses thresholds, events are introduced to create
    challenge (high tension) or opportunity (low tension).
    """

    def __init__(self, mode: StorytellerMode = StorytellerMode.CLASSIC):
        self.mode = mode
        self.dramatic_tension = 0.5
        self.ticks_since_last_event = 0
        self.event_history: list[dict] = []

    def _get_disaster_event_ids(self) -> list[str]:
        """Return the list of disaster event IDs so main.py can check them."""
        return [eid for eid, _, _ in EVENTS.get("disaster", [])]

    def get_event_category(self, event_id: str) -> str | None:
        """Return the category ('challenge', 'opportunity', 'social', 'disaster')
        for a given event_id, or None if not found."""
        for category, events in EVENTS.items():
            for eid, _, _ in events:
                if eid == event_id:
                    return category
        return None

    def tick(self, characters: list, time_engine, world_map) -> str | None:
        """Called each simulation tick. May return an event string to execute.

        Adjusts dramatic tension based on character well-being and elapsed
        time since the last event. When tension crosses mode-specific
        thresholds, generates and returns an event ID string.
        Returns None if no event is triggered this tick.
        """
        from config import (STORYTELLER_TENSION_HIGH, STORYTELLER_TENSION_LOW,
                           STORYTELLER_TENSION_RATE, STORYTELLER_EVENT_COOLDOWN_MIN,
                           STORYTELLER_EVENT_COOLDOWN_MAX)
        self.ticks_since_last_event += 1

        if not characters:
            return None

        # Adjust tension based on character well-being
        living = [c for c in characters if c.is_alive]
        if not living:
            return None

        avg_hunger = sum(c.hunger for c in living) / len(living)
        avg_energy = sum(c.energy for c in living) / len(living)
        avg_social = sum(c.social for c in living) / len(living)
        avg_wellbeing = (avg_hunger + avg_energy + avg_social) / 3

        # Tension moves toward inverse of well-being
        # Thriving (wellbeing high) → tension decreases
        # Struggling (wellbeing low) → tension increases
        target_tension = 1.0 - (avg_wellbeing / 100.0)
        target_tension = max(0.0, min(1.0, target_tension))

        # Smooth approach toward target
        if target_tension > self.dramatic_tension:
            self.dramatic_tension += STORYTELLER_TENSION_RATE
        else:
            self.dramatic_tension -= STORYTELLER_TENSION_RATE
        self.dramatic_tension = max(0.0, min(1.0, self.dramatic_tension))

        # Long time without events → tension slowly rises (boredom factor)
        boredom = min(0.3, self.ticks_since_last_event * 0.0005)
        self.dramatic_tension = min(1.0, self.dramatic_tension + boredom)

        # Check if we should fire an event based on mode
        cooldown_min = STORYTELLER_EVENT_COOLDOWN_MIN
        cooldown_max = STORYTELLER_EVENT_COOLDOWN_MAX

        # Mode-specific thresholds
        if self.mode == StorytellerMode.BUILDER:
            high_threshold = STORYTELLER_TENSION_HIGH + 0.1  # harder to trigger challenges
            low_threshold = STORYTELLER_TENSION_LOW + 0.1    # easier to get opportunities
            cooldown_min += 40  # fewer events
            cooldown_max += 80
        elif self.mode == StorytellerMode.CHAOS:
            high_threshold = STORYTELLER_TENSION_HIGH - 0.15  # easier challenges
            low_threshold = STORYTELLER_TENSION_LOW - 0.05
            cooldown_min -= 20  # more events
            cooldown_max -= 40
        else:
            high_threshold = STORYTELLER_TENSION_HIGH
            low_threshold = STORYTELLER_TENSION_LOW

        # Must respect cooldown
        if self.ticks_since_last_event < cooldown_min:
            return None

        # Check tension thresholds
        event_type = None
        if self.dramatic_tension >= high_threshold and self.ticks_since_last_event >= cooldown_min:
            event_type = "challenge"
        elif self.dramatic_tension <= low_threshold and self.ticks_since_last_event >= cooldown_max:
            event_type = "opportunity"
        else:
            # Random chance to fire when within range
            roll = random.random()
            if self.dramatic_tension >= high_threshold - 0.05:
                if roll < 0.05:  # 5% chance per tick near threshold
                    event_type = "challenge"
            elif self.dramatic_tension <= low_threshold + 0.05:
                if roll < 0.03:
                    event_type = "opportunity"

        if event_type is None:
            return None

        # Select an event from the appropriate category
        available = list(EVENTS.get(event_type, []))
        if not available:
            return None

        # Social events (stranger) can fire in either category
        if event_type == "opportunity" and random.random() < 0.2:
            available = EVENTS.get("social", [])

        # 25% chance that a challenge event is replaced by a disaster event
        if event_type == "challenge" and random.random() < 0.25:
            disaster_events = EVENTS.get("disaster", [])
            if disaster_events:
                available = disaster_events

        event_id, importance, description = random.choice(available)

        # Record the event
        self.event_history.append({
            "tick": time_engine.total_ticks,
            "tension": self.dramatic_tension,
            "event_id": event_id,
            "description": description,
        })
        self.ticks_since_last_event = 0

        # Tension resets after an event fires
        self.dramatic_tension *= 0.5

        return event_id
