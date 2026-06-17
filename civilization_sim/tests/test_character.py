"""Tests for character state summary (BUG 3 fix)."""

import sys
from unittest.mock import MagicMock

# Mock pygame before any module imports it
sys.modules["pygame"] = MagicMock()

from entities.character import Character  # noqa: E402


def _make_char(name="Test", hunger=100.0, thirst=100.0,
               energy=100.0, warmth=100.0, social=100.0):
    """Helper to create a character with specific need values."""
    char = Character(name=name, sex="male", x=10, y=10, age_years=25)
    char.hunger = hunger
    char.thirst = thirst
    char.energy = energy
    char.warmth = warmth
    char.social = social
    return char


class TestStateSummary:
    """get_state_summary() must include all need values, not only low ones."""

    FULL_NEEDS_PATTERN = (
        r"Hunger:\d+ Thirst:\d+ Energy:\d+ Warmth:\d+ Social:\d+"
    )
    NEED_LABELS = ["Hunger", "Thirst", "Energy", "Warmth", "Social"]

    def test_full_needs_line_present_when_all_high(self):
        """When all needs are 100, the full needs line must appear."""
        char = _make_char()
        summary = char.get_state_summary()

        lines = summary.split("\n")
        first_line = lines[0]

        for label in self.NEED_LABELS:
            assert label in first_line, (
                f"Expected '{label}' in first line of summary: {first_line!r}"
            )
        # All values should be 100
        assert "Hunger:100" in first_line
        assert "Thirst:100" in first_line
        assert "Energy:100" in first_line
        assert "Warmth:100" in first_line
        assert "Social:100" in first_line

    def test_full_needs_line_shows_exact_values(self):
        """Exact values are preserved in the needs line."""
        char = _make_char(hunger=73.2, thirst=45.8, energy=12.0,
                          warmth=88.5, social=99.9)
        summary = char.get_state_summary()
        first_line = summary.split("\n")[0]

        assert "Hunger:73" in first_line
        assert "Thirst:46" in first_line  # rounded
        assert "Energy:12" in first_line
        assert "Warmth:88" in first_line  # rounded (88.5 → :.0f rounds half-to-even → 88)
        assert "Social:100" in first_line  # rounded

    def test_low_needs_still_shown_as_alerts(self):
        """Low needs (< 60) are still shown as supplementary 'Low Needs' alerts."""
        char = _make_char(hunger=30.0, thirst=20.0, energy=100.0,
                          warmth=100.0, social=100.0)
        summary = char.get_state_summary()

        # Full line still present
        assert "Hunger:30" in summary

        # Low Needs alert present
        assert "Low Needs:" in summary
        assert "hunger=30" in summary
        assert "thirst=20" in summary

    def test_no_low_needs_line_when_all_high(self):
        """When all needs are >= 60, no 'Low Needs' line."""
        char = _make_char()
        summary = char.get_state_summary()
        assert "Low Needs:" not in summary

    def test_needs_line_is_first_line(self):
        """The full needs line is the very first line for maximum visibility."""
        char = _make_char()
        summary = char.get_state_summary()
        first_line = summary.split("\n")[0]
        assert first_line.startswith("Hunger:")
        assert first_line.count(" ") >= 4  # 4 spaces between 5 need fields

    def test_state_format_roundtrip(self):
        """Basic state info still present after adding needs line."""
        char = _make_char(name="Kael")
        summary = char.get_state_summary()
        assert "Name: Kael" in summary
        assert "Sex: male" in summary
        assert "Age: 25 years" in summary
        assert "Mood:" in summary
        assert "Current action:" in summary
