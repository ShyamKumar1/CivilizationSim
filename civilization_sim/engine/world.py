import random
import math
from enum import Enum
from typing import Optional

import config
from entities.animal import Animal


class Biome(Enum):
    FOREST = "forest"
    PLAINS = "plains"
    MOUNTAINS = "mountains"
    SWAMP = "swamp"
    DESERT = "desert"


class Tile:
    """A single tile in the world map."""

    def __init__(self, tile_type: str, passable: bool,
                 resource: Optional[str] = None,
                 resource_amount: int = 0,
                 biome: Biome = Biome.PLAINS,
                 height: float = 0.5,
                 is_cave: bool = False):
        self.type = tile_type
        self.passable = passable
        self.resource = resource
        self.resource_amount = resource_amount
        self.biome = biome
        self.height = height
        self.is_cave = is_cave

    def to_dict(self) -> dict:
        return {
            "type": self.type,
            "passable": self.passable,
            "resource": self.resource,
            "resource_amount": self.resource_amount,
            "biome": self.biome.value,
            "height": self.height,
            "is_cave": self.is_cave,
        }


class WorldMap:
    """Procedurally generated tile-based world map."""

    def __init__(self, seed: Optional[int] = None):
        if seed is None:
            seed = random.randint(0, 2 ** 31)
        self.seed = seed
        self.rng = random.Random(seed)
        self.width = config.WORLD_WIDTH_TILES
        self.height = config.WORLD_HEIGHT_TILES
        self.tiles: list[list[Tile]] = []
        self.animals: list[Animal] = []
        self.river_tiles: set[tuple[int, int]] = set()
        self._generate()

    def _generate_height_map(self) -> list[list[float]]:
        """Generate a smooth height map using simple box-blur noise."""
        raw = [[self.rng.random() for _ in range(self.width)] for _ in range(self.height)]
        heights = [[0.0 for _ in range(self.width)] for _ in range(self.height)]
        for y in range(self.height):
            for x in range(self.width):
                total = 0.0
                count = 0
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        ny, nx = y + dy, x + dx
                        if 0 <= ny < self.height and 0 <= nx < self.width:
                            total += raw[ny][nx]
                            count += 1
                heights[y][x] = total / count
        return heights

    def _generate_river_path(self) -> set[tuple[int, int]]:
        """Generate a snake-like river path from top to bottom edge."""
        river = set()
        start_x = self.width // 2 + self.rng.randint(-5, 5)
        for y in range(self.height):
            wobble = int(math.sin(y * 0.3) * 3)
            cx = start_x + wobble
            for dx in (-1, 0, 1):
                river.add((cx + dx, y))
        return river

    def _is_near_water(self, x: int, y: int, river: set, dist: int = 3) -> bool:
        """Check if a tile is within dist tiles of water (edge or river)."""
        # Direct river hit
        if (x, y) in river:
            return True
        # Edge proximity
        if x < dist or x >= self.width - dist or y < dist or y >= self.height - dist:
            return True
        # Proximity to river
        for dy in range(-dist, dist + 1):
            for dx in range(-dist, dist + 1):
                if dx == 0 and dy == 0:
                    continue
                nx, ny = x + dx, y + dy
                if (nx, ny) in river:
                    return True
        return False

    def _generate(self) -> None:
        """Generate the world map procedurally with biomes, rivers, and caves."""
        # Step 1: Generate height map
        heights = self._generate_height_map()

        # Step 2: Generate river path
        self.river_tiles = self._generate_river_path()

        # Step 3: Force water at edges and river path (zero height)
        for y in range(self.height):
            for x in range(self.width):
                dist_to_edge = min(x, self.width - 1 - x, y, self.height - 1 - y)
                if dist_to_edge < 4 or (x, y) in self.river_tiles:
                    heights[y][x] = 0.0

        # Step 4: Create tiles with biome-aware generation
        self.tiles = []
        for y in range(self.height):
            row: list[Tile] = []
            for x in range(self.width):
                h = heights[y][x]
                dist_x = min(x, self.width - 1 - x)
                dist_y = min(y, self.height - 1 - y)
                dist_to_edge = min(dist_x, dist_y)

                # Edge water
                if dist_to_edge < 4:
                    tile = Tile("water", False, biome=Biome.PLAINS, height=h)
                # River
                elif (x, y) in self.river_tiles:
                    tile = Tile("water", False, biome=Biome.PLAINS, height=h)
                # Mountain peaks — impassable stone
                elif h > 0.85:
                    tile = Tile("stone", False, biome=Biome.MOUNTAINS, height=h)
                # Mountain slopes — passable dirt/grass
                elif h > 0.75:
                    tt = "dirt" if self.rng.random() < 0.5 else "grass"
                    tile = Tile(tt, True, biome=Biome.MOUNTAINS, height=h)
                # Swamp — near water, low elevation
                elif self._is_near_water(x, y, self.river_tiles) and h < 0.3:
                    tt = "water" if self.rng.random() < 0.4 else "grass"
                    tile = Tile(tt, tt != "water", biome=Biome.SWAMP, height=h)
                # Desert — far from water, mid elevation
                elif not self._is_near_water(x, y, self.river_tiles, dist=5) and 0.3 <= h <= 0.5:
                    tile = Tile("dirt", True, biome=Biome.DESERT, height=h)
                # Forest — mid-high elevation
                elif 0.4 <= h <= 0.7:
                    tile = Tile("grass", True, biome=Biome.FOREST, height=h)
                # Plains — everything else
                else:
                    tile = Tile("grass", True, biome=Biome.PLAINS, height=h)

                # Coastal transition (original logic preserved)
                if tile.type != "water" and dist_to_edge < 8 and self.rng.random() < 0.3:
                    if tile.biome != Biome.SWAMP:
                        tile = Tile("water", False, biome=tile.biome, height=h)

                row.append(tile)
            self.tiles.append(row)

        # Step 5: Generate caves on mountain peaks
        self._generate_caves()

        # Step 6: Scatter resources by biome
        self._scatter_resources()

        # Step 7: Clear starting zone
        self._clear_starting_zone()

        # Step 8: Spawn animals
        self._spawn_animals()

    def _generate_tile(self, x: int, y: int, river_center: int) -> Tile:
        """Legacy single-tile generation (kept for compatibility)."""
        dist_to_edge_x = min(x, self.width - 1 - x)
        dist_to_edge_y = min(y, self.height - 1 - y)
        dist_to_edge = min(dist_to_edge_x, dist_to_edge_y)
        if dist_to_edge < 4:
            return Tile("water", False)
        if abs(x - river_center) <= 1:
            river_turn = int(math.sin(y * 0.3) * 2)
            if abs(x - river_center) <= 1 + river_turn:
                return Tile("water", False)
        if dist_to_edge < 8:
            if self.rng.random() < 0.3:
                return Tile("water", False)
        r = self.rng.random()
        if r < 0.6:
            tile_type = "grass"
        elif r < 0.75:
            tile_type = "dirt"
        else:
            tile_type = "grass"
        return Tile(tile_type, True)

    def _generate_caves(self) -> None:
        """Generate 3-5 cave systems on mountain peaks with small connected rooms."""
        candidates = []
        for y in range(self.height):
            for x in range(self.width):
                tile = self.tiles[y][x]
                if tile.biome == Biome.MOUNTAINS and tile.height > 0.8 and not tile.passable:
                    candidates.append((x, y))
        if not candidates:
            return
        num_caves = min(self.rng.randint(3, 5), len(candidates))
        entrances = self.rng.sample(candidates, num_caves)
        for ex, ey in entrances:
            cave_room = [(ex, ey)]
            visited = {(ex, ey)}
            remaining = self.rng.randint(4, 7)
            frontier = [(ex, ey)]
            while remaining > 0 and frontier:
                self.rng.shuffle(frontier)
                cx, cy = frontier.pop(0)
                for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                    if remaining <= 0:
                        break
                    nx, ny = cx + dx, cy + dy
                    if (nx, ny) in visited:
                        continue
                    if not (0 <= nx < self.width and 0 <= ny < self.height):
                        continue
                    visited.add((nx, ny))
                    neighbor = self.tiles[ny][nx]
                    if neighbor.type in ("stone", "dirt", "grass"):
                        frontier.append((nx, ny))
                        cave_room.append((nx, ny))
                        remaining -= 1
                if remaining <= 0:
                    break
            for cx, cy in cave_room:
                self.tiles[cy][cx].is_cave = True
                self.tiles[cy][cx].passable = True
                self.tiles[cy][cx].type = "dirt"

    def _scatter_resources(self) -> None:
        """Scatter resources across the map — biome-aware."""
        for y in range(self.height):
            for x in range(self.width):
                tile = self.tiles[y][x]

                # Caves always have flint and mushrooms
                if tile.is_cave:
                    if self.rng.random() < 0.5:
                        tile.resource = "flint"
                        tile.resource_amount = self.rng.randint(2, 5)
                    if self.rng.random() < 0.6 and not tile.resource:
                        tile.resource = "mushrooms"
                        tile.resource_amount = self.rng.randint(1, 4)
                    continue

                # Swamp water tiles have fish
                if tile.type == "water" and tile.biome == Biome.SWAMP:
                    if self.rng.random() < 0.25:
                        tile.resource = "fish"
                        tile.resource_amount = self.rng.randint(2, 5)
                    continue

                if not tile.passable:
                    continue

                # Biome-specific scattering
                if tile.biome == Biome.FOREST:
                    if self.rng.random() < 0.30:
                        tile.type = "tree"
                        tile.passable = False
                        tile.resource = "wood"
                        tile.resource_amount = self.rng.randint(3, 8)
                    elif self.rng.random() < 0.10:
                        tile.resource = "mushrooms"
                        tile.resource_amount = self.rng.randint(1, 4)

                elif tile.biome == Biome.PLAINS:
                    if self.rng.random() < 0.10:
                        tile.type = "tree"
                        tile.passable = False
                        tile.resource = "wood"
                        tile.resource_amount = self.rng.randint(3, 8)
                    elif self.rng.random() < 0.12:
                        tile.resource = "berries"
                        tile.resource_amount = self.rng.randint(1, 4)

                elif tile.biome == Biome.MOUNTAINS:
                    if self.rng.random() < 0.40:
                        tile.resource = "stone"
                        tile.resource_amount = self.rng.randint(2, 6)
                    elif self.rng.random() < 0.15:
                        tile.resource = "flint"
                        tile.resource_amount = self.rng.randint(1, 3)

                elif tile.biome == Biome.SWAMP:
                    if self.rng.random() < 0.25:
                        tile.resource = "reeds"
                        tile.resource_amount = self.rng.randint(2, 5)

                elif tile.biome == Biome.DESERT:
                    if self.rng.random() < 0.10:
                        tile.resource = "cacti"
                        tile.resource_amount = self.rng.randint(1, 3)

                # Fallback: original generic scattering
                if not tile.resource:
                    if self.rng.random() < 0.18:
                        tile.type = "tree"
                        tile.passable = False
                        tile.resource = "wood"
                        tile.resource_amount = self.rng.randint(3, 8)
                    elif self.rng.random() < 0.04:
                        tile.resource = "stone"
                        tile.resource_amount = self.rng.randint(2, 6)
                    elif tile.type in ("grass", "dirt") and self.rng.random() < 0.08:
                        tile.resource = "berries"
                        tile.resource_amount = self.rng.randint(1, 4)

    def _clear_starting_zone(self) -> None:
        """Clear a radius around the center for starting area."""
        cx = self.width // 2
        cy = self.height // 2
        radius = 8

        for y in range(self.height):
            for x in range(self.width):
                dist = math.sqrt((x - cx) ** 2 + (y - cy) ** 2)
                if dist <= radius:
                    tile = self.tiles[y][x]
                    tile.type = "grass"
                    tile.passable = True
                    tile.resource = None
                    tile.resource_amount = 0
                    tile.biome = Biome.PLAINS

    def get_tile(self, x: int, y: int) -> Optional[Tile]:
        """Get tile at coordinates. Returns None if out of bounds."""
        if 0 <= x < self.width and 0 <= y < self.height:
            return self.tiles[y][x]
        return None

    def harvest_resource(self, x: int, y: int, amount: int = 1) -> Optional[str]:
        """Harvest from a tile. Returns resource type or None.

        Reduces resource_amount. Converts depleted trees to dirt.
        """
        tile = self.get_tile(x, y)
        if not tile or not tile.resource or tile.resource_amount <= 0:
            return None

        resource = tile.resource
        tile.resource_amount -= amount

        if tile.resource_amount <= 0:
            tile.resource = None
            tile.resource_amount = 0
            if tile.type == "tree":
                tile.type = "dirt"
                tile.passable = True

        return resource

    def get_resources_near(self, x: int, y: int, radius: int = 5) -> list[dict]:
        """Return list of {x, y, resource, amount} for tiles with resources in radius."""
        results = []
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                nx, ny = x + dx, y + dy
                tile = self.get_tile(nx, ny)
                if tile and tile.resource and tile.resource_amount > 0:
                    results.append({
                        "x": nx,
                        "y": ny,
                        "resource": tile.resource,
                        "amount": tile.resource_amount,
                    })
        return results

    def _spawn_animals(self) -> None:
        """Spawn animals across the map on appropriate terrain."""
        self.animals = []

        # Rabbits (60) — anywhere passable
        for _ in range(60):
            x = self.rng.randint(5, self.width - 5)
            y = self.rng.randint(5, self.height - 5)
            if self.is_passable(x, y):
                self.animals.append(Animal("rabbit", x, y))

        # Deer (15) — anywhere passable
        for _ in range(15):
            x = self.rng.randint(5, self.width - 5)
            y = self.rng.randint(5, self.height - 5)
            if self.is_passable(x, y):
                self.animals.append(Animal("deer", x, y))

        # Wolves (8) — anywhere passable
        for _ in range(8):
            x = self.rng.randint(5, self.width - 5)
            y = self.rng.randint(5, self.height - 5)
            if self.is_passable(x, y):
                self.animals.append(Animal("wolf", x, y))

        # Goats (15) — on mountain slopes
        for _ in range(15):
            x = self.rng.randint(5, self.width - 5)
            y = self.rng.randint(5, self.height - 5)
            tile = self.get_tile(x, y)
            if tile and tile.biome == Biome.MOUNTAINS and tile.passable:
                self.animals.append(Animal("goat", x, y))

        # Frogs (20) — near swamp water
        for _ in range(20):
            x = self.rng.randint(5, self.width - 5)
            y = self.rng.randint(5, self.height - 5)
            tile = self.get_tile(x, y)
            if tile and tile.biome == Biome.SWAMP and tile.passable:
                self.animals.append(Animal("frog", x, y))

        # Snakes (10) — in desert
        for _ in range(10):
            x = self.rng.randint(5, self.width - 5)
            y = self.rng.randint(5, self.height - 5)
            tile = self.get_tile(x, y)
            if tile and tile.biome == Biome.DESERT and tile.passable:
                self.animals.append(Animal("snake", x, y))

        # Fish (30) — in river tiles
        for _ in range(30):
            x = self.rng.randint(5, self.width - 5)
            y = self.rng.randint(5, self.height - 5)
            if (x, y) in self.river_tiles:
                self.animals.append(Animal("fish", x, y))

    def clean_dead_animals(self) -> None:
        """Remove dead animals from the list so they don't accumulate forever."""
        self.animals = [a for a in self.animals if a.is_alive]

    def get_animals_near(self, x: int, y: int, radius: int = 8) -> list[Animal]:
        """Return living animals within radius of a position."""
        return [
            a for a in self.animals if a.is_alive
            and abs(a.x - x) <= radius and abs(a.y - y) <= radius
        ]

    def is_passable(self, x: int, y: int) -> bool:
        """Check if a tile is passable."""
        tile = self.get_tile(x, y)
        return tile is not None and tile.passable
