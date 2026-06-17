"""Headless observer v4 — LLM-driven decisions with auto-survival safety net."""
import asyncio, sys, os, time, random
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))

import config
from engine.world import WorldMap
from engine.time_engine import TimeEngine
from entities.character import Character, Relationship
from agents.memory import WorldDatabase
from systems import needs
from systems.crafting import init_registries, ITEM_REGISTRY, try_start_fire
from systems import social
from systems.reflection import ReflectionSystem, Reflection
from renderer.hud import add_event
from main import (_make_survival_fallback, _sync_get_decision,
                  _build_environment_context, is_near_fire,
                  _find_nearest_tile_type, _step_toward)
import concurrent.futures

_thread_pool = concurrent.futures.ThreadPoolExecutor(max_workers=2)
_pending: dict[str, concurrent.futures.Future] = {}

MAX_TICKS = 240
LOG_INTERVAL = 10
LLM_TIMEOUT = 30.0  # seconds to wait for LLM before falling back (matches config)

async def _llm_decide(c, chars, te, wm):
    """Get LLM decision with timeout fallback. Returns (decision, is_real_llm)."""
    nearby_nms = []
    for oc in chars:
        if oc.is_alive and oc.name != c.name \
                and abs(oc.x-c.x) <= 5 and abs(oc.y-c.y) <= 5:
            rel = next((r for r in c.relationships if r.character_name == oc.name), None)
            rh = f"({rel.bond_type})" if rel else ""
            nearby_nms.append(f"{oc.name}({oc.sex},{oc.current_action}){rh}")
    
    env = _build_environment_context(c, wm)
    world_desc = f"{te.describe()}. {env}"
    state = c.get_state_summary(world_desc)
    
    # Try LLM in thread with timeout
    future = _thread_pool.submit(_sync_get_decision, state, te.describe(), nearby_nms)
    is_real = False
    try:
        for _ in range(int(LLM_TIMEOUT * 10)):
            if future.done():
                decision = future.result()
                # A real LLM decision has a plan or a non-trivial thought
                thought = decision.get("thought", "")
                plan = decision.get("plan", [])
                is_real = bool(plan) or (bool(thought) and len(thought) > 10)
                return decision, is_real
            await asyncio.sleep(0.1)
        future.cancel()
    except Exception:
        pass
    
    if nearby_nms:
        state += "\n\nNearby: " + ", ".join(nearby_nms)
    return _make_survival_fallback(state), False


async def run_headless(seed: int = 42) -> list[dict]:
    init_registries()
    wm = WorldMap(seed=seed)
    te = TimeEngine()
    db = WorldDatabase("data/world.db")
    
    chars = []
    for cdef in config.STARTING_CHARACTERS:
        c = Character(cdef["name"], cdef["sex"], cdef["x"], cdef["y"])
        c.add_item("rock", 2); c.add_item("stick", 3); c.add_item("berries", 4)
        for other in config.STARTING_CHARACTERS:
            if other["name"] != cdef["name"]:
                c.relationships.append(Relationship(other["name"], "partner", 60.0))
        chars.append(c)
    
    fires: list[dict] = []
    metrics: list[dict] = []
    llm_successes = 0
    llm_fallbacks = 0
    
    for tick in range(MAX_TICKS):
        te.tick()
        
        # Age
        if te.total_ticks % config.AGING_INTERVAL_TICKS == 0:
            for c in chars:
                if c.is_alive:
                    c.age_days += 1
                    if c.age_days >= 360: c.age_years += 1; c.age_days = 0
        
        # Animals
        for a in wm.animals: a.update(wm)
        wm.clean_dead_animals()
        
        # Fires
        for i in reversed(range(len(fires))):
            fires[i]["fuel_ticks"] -= 1
            if fires[i]["fuel_ticks"] <= 0: del fires[i]
        
        pending_births = []

        # ── AGENT OBSERVATION ──
        for observer in chars:
            if not observer.is_alive:
                continue
            for observed in chars:
                if not observed.is_alive or observed.name == observer.name:
                    continue
                dist = abs(observer.x - observed.x) + abs(observer.y - observed.y)
                if dist <= config.OBSERVATION_RANGE:
                    observer.observe(
                        observed.name,
                        observed.current_action,
                        (observed.x, observed.y),
                        f"nearby {observed.current_action}",
                        te.total_ticks,
                    )

        for c in chars:
            if not c.is_alive: continue
            
            near_fire = any(abs(f["x"]-c.x)<=2 and abs(f["y"]-c.y)<=2 for f in fires)
            c.decay_needs(te.is_night, te.is_winter, near_fire)
            
            if not needs.check_survival(c, te, db):
                add_event(f"{c.name} died."); continue
            
            # ---- CRITICAL AUTO-SURVIVAL (bypasses LLM) ----
            # When resources aren't nearby, move toward them instead of
            # standing still and dying.
            auto_handled = False
            
            if c.thirst <= config.THIRST_CRITICAL:
                msg = needs.process_drink(c, wm)
                if "drinks" in msg.lower():
                    c.remember(msg); add_event(msg)
                    c.current_action = "drink_water"; auto_handled = True
                else:
                    nearest_water = _find_nearest_tile_type(c, wm, "water", 30)
                    if nearest_water:
                        _step_toward(c, wm, nearest_water[0], nearest_water[1])
                        c.current_action = "seeking_water"; auto_handled = True
            
            if not auto_handled and c.hunger <= config.HUNGER_CRITICAL:
                for fid in ["berries","cooked_meat","raw_meat"]:
                    if c.has_item(fid):
                        msg = needs.process_eat(c, fid, ITEM_REGISTRY)
                        if "eats" in msg.lower():
                            c.remember(msg); add_event(msg)
                            c.current_action = "eat"; auto_handled = True; break
                if not auto_handled:
                    nb = wm.get_resources_near(c.x,c.y,5)
                    bt = [t for t in nb if t["resource"]=="berries"]
                    if bt and wm.harvest_resource(bt[0]["x"],bt[0]["y"]):
                        c.add_item("berries"); c.gain_skill_xp("foraging",1)
                        c.current_action = "gather_berries"; auto_handled = True
                    else:
                        nearest_food = wm.get_resources_near(c.x, c.y, 20)
                        berry_far = [t for t in nearest_food if t["resource"] == "berries"]
                        if berry_far:
                            _step_toward(c, wm, berry_far[0]["x"], berry_far[0]["y"])
                            c.current_action = "seeking_food"; auto_handled = True
            
            if not auto_handled and c.energy <= config.ENERGY_CRITICAL:
                msg = needs.process_sleep(c)
                c.remember(msg); add_event(msg)
                c.current_action = "sleep"; auto_handled = True

            # SUSTAINED REST: keep sleeping until energy recovers
            # Eating takes priority over sleeping
            if not auto_handled and c.energy < 40 and c.current_action == "sleep":
                if c.hunger < 45:
                    for fid in ["cooked_meat","berries","raw_meat","cooked_fish","raw_fish"]:
                        if c.has_item(fid):
                            msg = needs.process_eat(c, fid, ITEM_REGISTRY)
                            if "eats" in msg.lower():
                                c.remember(msg); add_event(msg)
                                c.current_action = "eat"; auto_handled = True; break
                if not auto_handled:
                    msg = needs.process_sleep(c)
                    c.remember(msg); add_event(msg)
                    c.current_action = "sleep"; auto_handled = True

            # MODERATE AUTO-EAT: eat food from inventory when hungry
            if not auto_handled and c.hunger < 45:
                for fid in ["cooked_meat","berries","raw_meat","cooked_fish","raw_fish"]:
                    if c.has_item(fid):
                        msg = needs.process_eat(c, fid, ITEM_REGISTRY)
                        if "eats" in msg.lower():
                            c.remember(msg); add_event(msg)
                            c.current_action = "eat"; auto_handled = True; break
            
            if not auto_handled and c.warmth <= config.WARMTH_CRITICAL:
                fr = try_start_fire(c, fires, wm)
                if fr["success"]:
                    c.remember(fr["message"]); add_event(fr["message"])
                    c.current_action = "make_fire"; auto_handled = True
                else:
                    nb = wm.get_resources_near(c.x,c.y,5)
                    wt = [t for t in nb if t["resource"]=="wood"]
                    if wt and wm.harvest_resource(wt[0]["x"],wt[0]["y"]):
                        c.add_item("wood_log"); c.gain_skill_xp("foraging",1)
                        c.current_action = "gather_wood"; auto_handled = True
                    else:
                        nearest_wood = wm.get_resources_near(c.x, c.y, 25)
                        wood_far = [t for t in nearest_wood if t["resource"] == "wood"]
                        if wood_far:
                            _step_toward(c, wm, wood_far[0]["x"], wood_far[0]["y"])
                            c.current_action = "seeking_wood"; auto_handled = True
            
            if auto_handled: continue
            
            # Pregnancy
            if c.is_pregnant:
                birth = social.process_pregnancy(c, te, db)
                if birth.get("birth"):
                    baby = birth["baby"]
                    if c.has_item("berries"): c.remove_item("berries",1); baby.add_item("berries",1)
                    pending_births.append(baby)
                    add_event(birth["message"])
            
            # ---- LLM DECISION (with fallback) ----
            c._think_counter += 1
            if c._think_counter >= config.CHARACTER_THINK_INTERVAL_TICKS:
                c._think_counter = 0
                decision, is_real_llm = await _llm_decide(c, chars, te, wm)
                action = decision.get("action", "explore")
                thought = decision.get("thought", "")
                c.last_thought = thought
                c.mood = decision.get("emotion", "neutral")
                
                # Check if this was a real LLM response or fallback
                if is_real_llm:
                    llm_successes += 1
                else:
                    llm_fallbacks += 1
                
                # Execute action
                if action == "explore":
                    for _ in range(6):
                        dx = random.choice([-1,0,1]); dy = random.choice([-1,0,1])
                        if dx==0 and dy==0: continue
                        if wm.is_passable(c.x+dx, c.y+dy): c.x+=dx; c.y+=dy; break
                    c.current_action = "explore"
                    c.track_lifetime_action("explore")
                elif action.startswith("gather_") and c.age_years >= 6:
                    r = action[7:]
                    nb = wm.get_resources_near(c.x,c.y,6)
                    rt = [t for t in nb if t["resource"]==r]
                    if rt and wm.harvest_resource(rt[0]["x"],rt[0]["y"]):
                        im = {"wood":"wood_log","stone":"rock","berries":"berries"}
                        c.add_item(im.get(r,r)); c.gain_skill_xp("foraging",1)
                    c.current_action = action
                    c.track_lifetime_action("gather")
                elif action.startswith("talk_to ") and c.age_years >= 8:
                    tn = action[8:].strip()
                    tgt = next((oc for oc in chars if oc.name==tn and oc.is_alive and oc.age_years>=8), None)
                    if tgt:
                        msg = social.process_talk(c, tgt, te, db)
                        c.remember(msg)
                    c.current_action = "talk"
                    c.track_lifetime_action("talk")
                elif action.startswith("mate_with ") and c.age_years >= 14:
                    tn = action[10:].strip()
                    tgt = next((oc for oc in chars if oc.name==tn and oc.is_alive), None)
                    if tgt:
                        result = social.try_reproduce(c, tgt, te, db)
                    c.current_action = "mate"
                    c.track_lifetime_action("mate")
                elif action == "sleep":
                    needs.process_sleep(c)
                    c.current_action = "sleep"
                    c.track_lifetime_action("sleep")
                elif action == "rest":
                    c.energy = min(config.MAX_ENERGY, c.energy+0.5)
                    c.current_action = "rest"
                    c.track_lifetime_action("rest")
                elif action == "make_fire" and c.age_years >= 8:
                    r = try_start_fire(c, fires, wm)
                    if r["success"]: c.remember(r["message"])
                    c.current_action = "make_fire"
                    c.track_lifetime_action("make_fire")
                elif action == "drink_water":
                    needs.process_drink(c, wm)
                    c.current_action = "drink_water"
                    c.track_lifetime_action("drink_water")
                elif action.startswith("eat "):
                    fid = action[4:].strip()
                    needs.process_eat(c, fid, ITEM_REGISTRY)
                    c.current_action = "eat"
                    c.track_lifetime_action("eat")
                elif action.startswith("craft "):
                    rest = action[6:]
                    if " from " in rest:
                        parts = rest.split(" from ",1)
                        ings = parts[1].split("+")
                        if len(ings)==2:
                            from systems.crafting import try_craft_known, try_craft_with_agent
                            kn = try_craft_known(c, ings[0].strip(), ings[1].strip())
                            if kn["success"]:
                                c.current_action = "craft"
                                c.track_lifetime_action("craft")
                            else:
                                try:
                                    r = await try_craft_with_agent(c, ings[0].strip(), ings[1].strip(), db, te)
                                    if r["success"]: c.current_action = "craft"; c.track_lifetime_action("craft")
                                except: pass
                elif action.startswith("hunt "):
                    at = action[5:].strip()
                    na = wm.get_animals_near(c.x,c.y,5)
                    tgts = [a for a in na if a.type==at]
                    if tgts:
                        t = tgts[0]
                        if abs(c.x-t.x)+abs(c.y-t.y)<=1:
                            if t.take_damage(2):
                                for iid,qty in t.drops.items(): c.add_item(iid,qty)
                                c.gain_skill_xp("hunting",5)
                            else:
                                c.gain_skill_xp("hunting",1)
                        else:
                            dx=1 if t.x>c.x else -1 if t.x<c.x else 0
                            dy=1 if t.y>c.y else -1 if t.y<c.y else 0
                            if wm.is_passable(c.x+dx,c.y+dy): c.x+=dx; c.y+=dy
                    c.current_action = "hunt"
                    c.track_lifetime_action("hunt")
                else:
                    c.current_action = action.split(" ")[0]
        
        chars.extend(pending_births)

        # ── REFLECTION: synthesize memories into beliefs ──
        for c in chars:
            if not c.is_alive:
                continue
            if c.reflection_system.needs_reflection(te.total_ticks, te.total_ticks):
                memories = [m.content for m in c.memory_stream.retrieve(
                    min_importance=0.2, limit=20, recency_bias=True
                )]
                if len(memories) >= config.REFLECTION_MIN_MEMORIES:
                    existing = [r.content for r in c.reflection_system.reflections]
                    new_refs = c.reflection_system.synthesize(
                        c.name, memories, existing, te.total_ticks,
                    )
                    for ref in new_refs:
                        c.remember(f"Reflection: {ref.content}", te.total_ticks)
                        if len(c.reflection_system.reflections) > config.REFLECTION_MAX_REFLECTIONS:
                            c.reflection_system.reflections.sort(key=lambda r: r.importance)
                            c.reflection_system.reflections = \
                                c.reflection_system.reflections[-config.REFLECTION_MAX_REFLECTIONS:]
            c.reflection_system.decay(te.total_ticks)

        # ── EVOLVING IDENTITY: personality shifts ──
        if te.total_ticks % config.IDENTITY_EVOLUTION_INTERVAL == 0:
            for c in chars:
                if not c.is_alive:
                    continue
                c.evolve_personality()

        if tick % LOG_INTERVAL == 0:
            for c in chars:
                if not c.is_alive: continue
                inv = {e["item_id"]:e["quantity"] for e in c.inventory}
                sk = {s.name:int(s.level) for s in c.skills.values() if s.level>0}
                metrics.append({
                    "tick":tick,"name":c.name,"age":c.age_years,
                    "hunger":round(c.hunger,1),"thirst":round(c.thirst,1),
                    "energy":round(c.energy,1),"warmth":round(c.warmth,1),
                    "social":round(c.social,1),"mood":c.mood,
                    "action":c.current_action,"thought":c.last_thought[:50],
                    "inventory":inv,"skills":sk,"x":c.x,"y":c.y,
                    "pregnant":c.is_pregnant,
                })
        
        await asyncio.sleep(0)
    
    db.close()
    return metrics, llm_successes, llm_fallbacks


async def main():
    print(f"=== OBSERVER v4 ({MAX_TICKS} ticks, LLM enabled) ===")
    print(f"Think interval: {config.CHARACTER_THINK_INTERVAL_TICKS} ticks")
    print(f"LLM max_tokens: {config.LLM_MAX_TOKENS}")
    print()
    
    start = time.time()
    metrics, llm_ok, llm_fb = await run_headless(42)
    elapsed = time.time()-start
    
    names = sorted(set(m["name"] for m in metrics))
    all_acts = Counter(m["action"] for m in metrics)
    
    print(f"\n=== RESULTS ({elapsed:.1f}s) ===")
    print(f"LLM decisions: {llm_ok} real, {llm_fb} fallback")
    print(f"Chars: {names} | Snapshots: {len(metrics)}")
    print(f"Actions: {all_acts.most_common(15)}")
    
    for name in names:
        cm = [m for m in metrics if m["name"]==name]
        if not cm: continue
        f,l = cm[0], cm[-1]
        acts = Counter(m["action"] for m in cm)
        
        print(f"\n  {name} (age {f['age']}→{l['age']}):")
        print(f"    H:{f['hunger']:.0f}→{l['hunger']:.0f} T:{f['thirst']:.0f}→{l['thirst']:.0f} E:{f['energy']:.0f}→{l['energy']:.0f}")
        print(f"    W:{f['warmth']:.0f}→{l['warmth']:.0f} S:{f['social']:.0f}→{l['social']:.0f}")
        print(f"    Mood: {f['mood']}→{l['mood']}")
        print(f"    Actions: {acts.most_common(8)}")
        print(f"    Inv: {l['inventory']} | Skills: {l['skills']}")
        thoughts = [m["thought"] for m in cm if m["thought"]]
        if thoughts: print(f"    Thoughts: {thoughts[-3:]}")
    
    # Issues
    issues = []
    for name in names:
        cm = [m for m in metrics if m["name"]==name]
        if cm:
            l = cm[-1]
            if l["hunger"]<25: issues.append(f"{name}: LOW HUNGER ({l['hunger']:.0f})")
            if l["thirst"]<20: issues.append(f"{name}: LOW THIRST ({l['thirst']:.0f})")
            if l["energy"]<15: issues.append(f"{name}: LOW ENERGY ({l['energy']:.0f})")
            if l["warmth"]<15: issues.append(f"{name}: LOW WARMTH ({l['warmth']:.0f})")
            if l["social"]<25: issues.append(f"{name}: LOW SOCIAL ({l['social']:.0f})")
            act_set = set(m["action"] for m in cm)
            if "talk" not in act_set and l["social"]<50:
                issues.append(f"{name}: NEVER TALKED (social={l['social']:.0f})")
    
    print(f"\n{'✓ No critical issues' if not issues else '⚠️  ISSUES ('+str(len(issues))+'):'}")
    for i in issues: print(f"  - {i}")
    
    return metrics, issues


if __name__ == "__main__":
    asyncio.run(main())
