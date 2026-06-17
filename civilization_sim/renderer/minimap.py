import pygame

import config

# Scale: each world tile maps to a 2x2 pixel block on the minimap
SCALE = 2
MARGIN = 10

# Dead character dot color (not in config)
_COLOR_DEAD = (100, 100, 100)

_TILE_COLORS = {
    "water": config.COLOR_WATER,
    "grass": config.COLOR_GRASS,
    "dirt":  config.COLOR_DIRT,
    "stone": config.COLOR_STONE,
    "tree":  config.COLOR_TREE,
    "scorched": (80, 60, 40),
    "snow":    (230, 240, 250),
    "sand":    (210, 190, 140),
}


def _pick_character_color(char) -> tuple[int, int, int]:
    """Return the minimap dot color based on character status."""
    if not char.is_alive:
        return _COLOR_DEAD
    if char.wounds:
        return config.COLOR_DANGER
    if char.is_sick:
        return config.COLOR_HIGHLIGHT
    return config.COLOR_GOOD


def render_minimap(screen: pygame.Surface, world_map, characters: list,
                   camera_x: int, camera_y: int) -> None:
    """Draw a 160x120 minimap in the bottom-left corner of the screen.

    Each world tile is rendered as a 2x2 pixel block.  Terrain colors come
    from config constants.  Living characters appear as coloured dots:
      green    = alive and healthy
      red      = has wounds
      yellow   = sick
      gray     = dead

    A white outline rectangle shows the current camera viewport relative
    to the full world, and a semi-transparent dark background improves
    readability against the game world beneath.
    """
    mm_w = config.WORLD_WIDTH_TILES * SCALE
    mm_h = config.WORLD_HEIGHT_TILES * SCALE

    mm_x = MARGIN
    mm_y = config.SCREEN_HEIGHT - mm_h - MARGIN

    # ── Semi-transparent background behind the minimap ──────────────
    bg_surf = pygame.Surface((mm_w + 4, mm_h + 4), pygame.SRCALPHA)
    bg_surf.fill((*config.COLOR_BG_PANEL, 180))
    screen.blit(bg_surf, (mm_x - 2, mm_y - 2))

    # ── Accent border ────────────────────────────────────────────────
    pygame.draw.rect(screen, config.COLOR_ACCENT,
                     (mm_x - 2, mm_y - 2, mm_w + 4, mm_h + 4), 1)

    # ── Minimap tile surface ────────────────────────────────────────
    mm_surf = pygame.Surface((mm_w, mm_h))

    for y in range(config.WORLD_HEIGHT_TILES):
        for x in range(config.WORLD_WIDTH_TILES):
            tile = world_map.get_tile(x, y)
            if tile is None:
                continue
            color = _TILE_COLORS.get(tile.type, config.COLOR_GRASS)
            pygame.draw.rect(mm_surf, color,
                             (x * SCALE, y * SCALE, SCALE, SCALE))

    # ── Character dots ──────────────────────────────────────────────
    for char in characters:
        dot_color = _pick_character_color(char)
        pygame.draw.rect(mm_surf, dot_color,
                         (char.x * SCALE, char.y * SCALE, SCALE, SCALE))

    # ── Viewport rectangle (white outline) ──────────────────────────
    vp_x = camera_x // config.TILE_SIZE * SCALE
    vp_y = camera_y // config.TILE_SIZE * SCALE
    vp_w = config.SCREEN_WIDTH // config.TILE_SIZE * SCALE
    vp_h = config.SCREEN_HEIGHT // config.TILE_SIZE * SCALE
    pygame.draw.rect(mm_surf, (255, 255, 255),
                     (vp_x, vp_y, vp_w, vp_h), 1)

    screen.blit(mm_surf, (mm_x, mm_y))
