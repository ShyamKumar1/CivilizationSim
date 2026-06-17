"""Stats dashboard — full-screen overlay with a 2×3 chart grid.

Renders population, resources, skills, health, mood, and tech
time-series using only pygame primitives (no matplotlib).
"""

import math

import pygame

import config

# ── Colour helpers ───────────────────────────────────────────────────────

_CHART_COLORS = {
    "border": config.COLOR_ACCENT,
    "label": config.COLOR_HIGHLIGHT,
    "axis": config.COLOR_TEXT_DIM,
    "no_data": config.COLOR_TEXT_DIM,
    "population_line": config.COLOR_GOOD,
    "mood_line": config.COLOR_HIGHLIGHT,
    "recipe_line": config.COLOR_ACCENT,
    "health_healthy": config.COLOR_GOOD,
    "health_wounded": config.COLOR_ACCENT,
    "health_sick": config.COLOR_DANGER,
    "neutral_ref": config.COLOR_TEXT_DIM,
}


def _axis_label(text: str, font, color) -> pygame.Surface:
    """Short-hand for rendering a single axis label."""
    return font.render(text, False, color)


# ── Scaling helper ───────────────────────────────────────────────────────

def _scale_points(x_data, y_data, rect):
    """Convert (x_data, y_data) to pixel co-ordinates inside *rect*.

    Returns a list of ``(int, int)`` tuples suitable for
    ``pygame.draw.lines``, or an empty list when there is
    insufficient data.
    """
    if not x_data or len(x_data) < 2:
        return []

    x_min, x_max = min(x_data), max(x_data)
    y_min, y_max = min(y_data), max(y_data)

    if x_max == x_min:
        x_max = x_min + 1
    if y_max == y_min:
        y_max = y_min + 1

    inv_x_range = 1.0 / (x_max - x_min)
    inv_y_range = 1.0 / (y_max - y_min)

    points = []
    for xv, yv in zip(x_data, y_data):
        px = rect.x + (xv - x_min) * inv_x_range * rect.width
        py = rect.bottom - (yv - y_min) * inv_y_range * rect.height
        points.append((int(px), int(py)))
    return points


# ── Individual chart renderers ──────────────────────────────────────────

def _draw_population_chart(screen, stats_manager, inner, font):
    """Line: population over years."""
    years, pops = stats_manager.get_population_data()
    if not years or len(pops) < 2:
        _empty_chart(screen, inner, font)
        return

    y_min, y_max = min(pops), max(pops)
    # Y-axis labels
    screen.blit(_axis_label(str(y_min), font, _CHART_COLORS["axis"]),
                (inner.x - 4 - _axis_label(str(y_min), font, _CHART_COLORS["axis"]).get_width(),
                 inner.bottom - 6))
    screen.blit(_axis_label(str(y_max), font, _CHART_COLORS["axis"]),
                (inner.x - 4 - _axis_label(str(y_max), font, _CHART_COLORS["axis"]).get_width(),
                 inner.top - 4))

    pts = _scale_points(years, pops, inner)
    if pts:
        pygame.draw.lines(screen, _CHART_COLORS["population_line"], False, pts, 2)

    # X-axis label
    lbl = font.render("Year", False, _CHART_COLORS["axis"])
    screen.blit(lbl, (inner.centerx - lbl.get_width() // 2, inner.bottom + 2))


def _draw_resources_chart(screen, stats_manager, inner, font):
    """Bar chart — latest snapshot, top 6 items."""
    resource_data = stats_manager.get_resource_data()
    if not resource_data or not resource_data[-1]:
        _empty_chart(screen, inner, font)
        return

    latest = resource_data[-1]
    sorted_items = sorted(latest.items(), key=lambda kv: kv[1], reverse=True)[:6]
    if not sorted_items:
        _empty_chart(screen, inner, font)
        return

    max_qty = max(q for _, q in sorted_items) or 1
    n = len(sorted_items)
    bar_w = inner.width // max(n, 1)

    for i, (name, qty) in enumerate(sorted_items):
        bar_h = int((qty / max_qty) * (inner.height - 4))
        bar_x = inner.x + i * bar_w
        bar_y = inner.bottom - 2 - bar_h

        # Gradient: danger (low) → good (high)
        t = qty / max_qty
        r = int(config.COLOR_DANGER[0] + (config.COLOR_GOOD[0] - config.COLOR_DANGER[0]) * t)
        g = int(config.COLOR_DANGER[1] + (config.COLOR_GOOD[1] - config.COLOR_DANGER[1]) * t)
        b = int(config.COLOR_DANGER[2] + (config.COLOR_GOOD[2] - config.COLOR_DANGER[2]) * t)
        bar_color = (min(255, r), min(255, g), min(255, b))

        pygame.draw.rect(screen, bar_color, (bar_x, bar_y, bar_w - 2, bar_h))

        # Truncated label
        short = name[:8]
        lbl = font.render(short, False, _CHART_COLORS["axis"])
        # Rotate labels not supported in pygame; show below bar
        screen.blit(lbl, (bar_x + 1, inner.bottom + 2))

    # Y-axis max label
    screen.blit(_axis_label(str(max_qty), font, _CHART_COLORS["axis"]),
                (inner.x - 4 - _axis_label(str(max_qty), font, _CHART_COLORS["axis"]).get_width(),
                 inner.top - 4))


def _draw_skills_chart(screen, stats_manager, inner, font):
    """Heatmap grid — latest snapshot, one coloured rect per skill."""
    skill_data = stats_manager.get_skill_data()
    if not skill_data or not skill_data[-1]:
        _empty_chart(screen, inner, font)
        return

    latest = skill_data[-1]
    skills = sorted(latest.items())
    if not skills:
        _empty_chart(screen, inner, font)
        return

    max_level = max(lvl for _, lvl in skills) or 1
    grid_cols = min(3, len(skills))
    grid_rows = (len(skills) + grid_cols - 1) // grid_cols
    cell_w = inner.width // grid_cols
    cell_h = inner.height // grid_rows

    for idx, (sname, level) in enumerate(skills):
        col = idx % grid_cols
        row = idx // grid_cols
        intensity = level / max_level

        # Darker = lower skill, brighter = higher
        r = min(255, int(30 + intensity * 190))
        g = min(255, int(40 + intensity * 160))
        b = min(255, int(50 + intensity * 100))

        cx = inner.x + col * cell_w
        cy = inner.y + row * cell_h
        colour_rect = pygame.Rect(cx + 1, cy + 1, cell_w - 2, cell_h - 2)
        pygame.draw.rect(screen, (r, g, b), colour_rect)
        pygame.draw.rect(screen, _CHART_COLORS["axis"], colour_rect, 1)

        # Skill name & level
        name_lbl = font.render(sname, False, _CHART_COLORS["axis"])
        val_lbl = font.render(f"{level:.1f}", False, _CHART_COLORS["label"])
        screen.blit(name_lbl, (cx + 4, cy + 2))
        screen.blit(val_lbl, (cx + 4, cy + name_lbl.get_height() + 1))


def _draw_health_chart(screen, stats_manager, inner, font):
    """Pie chart — latest health distribution using ``pygame.draw.arc``."""
    health_data = stats_manager.get_health_data()
    if not health_data:
        _empty_chart(screen, inner, font)
        return

    latest = health_data[-1]
    slices = [
        ("Healthy", latest.get("healthy", 0), _CHART_COLORS["health_healthy"]),
        ("Wounded", latest.get("wounded", 0), _CHART_COLORS["health_wounded"]),
        ("Sick",    latest.get("sick", 0),    _CHART_COLORS["health_sick"]),
    ]
    total = sum(v for _, v, _ in slices)
    if total == 0:
        _empty_chart(screen, inner, font)
        return

    cx = inner.centerx
    cy = inner.centery
    radius = min(inner.width, inner.height) // 2 - 2
    arc_rect = pygame.Rect(cx - radius, cy - radius, radius * 2, radius * 2)
    line_width = max(radius, 4)  # thick enough to fill a wedge

    start = 0.0
    for _name, value, colour in slices:
        if value <= 0:
            continue
        portion = value / total
        end = start + portion * 2.0 * math.pi
        pygame.draw.arc(screen, colour, arc_rect, start, end, line_width)
        start = end

    # Compact legend below the pie
    lx = inner.left
    ly = inner.bottom + 2
    for name, value, colour in slices:
        if total > 0:
            pct = value / total * 100
        else:
            pct = 0.0
        lbl = font.render(f"{name} {pct:.0f}%", False, colour)
        screen.blit(lbl, (lx, ly))
        lx += lbl.get_width() + 8


def _draw_mood_chart(screen, stats_manager, inner, font):
    """Line: average mood over years (fixed 0–1 y-range)."""
    years, moods = stats_manager.get_mood_data()
    if not years or len(moods) < 2:
        _empty_chart(screen, inner, font)
        return

    # Y-axis labels (fixed domain 0.0 – 1.0)
    for val, label in [(0.0, "0"), (0.5, ".5"), (1.0, "1")]:
        ly = inner.bottom - int(val * inner.height)
        lbl = font.render(label, False, _CHART_COLORS["axis"])
        screen.blit(lbl, (inner.x - 4 - lbl.get_width(), ly - 4))

    # Neutral reference line at 0.5
    ny = inner.bottom - int(0.5 * inner.height)
    pygame.draw.line(screen, _CHART_COLORS["neutral_ref"],
                     (inner.x, ny), (inner.right, ny), 1)

    pts = _scale_points(years, moods, inner)
    if pts:
        pygame.draw.lines(screen, _CHART_COLORS["mood_line"], False, pts, 2)

    lbl = font.render("Year", False, _CHART_COLORS["axis"])
    screen.blit(lbl, (inner.centerx - lbl.get_width() // 2, inner.bottom + 2))


def _draw_recipe_chart(screen, stats_manager, inner, font):
    """Line: known recipe count over years."""
    years, counts = stats_manager.get_recipe_data()
    if not years or len(counts) < 2:
        _empty_chart(screen, inner, font)
        return

    y_min, y_max = min(counts), max(counts)
    screen.blit(_axis_label(str(y_min), font, _CHART_COLORS["axis"]),
                (inner.x - 4 - _axis_label(str(y_min), font, _CHART_COLORS["axis"]).get_width(),
                 inner.bottom - 6))
    screen.blit(_axis_label(str(y_max), font, _CHART_COLORS["axis"]),
                (inner.x - 4 - _axis_label(str(y_max), font, _CHART_COLORS["axis"]).get_width(),
                 inner.top - 4))

    pts = _scale_points(years, counts, inner)
    if pts:
        pygame.draw.lines(screen, _CHART_COLORS["recipe_line"], False, pts, 2)

    lbl = font.render("Year", False, _CHART_COLORS["axis"])
    screen.blit(lbl, (inner.centerx - lbl.get_width() // 2, inner.bottom + 2))


# ── Shared helpers ───────────────────────────────────────────────────────

def _empty_chart(screen, rect, font):
    """Draw a muted 'No data yet' placeholder centred in *rect*."""
    msg = font.render("No data yet", False, _CHART_COLORS["no_data"])
    pos = msg.get_rect(center=rect.center)
    screen.blit(msg, pos)


# ── Public API ───────────────────────────────────────────────────────────

def render_stats_dashboard(screen, stats_manager, font_small, font_normal):
    """Draw a full-screen stats overlay with a 2×3 chart grid.

    Parameters
    ----------
    screen : pygame.Surface
        The display surface to draw onto.
    stats_manager : StatsManager
        The game's statistics manager (provides time-series data).
    font_small : pygame.font.Font
        Small font for axis labels and chart annotations (12 px).
    font_normal : pygame.font.Font
        Normal-sized font for the panel title (14 px).
    """
    width = screen.get_width()
    height = screen.get_height()

    # ── Semi-transparent overlay ──────────────────────────────────────
    overlay = pygame.Surface((width, height), pygame.SRCALPHA)
    overlay.fill((*config.COLOR_BG_PANEL, 210))
    screen.blit(overlay, (0, 0))

    # ── Title (font_normal per spec) ──────────────────────────────────
    title = font_normal.render("Tribe Statistics", False, config.COLOR_ACCENT)
    title_rect = title.get_rect(center=(width // 2, 26))
    screen.blit(title, title_rect)

    # ── Close instruction ─────────────────────────────────────────────
    close = font_small.render("Press TAB to close", False, config.COLOR_TEXT_DIM)
    close_rect = close.get_rect(center=(width // 2, height - 14))
    screen.blit(close, close_rect)

    # ── Grid geometry (2 columns × 3 rows) ───────────────────────────
    cols = 2
    rows = 3
    gap = 14
    margin_x = 36
    margin_top = 44          # below title
    margin_bottom = 28       # above close instruction

    chart_w = (width - 2 * margin_x - gap * (cols - 1)) // cols
    chart_h = (height - margin_top - margin_bottom - gap * (rows - 1)) // rows

    # Each tuple: (label, draw_function)
    charts = [
        ("Population", _draw_population_chart),
        ("Resources",  _draw_resources_chart),
        ("Skills",     _draw_skills_chart),
        ("Health",     _draw_health_chart),
        ("Mood",       _draw_mood_chart),
        ("Tech",       _draw_recipe_chart),
    ]

    # ── Light chart background + border for visual separation ─────────
    chart_bg = (32, 30, 38, 180)  # slightly lighter than overlay

    for i, (label, draw_fn) in enumerate(charts):
        col = i % cols
        row = i // cols
        x = margin_x + col * (chart_w + gap)
        y = margin_top + row * (chart_h + gap)
        full_rect = pygame.Rect(x, y, chart_w, chart_h)

        # Chart background (subtle, to differentiate within the overlay)
        bg = pygame.Surface((full_rect.width, full_rect.height), pygame.SRCALPHA)
        bg.fill(chart_bg)
        screen.blit(bg, (full_rect.x, full_rect.y))

        # Coloured border
        pygame.draw.rect(screen, _CHART_COLORS["border"], full_rect, 2)

        # Chart title label (top-left inside border)
        lbl = font_small.render(label, False, _CHART_COLORS["label"])
        screen.blit(lbl, (full_rect.x + 6, full_rect.y + 4))

        # Inner drawing area — leave room for label and axes
        inner = pygame.Rect(
            full_rect.x + 36, full_rect.y + 20,
            full_rect.width - 44, full_rect.height - 36,
        )

        draw_fn(screen, stats_manager, inner, font_small)
