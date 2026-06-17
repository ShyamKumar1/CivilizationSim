import math
import random

import pygame

import config

# Module-level particle system
_particles: list[dict] = []


def spawn_gather_sparkles(world_x: int, world_y: int, color: tuple) -> None:
    """Spawn sparkle particles at a world position (e.g., on gather success)."""
    if not config.PARTICLES_ENABLED:
        return
    count = config.GATHER_SPARKLE_COUNT
    for _ in range(count):
        angle = random.uniform(0, 2 * math.pi)
        speed = random.uniform(0.5, 2.0)
        _particles.append({
            "x": float(world_x),
            "y": float(world_y),
            "vx": math.cos(angle) * speed,
            "vy": math.sin(angle) * speed - 0.5,
            "color": color,
            "alpha": 255,
            "life": 20,
            "max_life": 20,
        })


def _spawn_fire_embers(screen_x: int, screen_y: int) -> None:
    """Spawn ember particles for a single fire."""
    if not config.PARTICLES_ENABLED:
        return
    for _ in range(config.FIRE_EMBER_COUNT):
        _particles.append({
            "x": float(screen_x),
            "y": float(screen_y),
            "vx": random.uniform(-0.4, 0.4),
            "vy": random.uniform(-1.5, -0.3),
            "color": random.choice([(255, 160, 20), (255, 100, 10), (255, 200, 50)]),
            "alpha": 255,
            "life": 15,
            "max_life": 15,
        })


def render_particles(surface: pygame.Surface, camera_x: int, camera_y: int) -> None:
    """Update and render all particles."""
    ts = config.TILE_SIZE
    for i in reversed(range(len(_particles))):
        p = _particles[i]
        p["x"] += p["vx"]
        p["y"] += p["vy"]
        p["life"] -= 1
        if p["life"] <= 0:
            del _particles[i]
            continue
        ratio = p["life"] / p["max_life"]
        alpha = int(p["alpha"] * ratio)
        if alpha <= 0:
            del _particles[i]
            continue
        sx = int(p["x"] * ts + ts // 2 - camera_x)
        sy = int(p["y"] * ts + ts // 2 - camera_y)
        if 0 <= sx < config.SCREEN_WIDTH and 0 <= sy < config.SCREEN_HEIGHT:
            c = p["color"]
            color = (c[0], c[1], c[2], alpha)
            particle_surf = pygame.Surface((3, 3), pygame.SRCALPHA)
            particle_surf.fill(color)
            surface.blit(particle_surf, (sx - 1, sy - 1))


def render_characters(surface: pygame.Surface, characters: list,
                      camera_x: int, camera_y: int,
                      selected_char, font: pygame.font.Font) -> None:
    ts = config.TILE_SIZE
    for char in characters:
        if not char.is_alive:
            continue

        screen_x = char.x * ts - camera_x
        screen_y = char.y * ts - camera_y

        if (screen_x < -ts or screen_x > config.SCREEN_WIDTH + ts
                or screen_y < -ts or screen_y > config.SCREEN_HEIGHT + ts):
            continue

        if char.age_years < 12:
            color = (100, 200, 100)
        elif char.sex == "male":
            color = (80, 130, 220)
        else:
            color = (220, 120, 160)

        center_x = screen_x + ts // 2
        center_y = screen_y + ts // 2 - ts // 4

        # Shadow
        shadow_y = center_y + 10
        shadow_surf = pygame.Surface((14, 6), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow_surf, (0, 0, 0, 80), (0, 0, 14, 6))
        surface.blit(shadow_surf, (center_x - 7, shadow_y))

        # Body rectangle
        body_rect = pygame.Rect(center_x - 3, center_y + 1, 6, 10)
        pygame.draw.rect(surface, color, body_rect)
        pygame.draw.rect(surface, (0, 0, 0), body_rect, 1)

        # Arms
        arm_dx = 4
        pygame.draw.line(surface, color,
                         (center_x - 3, center_y + 3),
                         (center_x - 3 - arm_dx, center_y + 8), 2)
        pygame.draw.line(surface, color,
                         (center_x + 3, center_y + 3),
                         (center_x + 3 + arm_dx, center_y + 8), 2)

        # Head circle
        head_center = (center_x, center_y - 2)
        pygame.draw.circle(surface, color, head_center, 6)
        pygame.draw.circle(surface, (0, 0, 0), head_center, 6, 1)

        # Eyes (on head)
        eye_color = (0, 0, 0)
        pygame.draw.circle(surface, eye_color, (center_x - 2, center_y - 3), 1)
        pygame.draw.circle(surface, eye_color, (center_x + 2, center_y - 3), 1)

        # Pregnancy indicator
        if char.is_pregnant:
            pygame.draw.circle(surface, (255, 255, 255),
                               (center_x, center_y + 6), 2)

        # Selection ring
        if selected_char and char.name == selected_char.name:
            pygame.draw.circle(surface, config.COLOR_HIGHLIGHT, head_center, 9, 2)

        # Mood portrait
        portrait_x = screen_x + ts // 2
        portrait_y = screen_y - 8

        mood_color_map = {
            "happy": (80, 200, 100),
            "content": (80, 200, 100),
            "sad": (100, 140, 220),
            "depressed": (100, 140, 220),
            "angry": (220, 80, 80),
        }
        mood_color = mood_color_map.get(char.mood, (180, 180, 180))

        portrait_center = (portrait_x, portrait_y)
        pygame.draw.circle(surface, mood_color, portrait_center, 6)
        pygame.draw.circle(surface, (0, 0, 0), portrait_center, 6, 1)

        pygame.draw.circle(surface, (255, 255, 255), (portrait_x - 2, portrait_y - 2), 1)
        pygame.draw.circle(surface, (255, 255, 255), (portrait_x + 2, portrait_y - 2), 1)

        mouth_rect = pygame.Rect(portrait_x - 3, portrait_y + 1, 6, 3)
        if char.mood in ("happy", "content"):
            pygame.draw.arc(surface, (255, 255, 255), mouth_rect,
                            math.pi * 0.1, math.pi * 0.9, 1)
        elif char.mood in ("sad", "depressed"):
            pygame.draw.arc(surface, (255, 255, 255), mouth_rect,
                            math.pi * 1.1, math.pi * 1.9, 1)
        elif char.mood == "angry":
            pygame.draw.line(surface, (255, 255, 255),
                             (portrait_x - 2, portrait_y + 2),
                             (portrait_x + 2, portrait_y + 2))
            pygame.draw.line(surface, (255, 0, 0),
                             (portrait_x - 4, portrait_y - 4),
                             (portrait_x - 1, portrait_y - 3))
            pygame.draw.line(surface, (255, 0, 0),
                             (portrait_x + 4, portrait_y - 4),
                             (portrait_x + 1, portrait_y - 3))
        else:
            pygame.draw.line(surface, (255, 255, 255),
                             (portrait_x - 2, portrait_y + 2),
                             (portrait_x + 2, portrait_y + 2))

        # Health indicators
        if char.wounds:
            cx, cy = portrait_x + 5, portrait_y + 5
            pygame.draw.line(surface, (220, 40, 40), (cx - 2, cy), (cx + 2, cy), 2)
            pygame.draw.line(surface, (220, 40, 40), (cx, cy - 2), (cx, cy + 2), 2)
        if char.is_sick:
            pygame.draw.circle(surface, (220, 200, 40), (portrait_x - 5, portrait_y + 5), 2)

        # Name
        name_text = font.render(char.name, False, config.COLOR_TEXT)
        name_rect = name_text.get_rect(center=(screen_x + ts // 2, screen_y + 2))
        surface.blit(name_text, name_rect)

        # Title
        if char.title:
            try:
                title_font = pygame.font.Font(config.FONT_PATH, 8)
            except (FileNotFoundError, OSError):
                title_font = pygame.font.Font(None, font.get_height() - 4)
            title_text = title_font.render(char.title, False, config.COLOR_ACCENT)
            title_rect = title_text.get_rect(center=(screen_x + ts // 2, screen_y + 12))
            surface.blit(title_text, title_rect)

        # Speech bubble
        if char.last_thought:
            thought = char.last_thought[:35]
            thought_text = font.render(thought, False, config.COLOR_TEXT_DIM)
            thought_rect = thought_text.get_rect(center=(screen_x + ts // 2, screen_y - 20))
            surface.blit(thought_text, thought_rect)


def render_fires(surface: pygame.Surface, fires: list[dict],
                 camera_x: int, camera_y: int) -> None:
    ts = config.TILE_SIZE
    flicker = pygame.time.get_ticks() % 300
    for fire in fires:
        screen_x = fire["x"] * ts - camera_x
        screen_y = fire["y"] * ts - camera_y

        if (screen_x < -ts or screen_x > config.SCREEN_WIDTH + ts
                or screen_y < -ts or screen_y > config.SCREEN_HEIGHT + ts):
            continue

        fire_center = (screen_x + ts // 2, screen_y + ts // 2 - ts // 4)

        # Flicker oscillation
        phase = (fire["x"] * 7 + fire["y"] * 13 + flicker) % 300
        flicker_offset = int(2 * math.sin(phase * 0.1))

        r_outer = 10 + flicker_offset
        r_mid = 6 + flicker_offset // 2
        r_inner = 2 + flicker_offset // 2

        pygame.draw.circle(surface, (200, 60, 20), fire_center, r_outer)
        pygame.draw.circle(surface, (220, 120, 30), fire_center, r_mid)
        pygame.draw.circle(surface, (240, 200, 60), fire_center, r_inner)

        # Ember particles
        if random.random() < 0.4:
            _spawn_fire_embers(fire_center[0], fire_center[1])


def render_animals(surface: pygame.Surface, animals: list,
                   camera_x: int, camera_y: int) -> None:
    ts = config.TILE_SIZE
    for animal in animals:
        if not animal.is_alive:
            continue
        screen_x = animal.x * ts - camera_x
        screen_y = animal.y * ts - camera_y
        if (screen_x < -ts or screen_x > config.SCREEN_WIDTH + ts
                or screen_y < -ts or screen_y > config.SCREEN_HEIGHT + ts):
            continue

        cx = screen_x + ts // 2
        cy = screen_y + ts // 2
        color = animal.color
        size = animal.size
        atype = animal.type

        if atype == "rabbit":
            # Body ellipse
            body_rect = pygame.Rect(cx - size, cy - 1, size * 2, size)
            pygame.draw.ellipse(surface, color, body_rect)
            # Ears (tall ellipses)
            ear_w = max(1, size // 2)
            ear_h = size
            pygame.draw.ellipse(surface, color,
                                (cx - size // 2, cy - size - 2, ear_w, ear_h))
            pygame.draw.ellipse(surface, color,
                                (cx + size // 4, cy - size - 2, ear_w, ear_h))
            # Tail (small white circle)
            pygame.draw.circle(surface, (240, 240, 240),
                               (cx + size, cy), max(1, size // 3))
            # Eye dot
            pygame.draw.circle(surface, (0, 0, 0), (cx - size // 2, cy - 1), 1)

        elif atype == "deer":
            # Body rectangle
            body_rect = pygame.Rect(cx - size // 2, cy - size // 3, size, size * 2 // 3)
            pygame.draw.rect(surface, color, body_rect)
            # Legs (4 thin lines)
            leg_h = size // 2
            for lx in [cx - size // 3, cx - size // 6, cx + size // 6, cx + size // 3]:
                pygame.draw.line(surface, (100, 70, 40),
                                 (lx, cy + size // 3), (lx, cy + size // 3 + leg_h), 2)
            # Head with antlers on males (deer have no sex differentiation in data,
            # so show antlers randomly based on position)
            head_x = cx - size // 2 - 2
            pygame.draw.circle(surface, color, (head_x, cy - size // 4), size // 2)
            if (animal.x + animal.y) % 2 == 0:
                # Antlers
                pygame.draw.line(surface, (120, 80, 40),
                                 (head_x - 1, cy - size // 2),
                                 (head_x - size // 2, cy - size), 2)
                pygame.draw.line(surface, (120, 80, 40),
                                 (head_x + 1, cy - size // 2),
                                 (head_x + size // 2, cy - size), 2)

        elif atype == "wolf":
            # Angular body
            pts = [
                (cx, cy - size // 2),
                (cx + size, cy),
                (cx, cy + size // 2),
                (cx - size, cy),
            ]
            pygame.draw.polygon(surface, color, pts)
            # Pointed ear triangles
            pygame.draw.polygon(surface, (50, 40, 40),
                                [(cx - size // 3, cy - size // 2),
                                 (cx - size // 2, cy - size),
                                 (cx + size // 4, cy - size // 2)])
            pygame.draw.polygon(surface, (50, 40, 40),
                                [(cx + size // 3, cy - size // 2),
                                 (cx + size // 2, cy - size),
                                 (cx - size // 4, cy - size // 2)])
            # Red eye dots
            pygame.draw.circle(surface, (200, 30, 30), (cx - size // 3, cy - size // 4), 2)
            pygame.draw.circle(surface, (200, 30, 30), (cx + size // 3, cy - size // 4), 2)
            # Tail line
            pygame.draw.line(surface, color, (cx + size, cy),
                             (cx + size + size, cy - size // 3), 2)

        elif atype == "goat":
            # Body ellipse
            body_rect = pygame.Rect(cx - size // 2, cy - size // 3, size, size * 2 // 3)
            pygame.draw.ellipse(surface, color, body_rect)
            # Legs
            leg_h = size // 2
            for lx in [cx - size // 3, cx + size // 3]:
                pygame.draw.line(surface, (100, 90, 70),
                                 (lx, cy + size // 3), (lx, cy + size // 3 + leg_h), 2)
            # Head
            pygame.draw.circle(surface, color, (cx + size // 2 + 2, cy - size // 3), size // 2)
            # Horns
            pygame.draw.line(surface, (120, 100, 60),
                             (cx + size // 2 + 2, cy - size // 2),
                             (cx + size // 2 + 4, cy - size), 2)
            # Eye
            pygame.draw.circle(surface, (0, 0, 0), (cx + size // 2 + 3, cy - size // 3 - 1), 1)

        elif atype == "snake":
            # Wavy body using circle segments
            for i in range(3):
                seg_x = cx + int(math.sin(i * 1.5) * 3)
                seg_y = cy - 2 + i * 3
                r = max(1, size // 2)
                pygame.draw.circle(surface, color, (seg_x, seg_y), r)
            # Eye
            pygame.draw.circle(surface, (0, 0, 0), (cx, cy - size // 2 - 1), 1)

        else:
            # Default: colored dot with outline (frog, fish, etc.)
            pygame.draw.circle(surface, color, (cx, cy), size)
            pygame.draw.circle(surface, (0, 0, 0), (cx, cy), size, 1)
