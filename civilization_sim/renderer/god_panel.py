"""God Mode UI panel — inspection overlay and spawn controls.

Provides:
    render_god_panel(screen, god_mode, selected_entity, characters, world_map,
                     font_small, font_normal, mouse_pos)
    handle_god_click(mouse_pos, click_button, characters, world_map,
                     camera_x, camera_y, god_mode) -> dict | None
    get_entity_at_tile(tile_x, tile_y, characters, world_map)
"""

import math

import pygame

import config

# ── Spawn Panel Button Definitions ──────────────────────────────────
# Each entry: label, action, optional type/item, button color.
_SPAWN_BUTTONS = [
    {"label": "Spawn Character", "action": "spawn_character", "data": None,
     "color": config.COLOR_ACCENT},
    {"label": "Spawn Rabbit",    "action": "spawn_animal",    "data": "rabbit",
     "color": (180, 140, 120)},
    {"label": "Spawn Deer",      "action": "spawn_animal",    "data": "deer",
     "color": (160, 120, 80)},
    {"label": "Spawn Wolf",      "action": "spawn_animal",    "data": "wolf",
     "color": (80, 70, 70)},
    {"label": "Drop Berries",    "action": "drop_item",       "item": "berries",
     "color": (220, 40, 40)},
    {"label": "Drop Wood",       "action": "drop_item",       "item": "wood",
     "color": (120, 60, 20)},
]

_BUTTON_WIDTH = 130
_BUTTON_HEIGHT = 32
_BUTTON_SPACING = 6
_BUTTONS_PER_ROW = 2

# ── Spawn panel vertical footprint (computed once) ────────────────
_SPAWN_PANEL_TITLE_H = 20
_SPAWN_ROWS = math.ceil(len(_SPAWN_BUTTONS) / _BUTTONS_PER_ROW)
_SPAWN_PANEL_H = (
    _SPAWN_PANEL_TITLE_H
    + 10  # padding above first row
    + _SPAWN_ROWS * _BUTTON_HEIGHT
    + (_SPAWN_ROWS - 1) * _BUTTON_SPACING
    + 10  # padding below last row
)


def get_entity_at_tile(tile_x: int, tile_y: int, characters: list,
                       world_map) -> object | None:
    """Return the Character or Tile at (*tile_x*, *tile_y*), or *None*.

    Character check has priority (character occupies that tile).
    Falls back to :meth:`world_map.get_tile()`.
    """
    # Check living characters first
    for c in characters:
        if c.is_alive and c.x == tile_x and c.y == tile_y:
            return c

    # Fall back to the world tile
    return world_map.get_tile(tile_x, tile_y)


# ══════════════════════════════════════════════════════════════════
#  Public render entry
# ══════════════════════════════════════════════════════════════════

def render_god_panel(screen: pygame.Surface, god_mode: bool,
                     selected_entity, characters: list, world_map,
                     font_small: pygame.font.Font,
                     font_normal: pygame.font.Font,
                     mouse_pos: tuple[int, int]) -> None:
    """Render the God Mode overlay panel.

    Shows an entity inspector (character or tile) in the upper portion,
    and a spawn-control button grid at the bottom of the panel.

    Does nothing if *god_mode* is *False*.
    """
    if not god_mode:
        return

    panel_width = config.GOD_PANEL_WIDTH
    panel_x = config.SCREEN_WIDTH - panel_width
    panel_h = config.SCREEN_HEIGHT

    # ── Panel background (semi-transparent dark) ──
    panel_surf = pygame.Surface((panel_width, panel_h), pygame.SRCALPHA)
    panel_surf.fill((*config.COLOR_BG_PANEL, 210))
    screen.blit(panel_surf, (panel_x, 0))

    text_x = panel_x + 10
    text_y = 10
    ls = 18  # small line height
    ln = 22  # normal line height

    # ── Title ──
    title_lbl = font_normal.render("GOD MODE", False, config.COLOR_ACCENT)
    screen.blit(title_lbl, (text_x, text_y))
    text_y += 30

    # Separator
    sep_y = text_y
    pygame.draw.line(screen, config.COLOR_ACCENT,
                     (text_x, sep_y),
                     (panel_x + panel_width - 10, sep_y), 1)
    text_y += 12

    # ── Entity inspector section ──
    # Reserve space for spawn panel at the bottom
    inspector_max_y = panel_h - _SPAWN_PANEL_H - 10

    if selected_entity is None:
        _render_no_selection(screen, text_x, text_y, font_small)

    elif hasattr(selected_entity, "skills"):
        _render_character_inspector(
            screen, selected_entity, text_x, text_y,
            font_small, font_normal, ls, ln,
            max_y=inspector_max_y,
        )

    elif hasattr(selected_entity, "biome"):
        _render_tile_inspector(
            screen, selected_entity, text_x, text_y,
            font_small, font_normal, ls,
            max_y=inspector_max_y,
        )

    # ── Spawn panel (bottom) ──
    _render_spawn_panel(screen, panel_x, panel_width,
                        font_small, font_normal, mouse_pos)


# ══════════════════════════════════════════════════════════════════
#  Click handler
# ══════════════════════════════════════════════════════════════════

def handle_god_click(mouse_pos: tuple[int, int], click_button: int,
                     characters: list, world_map,
                     camera_x: int, camera_y: int,
                     god_mode: bool) -> dict | None:
    """Process a mouse click in God Mode.

    Returns an action *dict* when a click is meaningful, or *None* if
    God Mode is off or the click hit nothing actionable.

    Return values
    -------------
    ``{"action": "inspect", "entity": <Character>}``
        Left-click on a character (also triggers on right-click).
    ``{"action": "show_context_menu", "target": <Character>, ...}``
        Right-click on a character — the game loop should show a context
        menu with Inspect / Whisper / Kill / Heal / Teleport.
    ``{"action": "select_tile", "x": int, "y": int}``
        Click on a tile (not overlapping a character).
    ``{"action": "spawn_character"}``
        Clicked the "Spawn Character" button.
    ``{"action": "spawn_animal", "type": "rabbit" | "deer" | "wolf"}``
        Clicked an animal spawn button.
    ``{"action": "drop_item", "item": "berries" | "wood"}``
        Clicked a drop-item button.
    """
    if not god_mode:
        return None

    ts = config.TILE_SIZE
    mx, my = mouse_pos

    # ── Check spawn-panel buttons first ──
    panel_x = config.SCREEN_WIDTH - config.GOD_PANEL_WIDTH
    action = _check_spawn_button_click(mx, my, panel_x)
    if action is not None:
        return action

    # ── Convert screen mouse → tile coordinates ──
    tile_x = (mx + camera_x) // ts
    tile_y = (my + camera_y) // ts

    # ── Check for character under mouse ──
    char = _character_at_screen_pos(mouse_pos, characters, camera_x, camera_y, ts)

    if char is not None:
        if click_button == 3:  # right-click → context menu
            return {
                "action": "show_context_menu",
                "target": char,
                "mouse_x": mx,
                "mouse_y": my,
            }
        # left-click → inspect
        return {"action": "inspect", "entity": char}

    # ── Tile click (no character overlap) ──
    tile = world_map.get_tile(tile_x, tile_y)
    if tile is not None:
        return {"action": "select_tile", "x": tile_x, "y": tile_y, "entity": tile}

    return None


# ══════════════════════════════════════════════════════════════════
#  Internal helpers
# ══════════════════════════════════════════════════════════════════

def _character_at_screen_pos(screen_pos: tuple[int, int],
                             characters: list,
                             camera_x: int, camera_y: int,
                             ts: int) -> object | None:
    """Return the first Character whose on-screen circle contains *screen_pos*."""
    mx, my = screen_pos
    for c in characters:
        if not c.is_alive:
            continue
        cx = c.x * ts + ts // 2 - camera_x
        cy = c.y * ts + ts // 2 - ts // 4 - camera_y
        dist = math.hypot(mx - cx, my - cy)
        if dist <= 12:  # hit radius (selection ring + circle tolerance)
            return c
    return None


def _check_spawn_button_click(mx: int, my: int,
                              panel_x: int) -> dict | None:
    """If *mouse* is over a spawn button return its action dict, else *None*."""
    # Compute spawn-panel layout (mirrors _render_spawn_panel logic)
    grid_left = panel_x + 10
    grid_top = (config.SCREEN_HEIGHT - _SPAWN_PANEL_H
                + _SPAWN_PANEL_TITLE_H + 10)

    for idx, btn in enumerate(_SPAWN_BUTTONS):
        row = idx // _BUTTONS_PER_ROW
        col = idx % _BUTTONS_PER_ROW
        bx = grid_left + col * (_BUTTON_WIDTH + _BUTTON_SPACING)
        by = grid_top + row * (_BUTTON_HEIGHT + _BUTTON_SPACING)

        if bx <= mx <= bx + _BUTTON_WIDTH and by <= my <= by + _BUTTON_HEIGHT:
            action = btn["action"]
            if action == "spawn_character":
                return {"action": action}
            if action == "spawn_animal":
                return {"action": action, "type": btn["data"]}
            if action == "drop_item":
                return {"action": action, "item": btn["item"]}
    return None


# ══════════════════════════════════════════════════════════════════
#  Sub-renderers
# ══════════════════════════════════════════════════════════════════

def _render_no_selection(screen: pygame.Surface,
                         text_x: int, text_y: int,
                         font_small: pygame.font.Font) -> None:
    """Show placeholder when nothing is selected."""
    hint = font_small.render("Click an entity to inspect",
                             True, config.COLOR_TEXT_DIM)
    screen.blit(hint, (text_x, text_y))


def _render_character_inspector(screen: pygame.Surface,
                                c, text_x: int, start_y: int,
                                font_small: pygame.font.Font,
                                font_normal: pygame.font.Font,
                                ls: int, ln: int,
                                max_y: int) -> None:
    """Render inspectable fields for a Character inside the god panel."""
    text_y = start_y

    # ── Name / Sex / Age ──
    header = font_small.render(
        f"{c.name} ({c.sex}, {c.age_years}y)", False, config.COLOR_TEXT
    )
    screen.blit(header, (text_x, text_y))
    text_y += ls + 4

    # ── Action & Mood on one line ──
    _draw_label(screen, font_small, "Act:", c.current_action,
                text_x, text_y, ls)
    text_y += ls

    _draw_label(screen, font_small, "Mood:", c.mood,
                text_x, text_y, ls)
    text_y += ls + 6

    # ── Need bars ──
    _render_need_bars(screen, c, text_x, text_y, font_small)
    text_y += 5 * 34 + 8  # 5 bars × 34 px each + gap

    # ── Editable hint ──
    if text_y < max_y - 18:
        hint = font_small.render("Click a field to edit",
                                 True, config.COLOR_TEXT_DIM)
        screen.blit(hint, (text_x, text_y))
        text_y += ls

    # ── Skills ──
    if text_y < max_y - 18:
        _draw_section_title(screen, font_small, "Skills", text_x, text_y)
        text_y += ls + 2
        skill_parts = []
        for s in c.skills.values():
            if s.level > 0:
                label = f"{s.name} lv{s.level:.0f}"
                if s.specialties:
                    spec_str = ",".join(s.specialties)
                    label += f" [{spec_str}]"
                skill_parts.append(label)
        if skill_parts:
            for i in range(0, len(skill_parts), 2):
                if text_y >= max_y - 18:
                    break
                chunk = skill_parts[i:i + 2]
                line = ", ".join(chunk)
                lbl = font_small.render(line, False, config.COLOR_TEXT)
                screen.blit(lbl, (text_x, text_y))
                text_y += ls
        text_y += 6

    # ── Wounds ──
    if c.wounds and text_y < max_y - 18:
        _draw_section_title(screen, font_small, "Wounds", text_x, text_y)
        text_y += ls + 2
        for w in c.wounds[:3]:
            if text_y >= max_y - 18:
                break
            line = f"{w['type']} ({w['severity']}, {w['ticks_remaining']}t)"
            lbl = font_small.render(line, False, config.COLOR_DANGER)
            screen.blit(lbl, (text_x, text_y))
            text_y += ls
        if len(c.wounds) > 3:
            more = font_small.render(f"  ... +{len(c.wounds) - 3} more",
                                     True, config.COLOR_TEXT_DIM)
            screen.blit(more, (text_x, text_y))
            text_y += ls
        text_y += 6

    # ── Inventory ──
    if c.inventory and text_y < max_y - 18:
        _draw_section_title(screen, font_small, "Inventory", text_x, text_y)
        text_y += ls + 2
        inv_parts = [f"{e['item_id']} x{e['quantity']}"
                     for e in c.inventory[:6]]
        for i in range(0, len(inv_parts), 2):
            if text_y >= max_y - 18:
                break
            chunk = inv_parts[i:i + 2]
            line = "  ".join(chunk)
            lbl = font_small.render(line, False, config.COLOR_TEXT)
            screen.blit(lbl, (text_x, text_y))
            text_y += ls
        if len(c.inventory) > 6:
            more = font_small.render(f"  ... +{len(c.inventory) - 6} more",
                                     True, config.COLOR_TEXT_DIM)
            screen.blit(more, (text_x, text_y))
            text_y += ls
        text_y += 6

    # ── Relationships ──
    if c.relationships and text_y < max_y - 18:
        _draw_section_title(screen, font_small, "Relationships",
                            text_x, text_y)
        text_y += ls + 2
        for rel in c.relationships[:4]:
            if text_y >= max_y - 18:
                break
            line = f"{rel.character_name} ({rel.bond_type}, {rel.affection:.0f})"
            lbl = font_small.render(line, False, config.COLOR_TEXT)
            screen.blit(lbl, (text_x, text_y))
            text_y += ls
        if len(c.relationships) > 4:
            more = font_small.render(f"  ... +{len(c.relationships) - 4} more",
                                     True, config.COLOR_TEXT_DIM)
            screen.blit(more, (text_x, text_y))
            text_y += ls
        text_y += 6

    # ── Personality ──
    if text_y < max_y - 18:
        _draw_section_title(screen, font_small, "Personality", text_x, text_y)
        text_y += ls + 2
        desc = c.personality.describe()
        lbl = font_small.render(desc, False, config.COLOR_TEXT)
        screen.blit(lbl, (text_x, text_y))


def _render_tile_inspector(screen: pygame.Surface,
                           tile, text_x: int, start_y: int,
                           font_small: pygame.font.Font,
                           font_normal: pygame.font.Font,
                           ls: int,
                           max_y: int) -> None:
    """Render inspectable fields for a Tile inside the god panel."""
    text_y = start_y

    # Tile type header
    header = font_small.render(f"Tile: {tile.type}",
                               True, config.COLOR_HIGHLIGHT)
    screen.blit(header, (text_x, text_y))
    text_y += ls + 4

    rows = [
        ("Biome", tile.biome.value if tile.biome else "—"),
        ("Height", f"{tile.height:.2f}"),
        ("Passable", "Yes" if tile.passable else "No"),
    ]

    if tile.resource and tile.resource_amount > 0:
        rows.append(("Resource", f"{tile.resource} ({tile.resource_amount})"))

    rows.append(("Cave", "Yes" if tile.is_cave else "No"))

    for label, value in rows:
        if text_y > max_y - 18:
            break
        _draw_label(screen, font_small, f"{label}:", value,
                    text_x, text_y, ls)
        text_y += ls


def _render_spawn_panel(screen: pygame.Surface,
                        panel_x: int, panel_width: int,
                        font_small: pygame.font.Font,
                        font_normal: pygame.font.Font,
                        mouse_pos: tuple[int, int]) -> None:
    """Render the spawn-control grid at the bottom of the god panel."""
    panel_h = config.SCREEN_HEIGHT
    spawn_y = panel_h - _SPAWN_PANEL_H

    # Separator line above spawn panel
    pygame.draw.line(screen, config.COLOR_ACCENT,
                     (panel_x + 4, spawn_y),
                     (panel_x + panel_width - 4, spawn_y), 1)

    # Title
    title_y = spawn_y + 4
    title = font_small.render("SPAWN CONTROLS", False, config.COLOR_HIGHLIGHT)
    screen.blit(title, (panel_x + 10, title_y))

    # Button grid
    grid_left = panel_x + 10
    grid_top = spawn_y + _SPAWN_PANEL_TITLE_H + 10

    for idx, btn in enumerate(_SPAWN_BUTTONS):
        row = idx // _BUTTONS_PER_ROW
        col = idx % _BUTTONS_PER_ROW
        bx = grid_left + col * (_BUTTON_WIDTH + _BUTTON_SPACING)
        by = grid_top + row * (_BUTTON_HEIGHT + _BUTTON_SPACING)

        # Button background
        bg_color = btn["color"]
        # Hover highlight
        if bx <= mouse_pos[0] <= bx + _BUTTON_WIDTH and by <= mouse_pos[1] <= by + _BUTTON_HEIGHT:
            bg_color = tuple(min(255, v + 40) for v in bg_color)

        pygame.draw.rect(screen, bg_color, (bx, by, _BUTTON_WIDTH, _BUTTON_HEIGHT))
        pygame.draw.rect(screen, config.COLOR_TEXT_DIM,
                         (bx, by, _BUTTON_WIDTH, _BUTTON_HEIGHT), 1)

        # Button label
        lbl = font_small.render(btn["label"], False, config.COLOR_TEXT)
        lbl_rect = lbl.get_rect(center=(bx + _BUTTON_WIDTH // 2,
                                        by + _BUTTON_HEIGHT // 2))
        screen.blit(lbl, lbl_rect)


# ══════════════════════════════════════════════════════════════════
#  Drawing utilities
# ══════════════════════════════════════════════════════════════════

def _draw_label(screen: pygame.Surface, font: pygame.font.Font,
                label: str, value: str,
                x: int, y: int, line_h: int) -> None:
    """Draw a ``label: value`` pair on the same line."""
    lbl = font.render(label, False, config.COLOR_TEXT_DIM)
    val = font.render(value, False, config.COLOR_ACCENT)
    screen.blit(lbl, (x, y))
    screen.blit(val, (x + lbl.get_width(), y))


def _draw_section_title(screen: pygame.Surface, font: pygame.font.Font,
                        title: str, x: int, y: int) -> None:
    """Draw a highlighted section heading."""
    lbl = font.render(title, False, config.COLOR_HIGHLIGHT)
    screen.blit(lbl, (x, y))


def _render_need_bars(screen: pygame.Surface,
                      c, text_x: int, start_y: int,
                      font_small: pygame.font.Font) -> None:
    """Render five need bars (Hunger, Thirst, Energy, Warmth, Social)."""
    needs = [
        ("Hunger", c.hunger, config.MAX_HUNGER),
        ("Thirst", c.thirst, config.MAX_THIRST),
        ("Energy", c.energy, config.MAX_ENERGY),
        ("Warmth", c.warmth, config.MAX_WARMTH),
        ("Social", c.social, config.MAX_SOCIAL),
    ]

    # Constrain bar width to panel interior
    bar_width = min(240, config.GOD_PANEL_WIDTH - 40)
    bar_height = 12
    text_y = start_y

    for label, current, maximum in needs:
        ratio = max(0.0, min(1.0, current / maximum))

        if ratio < 0.2:
            color = config.COLOR_DANGER
        elif ratio < 0.4:
            color = config.COLOR_ACCENT
        else:
            color = config.COLOR_GOOD

        # Background track
        pygame.draw.rect(screen, (40, 38, 45),
                         (text_x, text_y + 14, bar_width, bar_height))
        # Fill
        if ratio > 0:
            pygame.draw.rect(screen, color,
                             (text_x, text_y + 14,
                              int(bar_width * ratio), bar_height))

        # Label
        lbl = font_small.render(
            f"{label} {current:.0f}/{maximum:.0f}", False, config.COLOR_TEXT
        )
        screen.blit(lbl, (text_x, text_y))
        text_y += 34


