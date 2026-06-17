import config


class TimeEngine:
    """Manages accelerated simulation time.

    Each tick advances time by config.SECONDS_PER_TICK (10 sim-seconds).
    Tracks seconds, minutes, hours, day, season, year.
    """

    def __init__(self):
        self.seconds: int = 0
        self.minutes: int = 0
        self.hours: int = 6        # start at dawn
        self.days: int = 0
        self.years: int = 0
        self.total_ticks: int = 0

        # Season tracking: spring=0, summer=1, autumn=2, winter=3
        self.season_names = ["Spring", "Summer", "Autumn", "Winter"]

    def tick(self) -> None:
        """Advance time by config.SECONDS_PER_TICK sim-seconds."""
        self.total_ticks += 1
        self.seconds += config.SECONDS_PER_TICK

        if self.seconds >= 60:
            self.seconds -= 60
            self.minutes += 1
            if self.minutes >= 60:
                self.minutes = 0
                self.hours += 1
                if self.hours >= 24:
                    self.hours = 0
                    self.days += 1
                    if self.days >= 360:
                        self.days = 0
                        self.years += 1

    @property
    def season(self) -> int:
        """Return 0=Spring, 1=Summer, 2=Autumn, 3=Winter."""
        return (self.days // 90) % 4

    @property
    def season_name(self) -> str:
        return self.season_names[self.season]

    @property
    def is_night(self) -> bool:
        """Night between 20:00 and 5:59."""
        return self.hours < 6 or self.hours >= 20

    @property
    def is_winter(self) -> bool:
        return self.season == 3

    def describe(self) -> str:
        """Return human-readable time string."""
        period = "Night" if self.is_night else "Day"
        hour_12 = self.hours % 12
        if hour_12 == 0:
            hour_12 = 12
        ampm = "AM" if self.hours < 12 else "PM"
        return f"Year {self.years + 1}, {self.season_name}, Day {self.days + 1}, {hour_12}:{self.minutes:02d} {ampm} ({period})"
