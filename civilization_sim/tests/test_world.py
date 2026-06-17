"""Tests for dead animal cleanup (BUG 2) and world map operations."""

import sys
from unittest.mock import MagicMock

# Mock pygame before any module imports it
sys.modules["pygame"] = MagicMock()

from entities.animal import Animal  # noqa: E402
from engine.world import WorldMap  # noqa: E402


class TestDeadAnimalCleanup:
    """clean_dead_animals() removes corpses from the world map."""

    def _world_with_mixed_animals(self):
        """Create a world with a mix of alive and dead animals."""
        world = WorldMap(seed=42)
        # Clear generated animals so we control the list
        world.animals = []

        alive = [Animal("rabbit", x, 10) for x in range(10)]
        dead = [Animal("deer", x, 20) for x in range(5)]
        for a in dead:
            a.is_alive = False

        world.animals = alive + dead
        return world, len(alive), len(dead)

    def test_clean_dead_removes_all_corpses(self):
        """After clean_dead_animals(), only alive animals remain."""
        world, alive_count, dead_count = self._world_with_mixed_animals()
        assert len(world.animals) == alive_count + dead_count

        world.clean_dead_animals()

        assert len(world.animals) == alive_count
        assert all(a.is_alive for a in world.animals)

    def test_clean_dead_on_all_alive(self):
        """When all animals are alive, clean_dead_animals() is a no-op."""
        world = WorldMap(seed=42)
        world.animals = [Animal("rabbit", x, 10) for x in range(5)]
        original_count = len(world.animals)

        world.clean_dead_animals()

        assert len(world.animals) == original_count

    def test_clean_dead_on_all_dead(self):
        """When all animals are dead, clean_dead_animals() empties the list."""
        world = WorldMap(seed=42)
        world.animals = [Animal("rabbit", x, 10) for x in range(3)]
        for a in world.animals:
            a.is_alive = False

        world.clean_dead_animals()

        assert len(world.animals) == 0

    def test_clean_dead_on_empty_list(self):
        """clean_dead_animals() handles an empty list gracefully."""
        world = WorldMap(seed=42)
        world.animals = []

        world.clean_dead_animals()  # should not raise

        assert len(world.animals) == 0

    def test_take_damage_death_triggers_cleanup(self):
        """Killing an animal via take_damage sets is_alive to False."""
        animal = Animal("rabbit", 10, 10)
        assert animal.is_alive is True

        killed = animal.take_damage(999)
        assert killed is True
        assert animal.is_alive is False

    def test_integration_world_spawns_mixed_state(self):
        """World-spawned animals are all alive initially."""
        world = WorldMap(seed=42)
        assert all(a.is_alive for a in world.animals)
