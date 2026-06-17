import os
import random

import pygame

import config

TILE_COLORS = {
    "grass": config.COLOR_GRASS,
    "dirt": config.COLOR_DIRT,
    "water": config.COLOR_WATER,
    "stone": config.COLOR_STONE,
    "tree": config.COLOR_TREE,
}

RESOURCE_DOT_COLORS = {
    "berries": (220, 40, 40),
    "wood": (120, 60, 20),
    "stone": (120, 120, 120),
}

# Full-world cache
_world_surface: pygame.Surface | None = None
_dot_surface: pygame.Surface | None = None

# Sprite cache — pre-rendered tile type surfaces (ts × ts)
_sprite_cache: dict[str, pygame.Surface] = {}
_grass_sprites: list[pygame.Surface] = []


def _brighten(color, amount):
    """Clamp-brighten an RGB tuple."""
    return tuple(min(255, c + amount) for c in color)


def _darken(color, amount):
    """Clamp-darken an RGB tuple."""
    return tuple(max(0, c - amount) for c in color)


def _build_grass_sprite(ts: int) -> pygame.Surface:
    """Create a pixel-art grass tile with subtle texture."""
    surf = pygame.Surface((ts, ts))
    base = config.COLOR_GRASS
    surf.fill(base)
    # Scatter darker and lighter pixels for texture
    for _ in range(ts * 2):
        px = random.randint(0, ts - 1)
        py = random.randint(0, ts - 1)
        shift = random.randint(-15, 15)
        c = tuple(max(0, min(255, base[i] + shift)) for i in range(3))
        surf.set_at((px, py), c)
    return surf


def _build_water_sprite(ts: int) -> pygame.Surface:
    """Create water tile with wave ripple pattern."""
    surf = pygame.Surface((ts, ts))
    base = config.COLOR_WATER
    surf.fill(base)
    # Horizontal wave lines
    for row in range(0, ts, 4):
        light = _brighten(base, 30)
        dark = _darken(base, 20)
        for col in range(ts):
            if (col + row // 2) % 6 < 3:
                surf.set_at((col, row), light)
            else:
                surf.set_at((col, row), dark)
    return surf


def _build_dirt_sprite(ts: int) -> pygame.Surface:
    """Create dirt tile with speckle pattern."""
    surf = pygame.Surface((ts, ts))
    base = config.COLOR_DIRT
    surf.fill(base)
    for _ in range(ts * 3):
        px = random.randint(0, ts - 1)
        py = random.randint(0, ts - 1)
        shift = random.randint(-20, 20)
        c = tuple(max(0, min(255, base[i] + shift)) for i in range(3))
        surf.set_at((px, py), c)
    return surf


def _build_stone_sprite(ts: int) -> pygame.Surface:
    """Create stone tile with crack lines."""
    surf = pygame.Surface((ts, ts))
    base = config.COLOR_STONE
    surf.fill(base)
    # Random darker speckles
    for _ in range(ts * 2):
        px = random.randint(0, ts - 1)
        py = random.randint(0, ts - 1)
        shift = random.randint(-25, 5)
        c = tuple(max(0, min(255, base[i] + shift)) for i in range(3))
        surf.set_at((px, py), c)
    # Crack lines
    crack_start = (random.randint(2, ts - 2), random.randint(2, ts - 2))
    cx, cy = crack_start
    for _ in range(ts):
        cx += random.randint(-1, 1)
        cy += random.randint(-1, 1)
        cx = max(0, min(ts - 1, cx))
        cy = max(0, min(ts - 1, cy))
        surf.set_at((cx, cy), _darken(base, 40))
        if random.random() < 0.3:
            # branch crack
            bx, by = cx + random.randint(-2, 2), cy + random.randint(-2, 2)
            bx = max(0, min(ts - 1, bx))
            by = max(0, min(ts - 1, by))
            surf.set_at((bx, by), _darken(base, 30))
    return surf


def _build_tree_sprite(ts: int) -> pygame.Surface:
    """Create tree tile: trunk on grass base."""
    surf = _build_grass_sprite(ts)
    dark_green = (20, 60, 20)
    trunk = (80, 50, 20)
    center = ts // 2
    # Canopy (circle of dark green)
    canopy_r = ts // 2 - 2
    for dx in range(-canopy_r, canopy_r + 1):
        for dy in range(-canopy_r, canopy_r + 1):
            if dx * dx + dy * dy <= canopy_r * canopy_r:
                cx, cy = center + dx, center + dy
                if 0 <= cx < ts and 0 <= cy < ts:
                    surf.set_at((cx, cy), dark_green)
    # Trunk
    for ty in range(center, ts):
        for tx in range(center - 2, center + 3):
            if 0 <= tx < ts:
                surf.set_at((tx, ty), trunk)
    return surf


def _build_scorched_sprite(ts: int) -> pygame.Surface:
    """Create scorched earth tile."""
    surf = pygame.Surface((ts, ts))
    base = (45, 35, 25)
    surf.fill(base)
    for _ in range(ts * 3):
        px = random.randint(0, ts - 1)
        py = random.randint(0, ts - 1)
        shift = random.randint(-15, 5)
        c = tuple(max(0, min(255, base[i] + shift)) for i in range(3))
        surf.set_at((px, py), c)
    # Occasional orange ember dots
    for _ in range(random.randint(3, 8)):
        px = random.randint(0, ts - 1)
        py = random.randint(0, ts - 1)
        surf.set_at((px, py), (200, 80, 10))
    return surf


def _load_grass_sprites(ts: int) -> list[pygame.Surface]:
    """Try loading external grass sprites; fall back to programmatic."""
    sprites = []
    # Resolve asset dir relative to this file (renderer/ dir's parent)
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    asset_dir = os.path.join(base_dir, config.ASSET_DIR)
    grass_patterns = ["grass_tiles.png", "grass.png", "grass_0.png", "grass_1.png"]
    loaded = False
    for fname in grass_patterns:
        path = os.path.join(asset_dir, fname)
        if os.path.exists(path):
            try:
                sheet = pygame.image.load(path).convert_alpha()
                sw, sh = sheet.get_size()
                if sw <= 0 or sh <= 0:
                    continue
                for y in range(0, sh, ts):
                    for x in range(0, sw, ts):
                        if x + ts <= sw and y + ts <= sh:
                            tile = sheet.subsurface((x, y, ts, ts))
                            sprites.append(tile)
                if sprites:
                    loaded = True
                    break
            except Exception:
                continue
    if not loaded:
        for _ in range(4):
            sprites.append(_build_grass_sprite(ts))
    return sprites


def _ensure_sprite_cache(ts: int) -> None:
    """Build/re-build the sprite cache for all tile types."""
    global _sprite_cache, _grass_sprites
    _sprite_cache.clear()
    _grass_sprites = _load_grass_sprites(ts)
    _sprite_cache["dirt"] = _build_dirt_sprite(ts)
    _sprite_cache["water"] = _build_water_sprite(ts)
    _sprite_cache["stone"] = _build_stone_sprite(ts)
    _sprite_cache["tree"] = _build_tree_sprite(ts)
    _sprite_cache["scorched"] = _build_scorched_sprite(ts)


def _get_tile_sprite(tile_type: str, x: int, y: int, ts: int) -> pygame.Surface:
    """Get the appropriate sprite surface for a tile at (x, y).

    Applies checkerboard variant shading for grass tiles.
    Returns a pre-shaded surface ready to blit.
    """
    if tile_type == "grass" or tile_type not in _sprite_cache:
        idx = (x * 7 + y * 13) % len(_grass_sprites)
        base_surf = _grass_sprites[idx]
        # Checkerboard variant shading
        variant = config.TILE_VARIANT_STRENGTH
        if variant <= 0 or (x + y) % 2 == 0:
            return base_surf
        # Darken every other tile
        result = pygame.Surface((ts, ts))
        result.blit(base_surf, (0, 0))
        dark_overlay = pygame.Surface((ts, ts), pygame.SRCALPHA)
        dark_overlay.fill((0, 0, 0, variant))
        result.blit(dark_overlay, (0, 0))
        return result
    else:
        return _sprite_cache.get(tile_type, _grass_sprites[0])


def _draw_resource_dot(dot_surf: pygame.Surface, x: int, y: int,
                       resource_type: str, ts: int) -> None:
    """Draw an enhanced resource indicator on the dot surface."""
    cx = x * ts + ts // 2
    cy = y * ts + ts // 2

    if resource_type == "berries":
        # Red berry circle
        pygame.draw.circle(dot_surf, (200, 30, 30), (cx, cy), 4)
        # Small green leaf at top
        pygame.draw.circle(dot_surf, (30, 180, 30), (cx, cy - 3), 2)
    elif resource_type == "wood":
        # Brown stump shape (small rectangle)
        stump_rect = pygame.Rect(cx - 2, cy - 1, 4, 5)
        pygame.draw.rect(dot_surf, (100, 60, 30), stump_rect)
        pygame.draw.rect(dot_surf, (70, 40, 15), stump_rect.inflate(-1, -1))
    elif resource_type == "stone":
        # Gray angular diamond shape
        pts = [(cx, cy - 4), (cx + 4, cy), (cx, cy + 4), (cx - 4, cy)]
        pygame.draw.polygon(dot_surf, (140, 130, 120), pts)
    else:
        color = RESOURCE_DOT_COLORS.get(resource_type)
        if color:
            pygame.draw.circle(dot_surf, color, (cx, cy), 3)


def _build_world_cache(world_map) -> None:
    """Pre-render the entire world map onto a surface for fast blitting."""
    global _world_surface, _dot_surface
    ts = config.TILE_SIZE
    w = world_map.width * ts
    h = world_map.height * ts
    _world_surface = pygame.Surface((w, h))
    _dot_surface = pygame.Surface((w, h), pygame.SRCALPHA)

    _ensure_sprite_cache(ts)

    grid_color = config.TILE_GRID_COLOR

    for y in range(world_map.height):
        for x in range(world_map.width):
            tile = world_map.get_tile(x, y)
            if not tile:
                continue

            rect = pygame.Rect(x * ts, y * ts, ts, ts)

            if config.TILE_SPRITES_ENABLED:
                sprite = _get_tile_sprite(tile.type, x, y, ts)
                _world_surface.blit(sprite, rect)
            else:
                color = TILE_COLORS.get(tile.type, config.COLOR_GRASS)
                pygame.draw.rect(_world_surface, color, rect)

            # Grid lines (skip water — water should blend)
            if tile.type != "water":
                # Right edge
                pygame.draw.line(_world_surface, grid_color,
                                 (x * ts + ts - 1, y * ts),
                                 (x * ts + ts - 1, y * ts + ts), 1)
                # Bottom edge
                pygame.draw.line(_world_surface, grid_color,
                                 (x * ts, y * ts + ts - 1),
                                 (x * ts + ts, y * ts + ts - 1), 1)

            # Resource dots on separate alpha layer
            if tile.resource and tile.resource_amount > 0:
                _draw_resource_dot(_dot_surface, x, y, tile.resource, ts)


def invalidate_cache() -> None:
    """Force tile cache to rebuild on next render call.

    Call this any time the world map changes (harvest, depletion, etc.)
    so the visual reflects the current tile state.
    """
    global _world_surface, _dot_surface, _sprite_cache, _grass_sprites
    _world_surface = None
    _dot_surface = None
    _sprite_cache.clear()
    _grass_sprites.clear()


def render_tiles(surface: pygame.Surface, world_map,
                 camera_x: int, camera_y: int) -> None:
    """Render visible world tiles to the surface using cached map."""
    if _world_surface is None:
        _build_world_cache(world_map)
    if _world_surface is None or _dot_surface is None:
        return

    src_rect = pygame.Rect(camera_x, camera_y, config.SCREEN_WIDTH, config.SCREEN_HEIGHT)
    surface.blit(_world_surface, (0, 0), src_rect)
    surface.blit(_dot_surface, (0, 0), src_rect)
