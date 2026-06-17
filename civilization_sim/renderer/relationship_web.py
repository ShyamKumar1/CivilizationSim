import pygame

import config


def render_relationship_web(screen: pygame.Surface, characters: list,
                            camera_x: int, camera_y: int,
                            font_small: pygame.font.Font) -> None:
    """Draw lines between nearby characters showing their relationships.

    For each pair of living characters within 30 tiles of each other:
    - Looks up the relationship (bond_type & affection)
    - Draws a coloured line between their screen positions
    - Labels the line with the target character's name at the midpoint
    """
    ts = config.TILE_SIZE
    proximity = 30  # tile-distance threshold

    living = [c for c in characters if c.is_alive]

    for i, char_a in enumerate(living):
        for char_b in living[i + 1:]:
            # Quick Manhattan distance check
            dist = abs(char_a.x - char_b.x) + abs(char_a.y - char_b.y)
            if dist > proximity:
                continue

            # Find the relationship from either direction
            rel = None
            for r in char_a.relationships:
                if r.character_name == char_b.name:
                    rel = r
                    break
            if rel is None:
                for r in char_b.relationships:
                    if r.character_name == char_a.name:
                        rel = r
                        break
            if rel is None:
                continue

            # ── Determine line colour ────────────────────────────────────
            # Priority: role-based bond > affection thresholds
            if rel.bond_type in ("child", "parent"):
                color = config.COLOR_WATER
            elif rel.bond_type == "partner":
                color = config.COLOR_HIGHLIGHT
            elif rel.affection > 60:
                color = config.COLOR_GOOD
            elif rel.affection < 30:
                color = config.COLOR_DANGER
            else:
                color = config.COLOR_TEXT_DIM

            # Line thickness scales with affection
            thickness = max(1, min(4, int(rel.affection / 25)))

            # World → screen coordinates (centre of tile)
            ax = char_a.x * ts - camera_x + ts // 2
            ay = char_a.y * ts - camera_y + ts // 2
            bx = char_b.x * ts - camera_x + ts // 2
            by = char_b.y * ts - camera_y + ts // 2

            # Skip if both endpoints are off-screen
            margin = ts * 2
            if ((ax < -margin or ax > config.SCREEN_WIDTH + margin or
                 ay < -margin or ay > config.SCREEN_HEIGHT + margin) and
                (bx < -margin or bx > config.SCREEN_WIDTH + margin or
                 by < -margin or by > config.SCREEN_HEIGHT + margin)):
                continue

            # Draw relationship line
            pygame.draw.line(screen, color, (ax, ay), (bx, by), thickness)

            # Name label at midpoint (slightly above to not intersect line)
            mx = (ax + bx) // 2
            my = (ay + by) // 2
            label = font_small.render(char_b.name, False, color)
            label_rect = label.get_rect(center=(mx, my - 10))
            screen.blit(label, label_rect)
