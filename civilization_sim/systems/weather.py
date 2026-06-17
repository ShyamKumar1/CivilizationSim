"""Weather system — cycles weather states and applies environmental effects.

Config constants required (add to config.py):
    WEATHER_TRANSITION_MIN=300
    WEATHER_TRANSITION_MAX=800
    WEATHER_RAIN_THIRST_BOOST=1.0
    WEATHER_STORM_WARMTH_MULT=3.0
    WEATHER_SNOW_WARMTH_MULT=2.0
    WEATHER_SNOW_MOVEMENT_MULT=0.5
    WEATHER_FOG_VISIBILITY_MULT=0.5
    WEATHER_SPRING_GROWTH_MULT=2.0
    WEATHER_SUMMER_THIRST_MULT=1.5
"""

import random
from enum import Enum

import config

try:
    from renderer.hud import add_event
except ImportError:
    def add_event(message: str) -> None:
        pass


class WeatherState(Enum):
    CLEAR = "clear"
    CLOUDY = "cloudy"
    RAIN = "rain"
    STORM = "storm"
    SNOW = "snow"
    FOG = "fog"


class WeatherManager:
    """Cycles weather states and applies tick-by-tick environmental effects.

    Owns weather state transitions and per-character effect application.
    Seasonal modifiers (growth rate, migration, berry availability) are
    set as instance attributes that other systems query.
    """

    def __init__(self):
        self.current_state = WeatherState.CLEAR
        self._state_ticks = 0
        self._transition_timer = random.randint(
            config.WEATHER_TRANSITION_MIN,
            config.WEATHER_TRANSITION_MAX,
        )
        self._growth_mult = 1.0
        self._migration_boost = False
        self._winter_berries = False

    def tick(self, characters: list, time_engine) -> None:
        """Apply weather effects each simulation tick.

        Checks for weather state transitions, applies seasonal modifiers,
        and adjusts per-character need decay multipliers based on current
        weather and season.
        """
        self._state_ticks += 1

        if self._state_ticks >= self._transition_timer:
            self._transition_state(time_engine.is_winter)
            self._state_ticks = 0
            self._transition_timer = random.randint(
                config.WEATHER_TRANSITION_MIN,
                config.WEATHER_TRANSITION_MAX,
            )

        self._growth_mult = 1.0
        self._migration_boost = False
        self._winter_berries = False

        season = time_engine.season
        if season == 0:
            self._growth_mult = config.WEATHER_SPRING_GROWTH_MULT
        elif season == 2:
            self._migration_boost = True
        elif season == 3:
            self._winter_berries = True

        for character in characters:
            if not character.is_alive:
                continue

            character._weather_warmth_mult = 1.0
            character._weather_movement_mult = 1.0
            character._weather_visibility_mult = 1.0
            character._weather_thirst_mult = 1.0

            if season == 1:
                character._weather_thirst_mult = config.WEATHER_SUMMER_THIRST_MULT

            state = self.current_state

            if state == WeatherState.RAIN:
                if not getattr(character, "in_cave", False):
                    character.thirst = min(
                        config.MAX_THIRST,
                        character.thirst + config.WEATHER_RAIN_THIRST_BOOST,
                    )

            elif state == WeatherState.STORM:
                character._weather_warmth_mult = config.WEATHER_STORM_WARMTH_MULT

            elif state == WeatherState.SNOW:
                character._weather_movement_mult = config.WEATHER_SNOW_MOVEMENT_MULT
                character._weather_warmth_mult = config.WEATHER_SNOW_WARMTH_MULT

            elif state == WeatherState.FOG:
                character._weather_visibility_mult = config.WEATHER_FOG_VISIBILITY_MULT

    def _transition_state(self, is_winter: bool) -> None:
        """Weighted random transition to next weather state.

        Filters winter-only transitions (SNOW) when is_winter is False.
        Fires an add_event call to announce the new weather to the HUD log.
        """
        transitions = {
            WeatherState.CLEAR: [
                (WeatherState.CLOUDY, 40),
                (WeatherState.RAIN, 20),
                (WeatherState.FOG, 15),
                (WeatherState.CLEAR, 25),
            ],
            WeatherState.CLOUDY: [
                (WeatherState.RAIN, 40),
                (WeatherState.CLEAR, 30),
                (WeatherState.STORM, 15),
                (WeatherState.FOG, 15),
            ],
            WeatherState.RAIN: [
                (WeatherState.STORM, 20),
                (WeatherState.CLOUDY, 40),
                (WeatherState.CLEAR, 30),
                (WeatherState.FOG, 10),
            ],
            WeatherState.STORM: [
                (WeatherState.RAIN, 40),
                (WeatherState.CLOUDY, 30),
                (WeatherState.CLEAR, 20),
                (WeatherState.SNOW, 10),
            ],
            WeatherState.SNOW: [
                (WeatherState.CLOUDY, 50),
                (WeatherState.CLEAR, 30),
                (WeatherState.FOG, 20),
            ],
            WeatherState.FOG: [
                (WeatherState.CLEAR, 40),
                (WeatherState.CLOUDY, 30),
                (WeatherState.RAIN, 20),
                (WeatherState.SNOW, 10),
            ],
        }

        current = self.current_state
        candidates = list(transitions.get(current, transitions[WeatherState.CLEAR]))

        if not is_winter:
            candidates = [(s, w) for s, w in candidates if s != WeatherState.SNOW]

        total_weight = sum(w for _, w in candidates)
        roll = random.uniform(0, total_weight)
        cumulative = 0
        for state, weight in candidates:
            cumulative += weight
            if roll <= cumulative:
                self.current_state = state
                break

        event_messages = {
            WeatherState.RAIN: "Rain begins to fall.",
            WeatherState.STORM: "A storm is coming — seek shelter!",
            WeatherState.SNOW: "Snow blankets the ground.",
            WeatherState.FOG: "Fog rolls in, reducing visibility.",
            WeatherState.CLEAR: "The sky clears.",
        }
        msg = event_messages.get(self.current_state)
        if msg:
            add_event(msg)
