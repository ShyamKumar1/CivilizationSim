"""Ecology system — plant regrowth, predator-prey dynamics, breeding, and starvation.

Manages natural resource regeneration and wildlife population dynamics.
Runs as a tick-based manager in the simulation loop.

Config constants needed in config.py:
    ECOLOGY_BERRY_REGROW_MIN = 300
    ECOLOGY_BERRY_REGROW_MAX = 500
    ECOLOGY_TREE_SPREAD_INTERVAL = 200
    ECOLOGY_TREE_SPREAD_CHANCE = 0.05
    ECOLOGY_MAX_TREE_DENSITY = 0.25
    ECOLOGY_PREDATOR_RANGE = 5
    ECOLOGY_WOLF_STARVE_THRESHOLD = 400
    ECOLOGY_BREED_RANGE = 5
    ECOLOGY_BREED_INTERVAL = 600
    ECOLOGY_RABBIT_BREED_CHANCE = 0.10
    ECOLOGY_DEER_PREFER_RANGE = 3
    ECOLOGY_MIN_POPULATION = 10
"""

import random

import config

try:
    from renderer.hud import add_event
except ImportError:
    def add_event(message: str) -> None:
        pass


class EcologyManager:
    """Manages plant regrowth, predator-prey dynamics, breeding, and starvation.

    Tracks regrowth timers for harvested berry tiles, tree seed spread,
    wolf hunting behaviour, rabbit breeding, deer migration, and animal
    starvation. Exposes a ``_respawn_boost`` flag for the simulation loop
    to use when the total animal population drops critically low.
    """

    def __init__(self) -> None:
        #: {(x, y): tick} — tick when a harvested berry tile should regrow
        self._regrowth_timers: dict[tuple[int, int], int] = {}
        #: set[(x, y)] — berry positions recorded at end of previous tick
        self._prev_berry_positions: set[tuple[int, int]] = set()
        #: {id(animal): hunger_counter} — per-animal hunger tracking
        self._animal_hunger: dict[int, int] = {}
        #: {animal_type: ticks_since_last_breed_check}
        self._breed_cooldown: dict[str, int] = {}
        #: Flag read by main.py to double the animal respawn rate
        self._respawn_boost = False

    # ── Public API ────────────────────────────────────────────────────

    def tick(self, characters: list, world_map, time_engine) -> None:
        """Run all ecology subsystems for one simulation tick.

        Called from ``run_simulation_tick()`` in main.py.  Delegates to
        six sub-methods that must be called in dependency-safe order.
        Seasonal modifiers affect regrowth, breeding, and tree spread rates.
        """
        season = time_engine.season
        # Store seasonal modifiers for sub-methods
        if season == 0:  # Spring
            self._berry_mult = config.ECOLOGY_SPRING_BERRY_REGROW_MULT
            self._breed_mult = config.ECOLOGY_SPRING_BREED_MULT
            self._tree_mult = config.ECOLOGY_SPRING_TREE_SPREAD_MULT
        elif season == 1:  # Summer
            self._berry_mult = config.ECOLOGY_SUMMER_BERRY_REGROW_MULT
            self._breed_mult = 1.0
            self._tree_mult = 1.0
        elif season == 2:  # Autumn
            self._berry_mult = config.ECOLOGY_AUTUMN_BERRY_REGROW_MULT
            self._breed_mult = 0.5
            self._tree_mult = 0.5
        else:  # Winter
            self._berry_mult = config.ECOLOGY_WINTER_BERRY_REGROW_MULT
            self._breed_mult = config.ECOLOGY_WINTER_BREED_MULT
            self._tree_mult = config.ECOLOGY_WINTER_TREE_SPREAD_MULT

        self._regrow_resources(world_map, time_engine)
        self._spread_trees(world_map, time_engine)
        self._predator_prey(world_map, time_engine)
        self._breed_animals(world_map, time_engine)
        self._starve_animals(world_map, time_engine)
        self._check_overhunting(world_map)

        # Increment every type's breed cooldown by one each tick
        for atype in list(self._breed_cooldown):
            self._breed_cooldown[atype] += 1

    # ── Plant regrowth ────────────────────────────────────────────────

    def _regrow_resources(self, world_map, time_engine) -> None:
        """Restore berries on harvested tiles after a configurable delay.

        Tracks which tiles had berries at the end of each tick.  When a
        previously-berry tile is found depleted, a regrow timer is
        scheduled.  Expired timers restore the resource.
        """
        # 1.  Process expired timers — restore the berry resource
        expired: list[tuple[int, int]] = []
        for (x, y), timer_data in self._regrowth_timers.items():
            # Handle both old (int) and new (tuple) formats
            if isinstance(timer_data, tuple):
                regrow_tick, amount = timer_data
            else:
                regrow_tick, amount = timer_data, random.randint(2, 5)
            if time_engine.total_ticks >= regrow_tick:
                tile = world_map.get_tile(x, y)
                if tile and tile.resource is None:
                    tile.resource = "berries"
                    tile.resource_amount = amount
                expired.append((x, y))

        for pos in expired:
            del self._regrowth_timers[pos]

        # 2.  Snapshot current berry positions
        current: set[tuple[int, int]] = set()
        for y in range(world_map.height):
            for x in range(world_map.width):
                tile = world_map.get_tile(x, y)
                if tile and tile.resource == "berries":
                    current.add((x, y))

        # 3.  Detect newly depleted tiles and schedule regrow timers
        if self._prev_berry_positions:
            newly_depleted = self._prev_berry_positions - current
            for pos in newly_depleted:
                if pos not in self._regrowth_timers:
                    base_min = config.ECOLOGY_BERRY_REGROW_MIN
                    base_max = config.ECOLOGY_BERRY_REGROW_MAX
                    if self._berry_mult == 0:
                        continue  # winter: no regrowth
                    regrow_tick = time_engine.total_ticks + int(
                        random.randint(base_min, base_max) / self._berry_mult
                    )
                    # Extra berries in summer, fewer in autumn
                    amount = random.randint(2, 5)
                    if time_engine.season == 1:  # summer bounty
                        amount = random.randint(3, 7)
                    self._regrowth_timers[pos] = (regrow_tick, amount)

        self._prev_berry_positions = current

    # ── Tree spread ───────────────────────────────────────────────────

    def _spread_trees(self, world_map, time_engine) -> None:
        """Trees spread to adjacent grass/dirt tiles at fixed intervals.

        Runs every ``ECOLOGY_TREE_SPREAD_INTERVAL`` ticks.  Each tree
        tile has a ``ECOLOGY_TREE_SPREAD_CHANCE`` to convert one adjacent
        grass/dirt tile into a new tree.  Total tree coverage is capped
        at ``ECOLOGY_MAX_TREE_DENSITY`` of all non-water tiles.
        """
        if time_engine.total_ticks % config.ECOLOGY_TREE_SPREAD_INTERVAL != 0:
            return

        # Seasonal multiplier: trees spread faster in spring, slower in winter
        spread_chance = config.ECOLOGY_TREE_SPREAD_CHANCE * self._tree_mult
        land_tiles = 0
        tree_tiles = 0
        for y in range(world_map.height):
            for x in range(world_map.width):
                tile = world_map.get_tile(x, y)
                if tile and tile.type != "water":
                    land_tiles += 1
                if tile and tile.type == "tree":
                    tree_tiles += 1

        max_trees = int(land_tiles * config.ECOLOGY_MAX_TREE_DENSITY)
        if tree_tiles >= max_trees:
            return

        # Each existing tree attempts to spread
        for y in range(world_map.height):
            for x in range(world_map.width):
                tile = world_map.get_tile(x, y)
                if not tile or tile.type != "tree":
                    continue
                if random.random() > spread_chance:
                    continue

                # Gather adjacent grass/dir neighbors
                neighbours: list[tuple[int, int]] = []
                for dy, dx in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                    nt = world_map.get_tile(x + dx, y + dy)
                    if nt and nt.type in ("grass", "dirt"):
                        neighbours.append((x + dx, y + dy))

                if not neighbours:
                    continue

                sx, sy = random.choice(neighbours)
                st = world_map.get_tile(sx, sy)
                st.type = "tree"
                st.passable = False
                st.resource = "wood"
                st.resource_amount = random.randint(3, 8)
                tree_tiles += 1
                if tree_tiles >= max_trees:
                    return

    # ── Predator-prey + deer migration ────────────────────────────────

    def _predator_prey(self, world_map, time_engine) -> None:
        """Wolves hunt rabbits; deer migrate toward grass near trees.

        Wolf behaviour
        --------------
        Hunger increases by 1 each tick (tracked per wolf via
        ``_animal_hunger``).  Wolves search for the nearest rabbit
        within ``ECOLOGY_PREDATOR_RANGE`` tiles.  If adjacent, the
        rabbit is killed and the wolf's hunger resets to 0.  Otherwise
        the wolf moves one step toward the rabbit.

        Deer migration
        --------------
        Deer move toward grass tiles that have at least one tree within
        ``ECOLOGY_DEER_PREFER_RANGE`` tiles, simulating a preference
        for forest-edge grazing habitat.
        """
        # ─── Wolf hunting ───────────────────────────────────────────
        wolves = [a for a in world_map.animals if a.is_alive and a.type == "wolf"]
        rabbits = [a for a in world_map.animals if a.is_alive and a.type == "rabbit"]

        if wolves and rabbits:
            for wolf in wolves:
                wid = id(wolf)
                self._animal_hunger[wid] = self._animal_hunger.get(wid, 0) + 1

                # Nearest rabbit within range
                nearest = None
                nearest_dist = 9999
                for rabbit in rabbits:
                    if not rabbit.is_alive:
                        continue
                    d = abs(wolf.x - rabbit.x) + abs(wolf.y - rabbit.y)
                    if d <= config.ECOLOGY_PREDATOR_RANGE and d < nearest_dist:
                        nearest = rabbit
                        nearest_dist = d

                if nearest is None:
                    continue

                if nearest_dist <= 1:
                    # Catch and eat — kill rabbit, reset wolf hunger
                    nearest.is_alive = False
                    self._animal_hunger[wid] = 0
                    add_event("A wolf has caught a rabbit!")
                else:
                    # Move one step toward the nearest rabbit
                    dx = 1 if nearest.x > wolf.x else -1 if nearest.x < wolf.x else 0
                    dy = 1 if nearest.y > wolf.y else -1 if nearest.y < wolf.y else 0
                    if dx != 0 and world_map.is_passable(wolf.x + dx, wolf.y):
                        wolf.x += dx
                    elif dy != 0 and world_map.is_passable(wolf.x, wolf.y + dy):
                        wolf.y += dy

        # ─── Deer migration ─────────────────────────────────────────
        deer_list = [a for a in world_map.animals if a.is_alive and a.type == "deer"]
        if not deer_list:
            return

        # Build a list of grass tiles that have a tree nearby
        preferred: list[tuple[int, int]] = []
        for y in range(world_map.height):
            for x in range(world_map.width):
                tile = world_map.get_tile(x, y)
                if not tile or tile.type != "grass":
                    continue
                has_tree = False
                for dy in range(-config.ECOLOGY_DEER_PREFER_RANGE,
                                 config.ECOLOGY_DEER_PREFER_RANGE + 1):
                    for dx in range(-config.ECOLOGY_DEER_PREFER_RANGE,
                                     config.ECOLOGY_DEER_PREFER_RANGE + 1):
                        if dx == 0 and dy == 0:
                            continue
                        nt = world_map.get_tile(x + dx, y + dy)
                        if nt and nt.type == "tree":
                            has_tree = True
                            break
                    if has_tree:
                        break
                if has_tree:
                    preferred.append((x, y))

        if not preferred:
            return

        for deer in deer_list:
            target = min(
                preferred,
                key=lambda t: abs(deer.x - t[0]) + abs(deer.y - t[1]),
            )
            dist = abs(deer.x - target[0]) + abs(deer.y - target[1])
            if dist <= 1:
                continue  # already at a preferred tile

            dx = 1 if target[0] > deer.x else -1 if target[0] < deer.x else 0
            dy = 1 if target[1] > deer.y else -1 if target[1] < deer.y else 0
            if dx != 0 and world_map.is_passable(deer.x + dx, deer.y):
                deer.x += dx
            elif dy != 0 and world_map.is_passable(deer.x, deer.y + dy):
                deer.y += dy

    # ── Animal breeding ──────────────────────────────────────────────

    def _breed_animals(self, world_map, time_engine) -> None:
        """Rabbits breed in groups every ``ECOLOGY_BREED_INTERVAL`` ticks.

        Rabbits within ``ECOLOGY_BREED_RANGE`` of each other are
        clustered.  Each cluster of 2+ rabbits has a
        ``ECOLOGY_RABBIT_BREED_CHANCE`` of spawning a baby rabbit on a
        nearby passable tile when the interval fires.
        """
        atype = "rabbit"
        if atype not in self._breed_cooldown:
            self._breed_cooldown[atype] = 0

        cd = self._breed_cooldown[atype]
        if cd < config.ECOLOGY_BREED_INTERVAL:
            return

        self._breed_cooldown[atype] = 0

        rabbits = [a for a in world_map.animals if a.is_alive and a.type == "rabbit"]
        if len(rabbits) < 2:
            return

        # Cluster rabbits by proximity (simple BFS)
        unvisited = set(id(r) for r in rabbits)
        rabbit_by_id = {id(r): r for r in rabbits}
        clusters: list[list] = []

        while unvisited:
            start_id = next(iter(unvisited))
            cluster = [rabbit_by_id[start_id]]
            unvisited.remove(start_id)

            changed = True
            while changed:
                changed = False
                for rid in list(unvisited):
                    r = rabbit_by_id[rid]
                    for cr in cluster:
                        if abs(r.x - cr.x) + abs(r.y - cr.y) <= config.ECOLOGY_BREED_RANGE:
                            cluster.append(r)
                            unvisited.remove(rid)
                            changed = True
                            break
            clusters.append(cluster)

        # Each cluster of 2+ rabbits may breed (seasonal multiplier)
        for cluster in clusters:
            if len(cluster) < 2:
                continue
            breed_chance = config.ECOLOGY_RABBIT_BREED_CHANCE * self._breed_mult
            if random.random() >= breed_chance:
                continue

            parent = random.choice(cluster)
            # Try up to 10 positions around the parent for a spawn spot
            for _ in range(10):
                bx = parent.x + random.randint(-2, 2)
                by = parent.y + random.randint(-2, 2)
                if world_map.is_passable(bx, by):
                    from entities.animal import Animal
                    baby = Animal("rabbit", bx, by)
                    world_map.animals.append(baby)
                    add_event(f"A baby rabbit is born at ({bx}, {by})!")
                    break

    # ── Starvation ────────────────────────────────────────────────────

    def _starve_animals(self, world_map, time_engine) -> None:
        """Increment hunger for herbivores; kill animals past the threshold.

        Herbivore hunger (rabbits, deer) increases by 1 per tick and
        resets to 0 when the animal is standing on a grass or berry
        tile (representing grazing/browsing).

        Wolf hunger is managed by ``_predator_prey`` — it is already
        incremented there, so this method only checks the threshold.

        Any animal (wolf, rabbit, deer) whose hunger exceeds
        ``ECOLOGY_WOLF_STARVE_THRESHOLD`` dies and is removed from the
        tracking dict.
        """
        dead_ids: list[int] = []

        for animal in world_map.animals:
            if not animal.is_alive:
                continue
            aid = id(animal)

            if animal.type in ("rabbit", "deer"):
                # Herbivore: increment hunger, reset if grazing
                hunger = self._animal_hunger.get(aid, 0) + 1

                tile = world_map.get_tile(animal.x, animal.y)
                if tile and (tile.type == "grass" or tile.resource == "berries"):
                    hunger = 0

                self._animal_hunger[aid] = hunger

            # Starvation check applies to ALL animal types
            hunger = self._animal_hunger.get(aid, 0)
            if hunger > config.ECOLOGY_WOLF_STARVE_THRESHOLD:
                animal.is_alive = False
                dead_ids.append(aid)
                add_event(f"A {animal.type} has starved to death.")

        for aid in dead_ids:
            self._animal_hunger.pop(aid, None)

    # ── Overhunting protection ────────────────────────────────────────

    def _check_overhunting(self, world_map) -> None:
        """Enable respawn boost when total animal population is critically low.

        Sets ``_respawn_boost = True`` when the number of living animals
        drops below ``ECOLOGY_MIN_POPULATION``.  The main simulation
        loop reads this flag to double the natural respawn rate.
        """
        alive = sum(1 for a in world_map.animals if a.is_alive)
        self._respawn_boost = alive < config.ECOLOGY_MIN_POPULATION
