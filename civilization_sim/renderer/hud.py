import pygame

import config

_event_log: list[dict] = []
_MAX_LOG_LINES = 15
_LOG_PERSIST_COUNT = _MAX_LOG_LINES * 3
_event_filter: str = "all"

_EVENT_COLORS = {
    "info":      config.COLOR_TEXT,
    "danger":    config.COLOR_DANGER,
    "social":    config.COLOR_WATER,
    "discovery": config.COLOR_HIGHLIGHT,
    "death":     config.COLOR_TEXT_DIM,
    "birth":     config.COLOR_GOOD,
    "disaster":  config.COLOR_TEXT,
}

_EVENT_ICONS = {
    "danger":    "\u25c6",
    "disaster":  "\u25cf",
    "discovery": "\u2605",
    "social":    "\u2665",
}

_FILTER_BUTTONS = ["All", "Danger", "Social", "Discovery", "Death", "Birth"]
_FILTER_BUTTON_W = 72
_FILTER_BUTTON_H = 18
_FILTER_BUTTON_GAP = 4

_log_counter = 0


def add_event(message: str, event_type: str = "info", location: tuple | None = None) -> None:
    global _log_counter
    _log_counter += 1
    event = {
        "message": message,
        "type": event_type,
        "location": location,
        "tick": 0,
        "seq": _log_counter,
    }
    _event_log.append(event)
    if len(_event_log) > _LOG_PERSIST_COUNT:
        _event_log[:] = _event_log[-_LOG_PERSIST_COUNT:]


def _draw_gradient_rect(surface: pygame.Surface, rect: pygame.Rect,
                        top_color: tuple, bottom_color: tuple) -> None:
    """Draw a vertical gradient from top_color to bottom_color."""
    x, y, w, h = rect
    for row in range(h):
        ratio = row / max(h - 1, 1)
        r = int(top_color[0] + (bottom_color[0] - top_color[0]) * ratio)
        g = int(top_color[1] + (bottom_color[1] - top_color[1]) * ratio)
        b = int(top_color[2] + (bottom_color[2] - top_color[2]) * ratio)
        pygame.draw.line(surface, (r, g, b), (x, y + row), (x + w, y + row))


def render_character_panel(surface: pygame.Surface, character,
                           font_small: pygame.font.Font,
                           font_normal: pygame.font.Font) -> None:
    if not character:
        return

    panel_width = 280
    panel_x = config.SCREEN_WIDTH - panel_width
    panel_y = 30
    panel_height = config.SCREEN_HEIGHT - 30

    # Panel background with gradient
    panel_surf = pygame.Surface((panel_width, panel_height))
    _draw_gradient_rect(panel_surf,
                        pygame.Rect(0, 0, panel_width, panel_height),
                        (15, 13, 20), (25, 22, 35))
    # Left accent border
    pygame.draw.rect(panel_surf, config.COLOR_ACCENT,
                     (0, 0, 1, panel_height))
    panel_surf.set_alpha(220)
    surface.blit(panel_surf, (panel_x, panel_y))

    text_x = panel_x + 12
    text_y = panel_y + 10
    line_height = 22

    # Name, sex, age
    name_text = font_normal.render(
        f"{character.name} ({character.sex}, {character.age_years})",
        True, config.COLOR_TEXT
    )
    surface.blit(name_text, (text_x, text_y))
    text_y += 30

    # Action and mood
    def draw_label(label: str, value: str, y: int) -> int:
        lbl = font_small.render(f"{label}: ", False, config.COLOR_TEXT_DIM)
        val = font_small.render(value, False, config.COLOR_ACCENT)
        surface.blit(lbl, (text_x, y))
        surface.blit(val, (text_x + lbl.get_width(), y))
        return y + line_height

    text_y = draw_label("Action", character.current_action, text_y)
    text_y = draw_label("Mood", character.mood, text_y)
    text_y += 6

    # Section header background bar helper
    def draw_section_header(label: str, y: int) -> int:
        header_text = font_small.render(label, False, config.COLOR_HIGHLIGHT)
        # Subtle background bar
        bar_rect = pygame.Rect(text_x - 2, y - 2, 200, line_height - 2)
        bar_surf = pygame.Surface(bar_rect.size, pygame.SRCALPHA)
        bar_surf.fill((*config.COLOR_ACCENT, 40))
        surface.blit(bar_surf, bar_rect)
        surface.blit(header_text, (text_x, y))
        return y + line_height + 4

    # Need bars
    needs = [
        ("Hunger", character.hunger, config.MAX_HUNGER, config.HUNGER_CRITICAL),
        ("Thirst", character.thirst, config.MAX_THIRST, config.THIRST_CRITICAL),
        ("Energy", character.energy, config.MAX_ENERGY, config.ENERGY_CRITICAL),
        ("Warmth", character.warmth, config.MAX_WARMTH, config.WARMTH_CRITICAL),
        ("Social", character.social, config.MAX_SOCIAL, config.SOCIAL_LOW),
    ]

    for label, current, maximum, critical in needs:
        bar_width = 230
        bar_height = 12
        bar_x = text_x
        bar_y = text_y + 14
        ratio = max(0.0, min(1.0, current / maximum))

        # Bar color
        if ratio < 0.2:
            color = config.COLOR_DANGER
        elif ratio < 0.4:
            color = config.COLOR_ACCENT
        else:
            color = config.COLOR_GOOD

        # Bar background (darker shade)
        dark_bg = tuple(max(0, c - 15) for c in color)
        bg_rect = pygame.Rect(bar_x, bar_y, bar_width, bar_height)
        pygame.draw.rect(surface, dark_bg, bg_rect)

        # Bar fill with gradient (brighter on left)
        if ratio > 0:
            fill_width = int(bar_width * ratio)
            bright = tuple(min(255, c + 40) for c in color)
            for px in range(fill_width):
                grad_ratio = 1.0 - px / max(fill_width, 1)
                r = int(bright[0] * grad_ratio + color[0] * (1 - grad_ratio))
                g = int(bright[1] * grad_ratio + color[1] * (1 - grad_ratio))
                b = int(bright[2] * grad_ratio + color[2] * (1 - grad_ratio))
                pygame.draw.line(surface, (r, g, b),
                                 (bar_x + px, bar_y),
                                 (bar_x + px, bar_y + bar_height))

            # Highlight line at top of bar
            highlight = tuple(min(255, c + 80) for c in color)
            pygame.draw.line(surface, highlight,
                             (bar_x, bar_y),
                             (bar_x + fill_width - 1, bar_y), 1)

        # Critical threshold tick
        critical_x = bar_x + int(bar_width * (critical / maximum))
        tick_color = config.COLOR_DANGER if ratio < (critical / maximum) else (80, 80, 80)
        pygame.draw.line(surface, tick_color,
                         (critical_x, bar_y - 2), (critical_x, bar_y + bar_height + 2), 1)

        # Label
        lbl = font_small.render(f"{label} {current:.0f}/{maximum:.0f}", False, config.COLOR_TEXT)
        surface.blit(lbl, (text_x, text_y))
        text_y += 34

    text_y += 6

    # Inventory
    text_y = draw_section_header("Inventory", text_y)
    for entry in character.inventory[:8]:
        item_id = entry["item_id"]
        qty = entry["quantity"]
        inv_text = font_small.render(f"  {item_id} x{qty}", False, config.COLOR_TEXT)
        surface.blit(inv_text, (text_x, text_y))
        text_y += 18

    if len(character.inventory) > 8:
        more = font_small.render(f"  ... +{len(character.inventory) - 8} more", False, config.COLOR_TEXT_DIM)
        surface.blit(more, (text_x, text_y))
        text_y += 18

    text_y += 4

    # Skills
    text_y = draw_section_header("Skills", text_y)
    for skill in character.skills.values():
        if skill.level > 0:
            sk = font_small.render(f"  {skill.name} lv{skill.level:.0f}", False, config.COLOR_TEXT)
            surface.blit(sk, (text_x, text_y))
            text_y += 18

    # Specialties
    all_specs = {}
    for skill in character.skills.values():
        for spec_name, spec_level in skill.specialties.items():
            all_specs[spec_name] = spec_level
    if all_specs:
        text_y += 2
        text_y = draw_section_header("Specialties", text_y)
        for spec_name, spec_level in sorted(all_specs.items()):
            sp = font_small.render(f"  {spec_name}", False, config.COLOR_ACCENT)
            surface.blit(sp, (text_x, text_y))
            text_y += 18

    # Health
    text_y += 2
    text_y = draw_section_header("Health", text_y)
    if character.wounds:
        for w in character.wounds[:3]:
            w_text = font_small.render(f"  {w.get('type','wound')} ({w.get('severity','?')})", False, config.COLOR_DANGER)
            surface.blit(w_text, (text_x, text_y))
            text_y += 18
    if character.is_sick:
        sick_text = font_small.render(f"  Sick ({character.sick_ticks} ticks)", False, config.COLOR_HIGHLIGHT)
        surface.blit(sick_text, (text_x, text_y))
        text_y += 18
    if not character.wounds and not character.is_sick:
        healthy = font_small.render("  Healthy", False, config.COLOR_GOOD)
        surface.blit(healthy, (text_x, text_y))
        text_y += 18

    # Title and tribe
    if character.title or character.tribe_name:
        text_y += 2
        if character.title:
            t = font_small.render(f"Title: {character.title}", False, config.COLOR_ACCENT)
            surface.blit(t, (text_x, text_y))
            text_y += 18
        if character.tribe_name:
            tribe_str = f"Tribe: {character.tribe_name}"
            if character.tribe_role:
                tribe_str += f" ({character.tribe_role})"
            t = font_small.render(tribe_str, False, config.COLOR_TEXT)
            surface.blit(t, (text_x, text_y))
            text_y += 18

    # Reputation
    if character.reputation:
        text_y += 2
        text_y = draw_section_header("Reputation", text_y)
        sorted_rep = sorted(character.reputation.items(), key=lambda x: x[1], reverse=True)[:4]
        for name, score in sorted_rep:
            color = config.COLOR_GOOD if score > 0 else config.COLOR_DANGER if score < 0 else config.COLOR_TEXT_DIM
            r = font_small.render(f"  {name}: {score:+.0f}", False, color)
            surface.blit(r, (text_x, text_y))
            text_y += 18


def render_time_bar(surface: pygame.Surface, time_engine,
                    font_normal: pygame.font.Font,
                    font_small: pygame.font.Font) -> None:
    bar_height = 30
    bar_surf = pygame.Surface((config.SCREEN_WIDTH, bar_height))
    _draw_gradient_rect(bar_surf,
                        pygame.Rect(0, 0, config.SCREEN_WIDTH, bar_height),
                        (15, 13, 20), (20, 18, 25))
    bar_surf.set_alpha(220)
    surface.blit(bar_surf, (0, 0))

    time_str = time_engine.describe()
    time_text = font_small.render(time_str, False, config.COLOR_ACCENT)
    surface.blit(time_text, (10, 8))

    period_text = "\u2600 Day" if not time_engine.is_night else "\u263D Night"
    period_color = config.COLOR_GOOD if not time_engine.is_night else config.COLOR_DANGER
    period_label = font_small.render(period_text, False, period_color)
    period_rect = period_label.get_rect(right=config.SCREEN_WIDTH - 10, centery=15)
    surface.blit(period_label, period_rect)


def render_event_log(surface: pygame.Surface,
                     font_small: pygame.font.Font) -> None:
    log_height = config.EVENT_LOG_HEIGHT
    log_y = config.SCREEN_HEIGHT - log_height

    log_surf = pygame.Surface((config.SCREEN_WIDTH, log_height), pygame.SRCALPHA)
    log_surf.fill((*config.COLOR_BG_PANEL, 240))
    surface.blit(log_surf, (0, log_y))

    pygame.draw.line(surface, config.COLOR_ACCENT, (0, log_y), (config.SCREEN_WIDTH, log_y), 2)

    # Filter buttons
    btn_y = log_y + 4
    btn_start_x = 10
    for i, label in enumerate(_FILTER_BUTTONS):
        btn_x = btn_start_x + i * (_FILTER_BUTTON_W + _FILTER_BUTTON_GAP)
        type_key = label.lower()
        btn_color = _EVENT_COLORS.get(type_key, config.COLOR_TEXT)
        is_active = (_event_filter == type_key)

        if is_active:
            pygame.draw.rect(surface, btn_color,
                             (btn_x, btn_y, _FILTER_BUTTON_W, _FILTER_BUTTON_H))
            btn_text = font_small.render(label, False, (0, 0, 0))
        else:
            pygame.draw.rect(surface, btn_color,
                             (btn_x, btn_y, _FILTER_BUTTON_W, _FILTER_BUTTON_H), 1)
            btn_text = font_small.render(label, False, btn_color)

        text_rect = btn_text.get_rect(
            center=(btn_x + _FILTER_BUTTON_W // 2, btn_y + _FILTER_BUTTON_H // 2))
        surface.blit(btn_text, text_rect)

    # Filtered events
    if _event_filter == "all":
        filtered = list(_event_log)
    else:
        filtered = [e for e in _event_log if e.get("type", "info") == _event_filter]

    visible = filtered[-_MAX_LOG_LINES:]

    button_area_bottom = btn_y + _FILTER_BUTTON_H + 4
    event_area_top = button_area_bottom
    event_area_height = log_height - (event_area_top - log_y)

    line_h = 14
    start_y = event_area_top + (event_area_height - len(visible) * line_h) // 2

    for i, event in enumerate(visible):
        msg = event.get("message", str(event))
        etype = event.get("type", "info")

        alpha = 255 - int((len(visible) - i - 1) * (80 / max(len(visible), 1)))
        alpha = max(190, alpha)

        base_color = _EVENT_COLORS.get(etype, config.COLOR_TEXT)
        color = (
            min(255, base_color[0] * alpha // 255),
            min(255, base_color[1] * alpha // 255),
            min(255, base_color[2] * alpha // 255),
        )

        # Icon prefix
        icon = _EVENT_ICONS.get(etype, "  ")
        display_text = f"{icon} {msg}"
        text = font_small.render(display_text, False, color)
        surface.blit(text, (10, start_y + i * line_h))


def handle_event_log_click(mouse_pos: tuple[int, int]) -> dict | None:
    global _event_filter
    mx, my = mouse_pos
    log_height = config.EVENT_LOG_HEIGHT
    log_y = config.SCREEN_HEIGHT - log_height

    btn_y = log_y + 4
    btn_start_x = 10
    for i, label in enumerate(_FILTER_BUTTONS):
        btn_x = btn_start_x + i * (_FILTER_BUTTON_W + _FILTER_BUTTON_GAP)
        if btn_x <= mx <= btn_x + _FILTER_BUTTON_W and btn_y <= my <= btn_y + _FILTER_BUTTON_H:
            _event_filter = label.lower()
            return None

    if _event_filter == "all":
        filtered = list(_event_log)
    else:
        filtered = [e for e in _event_log if e.get("type", "info") == _event_filter]

    visible = filtered[-_MAX_LOG_LINES:]

    button_area_bottom = btn_y + _FILTER_BUTTON_H + 4
    event_area_top = button_area_bottom
    event_area_height = log_height - (event_area_top - log_y)
    line_h = 14
    start_y = event_area_top + (event_area_height - len(visible) * line_h) // 2

    for i, event in enumerate(visible):
        event_y = start_y + i * line_h
        if event_y <= my <= event_y + line_h:
            if event.get("location") is not None:
                return event
            return None

    return None


def render_discovery_popup(surface: pygame.Surface, message: str,
                           font_normal: pygame.font.Font,
                           ticks_remaining: int) -> None:
    if ticks_remaining <= 0 or not message:
        return

    alpha = min(255, int(ticks_remaining * 1.5))
    alpha = max(0, alpha)

    popup_width = 500
    popup_height = 60
    popup_x = (config.SCREEN_WIDTH - popup_width) // 2
    popup_y = config.SCREEN_HEIGHT // 3

    popup_surf = pygame.Surface((popup_width, popup_height), pygame.SRCALPHA)
    popup_surf.fill((*config.COLOR_ACCENT, min(220, alpha)))
    surface.blit(popup_surf, (popup_x, popup_y))

    text = font_normal.render(message, False, config.COLOR_POPUP_TEXT)
    text_rect = text.get_rect(center=(config.SCREEN_WIDTH // 2, popup_y + popup_height // 2))
    surface.blit(text, text_rect)
