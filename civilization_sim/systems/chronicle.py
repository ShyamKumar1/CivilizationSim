"""Chronicle system — civilization history recorder.

Records major events (births, deaths, discoveries, disasters) in a
persistent markdown file. Only events exceeding the importance threshold
are recorded — routine gathering and socializing are excluded.
"""


class Chronicle:
    """Records and persists civilization history as a markdown chronicle.

    Major events (importance >= 0.7) are appended to an in-memory list
    and periodically saved to a markdown file for post-simulation reading.
    """

    def __init__(self, filepath: str = "chronicle.md"):
        from config import CHRONICLE_FILEPATH
        self.entries: list[dict] = []
        self.filepath = filepath if filepath else CHRONICLE_FILEPATH

    def record(self, tick: int, year: int, event_type: str,
               description: str, importance: float,
               characters: list[str]) -> None:
        """Record a major event in the civilization's history.

        Only events with importance >= CHRONICLE_MIN_IMPORTANCE are retained.
        Each entry stores the tick, year, type, description, and involved
        character names for later retrieval and display.
        """
        from config import CHRONICLE_MIN_IMPORTANCE
        if importance < CHRONICLE_MIN_IMPORTANCE:
            return
        self.entries.append({
            "tick": tick,
            "year": year,
            "event_type": event_type,
            "description": description,
            "importance": importance,
            "characters": characters,
        })

    def generate_history(self) -> str:
        """Generate a readable markdown history from all entries.

        Groups entries by year and formats them chronologically with
        importance markers (★ for >= 0.9, ◆ for >= 0.8, ● for >= 0.7).
        """
        if not self.entries:
            return "# Civilization Chronicle\n\n*No significant events recorded yet.*\n"

        lines = ["# Civilization Chronicle", ""]
        current_year = None

        sorted_entries = sorted(self.entries, key=lambda e: (e["year"], e["tick"]))

        for entry in sorted_entries:
            year = entry["year"]
            if year != current_year:
                current_year = year
                lines.append(f"## Year {year}")
                lines.append("")

            # Importance marker
            imp = entry["importance"]
            if imp >= 0.9:
                marker = "★"
            elif imp >= 0.8:
                marker = "◆"
            else:
                marker = "●"

            chars = ", ".join(entry["characters"])
            lines.append(
                f"- {marker} **{entry['event_type'].title()}**: "
                f"{entry['description']} "
                f"({chars})"
            )

        lines.append("")
        return "\n".join(lines)

    def get_chapter(self, year: int) -> str:
        """Get the formatted events for a specific year."""
        year_entries = [e for e in self.entries if e["year"] == year]
        if not year_entries:
            return f"No events recorded for year {year}."
        lines = [f"## Year {year}"]
        for e in sorted(year_entries, key=lambda x: x["importance"], reverse=True):
            lines.append(f"- {e['event_type'].title()}: {e['description']}")
        return "\n".join(lines)

    def save(self) -> None:
        """Write the chronicle to disk as a markdown file."""
        history = self.generate_history()
        with open(self.filepath, "w") as f:
            f.write(history)

    def recent_entries(self, n: int = 5) -> list[dict]:
        """Return the n most recent entries for HUD display."""
        return sorted(self.entries, key=lambda e: (e["year"], e["tick"]), reverse=True)[:n]
