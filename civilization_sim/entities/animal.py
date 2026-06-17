import random
from typing import Optional


ANIMAL_TYPES = {
    "rabbit": {
        "hp": 3,
        "speed": 2,
        "drops": {"raw_meat": 1, "fur": 1},
        "color": (180, 140, 120),
        "size": 4,
    },
    "deer": {
        "hp": 8,
        "speed": 3,
        "drops": {"raw_meat": 4, "fur": 3},
        "color": (160, 120, 80),
        "size": 6,
    },
    "wolf": {
        "hp": 12,
        "speed": 4,
        "drops": {"raw_meat": 3, "fur": 2, "bone": 2},
        "color": (80, 70, 70),
        "size": 7,
    },
    "goat": {
        "hp": 10,
        "speed": 3,
        "drops": {"raw_meat": 3, "fur": 2, "bone": 2},
        "color": (180, 170, 160),
        "size": 5,
    },
    "frog": {
        "hp": 1,
        "speed": 1,
        "drops": {"raw_meat": 1},
        "color": (80, 160, 80),
        "size": 2,
    },
    "snake": {
        "hp": 2,
        "speed": 2,
        "drops": {"raw_meat": 1, "bone": 1},
        "color": (140, 120, 60),
        "size": 3,
    },
    "fish": {
        "hp": 1,
        "speed": 1,
        "drops": {"raw_fish": 1},
        "color": (120, 160, 200),
        "size": 2,
    },
}


class Animal:
    """A wild animal in the world that characters can hunt."""

    def __init__(self, animal_type: str, x: int, y: int):
        self.type = animal_type
        self.x = x
        self.y = y
        traits = ANIMAL_TYPES[animal_type]
        self.hp = traits["hp"]
        self.max_hp = traits["hp"]
        self.speed = traits["speed"]
        self.color = traits["color"]
        self.size = traits["size"]
        self.is_alive = True
        self.move_cooldown = 0

    @property
    def drops(self) -> dict[str, int]:
        return dict(ANIMAL_TYPES[self.type]["drops"])

    def take_damage(self, amount: int) -> bool:
        """Reduce HP. Returns True if killed."""
        self.hp -= amount
        if self.hp <= 0:
            self.is_alive = False
            return True
        return False

    def update(self, world_map) -> None:
        """Move the animal randomly within passable terrain."""
        if not self.is_alive or self.move_cooldown > 0:
            self.move_cooldown -= 1
            return

        # Move in a random direction
        for _ in range(self.speed):
            dx = random.choice([-1, 0, 1])
            dy = random.choice([-1, 0, 1])
            if dx == 0 and dy == 0:
                continue
            nx, ny = self.x + dx, self.y + dy
            if world_map.is_passable(nx, ny):
                self.x, self.y = nx, ny
                break

        # Reset cooldown (ticks between moves)
        self.move_cooldown = random.randint(5, 15)
