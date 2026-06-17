"""Tests for tile renderer cache invalidation (BUG 1)."""

import sys
from unittest.mock import MagicMock

# Mock pygame before any module imports it
sys.modules["pygame"] = MagicMock()
import pygame  # noqa: E402

from renderer.tile_renderer import invalidate_cache, render_tiles  # noqa: E402


def _make_mock_world(width=10, height=10):
    """Create a minimal mock world for testing."""
    world = MagicMock()
    world.width = width
    world.height = height
    tile = MagicMock()
    tile.type = "grass"
    tile.resource = None
    tile.resource_amount = 0
    world.get_tile.return_value = tile
    return world


class TestCacheInvalidation:
    """invalidate_cache() sets internal surfaces to None so next render rebuilds."""

    def test_invalidate_cache_resets_surfaces(self):
        """After building cache and invalidating, surfaces are None."""
        world = _make_mock_world()
        surface = pygame.Surface((100, 100))

        # First render builds the cache
        render_tiles(surface, world, 0, 0)

        # Cache was built (render succeeds)
        import renderer.tile_renderer as tr
        assert tr._world_surface is not None
        assert tr._dot_surface is not None

        # Invalidate
        invalidate_cache()

        # Cache is cleared
        assert tr._world_surface is None
        assert tr._dot_surface is None

    def test_render_after_invalidate_rebuilds_cache(self):
        """After invalidate, the next render call rebuilds the cache."""
        world = _make_mock_world()
        surface = pygame.Surface((100, 100))

        # Build cache
        render_tiles(surface, world, 0, 0)
        import renderer.tile_renderer as tr
        assert tr._world_surface is not None
        assert tr._dot_surface is not None

        # Invalidate and re-render — surfaces are rebuilt (not None)
        invalidate_cache()
        assert tr._world_surface is None
        assert tr._dot_surface is None

        render_tiles(surface, world, 0, 0)
        assert tr._world_surface is not None
        assert tr._dot_surface is not None

    def test_multiple_invalidates_are_idempotent(self):
        """Calling invalidate_cache multiple times is safe."""
        world = _make_mock_world()
        surface = pygame.Surface((100, 100))

        render_tiles(surface, world, 0, 0)

        invalidate_cache()
        invalidate_cache()  # second call — surfaces already None
        invalidate_cache()  # third call

        import renderer.tile_renderer as tr
        assert tr._world_surface is None
        assert tr._dot_surface is None

    def test_render_without_build_does_not_crash(self):
        """render_tiles handles first-call build gracefully."""
        world = _make_mock_world()
        surface = pygame.Surface((100, 100))

        # No pre-built cache — render should build it automatically
        render_tiles(surface, world, 0, 0)
        import renderer.tile_renderer as tr
        assert tr._world_surface is not None
