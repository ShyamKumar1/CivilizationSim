import asyncio
import sys
import random
import concurrent.futures

import pygame

import config
from engine.world import WorldMap
from engine.time_engine import TimeEngine
from entities.character import Character, Relationship
from agents.memory import WorldDatabase
from systems import needs
from systems.crafting import (
    init_registries, ITEM_REGISTRY, RECIPE_REGISTRY,
    try_craft_known, try_craft_with_agent, try_start_fire,
)
from systems import social
from systems.storyteller import Storyteller, StorytellerMode
from systems.chronicle import Chronicle
from systems.planning import (
    format_plan_context, plan_needs_refresh, extract_plan,
    set_plan, track_plan_action,
)
from systems.tribe import TribeManager
from systems.culture import CultureManager
from systems.economy import EconomyManager
from systems.governance import GovernanceManager
from systems.religion import ReligionManager
from systems.ecology import EcologyManager
from systems.weather import WeatherManager
from systems.health import HealthManager
from systems.reputation import ReputationManager
from systems.stats import StatsManager
from systems.spatial import SpatialManager
from systems.ai_tiers import AITierManager
from systems.arcs import ArcManager
from systems.quests import QuestManager
from renderer.tile_renderer import render_tiles, invalidate_cache
from renderer.entity_renderer import render_characters, render_fires, render_animals, render_particles
from renderer.hud import (
    add_event, render_character_panel, render_time_bar,
    render_event_log, render_discovery_popup,
)
from renderer.relationship_web import render_relationship_web
from renderer.minimap import render_minimap
from renderer.timeline import render_timeline
from renderer.stats_dashboard import render_stats_dashboard
from renderer.god_panel import render_god_panel, handle_god_click, get_entity_at_tile
from agents.character_agent import SYSTEM_PROMPT, _extract_json
from systems.reflection import ReflectionSystem, Reflection

# Thread pool for LLM calls — threads get real OS time slices
_thread_pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)
_pending_decisions: dict[str, concurrent.futures.Future] = {}

# Concurrency limiter — prevent flooding the LLM endpoint
import threading as _threading
_llm_semaphore = _threading.Semaphore(3)  # max 3 concurrent LLM calls


def _make_survival_fallback(character_state: str) -> dict:
    """Pick a sensible action when the LLM call fails.

    Parses the needs line from the state summary string so this can be called
    from the thread pool where we don't have access to the Character object.
    """
    if "Thirst:" not in character_state:
        return {"action": "explore", "thought": "What's out there?", "emotion": "curious", "target_x": None, "target_y": None}

    try:
        thirst_str = character_state.split("Thirst:")[1].split(" ")[0]
        hunger_str = character_state.split("Hunger:")[1].split(" ")[0]
        energy_str = character_state.split("Energy:")[1].split(" ")[0]
        social_str = character_state.split("Social:")[1].split("\n")[0].split(" ")[0]
        thirst = float(thirst_str)
        hunger = float(hunger_str)
        energy = float(energy_str)
        social = float(social_str)
    except (ValueError, IndexError):
        return {"action": "explore", "thought": "What's out there?", "emotion": "curious", "target_x": None, "target_y": None}

    # Parse nearby names for social actions
    nearby_name = None
    if "\nNearby: " in character_state:
        nearby_section = character_state.split("\nNearby: ")[1].split("\n")[0]
        first_entry = nearby_section.split(",")[0].strip()
        nearby_name = first_entry.split("(")[0].strip() if first_entry else None

    if thirst <= config.THIRST_CRITICAL:
        return {"action": "drink_water", "thought": "I need water!", "emotion": "desperate", "target_x": None, "target_y": None}
    if hunger <= config.HUNGER_CRITICAL:
        for food in ["berries", "cooked_meat", "raw_meat"]:
            if food in character_state:
                return {"action": f"eat {food}", "thought": "I need food.", "emotion": "hungry", "target_x": None, "target_y": None}
        return {"action": "gather_berries", "thought": "I need food.", "emotion": "hungry", "target_x": None, "target_y": None}
    if energy <= config.ENERGY_CRITICAL:
        return {"action": "sleep", "thought": "I'm exhausted... must rest.", "emotion": "exhausted", "target_x": None, "target_y": None}
    if thirst <= 50:
        return {"action": "drink_water", "thought": "Getting thirsty...", "emotion": "concerned", "target_x": None, "target_y": None}
    if hunger <= 50:
        return {"action": "gather_berries", "thought": "Getting hungry...", "emotion": "concerned", "target_x": None, "target_y": None}

    is_extraverted = "extraverted" in character_state
    is_anxious = "anxious" in character_state
    is_curious = "curious" in character_state
    is_diligent = "diligent" in character_state

    sleep_threshold = config.NEUROTIC_SLEEP_ENERGY_THRESHOLD if is_anxious else 40
    if energy <= sleep_threshold:
        return {"action": "rest" if energy > 30 else "sleep", "thought": "I need to recover my strength.", "emotion": "anxious" if is_anxious else "tired", "target_x": None, "target_y": None}

    # If energy is below 55, prefer restful activities
    if energy < 55:
        if random.random() < 0.4:
            return {"action": "rest", "thought": "Catching my breath.", "emotion": "tired", "target_x": None, "target_y": None}
        return {"action": "gather_berries", "thought": "Light work while I recover.", "emotion": "tired", "target_x": None, "target_y": None}

    talk_threshold = config.SOCIAL_TALK_THRESHOLD_EXTRAVERT if is_extraverted else config.SOCIAL_TALK_THRESHOLD_DEFAULT
    if social <= talk_threshold and nearby_name:
        return {"action": f"talk_to {nearby_name}", "thought": f"I should spend time with {nearby_name}.", "emotion": "social", "target_x": None, "target_y": None}
    if social >= 75 and nearby_name and "partner" in character_state:
        return {"action": f"mate_with {nearby_name}", "thought": f"I feel close to {nearby_name}.", "emotion": "loving", "target_x": None, "target_y": None}

    # Hunting — if character has a weapon, encourage hunting
    has_weapon = any(w in character_state for w in ["flint_spear", "crude_knife", "flint"])
    if has_weapon and random.random() < 0.35:
        animal = "deer" if hunger <= 60 and random.random() < 0.5 else "rabbit"
        return {"action": f"hunt {animal}", "thought": f"I'll hunt a {animal} for meat.", "emotion": "focused", "target_x": None, "target_y": None}

    # Crafting
    if "rock" in character_state and random.random() < 0.20:
        return {"action": "craft flint from rock+rock", "thought": "Sharp stone is useful.", "emotion": "focused", "target_x": None, "target_y": None}
    if "flint" in character_state and "stick" in character_state and random.random() < 0.35:
        return {"action": "craft crude_knife from stick+flint", "thought": "A cutting tool.", "emotion": "focused", "target_x": None, "target_y": None}

    explore_chance = 0.20 if is_curious else 0.10
    if random.random() < explore_chance:
        return {"action": "explore", "thought": "Let's see what's out there.", "emotion": "curious", "target_x": None, "target_y": None}

    fire_chance = 0.20 if is_diligent else 0.12
    if random.random() < fire_chance:
        return {"action": "make_fire", "thought": "Fire keeps me warm and safe.", "emotion": "industrious", "target_x": None, "target_y": None}

    # Diverse gathering — don't just gather berries
    gather_choices = ["gather_wood", "gather_wood", "gather_stone",
                      "gather_berries", "gather_berries", "gather_berries",
                      "explore", "drink_water"]
    return {"action": random.choice(gather_choices), "thought": "Keeping busy.", "emotion": "productive", "target_x": None, "target_y": None}


def _process_reflection(character, memories: list[str],
                         existing: list[str], tick: int) -> None:
    """Run reflection synthesis in thread pool — non-blocking callback.

    Calls the LLM, stores results on the character, and caps
    the reflection count. Errors are silently caught — reflection
    is best-effort and never blocks the game loop.
    """
    import sys as _sys
    acquired = _llm_semaphore.acquire(timeout=30)
    if not acquired:
        return  # too many concurrent calls, skip this reflection cycle
    try:
        new_reflections = character.reflection_system.synthesize(
            character.name, memories, existing, tick,
        )
        for ref in new_reflections:
            character.remember(f"Reflection: {ref.content}", tick)
            # Cap total reflections
            refs = character.reflection_system.reflections
            if len(refs) > config.REFLECTION_MAX_REFLECTIONS:
                refs.sort(key=lambda r: r.importance)
                excess = len(refs) - config.REFLECTION_MAX_REFLECTIONS
                character.reflection_system.reflections = refs[excess:]
    except Exception as e:
        print(f"[REFLECTION] Thread-pool error for {character.name}: {type(e).__name__}: {e}", file=_sys.stderr)
    finally:
        _llm_semaphore.release()


def _sync_get_decision(character_state: str, world_context: str,
                       nearby_names: list[str]) -> dict:
    """Synchronous LLM call (runs in thread pool) with retry on transient failures."""
    import httpx
    import json
    import time as _time

    headers = {
        "Authorization": f"Bearer {config.OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://civilizationsim.local",
        "X-Title": "CivilizationSim",
    }
    full_context = character_state
    if nearby_names:
        full_context += "\n\nNearby: " + ", ".join(nearby_names)

    payload = {
        "model": config.LLM_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": full_context},
        ],
        "max_tokens": config.LLM_MAX_TOKENS,
        "temperature": 0.8,
    }

    # Retry loop with exponential backoff for transient failures
    max_retries = 2
    base_delay = 2.0

    for attempt in range(max_retries + 1):
        try:
            with httpx.Client(timeout=config.LLM_TIMEOUT) as client:
                resp = client.post(config.LLM_BASE_URL, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()

            content = ""
            reasoning = ""
            try:
                msg = data["choices"][0]["message"]
                content = msg.get("content") or ""
                reasoning = msg.get("reasoning_content") or ""
                content = content.strip() if content else ""
            except (KeyError, IndexError, TypeError) as e:
                import sys as _sys, json as _json
                print(f"[LLM RAW] Unexpected response structure: {_json.dumps(data, indent=2)[:500]}", file=_sys.stderr)
                return _make_survival_fallback(character_state)

            if not content:
                if reasoning:
                    import re as _re
                    json_match = _re.findall(r'\{[^{}]*"action"\s*:\s*"[^"]*"[^{}]*\}', reasoning)
                    if json_match:
                        content = json_match[-1]
                if not content:
                    if attempt < max_retries:
                        _time.sleep(base_delay * (2 ** attempt))
                        continue
                    if not hasattr(_sync_get_decision, '_empty_logged'):
                        _sync_get_decision._empty_logged = True
                        print(f"[LLM RAW] Empty content after retries. Keys: {list(data.keys())}", file=_sys.stderr)

            decision = _extract_json(content)
            if decision:
                return decision
            if attempt < max_retries and content:
                _time.sleep(base_delay * (2 ** attempt))
                continue
            snippet = content[:200].replace("\n", "\\n") if content else "(empty)"
            print(f"[LLM PARSE] Failed after {attempt+1} attempts. Raw: {snippet}", file=_sys.stderr)

        except (httpx.ReadTimeout, httpx.ConnectTimeout,
                httpx.RemoteProtocolError, httpx.HTTPStatusError) as e:
            # Retry on timeouts, connection errors, and 5xx server errors.
            # opencode.ai proxy intermittently returns 500 for valid requests
            # (known issue: github.com/anomalyco/opencode/issues/30310)
            if attempt < max_retries:
                delay = base_delay * (2 ** attempt)
                import sys as _sys
                print(f"[LLM RETRY] {type(e).__name__} attempt {attempt+1}, retrying in {delay:.0f}s...", file=_sys.stderr)
                _time.sleep(delay)
                continue
            import sys as _sys
            print(f"[LLM ERROR] {type(e).__name__}: {e} (after {max_retries+1} attempts)", file=_sys.stderr)
        except Exception as e:
            import sys as _sys
            print(f"[LLM ERROR] {type(e).__name__}: {e}", file=_sys.stderr)
            break

    return _make_survival_fallback(character_state)

# ── Globals ──────────────────────────────────────────────────────────
fires: list[dict] = []
popup_message: str = ""
popup_ticks: int = 0
show_relationships: bool = False
camera_x: int = 0
camera_y: int = 0
selected_char: Character | None = None
characters: list[Character] = []
tick_accumulator: float = 0.0
storyteller: Storyteller | None = None
chronicle: Chronicle | None = None
time_engine: TimeEngine | None = None
tribe_manager: TribeManager | None = None
culture_manager: CultureManager | None = None
economy_manager: EconomyManager | None = None
governance_manager: GovernanceManager | None = None
religion_manager: ReligionManager | None = None
ecology_manager: EcologyManager | None = None
weather_manager: WeatherManager | None = None
health_manager: HealthManager | None = None
reputation_manager: ReputationManager | None = None
stats_manager: StatsManager | None = None
spatial_manager: SpatialManager | None = None
ai_tier_manager: AITierManager | None = None
arc_manager: ArcManager | None = None
quest_manager: QuestManager | None = None
# New UI state
god_mode: bool = False
show_relationship_web: bool = False
show_stats_dashboard: bool = False
show_timeline: bool = False
god_selected_entity = None  # Character, Tile, or None


async def execute_action(character: Character, decision: dict,
                         db: WorldDatabase, time_engine: TimeEngine) -> None:
    """Execute a character's LLM decision by routing to the correct system."""
    global popup_message, popup_ticks, chronicle

    action = decision.get("action", "explore")
    thought = decision.get("thought", "")
    target_x = decision.get("target_x")
    target_y = decision.get("target_y")

    stage = character.life_stage
    if stage == "infant" and action not in ("sleep", "rest", "eat", "drink_water", "idle"):
        action = "idle"
    elif stage == "child" and action.startswith(("craft ", "make_fire", "hunt ")):
        action = "explore"
    elif stage == "child" and action.startswith("talk_to "):
        action = "explore"
    elif stage == "adolescent" and action.startswith("mate_with "):
        action = "talk_to" + action[9:] if action.startswith("mate_with ") else "explore"

    character.last_thought = thought
    result_msg = ""

    if action == "gather_wood":
        nearby = world_map.get_resources_near(character.x, character.y, 3)
        wood_tiles = [t for t in nearby if t["resource"] == "wood"]
        if wood_tiles:
            t = wood_tiles[0]
            harvested = world_map.harvest_resource(t["x"], t["y"])
            if harvested:
                invalidate_cache()
                character.add_item("wood_log")
                character.gain_skill_xp("foraging", 2.0)
                result_msg = f"{character.name} gathers wood."
        else:
            result_msg = f"{character.name} looks for wood but finds none nearby."
        character.track_lifetime_action("gather_wood")

    elif action == "gather_stone":
        nearby = world_map.get_resources_near(character.x, character.y, 3)
        stone_tiles = [t for t in nearby if t["resource"] == "stone"]
        if stone_tiles:
            t = stone_tiles[0]
            harvested = world_map.harvest_resource(t["x"], t["y"])
            if harvested:
                invalidate_cache()
                character.add_item("rock")
                character.gain_skill_xp("foraging", 2.0)
                result_msg = f"{character.name} gathers stone."
        else:
            result_msg = f"{character.name} looks for stone but finds none nearby."
        character.track_lifetime_action("gather_stone")

    elif action == "gather_berries":
        nearby = world_map.get_resources_near(character.x, character.y, 3)
        berry_tiles = [t for t in nearby if t["resource"] == "berries"]
        if berry_tiles:
            t = berry_tiles[0]
            harvested = world_map.harvest_resource(t["x"], t["y"])
            if harvested:
                invalidate_cache()
                character.add_item("berries")
                character.gain_skill_xp("foraging", 1.0)
                result_msg = f"{character.name} gathers berries."
        else:
            result_msg = f"{character.name} looks for berries but finds none nearby."
        character.track_lifetime_action("gather_berries")

    elif action == "drink_water":
        result_msg = needs.process_drink(character, world_map)
        character.track_lifetime_action("drink_water")

    elif action.startswith("eat "):
        item_id = action[4:].strip()
        result_msg = needs.process_eat(character, item_id, ITEM_REGISTRY)
        character.track_lifetime_action("eat")

    elif action == "sleep":
        character.current_action = "sleep"
        result_msg = needs.process_sleep(character)
        character.track_lifetime_action("sleep")

    elif action == "rest":
        character.current_action = "rest"
        character.energy = min(config.MAX_ENERGY, character.energy + 0.5)
        result_msg = f"{character.name} rests briefly."
        character.track_lifetime_action("rest")

    elif action == "make_fire":
        result = try_start_fire(character, fires, world_map)
        result_msg = result["message"]
        if result["success"]:
            add_event(result_msg)
        character.track_lifetime_action("make_fire")

    elif action.startswith("craft "):
        # Parse: "craft <result> from <item1>+<item2>"
        rest = action[6:]
        if " from " in rest:
            parts = rest.split(" from ", 1)
            # result_id = parts[0].strip() -- not directly needed
            ingredients = parts[1].split("+")
            if len(ingredients) == 2:
                item1 = ingredients[0].strip()
                item2 = ingredients[1].strip()
                result = await try_craft_with_agent(
                    character, item1, item2, db, time_engine
                )
                result_msg = result["message"]
                if result.get("new_discovery"):
                    popup_message = f"Discovery: {result['result_item_id']}!"
                    popup_ticks = 180
                    add_event(result_msg)
                elif result["success"]:
                    add_event(result_msg)
            else:
                result_msg = f"{character.name} tries to craft but doesn't know how."
        else:
            result_msg = f"{character.name} tries to craft but the command is unclear."
        character.track_lifetime_action("craft")

    elif action.startswith("talk_to "):
        target_name = action[8:].strip()
        target = next((c for c in characters if c.name == target_name and c.is_alive), None)
        if target:
            result_msg = social.process_talk(character, target, time_engine, db)
            if economy_manager and random.random() < 0.12:
                trade_msg = economy_manager.trade(character, target)
                if trade_msg:
                    add_event(trade_msg)
                    character.remember(trade_msg)
        else:
            result_msg = f"{character.name} tries to talk to {target_name} but no one is there."
        character.track_lifetime_action("talk")

    elif action.startswith("mate_with "):
        target_name = action[10:].strip()
        target = next((c for c in characters if c.name == target_name and c.is_alive), None)
        if target:
            result = social.try_reproduce(character, target, time_engine, db)
            result_msg = result["message"]
        else:
            result_msg = f"{character.name} seeks a mate but finds no one."
        character.track_lifetime_action("mate")

    elif action.startswith("move_to "):
        parts = action[8:].strip().split()
        if len(parts) == 2:
            try:
                tx, ty = int(parts[0]), int(parts[1])
                dx = tx - character.x
                dy = ty - character.y
                if dx != 0:
                    step_x = character.x + (1 if dx > 0 else -1)
                    if world_map.is_passable(step_x, character.y):
                        character.x = step_x
                if character.x == tx:
                    if dy != 0:
                        step_y = character.y + (1 if dy > 0 else -1)
                        if world_map.is_passable(tx, step_y):
                            character.y = step_y
                result_msg = f"{character.name} moves toward ({tx}, {ty})."
            except ValueError:
                result_msg = f"{character.name} is unsure where to go."
        else:
            result_msg = f"{character.name} is unsure where to go."
        character.track_lifetime_action("move")

    elif action.startswith("hunt "):
        animal_type = action[5:].strip()
        nearby = world_map.get_animals_near(character.x, character.y, 8)
        targets = [a for a in nearby if a.type == animal_type]
        if targets:
            target = targets[0]
            dist = abs(character.x - target.x) + abs(character.y - target.y)
            if dist <= 1:
                killed = target.take_damage(2)
                if killed:
                    for item_id, qty in target.drops.items():
                        character.add_item(item_id, qty)
                    character.gain_skill_xp("hunting", 5.0)
                    result_msg = f"{character.name} kills a {animal_type}!"
                else:
                    character.gain_skill_xp("hunting", 1.0)
                    result_msg = f"{character.name} wounds a {animal_type}."
            else:
                dx = 1 if target.x > character.x else -1 if target.x < character.x else 0
                dy = 1 if target.y > character.y else -1 if target.y < character.y else 0
                nx, ny = character.x + dx, character.y + dy
                if world_map.is_passable(nx, ny):
                    character.x, character.y = nx, ny
                    result_msg = f"{character.name} stalks a {animal_type}."
                else:
                    result_msg = f"{character.name} can't reach the {animal_type}."
        else:
            result_msg = f"{character.name} searches for {animal_type} but finds none."
        character.track_lifetime_action("hunt")

    elif action == "explore":
        # Move 2-4 tiles in a random direction (step-by-step passability)
        dx = random.choice([-1, 0, 1])
        dy = random.choice([-1, 0, 1])
        if dx == 0 and dy == 0:
            dx = 1
        steps = random.randint(2, 4)
        moved = 0
        for _ in range(steps):
            nx = character.x + dx
            ny = character.y + dy
            if world_map.is_passable(nx, ny):
                character.x, character.y = nx, ny
                moved += 1
            else:
                break
        if moved > 0:
            result_msg = f"{character.name} explores ({moved} tiles)."
        else:
            result_msg = f"{character.name} explores but finds the way blocked."
        character.track_lifetime_action("explore")

    elif action.startswith("cooperate_with "):
        # Parse: "cooperate_with <name> on <action>"
        rest = action[15:].strip()  # after "cooperate_with "
        if " on " in rest:
            partner_name, sub_action = rest.split(" on ", 1)
            partner_name = partner_name.strip()
            sub_action = sub_action.strip()
        else:
            partner_name = rest
            sub_action = "explore"

        target = next((c for c in characters if c.name == partner_name and c.is_alive), None)
        if target:
            # Check if target is willing to cooperate
            if target.cooperation_request and target.cooperation_partner == character.name:
                # Both agreed — execute cooperation!
                target.clear_cooperation()
                character.clear_cooperation()

                # Boosted results from cooperation
                if sub_action.startswith("hunt "):
                    animal_type = sub_action[5:].strip()
                    nearby = world_map.get_animals_near(character.x, character.y, 8)
                    targets = [a for a in nearby if a.type == animal_type]
                    if targets:
                        hunt_target = targets[0]
                        killed = hunt_target.take_damage(config.COOPERATION_HUNT_DAMAGE)
                        if killed:
                            for item_id, qty in hunt_target.drops.items():
                                character.add_item(item_id, qty)
                                target.add_item(item_id, min(qty, 1))
                            character.gain_skill_xp("hunting", 5.0 * config.COOPERATION_BONUS_XP)
                            target.gain_skill_xp("hunting", 3.0 * config.COOPERATION_BONUS_XP)
                            result_msg = f"{character.name} and {target.name} hunt a {animal_type} together!"
                        else:
                            result_msg = f"{character.name} and {target.name} stalk a {animal_type} together."
                    else:
                        result_msg = f"{character.name} and {target.name} look for {animal_type} but find nothing."
                elif sub_action.startswith("craft "):
                    rest_craft = sub_action[6:]
                    if " from " in rest_craft:
                        parts = rest_craft.split(" from ", 1)
                        ings = parts[1].split("+")
                        if len(ings) == 2:
                            result = await try_craft_with_agent(
                                character, ings[0].strip(), ings[1].strip(), db, time_engine
                            )
                            result_msg = result["message"]
                            if result["success"]:
                                character.gain_skill_xp("crafting", 2.0 * config.COOPERATION_BONUS_XP)
                                target.gain_skill_xp("crafting", 1.0 * config.COOPERATION_BONUS_XP)
                                if result.get("new_discovery"):
                                    popup_message = f"Discovery: {result['result_item_id']}!"
                                    popup_ticks = 180
                        else:
                            result_msg = f"{character.name} and {target.name} try to craft together."
                    else:
                        result_msg = f"{character.name} and {target.name} cooperate on crafting."
                else:
                    result_msg = f"{character.name} and {target.name} cooperate on {sub_action}."

                # Cooperation bonuses
                character.social = min(config.MAX_SOCIAL, character.social + config.COOPERATION_SOCIAL_BOOST)
                target.social = min(config.MAX_SOCIAL, target.social + config.COOPERATION_SOCIAL_BOOST)
                from systems.social import _update_relationship
                _update_relationship(character, target.name, config.COOPERATION_AFFECTION_GAIN)
                _update_relationship(target, character.name, config.COOPERATION_AFFECTION_GAIN)
                character.track_lifetime_action("cooperate")
                target.track_lifetime_action("cooperate")

                # Observe each other
                character.observe(target.name, f"cooperated on {sub_action}",
                                 (target.x, target.y), result_msg, time_engine.total_ticks)
                target.observe(character.name, f"cooperated on {sub_action}",
                              (character.x, character.y), result_msg, time_engine.total_ticks)
            else:
                # Propose cooperation — target will see this in their state summary
                character.propose_cooperation(partner_name, sub_action)
                result_msg = f"{character.name} proposes to cooperate with {target.name} on {sub_action}."
        else:
            result_msg = f"{character.name} seeks {partner_name} to cooperate but can't find them."

    else:
        result_msg = f"{character.name} {action}."

    if result_msg:
        character.remember(result_msg)
        add_event(result_msg)
        character.current_action = action.split(" ")[0]
        fail_indicators = ["finds none", "can't", "cannot", "blocked", "doesn't have",
                           "unsure", "no known recipe"]
        success = not any(ind in result_msg.lower() for ind in fail_indicators)
        character.record_action_result(character.current_action, success)

        if success:
            track_plan_action(character, action)

        if chronicle and success:
            year = time_engine.years + 1
            tick = time_engine.total_ticks
            msg_lower = result_msg.lower()
            if "died" in msg_lower or "has died" in msg_lower:
                chronicle.record(tick, year, "death", result_msg, 1.0, [character.name])
                if culture_manager and character.tribe_name:
                    culture_manager.create_taboo(character.tribe_name,
                                                f"death by {character.current_action}")
            elif "makes fire" in msg_lower or "starts a fire" in msg_lower:
                chronicle.record(tick, year, "fire", result_msg, 0.8, [character.name])
                if culture_manager and character.tribe_name:
                    culture_manager.create_meme_from_event(
                        character.tribe_name, "fire keeps us warm and safe",
                        character.name, tick)
            elif "craft" in action and ("new discovery" in msg_lower or "discovers" in msg_lower):
                chronicle.record(tick, year, "discovery", result_msg, 0.9, [character.name])
                if culture_manager and character.tribe_name:
                    culture_manager.create_meme_from_event(
                        character.tribe_name, result_msg, character.name, tick)

            if culture_manager and character.tribe_name and success:
                culture_manager.record_tradition(character.tribe_name, character.current_action)


def spawn_characters(db: WorldDatabase, time_engine: TimeEngine) -> list[Character]:
    """Create starting characters with initial inventory."""
    result = []
    for cdef in config.STARTING_CHARACTERS:
        char = Character(
            name=cdef["name"],
            sex=cdef["sex"],
            x=cdef["x"],
            y=cdef["y"],
        )
        # Starting inventory
        char.add_item("rock", 2)
        char.add_item("stick", 3)
        char.add_item("berries", 4)

        # Add initial relationship
        for other in config.STARTING_CHARACTERS:
            if other["name"] != cdef["name"]:
                char.relationships.append(
                    Relationship(character_name=other["name"], bond_type="partner", affection=60.0)
                )
        result.append(char)
        if ai_tier_manager:
            ai_tier_manager.assign_initial_tier(char, is_starting=True)
        db.log_event("spawn", f"{char.name} has entered the world.", char.name,
                     time_engine)
    return result


def is_near_fire(character: Character) -> bool:
    """Check if a character is near any active fire."""
    for fire in fires:
        if abs(character.x - fire["x"]) <= 2 and abs(character.y - fire["y"]) <= 2:
            return True
    return False


def _build_environment_context(character: Character, world_map: WorldMap) -> str:
    """Describe what the character can perceive around them.

    Returns a compact string like:
    'On grass. Adjacent: water. Trees:3 Berries:2. Rabbits:2 Deer:1 Near:fire'
    """
    parts = []

    tile = world_map.get_tile(character.x, character.y)
    if tile:
        parts.append(f"On {tile.type}.")

    water_near = False
    for dx in range(-2, 3):
        for dy in range(-2, 3):
            t = world_map.get_tile(character.x + dx, character.y + dy)
            if t and t.type == "water":
                water_near = True
                break
        if water_near:
            break
    if water_near:
        parts.append("Adjacent: water.")

    nearby = world_map.get_resources_near(character.x, character.y, 3)
    if nearby:
        counts: dict[str, int] = {}
        for r in nearby:
            counts[r["resource"]] = counts.get(r["resource"], 0) + 1
        resource_str = " ".join(
            f"{res}:{cnt}"
            for res, cnt in sorted(counts.items())
        )
        parts.append(resource_str)

    animals = world_map.get_animals_near(character.x, character.y, 5)
    if animals:
        anim_counts: dict[str, int] = {}
        for a in animals:
            anim_counts[a.type] = anim_counts.get(a.type, 0) + 1
        anim_str = " ".join(
            f"{atype}:{cnt}"
            for atype, cnt in sorted(anim_counts.items())
        )
        parts.append(anim_str)

    if is_near_fire(character):
        parts.append("Near:fire")

    return " ".join(parts)


def handle_events(db: WorldDatabase) -> bool:
    """Process pygame events. Returns False if game should quit."""
    global camera_x, camera_y, selected_char, popup_ticks, popup_message, show_relationships
    global god_mode, show_relationship_web, show_stats_dashboard, show_timeline, god_selected_entity

    if world_map is None:
        raise RuntimeError("world_map not initialized before handle_events()")

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            return False

        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_TAB:
                # 3-way cycle: character select → stats dashboard → character select
                if show_stats_dashboard:
                    show_stats_dashboard = False
                    living = [c for c in characters if c.is_alive]
                    if selected_char and selected_char in living:
                        idx = living.index(selected_char)
                        selected_char = living[(idx + 1) % len(living)]
                    elif living:
                        selected_char = living[0]
                else:
                    show_stats_dashboard = True

            elif event.key == pygame.K_f:
                if selected_char:
                    center_x = selected_char.x * config.TILE_SIZE + config.TILE_SIZE // 2 - config.SCREEN_WIDTH // 2
                    center_y = selected_char.y * config.TILE_SIZE + config.TILE_SIZE // 2 - config.SCREEN_HEIGHT // 2
                    camera_x = max(0, center_x)
                    camera_y = max(0, center_y)

            elif event.key == pygame.K_g:
                god_mode = not god_mode

            elif event.key == pygame.K_r:
                show_relationship_web = not show_relationship_web

            elif event.key == pygame.K_t:
                show_timeline = not show_timeline

        elif event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 1:  # Left click
                mx, my = event.pos
                if god_mode:
                    tile_x = (mx + camera_x) // config.TILE_SIZE
                    tile_y = (my + camera_y) // config.TILE_SIZE
                    god_selected_entity = get_entity_at_tile(tile_x, tile_y, characters, world_map)
                # Check HUD area — ignore clicks on right panel
                elif mx < config.SCREEN_WIDTH - 280:
                    tile_x = (mx + camera_x) // config.TILE_SIZE
                    tile_y = (my + camera_y) // config.TILE_SIZE
                    for char in characters:
                        if char.is_alive and char.x == tile_x and char.y == tile_y:
                            selected_char = char
                            break
            elif event.button == 3 and god_mode:  # Right click in god mode
                mx, my = event.pos
                action = handle_god_click((mx, my), event.button, characters, world_map,
                                          camera_x, camera_y, god_mode)
                if action:
                    if action.get("action") == "spawn_character":
                        add_event("God spawned a character")
                    elif action.get("action") == "spawn_animal":
                        add_event(f"God spawned a {action.get('type', 'creature')}")
                    elif action.get("action") == "drop_item":
                        add_event(f"God dropped {action.get('item', 'something')}")
                    elif action.get("action") == "inspect":
                        god_selected_entity = action.get("entity")
                    elif action.get("action") == "select_tile":
                        add_event(f"God selected tile ({action.get('x')}, {action.get('y')})")

    # Camera pan with WASD/arrows (held keys)
    keys = pygame.key.get_pressed()
    pan_speed = 4
    if keys[pygame.K_w] or keys[pygame.K_UP]:
        camera_y = max(0, camera_y - pan_speed)
    if keys[pygame.K_s] or keys[pygame.K_DOWN]:
        camera_y = min(world_map.height * config.TILE_SIZE - config.SCREEN_HEIGHT, camera_y + pan_speed)
    if keys[pygame.K_a] or keys[pygame.K_LEFT]:
        camera_x = max(0, camera_x - pan_speed)
    if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
        camera_x = min(world_map.width * config.TILE_SIZE - config.SCREEN_WIDTH, camera_x + pan_speed)

    return True


def _process_storyteller_event(event_id: str, characters: list,
                               world_map, time_engine) -> None:
    """Execute a storyteller narrative event."""
    from entities.animal import Animal
    living = [c for c in characters if c.is_alive]
    if not living:
        return

    center_x = int(sum(c.x for c in living) / len(living))
    center_y = int(sum(c.y for c in living) / len(living))

    if event_id == "wolf_pack":
        count = random.randint(2, 4)
        for _ in range(count):
            wx = center_x + random.randint(-5, 5)
            wy = center_y + random.randint(-5, 5)
            if world_map.is_passable(wx, wy):
                world_map.animals.append(Animal("wolf", wx, wy))
        add_event("A pack of wolves has been spotted near the tribe!")
        if chronicle:
            chronicle.record(time_engine.total_ticks, time_engine.years + 1,
                           "danger", "Wolf pack threatens the tribe", 0.8, [])

    elif event_id == "storm":
        fires.clear()
        add_event("A violent storm rolls in — all fires have been extinguished!")
        if chronicle:
            chronicle.record(time_engine.total_ticks, time_engine.years + 1,
                           "disaster", "Storm extinguished all fires", 0.75, [])

    elif event_id == "bounty":
        add_event("Berries are in abundance — the bushes are heavy with fruit.")
        if chronicle:
            chronicle.record(time_engine.total_ticks, time_engine.years + 1,
                           "bounty", "Berry bushes flourish", 0.5, [])

    elif event_id == "migration_herd":
        count = random.randint(3, 5)
        for _ in range(count):
            mx = center_x + random.randint(-8, 8)
            my = center_y + random.randint(-8, 8)
            if world_map.is_passable(mx, my):
                world_map.animals.append(Animal("deer", mx, my))
        add_event("A herd of deer passes through the area — easy hunting!")
        if chronicle:
            chronicle.record(time_engine.total_ticks, time_engine.years + 1,
                           "migration", "Deer herd migrates through", 0.6, [])

    elif event_id == "stranger":
        names = ["Eira", "Thorn", "Runa", "Orin", "Feyra", "Bram", "Nessa", "Garrick"]
        available = [n for n in names if not any(c.name == n for c in characters)]
        if available:
            name = random.choice(available)
            sex = random.choice(["male", "female"])
            sx = center_x + random.randint(-4, 4)
            sy = center_y + random.randint(-4, 4)
            if world_map.is_passable(sx, sy):
                new_char = Character(name=name, sex=sex, x=sx, y=sy,
                                    age_years=random.randint(16, 30))
                new_char.add_item("berries", 3)
                characters.append(new_char)
                add_event(f"A lone wanderer named {name} appears!")
                if chronicle:
                    chronicle.record(time_engine.total_ticks, time_engine.years + 1,
                                   "arrival", f"Stranger {name} joins the tribe", 0.7, [name])

    elif event_id in ("drought", "earthquake", "discovery"):
        descriptions = {
            "drought": "Water sources are drying up. The land grows parched.",
            "earthquake": "The ground trembles violently! The land shifts.",
            "discovery": "Someone stumbles upon something unusual nearby.",
        }
        add_event(descriptions.get(event_id, f"A {event_id} occurs."))
        if chronicle:
            chronicle.record(time_engine.total_ticks, time_engine.years + 1,
                           event_id, descriptions.get(event_id, ""), 0.7, [])

    elif event_id == "wildfire":
        from entities.animal import Animal as _Anim
        burned = 0
        for dx in range(-3, 4):
            for dy in range(-3, 4):
                tx = center_x + dx
                ty = center_y + dy
                tile = world_map.get_tile(tx, ty)
                if tile and tile.type in ("grass", "tree") and random.random() < 0.3:
                    fires.append({"x": tx, "y": ty, "fuel_ticks": random.randint(50, 150)})
                    if random.random() < 0.2:
                        tile.type = "scorched"
                    burned += 1
        add_event(f"Wildfire rages — {burned} tiles ignited!")
        if chronicle:
            chronicle.record(time_engine.total_ticks, time_engine.years + 1,
                           "disaster", f"Wildfire burned {burned} tiles", 0.85, [])

    elif event_id == "flood":
        flooded = 0
        for dx in range(-4, 5):
            for dy in range(-4, 5):
                tx = center_x + dx
                ty = center_y + dy
                tile = world_map.get_tile(tx, ty)
                if tile and tile.type != "water" and random.random() < 0.25:
                    tile.flooded = True
                    tile.flood_start_tick = time_engine.total_ticks
                    flooded += 1
        add_event(f"Flood waters rise — {flooded} tiles submerged!")
        if chronicle:
            chronicle.record(time_engine.total_ticks, time_engine.years + 1,
                           "disaster", f"Flood submerged {flooded} tiles", 0.85, [])

    elif event_id == "plague":
        infected = 0
        for c in living:
            if random.random() < 0.2:
                if health_manager:
                    health_manager.inflict_sickness(c, "plague")
                infected += 1
        add_event(f"Plague sweeps through — {infected} tribe members infected!")
        if chronicle:
            chronicle.record(time_engine.total_ticks, time_engine.years + 1,
                           "disaster", f"Plague infected {infected} tribe members", 0.9, [])

    elif event_id == "predator_attack":
        count = random.randint(2, 4)
        spawned = 0
        for _ in range(count):
            wx = center_x + random.randint(-6, 6)
            wy = center_y + random.randint(-6, 6)
            if world_map.is_passable(wx, wy):
                from entities.animal import Animal as _PredAnim
                wolf = _PredAnim("wolf", wx, wy)
                wolf.aggression = 1.0
                world_map.animals.append(wolf)
                spawned += 1
        add_event(f"Predator attack — {spawned} wolves stalk the tribe!")
        if chronicle:
            chronicle.record(time_engine.total_ticks, time_engine.years + 1,
                           "danger", f"Predator attack with {spawned} wolves", 0.85, [])


def _find_nearest_tile_type(character: Character, world_map: WorldMap,
                             tile_type: str, max_range: int = 30) -> tuple[int, int] | None:
    """Find the nearest tile of a given type within max_range. Returns (x, y) or None."""
    best = None
    best_dist = max_range + 1
    cx, cy = character.x, character.y
    for dx in range(-max_range, max_range + 1):
        for dy in range(-max_range, max_range + 1):
            dist = abs(dx) + abs(dy)
            if dist >= best_dist:
                continue
            tile = world_map.get_tile(cx + dx, cy + dy)
            if tile and tile.type == tile_type:
                best = (cx + dx, cy + dy)
                best_dist = dist
    return best


def _step_toward(character: Character, world_map: WorldMap, tx: int, ty: int) -> bool:
    """Move character one step toward (tx, ty). Returns True if moved."""
    dx = 1 if tx > character.x else -1 if tx < character.x else 0
    dy = 1 if ty > character.y else -1 if ty < character.y else 0
    # Try diagonal, then cardinal
    if dx != 0 and dy != 0 and world_map.is_passable(character.x + dx, character.y + dy):
        character.x += dx
        character.y += dy
        return True
    if dx != 0 and world_map.is_passable(character.x + dx, character.y):
        character.x += dx
        return True
    if dy != 0 and world_map.is_passable(character.x, character.y + dy):
        character.y += dy
        return True
    return False


async def run_simulation_tick(db: WorldDatabase, time_engine: TimeEngine) -> None:
    """Run one tick of simulation."""
    global popup_ticks, storyteller, chronicle

    time_engine.tick()

    if spatial_manager:
        spatial_manager.tick(characters, world_map, time_engine)

    if storyteller:
        event_id = storyteller.tick(characters, time_engine, world_map)
        if event_id:
            _process_storyteller_event(event_id, characters, world_map, time_engine)

    # Age characters
    if time_engine.total_ticks % config.AGING_INTERVAL_TICKS == 0:
        for char in characters:
            if char.is_alive:
                char.age_days += 1
                if char.age_days >= 360:
                    char.age_years += 1
                    char.age_days = 0

    # Move animals
    for animal in world_map.animals:
        animal.update(world_map)

    world_map.clean_dead_animals()

    # Respawn animals occasionally
    if time_engine.total_ticks % 600 == 0 and len(world_map.animals) < 50:
        from entities.animal import Animal
        atype = random.choice(["rabbit", "rabbit", "rabbit", "deer"])
        x = random.randint(5, world_map.width - 5)
        y = random.randint(5, world_map.height - 5)
        if world_map.is_passable(x, y):
            world_map.animals.append(Animal(atype, x, y))

    # Update fires
    for i in reversed(range(len(fires))):
        fires[i]["fuel_ticks"] -= 1
        if fires[i]["fuel_ticks"] <= 0:
            del fires[i]

    # Collect pending births to avoid mutating the list during iteration
    pending_births: list[Character] = []

    # ── AGENT OBSERVATION: characters notice what nearby characters are doing ──
    # Based on Generative Agents paper (Park et al., 2023)
    for observer in characters:
        if not observer.is_alive:
            continue
        for observed in characters:
            if not observed.is_alive or observed.name == observer.name:
                continue
            dist = abs(observer.x - observed.x) + abs(observer.y - observed.y)
            if dist <= config.OBSERVATION_RANGE:
                observer.observe(
                    observed.name,
                    observed.current_action,
                    (observed.x, observed.y),
                    f"nearby {observed.current_action}",
                    time_engine.total_ticks,
                )

    # Process each character
    for character in characters:
        if not character.is_alive:
            continue

        nearby = is_near_fire(character)
        character.decay_needs(time_engine.is_night, time_engine.is_winter, nearby)

        # Survival check
        if not needs.check_survival(character, time_engine, db):
            death_msg = f"{character.name} has died."
            add_event(death_msg)
            if chronicle:
                chronicle.record(time_engine.total_ticks, time_engine.years + 1,
                               "death", death_msg, 1.0, [character.name])
            continue

        # Critical auto-survival — ONLY for truly critical needs (near-zero).
        # LLM handles everything else: eating, drinking, resting, socializing,
        # crafting, exploring, mating. This gives characters real agency.
        #
        # When critical-auto-survival CAN'T resolve (e.g. no water nearby),
        # move the character toward the nearest known resource so they don't
        # just stand there dying.
        auto_handled = False

        if character.thirst <= config.THIRST_CRITICAL:
            msg = needs.process_drink(character, world_map)
            if "drinks" in msg.lower():
                character.remember(msg)
                add_event(msg)
                character.current_action = "drink_water"
                auto_handled = True
            else:
                # No water within 2 tiles — move toward nearest water
                nearest_water = _find_nearest_tile_type(character, world_map, "water", 30)
                if nearest_water:
                    _step_toward(character, world_map, nearest_water[0], nearest_water[1])
                    character.current_action = "seeking_water"
                    auto_handled = True

        if not auto_handled and character.hunger <= config.HUNGER_CRITICAL:
            ate = False
            for food_id in ["berries", "cooked_meat", "raw_meat"]:
                if character.has_item(food_id):
                    msg = needs.process_eat(character, food_id, ITEM_REGISTRY)
                    if "eats" in msg.lower():
                        character.remember(msg)
                        add_event(msg)
                        character.current_action = "eat"
                        ate = True
                        auto_handled = True
                        break
            if not ate:
                nearby = world_map.get_resources_near(character.x, character.y, 5)
                berry_tiles = [t for t in nearby if t["resource"] == "berries"]
                if berry_tiles:
                    t = berry_tiles[0]
                    harvested = world_map.harvest_resource(t["x"], t["y"])
                    if harvested:
                        invalidate_cache()
                        character.add_item("berries")
                        character.gain_skill_xp("foraging", 1.0)
                        msg = f"{character.name} gathers berries out of hunger."
                        character.remember(msg)
                        add_event(msg)
                        character.current_action = "gather_berries"
                        auto_handled = True
                else:
                    # No berries nearby — move toward nearest food source
                    nearest_food = world_map.get_resources_near(character.x, character.y, 20)
                    berry_far = [t for t in nearest_food if t["resource"] == "berries"]
                    if berry_far:
                        _step_toward(character, world_map, berry_far[0]["x"], berry_far[0]["y"])
                        character.current_action = "seeking_food"
                        auto_handled = True

        if not auto_handled and character.energy <= config.ENERGY_CRITICAL:
            msg = needs.process_sleep(character)
            character.remember(msg)
            add_event(msg)
            character.current_action = "sleep"
            auto_handled = True

        # SUSTAINED REST: if energy is still low after critical sleep,
        # keep sleeping until adequately recovered. Prevents the
        # ping-pong where LLM takes over at energy=12 and drains it again.
        # NOTE: eating takes priority over sleeping — if hungry with food,
        # eat first, then continue sleeping next tick.
        if not auto_handled and character.energy < 40 and character.current_action == "sleep":
            # Check if we should eat first
            if character.hunger < 45:
                for food_id in ["cooked_meat", "berries", "raw_meat", "cooked_fish", "raw_fish"]:
                    if character.has_item(food_id):
                        msg = needs.process_eat(character, food_id, ITEM_REGISTRY)
                        if "eats" in msg.lower():
                            character.remember(msg)
                            add_event(msg)
                            character.current_action = "eat"
                            auto_handled = True
                            break
            if not auto_handled:
                msg = needs.process_sleep(character)
                character.remember(msg)
                add_event(msg)
                character.current_action = "sleep"
                auto_handled = True

        # MODERATE AUTO-EAT: if hunger is below 45 and food is in inventory,
        # eat it. Don't wait for critical hunger — the character has food, use it.
        if not auto_handled and character.hunger < 45:
            for food_id in ["cooked_meat", "berries", "raw_meat", "cooked_fish", "raw_fish"]:
                if character.has_item(food_id):
                    msg = needs.process_eat(character, food_id, ITEM_REGISTRY)
                    if "eats" in msg.lower():
                        character.remember(msg)
                        add_event(msg)
                        character.current_action = "eat"
                        auto_handled = True
                        break

        if not auto_handled and character.warmth <= config.WARMTH_CRITICAL:
            fire_result = try_start_fire(character, fires, world_map)
            if fire_result["success"]:
                character.remember(fire_result["message"])
                add_event(fire_result["message"])
                character.current_action = "make_fire"
                auto_handled = True
            else:
                nearby = world_map.get_resources_near(character.x, character.y, 5)
                wood_tiles = [t for t in nearby if t["resource"] == "wood"]
                if wood_tiles:
                    t = wood_tiles[0]
                    harvested = world_map.harvest_resource(t["x"], t["y"])
                    if harvested:
                        invalidate_cache()
                        character.add_item("wood_log")
                        character.gain_skill_xp("foraging", 1.0)
                        msg = f"{character.name} gathers wood to stay warm."
                        character.remember(msg)
                        add_event(msg)
                        character.current_action = "gather_wood"
                        auto_handled = True
                else:
                    nearest_wood = world_map.get_resources_near(character.x, character.y, 25)
                    wood_far = [t for t in nearest_wood if t["resource"] == "wood"]
                    if wood_far:
                        _step_toward(character, world_map, wood_far[0]["x"], wood_far[0]["y"])
                        character.current_action = "seeking_wood"
                        auto_handled = True

        # ONLY critical needs skip the LLM. Everything else (hunger at 25,
        # thirst at 20, energy at 15, social at any level) is the LLM's job.
        if auto_handled:
            continue

        # Pregnancy check
        if character.is_pregnant:
            birth_result = social.process_pregnancy(character, time_engine, db)
            if birth_result.get("birth"):
                baby = birth_result["baby"]
                pending_births.append(baby)
                add_event(birth_result["message"])
                if chronicle:
                    chronicle.record(time_engine.total_ticks, time_engine.years + 1,
                                   "birth", birth_result["message"], 0.95,
                                   [baby.name, character.name])

        # Think interval — fire LLM calls in thread pool, never block rendering
        character._think_counter += 1
        think_interval = (ai_tier_manager.get_think_interval(character)
                          if ai_tier_manager else config.CHARACTER_THINK_INTERVAL_TICKS)
        if character._think_counter >= think_interval:
            character._think_counter = 0
            # Check if a previous decision is still in flight
            if character.name in _pending_decisions:
                future = _pending_decisions[character.name]
                if future.done():
                    try:
                        decision = future.result()
                    except Exception:
                        decision = _make_survival_fallback("")
                    new_plan = extract_plan(decision)
                    if new_plan:
                        set_plan(character, new_plan)
                        character.last_plan_day = time_engine.days
                    await execute_action(character, decision, db, time_engine)
                    del _pending_decisions[character.name]
                else:
                    # LLM still thinking — use a lightweight fallback so the
                    # character doesn't stand idle for multiple think cycles.
                    # The real LLM decision will be applied when it arrives.
                    fallback = _make_survival_fallback(character.get_state_summary(""))
                    if fallback:
                        await execute_action(character, fallback, db, time_engine)
            else:
                # Check if AI tier says to skip LLM and use fallback instead
                if ai_tier_manager and ai_tier_manager.should_skip_llm(character):
                    decision = _make_survival_fallback(character.get_state_summary(""))
                    if decision:
                        await execute_action(character, decision, db, time_engine)
                    continue
                nearby_names = []
                for c in characters:
                    if c.is_alive and c.name != character.name \
                            and abs(c.x - character.x) <= 5 and abs(c.y - character.y) <= 5:
                        rel = next((r for r in character.relationships if r.character_name == c.name), None)
                        rel_hint = f"({rel.bond_type})" if rel else ""
                        nearby_names.append(f"{c.name}({c.sex}, {c.current_action}){rel_hint}")
                env_context = _build_environment_context(character, world_map)
                world_desc = f"{time_engine.describe()}. {env_context}"
                state = character.get_state_summary(world_desc)

                if plan_needs_refresh(character, time_engine):
                    state += "\n\n" + config.PLAN_NEW_DAY_PROMPT
                elif character.current_plan:
                    plan_ctx = format_plan_context(character)
                    if plan_ctx:
                        state += "\n\n" + plan_ctx

                future = _thread_pool.submit(
                    _sync_get_decision, state, time_engine.describe(), nearby_names
                )
                _pending_decisions[character.name] = future

    # Decay popup
    if popup_ticks > 0:
        popup_ticks -= 1

    # Add any pending births after the loop (never mutate list during iteration)
    characters.extend(pending_births)

    if tribe_manager:
        tribe_manager.tick(characters, time_engine)
    if culture_manager:
        culture_manager.tick(characters, time_engine)
    if economy_manager:
        economy_manager.tick(characters, time_engine)
    if governance_manager:
        governance_manager.tick(characters, time_engine)
    if religion_manager:
        religion_manager.tick(characters, time_engine)
    if ecology_manager:
        ecology_manager.tick(characters, world_map, time_engine)
    if weather_manager:
        weather_manager.tick(characters, time_engine)
    if health_manager:
        health_manager.tick(characters, time_engine)
    if reputation_manager:
        reputation_manager.tick(characters, time_engine)
    if stats_manager:
        stats_manager.tick(characters, time_engine)
    if ai_tier_manager:
        ai_tier_manager.tick(characters, time_engine)
    if arc_manager and chronicle:
        arc_manager.tick(characters, time_engine, chronicle)
    if quest_manager:
        quest_manager.tick(characters, time_engine)

    # ── REFLECTION SYSTEM: synthesize memories into higher-level beliefs ──
    # Based on Generative Agents paper — periodic LLM-driven reflection
    # Runs in thread pool so it NEVER blocks the game loop
    for character in characters:
        if not character.is_alive:
            continue
        if character.reflection_system.needs_reflection(
            time_engine.total_ticks, time_engine.total_ticks
        ):
            memories = [m.content for m in character.memory_stream.retrieve(
                min_importance=0.2, limit=20, recency_bias=True
            )]
            if len(memories) >= config.REFLECTION_MIN_MEMORIES:
                existing = [r.content for r in character.reflection_system.reflections]
                # Fire reflection in thread pool — non-blocking
                _thread_pool.submit(
                    _process_reflection,
                    character, memories, existing, time_engine.total_ticks,
                )

        # Decay old unreinforced reflections (cheap, sync is fine)
        character.reflection_system.decay(time_engine.total_ticks)

    # ── EVOLVING IDENTITY: personality shifts from lived experience ──
    if time_engine.total_ticks % config.IDENTITY_EVOLUTION_INTERVAL == 0:
        for character in characters:
            if not character.is_alive:
                continue
            changes = character.evolve_personality()
            if changes:
                add_event(
                    f"{character.name}'s personality evolves: {', '.join(changes)}"
                )

    # Brief yield so the event loop doesn't starve (LLM calls now in threads)
    await asyncio.sleep(0)


def render(screen: pygame.Surface, font_small: pygame.font.Font,
           font_normal: pygame.font.Font, time_engine: TimeEngine) -> None:
    """Render the entire game frame."""
    global show_relationships, show_relationship_web, show_timeline, show_stats_dashboard, god_mode, god_selected_entity

    if world_map is None:
        raise RuntimeError("world_map not initialized before render()")

    screen.fill((10, 10, 15))

    # World tiles
    render_tiles(screen, world_map, camera_x, camera_y)

    # Animals (beneath characters, above tiles)
    render_animals(screen, world_map.animals, camera_x, camera_y)

    # Fires
    render_fires(screen, fires, camera_x, camera_y)

    # Characters
    render_characters(screen, characters, camera_x, camera_y, selected_char, font_small)

    # Particles (must render after characters, before overlays)
    render_particles(screen, camera_x, camera_y)

    # Day/Night + Seasonal lighting overlay
    overlay = pygame.Surface((config.SCREEN_WIDTH, config.SCREEN_HEIGHT), pygame.SRCALPHA)
    if time_engine.is_night:
        overlay.fill((10, 15, 40, config.NIGHT_OVERLAY_ALPHA))
    elif time_engine.hours in (5, 6, 19, 20):
        overlay.fill((40, 25, 10, config.DAWN_DUSK_OVERLAY_ALPHA))
    # Seasonal tints (daytime only)
    elif time_engine.is_winter:
        overlay.fill((200, 210, 230, 15))
    elif time_engine.season == 2:
        overlay.fill((40, 30, 10, 10))
    screen.blit(overlay, (0, 0))

    render_minimap(screen, world_map, characters, camera_x, camera_y)

    if show_relationship_web:
        render_relationship_web(screen, characters, camera_x, camera_y, font_small)

    if show_timeline and chronicle:
        render_timeline(screen, chronicle, time_engine, font_small)

    if show_stats_dashboard and stats_manager:
        render_stats_dashboard(screen, stats_manager, font_small, font_normal)

    if god_mode:
        render_god_panel(screen, god_mode, god_selected_entity, characters, world_map,
                         font_small, font_normal, pygame.mouse.get_pos())

    # HUD
    render_time_bar(screen, time_engine, font_normal, font_small)
    render_character_panel(screen, selected_char, font_small, font_normal)
    render_event_log(screen, font_small)
    render_discovery_popup(screen, popup_message, font_normal, popup_ticks)

    # Controls hint
    hint = font_small.render("WASD:Move | TAB:Stats | F:Focus | G:God | R:Relations | T:Timeline | Click:Char",
                              False, config.COLOR_TEXT_DIM)
    screen.blit(hint, (10, config.SCREEN_HEIGHT - 18))

    pygame.display.flip()


async def main_async() -> None:
    """Async entry point for the game."""
    global world_map, selected_char, camera_x, camera_y, characters
    global popup_message, popup_ticks, tick_accumulator, fires
    global storyteller, chronicle, time_engine
    global tribe_manager, culture_manager, economy_manager, governance_manager, religion_manager
    global ecology_manager, weather_manager, health_manager, reputation_manager
    global stats_manager, spatial_manager, ai_tier_manager, arc_manager, quest_manager

    # Initialize
    pygame.init()
    screen = pygame.display.set_mode((config.SCREEN_WIDTH, config.SCREEN_HEIGHT))
    pygame.display.set_caption(config.WINDOW_TITLE)
    clock = pygame.time.Clock()

    try:
        font_small = pygame.font.Font(config.FONT_PATH, config.FONT_SIZE_SMALL)
        font_normal = pygame.font.Font(config.FONT_PATH, config.FONT_SIZE_NORMAL)
    except (FileNotFoundError, OSError):
        font_small = pygame.font.SysFont("monospace", 8)
        font_normal = pygame.font.SysFont("monospace", 12)

    # Game state
    init_registries()
    world_map = WorldMap()
    time_engine = TimeEngine()
    db = WorldDatabase("data/world.db")

    characters = spawn_characters(db, time_engine)
    selected_char = characters[0] if characters else None

    storyteller = Storyteller(mode=StorytellerMode.CLASSIC)
    chronicle = Chronicle()
    tribe_manager = TribeManager()
    culture_manager = CultureManager()
    economy_manager = EconomyManager()
    # NOTE: When adding new items to BASE_ITEMS, also update
    # ECONOMY_BASE_ITEM_VALUES in config.py with appropriate base prices.
    governance_manager = GovernanceManager()
    religion_manager = ReligionManager()
    ecology_manager = EcologyManager()
    weather_manager = WeatherManager()
    health_manager = HealthManager()
    reputation_manager = ReputationManager()
    stats_manager = StatsManager()
    spatial_manager = SpatialManager()
    ai_tier_manager = AITierManager()
    arc_manager = ArcManager()
    quest_manager = QuestManager()

    if selected_char:
        camera_x = selected_char.x * config.TILE_SIZE - config.SCREEN_WIDTH // 2 + config.TILE_SIZE // 2
        camera_y = selected_char.y * config.TILE_SIZE - config.SCREEN_HEIGHT // 2 + config.TILE_SIZE // 2
        camera_x = max(0, camera_x)
        camera_y = max(0, camera_y)

    add_event("CivilizationSim started.")
    add_event(f"Characters: {', '.join(c.name for c in characters)}")

    running = True
    dt = 0.0
    frame_time = 1.0 / config.FPS

    while running:
        frame_start = pygame.time.get_ticks()

        running = handle_events(db)
        if not running:
            break

        # Tick accumulation
        tick_accumulator += dt
        tick_interval = 1.0 / config.TICK_RATE
        if tick_accumulator >= tick_interval:
            tick_accumulator -= tick_interval
            await run_simulation_tick(db, time_engine)

        render(screen, font_small, font_normal, time_engine)

        if chronicle and time_engine.total_ticks % 600 == 0:
            chronicle.save()

        # Async-aware frame limiter — sleep yields to background LLM tasks
        elapsed = (pygame.time.get_ticks() - frame_start) / 1000.0
        sleep_time = max(0.0, frame_time - elapsed)
        if sleep_time > 0:
            await asyncio.sleep(sleep_time)
        dt = (pygame.time.get_ticks() - frame_start) / 1000.0

    if chronicle:
        chronicle.save()
    db.close()
    pygame.quit()
    sys.exit(0)


def main() -> None:
    """Entry point."""
    asyncio.run(main_async())


if __name__ == "__main__":
    main()


# Type forward declaration for module-level globals used in functions
world_map: WorldMap = None  # type: ignore
