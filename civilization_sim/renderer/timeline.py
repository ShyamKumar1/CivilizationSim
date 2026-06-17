"""Timeline scrubber bar — civilization history at a glance.

Renders a horizontal timeline at the bottom of the screen showing the
full span of recorded history with colour-coded event markers and a
white current-position indicator.
"""

import pygame

import config


def render_timeline(
    screen: pygame.Surface,
    chronicle,
    time_engine,
    font_small: pygame.font.Font,
) -> None:
    """Draw a horizontal timeline scrubber bar at the bottom of *screen*.

    Parameters
    ----------
    screen :
        The main display surface to draw onto.
    chronicle :
        A ``Chronicle`` instance (or ``None``).  Expected to have
        ``.entries`` — a list of dicts with keys ``year``,
        ``event_type``, and ``description``.
    time_engine :
        A ``TimeEngine`` instance with a ``.years`` attribute (0‑based
        current year).
    font_small :
        Pygame font used for year labels and placeholder text.
    """
    # ── Bar geometry ────────────────────────────────────────────────────
    bar_y = config.SCREEN_HEIGHT - 30
    bar_height = 24
    bar_width = config.SCREEN_WIDTH
    bar_rect = pygame.Rect(0, bar_y, bar_width, bar_height)

    # ── Bar background (always drawn) ────────────────────────────────────
    pygame.draw.rect(screen, (30, 28, 35), bar_rect)

    # Bottom accent line — visual anchor against whatever sits below
    pygame.draw.line(
        screen, config.COLOR_ACCENT,
        (0, bar_y + bar_height),
        (bar_width, bar_y + bar_height),
        1,
    )

    # ── No-chronicle placeholder ─────────────────────────────────────────
    if chronicle is None:
        text = font_small.render("No chronicle", False, config.COLOR_TEXT_DIM)
        text_rect = text.get_rect(
            center=(bar_width // 2, bar_y + bar_height // 2)
        )
        screen.blit(text, text_rect)
        return

    # ── Time span ────────────────────────────────────────────────────────
    current_year = time_engine.years  # 0‑based
    total_span = max(current_year, 1)  # avoid division by zero

    def _year_to_x(year: int) -> int:
        """Map a 0‑based *year* to a pixel x‑coordinate on the bar."""
        return int(year / total_span * (bar_width - 1))

    # ── Year markers (every 5 years) ─────────────────────────────────────
    _TICK_TOP = bar_y + 2
    _TICK_BOT = bar_y + 8
    _LABEL_Y = bar_y + 10

    # Simple density guard: skip labels when consecutive 5‑year markers
    # would leave fewer than 40 px between them (labels are ~20 px wide).
    min_marker_gap = 40
    pixel_per_year = (bar_width - 1) / total_span
    step = 5
    if pixel_per_year * step < min_marker_gap:
        # Increase step until markers are far enough apart
        step = max(5, int(min_marker_gap / pixel_per_year / 5) * 5)
        step = max(5, (step // 5) * 5)  # snap to nearest multiple of 5

    for year in range(0, current_year + 1, step):
        x = _year_to_x(year)
        # Tick mark
        pygame.draw.line(
            screen, config.COLOR_TEXT_DIM, (x, _TICK_TOP), (x, _TICK_BOT), 1,
        )
        # Year label (1‑based for readability)
        label = font_small.render(str(year + 1), False, config.COLOR_TEXT_DIM)
        screen.blit(label, (x - label.get_width() // 2, _LABEL_Y))

    # ── Chronicle event dots ─────────────────────────────────────────────
    # Event-type → colour mapping
    type_colors: dict[str, tuple[int, int, int]] = {
        "death": config.COLOR_DANGER,
        "birth": config.COLOR_GOOD,
        "discovery": config.COLOR_HIGHLIGHT,
        "danger": (220, 140, 40),  # warm orange — distinct from gold/red
    }

    # Deduplicate: show at most one dot per (year, event_type) pair
    # to keep the bar readable when the chronicle is dense.
    shown: set[tuple[int, str]] = set()
    dot_y = bar_y + 17  # dot centre row (near the bottom of the bar)

    for entry in chronicle.entries:
        year = entry["year"]
        etype = entry.get("event_type", "other")
        key = (year, etype)

        if key in shown:
            continue
        shown.add(key)

        ex = _year_to_x(year)
        ex = max(2, min(bar_width - 2, ex))  # clamp to bar edges

        colour = type_colors.get(etype, (140, 140, 140))  # gray fallback

        pygame.draw.circle(screen, colour, (ex, dot_y), 3)
        pygame.draw.circle(screen, (0, 0, 0), (ex, dot_y), 3, 1)  # outline

    # ── Current-position indicator (white vertical line) ─────────────────
    current_x = _year_to_x(current_year)
    current_x = max(0, min(bar_width - 1, current_x))
    pygame.draw.line(
        screen, (255, 255, 255),
        (current_x, bar_y),
        (current_x, bar_y + bar_height),
        1,
    )
