"""StatsManager — collects yearly simulation metrics for visualization and analysis.

Required config values (add to config.py):
    STATS_MAX_YEARS = 50             # max data points retained per time-series
    STATS_COLLECTION_AGE_MIN = 9     # min age for skill metric tracking
"""

import config


class StatsManager:
    """Tracks population, resources, skills, health, mood, and tech over time.

    Collects one snapshot per simulation year. Retains at most
    ``STATS_MAX_YEARS`` data points per time-series.
    """

    def __init__(self):
        # Time-series arrays (one entry per collected year)
        self.population: list[int] = []
        self.resources: list[dict] = []
        self.skills: list[dict] = []
        self.health: list[dict] = []
        self.mood_history: list[float] = []
        self.known_recipes_count: list[int] = []
        self.years: list[int] = []

        self._last_collection_year: int = -1

    # ── tick interface (matches TribeManager/EconomyManager pattern) ──

    def tick(self, characters: list, time_engine) -> None:
        """Collect a yearly metrics snapshot if the year has advanced."""
        if time_engine.years != self._last_collection_year:
            self._collect_snapshot(characters, time_engine)

    # ── snapshot collection ──────────────────────────────────────────

    def _collect_snapshot(self, characters: list, time_engine) -> None:
        """Gather current metrics and append to all time-series arrays."""
        living = [c for c in characters if c.is_alive]

        # Population
        self.population.append(len(living))
        self.years.append(time_engine.years)

        # Resources — aggregate inventory item quantities across all characters
        resource_counts: dict[str, int] = {}
        for c in living:
            for entry in c.inventory:
                item_id = entry["item_id"]
                qty = entry["quantity"]
                resource_counts[item_id] = resource_counts.get(item_id, 0) + qty
        self.resources.append(resource_counts)

        # Skills — average level per skill across living characters >= age min
        min_age = config.STATS_COLLECTION_AGE_MIN
        skill_candidates = [c for c in living if c.age_years >= min_age]
        skill_averages: dict[str, float] = {}
        if skill_candidates:
            for skill_name in skill_candidates[0].skills:
                total = sum(c.skills[skill_name].level for c in skill_candidates)
                skill_averages[skill_name] = total / len(skill_candidates)
        self.skills.append(skill_averages)

        # Health — healthy (no wounds, not sick), wounded, sick
        healthy = 0
        wounded = 0
        sick = 0
        for c in living:
            has_wounds = len(getattr(c, "wounds", [])) > 0
            is_sick = getattr(c, "is_sick", False)
            if not has_wounds and not is_sick:
                healthy += 1
            if has_wounds:
                wounded += 1
            if is_sick:
                sick += 1
        self.health.append({
            "healthy": healthy,
            "wounded": wounded,
            "sick": sick,
        })

        # Mood — map mood string to numeric and average across population
        mood_map = {
            "happy": 1.0,
            "content": 0.8,
            "neutral": 0.5,
            "anxious": 0.3,
            "stressed": 0.3,
            "sad": 0.1,
            "depressed": 0.1,
            "angry": 0.0,
        }
        if living:
            avg_mood = sum(mood_map.get(c.mood, 0.5) for c in living) / len(living)
        else:
            avg_mood = 0.0
        self.mood_history.append(avg_mood)

        # Known recipes — lazy import of RECIPE_REGISTRY from crafting module
        try:
            from systems.crafting import RECIPE_REGISTRY  # noqa: PLC0415
            self.known_recipes_count.append(len(RECIPE_REGISTRY))
        except ImportError:
            self.known_recipes_count.append(0)

        # Trim arrays to STATS_MAX_YEARS
        max_len = config.STATS_MAX_YEARS
        if len(self.years) > max_len:
            self.population = self.population[-max_len:]
            self.resources = self.resources[-max_len:]
            self.skills = self.skills[-max_len:]
            self.health = self.health[-max_len:]
            self.mood_history = self.mood_history[-max_len:]
            self.known_recipes_count = self.known_recipes_count[-max_len:]
            self.years = self.years[-max_len:]

        self._last_collection_year = time_engine.years

    # ── data access ──────────────────────────────────────────────────

    def get_population_data(self) -> tuple[list[int], list[int]]:
        """Return (years, population_counts)."""
        return (self.years, self.population)

    def get_resource_data(self) -> list[dict]:
        """Return list of per-year resource-quantity dicts."""
        return self.resources

    def get_skill_data(self) -> list[dict]:
        """Return list of per-year skill-average dicts."""
        return self.skills

    def get_health_data(self) -> list[dict]:
        """Return list of per-year {healthy, wounded, sick} counts."""
        return self.health

    def get_mood_data(self) -> tuple[list[int], list[float]]:
        """Return (years, average_mood_per_year)."""
        return (self.years, self.mood_history)

    def get_recipe_data(self) -> tuple[list[int], list[int]]:
        """Return (years, recipe_count_per_year)."""
        return (self.years, self.known_recipes_count)
