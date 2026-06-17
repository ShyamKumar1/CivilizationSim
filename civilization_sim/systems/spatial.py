"""SpatialManager — chunk-based spatial optimization for the simulation.

Required config constants (add to config.py)::

    CHUNK_SIZE = 20
    BUBBLE_RANGE = 15
    LOD_NEAR = 30
    LOD_MEDIUM = 50
    LOD_NEAR_INTERVAL = 1
    LOD_MEDIUM_INTERVAL = 3
    LOD_FAR_INTERVAL = 5
"""

import config


class SpatialManager:
    """Divides the world into chunks for spatial queries, groups nearby
    characters into activity bubbles, and manages LOD-based update skipping.

    Call ``tick()`` at the start of ``run_simulation_tick()`` to refresh
    active chunks.  Call ``tag_update_frequency()`` from the render loop
    where camera coordinates are available.
    """

    def __init__(self):
        self.chunk_size = config.CHUNK_SIZE
        self.chunks_x = config.WORLD_WIDTH_TILES // self.chunk_size + 1
        self.chunks_y = config.WORLD_HEIGHT_TILES // self.chunk_size + 1
        self._active_chunks: set[tuple[int, int]] = set()
        self._update_counters: dict[int, int] = {}

    # ── tick interface (matches TribeManager / EconomyManager pattern) ──

    def tick(self, characters: list, world_map, time_engine) -> None:
        """Refresh active chunks and process per-tick spatial bookkeeping.

        Called at the start of ``run_simulation_tick()``.  Does **not**
        receive camera coordinates; call ``tag_update_frequency()``
        separately from the render loop when camera position is known.
        """
        self.update_active_chunks(characters)

    # ── Chunk system ──────────────────────────────────────────────────

    def get_chunk(self, x: int, y: int) -> tuple[int, int]:
        """Return the chunk coordinates for a world position ``(x, y)``."""
        return (x // self.chunk_size, y // self.chunk_size)

    def update_active_chunks(self, characters: list) -> None:
        """Clear and rebuild the active-chunk set from living positions."""
        self._active_chunks.clear()
        for c in characters:
            if c.is_alive:
                self._active_chunks.add(self.get_chunk(c.x, c.y))

    def is_chunk_active(self, cx: int, cy: int) -> bool:
        """Return True if chunk ``(cx, cy)`` contains at least one living character."""
        return (cx, cy) in self._active_chunks

    def is_chunk_empty(self, cx: int, cy: int) -> bool:
        """Return True if chunk ``(cx, cy)`` contains no living characters."""
        return (cx, cy) not in self._active_chunks

    # ── Activity bubbles ─────────────────────────────────────────────

    def get_bubbles(self, characters: list) -> list[dict]:
        """Group living characters within ``BUBBLE_RANGE`` into bubbles.

        Uses a grid-based spatial hash (cell size = BUBBLE_RANGE) and
        flood-fill over occupied cells → **O(n)** total complexity.

        Each returned bubble dict::

            {"center": (avg_x, avg_y),
             "characters": [Character, ...],
             "world_desc": str}
        """
        bucket_range = config.BUBBLE_RANGE
        # 1. Assign characters to grid cells of size BUBBLE_RANGE
        grid: dict[tuple[int, int], list] = {}
        for c in characters:
            if not c.is_alive:
                continue
            gx = c.x // bucket_range
            gy = c.y // bucket_range
            grid.setdefault((gx, gy), []).append(c)

        # 2. Flood-fill over adjacent occupied cells to form bubbles
        visited: set[tuple[int, int]] = set()
        bubbles: list[dict] = []

        for start_cell in grid:
            if start_cell in visited:
                continue
            # BFS over cells that share an edge (8-directional within ±1)
            queue = [start_cell]
            visited.add(start_cell)
            merged_chars: list = []
            while queue:
                cell = queue.pop(0)
                merged_chars.extend(grid[cell])
                gx, gy = cell
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        if dx == 0 and dy == 0:
                            continue
                        nx, ny = gx + dx, gy + dy
                        neighbor = (nx, ny)
                        if neighbor in grid and neighbor not in visited:
                            visited.add(neighbor)
                            queue.append(neighbor)

            # Deduplicate by object identity
            seen_ids: set[int] = set()
            unique: list = []
            for ch in merged_chars:
                cid = id(ch)
                if cid not in seen_ids:
                    seen_ids.add(cid)
                    unique.append(ch)

            if not unique:
                continue

            avg_x = sum(ch.x for ch in unique) / len(unique)
            avg_y = sum(ch.y for ch in unique) / len(unique)
            world_desc = self._describe_location(int(avg_x), int(avg_y))
            bubbles.append({
                "center": (avg_x, avg_y),
                "characters": unique,
                "world_desc": world_desc,
            })

        return bubbles

    def get_bubble_for(self, character, bubbles: list[dict]) -> dict | None:
        """Return the bubble *character* belongs to, or None."""
        for bubble in bubbles:
            if character in bubble["characters"]:
                return bubble
        return None

    # ── LOD system ───────────────────────────────────────────────────

    def tag_update_frequency(self, characters: list, world_map,
                             camera_x: int, camera_y: int) -> None:
        """Tag entities with LOD intervals based on distance from camera.

        Uses Chebyshev distance (``max(|dx|, |dy|)``) from the camera
        centre ``(camera_x, camera_y)`` **in tile coordinates**.

        * ``< LOD_NEAR`` (30)  → update every tick (interval 1)
        * ``< LOD_MEDIUM`` (50) → update every 3 ticks
        * ``>= LOD_MEDIUM`` (50) → update every 5 ticks

        Animals beyond ``LOD_MEDIUM`` additionally get
        ``_skip_movement = True`` so they only track alive/dead state.
        """
        near = config.LOD_NEAR
        medium = config.LOD_MEDIUM

        for c in characters:
            if not c.is_alive:
                continue
            dist = max(abs(c.x - camera_x), abs(c.y - camera_y))
            if dist < near:
                c._lod_update_interval = config.LOD_NEAR_INTERVAL       # 1
            elif dist < medium:
                c._lod_update_interval = config.LOD_MEDIUM_INTERVAL     # 3
            else:
                c._lod_update_interval = config.LOD_FAR_INTERVAL        # 5

        for animal in world_map.animals:
            if not animal.is_alive:
                continue
            dist = max(abs(animal.x - camera_x), abs(animal.y - camera_y))
            if dist < near:
                animal._lod_update_interval = config.LOD_NEAR_INTERVAL
                animal._skip_movement = False
            elif dist < medium:
                animal._lod_update_interval = config.LOD_MEDIUM_INTERVAL
                animal._skip_movement = False
            else:
                animal._lod_update_interval = config.LOD_FAR_INTERVAL
                animal._skip_movement = True

    def should_update(self, entity, current_tick: int) -> bool:
        """Return True if *entity* should be processed on *current_tick*.

        Entities with interval 1 always return True.  For others, returns
        True when enough ticks have elapsed since the last recorded update
        and records the tick so the next call returns False.
        """
        interval = getattr(entity, "_lod_update_interval", 1)
        if interval <= 1:
            return True
        last = self._update_counters.get(id(entity), -1)
        if current_tick - last >= interval:
            self._update_counters[id(entity)] = current_tick
            return True
        return False

    # ── Internal helpers ─────────────────────────────────────────────

    @staticmethod
    def _describe_location(x: int, y: int) -> str:
        """Build a compact position descriptor for a bubble's centre.

        Returns something like ``"Chunk (1, 2) at centre (25, 42)"``.
        The main loop may replace this with a richer environment context.
        """
        chunk = (x // config.CHUNK_SIZE, y // config.CHUNK_SIZE)
        return f"Chunk {chunk} at centre ({x}, {y})"
