You are a top 0.01% AI engineer and Python architect. You are implementing Phases 3–7 of CivilizationSim — elevating a working prehistoric civilization simulator into a production-grade system with a living ecosystem, deep character progression, narrative engine, god-mode interface, and 50+ agent scalability.

READ THE ENTIRE PROMPT BEFORE WRITING ANY CODE.

---

## CURRENT ARCHITECTURE (What Exists)

### Directory Layout
```
civilization_sim/
├── main.py                    # Game loop, execute_action, fallback AI, LLM thread pool
├── config.py                  # ALL constants (163 lines, 85+ constants)
├── observer.py                # Headless observer for verification
├── engine/
│   ├── world.py               # WorldMap (procedural tile gen, resources, animals)
│   └── time_engine.py         # TimeEngine (ticks, days, seasons, years)
├── entities/
│   ├── character.py           # Character class (277 lines — needs, skills, personality,
│   │                          #   memory_stream, life_stage, plan, tribe, specialization)
│   ├── animal.py              # Animal class (position, health, drops, movement)
│   └── item.py                # Item dataclass
├── systems/
│   ├── personality.py         # PersonalityTraits (OCEAN/Big Five, random(), describe())
│   ├── memory_stream.py       # Memory, MemoryStream (importance-weighted, retrieval)
│   ├── planning.py            # plan_needs_refresh, extract_plan, track_plan_action
│   ├── needs.py               # process_drink, process_eat, process_sleep, check_survival
│   ├── social.py              # process_talk, try_reproduce, process_pregnancy
│   ├── crafting.py            # ITEM_REGISTRY, RECIPE_REGISTRY, try_craft_with_agent
│   ├── storyteller.py         # Storyteller (dramatic tension, 8 event types)
│   ├── chronicle.py           # Chronicle (markdown history, record/save/generate)
│   ├── tribe.py               # TribeManager (formation, knowledge sharing, roles)
│   ├── culture.py             # CultureManager (memes, traditions, taboos, stories)
│   ├── economy.py             # EconomyManager (barter, food sharing, wealth)
│   ├── governance.py          # GovernanceManager (rules, enforcement, councils)
│   └── religion.py            # ReligionManager (beliefs, rituals, shamans)
├── agents/
│   ├── character_agent.py     # SYSTEM_PROMPT, _extract_json (5-strategy parser)
│   ├── crafting_agent.py      # LLM-powered recipe discovery
│   └── memory.py              # WorldDatabase (SQLite persistence)
├── renderer/
│   ├── tile_renderer.py       # render_tiles, invalidate_cache
│   ├── entity_renderer.py     # render_characters, render_fires, render_animals
│   └── hud.py                 # add_event, render_character_panel, render_time_bar, etc.
└── tests/                     # 16 unit tests (test_character.py, test_world.py, etc.)
```

### Critical Architectural Patterns (DO NOT BREAK)
1. **Characters are regular classes** (not dataclasses) with typed attributes
2. **Systems are stateless functions or manager classes** in `systems/` modules
3. **LLM calls use `httpx`** with OpenCode Go API at `https://opencode.ai/zen/go/v1/chat/completions`
4. **Model is `deepseek-v4-flash`** — a REASONING model needing `max_tokens >= 2000`
5. **JSON extraction** uses `_extract_json()` from `agents/character_agent.py` — 5-strategy parser
6. **Fallback AI** is `_make_survival_fallback()` in `main.py` — parses character state string
7. **Auto-survival** runs in `run_simulation_tick()` — handles critical needs before LLM
8. **Thread pool** for LLM calls (`concurrent.futures.ThreadPoolExecutor`, max_workers=4)
9. **Config lives in `config.py`** — NO magic numbers ANYWHERE else
10. **`add_event()`** in `renderer/hud.py` for logging
11. **Managers follow tick pattern**: `manager.tick(characters, time_engine)` called in `run_simulation_tick()`
12. **Globals** declared at module level in `main.py`, initialized in `main_async()`

### Current Character.__init__ Fields (in order)
```python
self.name, self.sex, self.x, self.y, self.age_years, self.age_days
self.is_alive, self.is_pregnant, self.pregnancy_days
self.hunger, self.thirst, self.energy, self.warmth, self.social
self.personality: PersonalityTraits
self.inventory: list[dict]
self.equipped: dict[str, str]
self.skills: dict[str, Skill]  # 9 skills
self.known_recipes, self.known_facts
self.memory_stream: MemoryStream
self._action_stats: dict[str, list[int]]
self.relationships: list[Relationship]
self.current_action, self.last_thought, self.mood, self._think_counter
self.current_plan, self.plan_progress, self.last_plan_day
self.tribe_name, self.tribe_role, self.specialization
```

### Current WorldMap Capabilities
- 80x60 tile grid, procedural generation (grass/dirt/water/stone/tree)
- Resources: wood, stone, berries (scattered, harvested, no regrowth)
- Animals: rabbit, deer, wolf (move, take damage, drop items)
- `get_resources_near(x, y, range)` → list of resource tiles
- `get_animals_near(x, y, range)` → list of animals
- `harvest_resource(x, y)` → remove resource, return bool
- `is_passable(x, y)` → bool
- `get_tile(x, y)` → Tile object
- NO plant regrowth, NO food chains, NO weather, NO biomes, NO elevation

### Existing Integration Points in main.py
```python
# run_simulation_tick() calls, in order:
time_engine.tick()
storyteller.tick() → _process_storyteller_event()
# character loop: decay_needs, check_survival, auto-survival, LLM decisions, pregnancy
tribe_manager.tick()
culture_manager.tick()
economy_manager.tick()
governance_manager.tick()
religion_manager.tick()
```

### 16 Unit Tests (MUST ALL PASS AFTER EVERY PHASE)
- `tests/test_character.py` — tests `get_state_summary()` output format, needs values
- `tests/test_world.py` — tests world generation, resource scattering, animal spawning
- `tests/test_tile_renderer.py` — tests renderer logic

---

## WHAT YOU ARE BUILDING

### PHASE 3 — THE WORLD (Ecology, Weather, Disasters)
**Goal:** A living, breathing ecosystem that creates emergent drama.

#### 3.1 Ecology System — `systems/ecology.py`
```
Plant growth cycles:
- Berries regrow after 300-500 ticks on existing berry tiles
- Trees can spread seeds to adjacent grass tiles (5% chance per 200 ticks)
- Resources have max density (prevent infinite berry fields)

Animal population dynamics:
- Predator-prey: wolves hunt rabbits/deer when hungry
- Rabbit breeding: if 2+ rabbits within 5 tiles, 10% chance per 600 ticks to spawn a baby
- Deer migration: move toward grass tiles with trees nearby
- Starvation: animals die if they can't find food for 400+ ticks
- Overhunting consequences: if animal population drops below 5, respawn rate doubles

Food chains:
- Grass → Rabbit → Wolf
- Trees/Berries → Deer → Wolf
- Characters can observe: "The wolves have been hunting rabbits. Few remain."
```
- [ ] Create `systems/ecology.py` with `EcologyManager` class
- [ ] `tick(characters, world_map, time_engine)` — called each tick
- [ ] Plant regrowth: track `_regrowth_timers` dict for harvested resources
- [ ] Animal AI: predator hunt, prey flee, breeding, starvation
- [ ] Update `config.py`: ECOLOGY_BERRY_REGROW_TICKS, ECOLOGY_TREE_SPREAD_CHANCE, etc.
- [ ] Integrate into `run_simulation_tick()`: `ecology_manager.tick(characters, world_map, time_engine)`

#### 3.2 Weather & Climate — `systems/weather.py`
```
Weather states cycle:
- Clear → Cloudy → Rain → Storm → Clear (with random transitions)
- Snow in winter (every 3rd winter day)
- Fog reduces visibility (animals harder to spot)

Effects:
- Rain: fills thirst slightly if character is outside (no need to find water)
- Storm: warmth decays 3x faster, characters seek shelter
- Snow: movement speed halved, warmth decays 2x faster
- Fog: get_animals_near returns half as many animals

Seasonal effects (already have is_winter, enhance):
- Spring: berry regrowth 2x faster
- Summer: thirst decays 1.5x faster
- Autumn: deer migration passes through more often
- Winter: berry_resource_amount is 0 (no berries available)

Visual feedback: (minimal — just event log messages for Phase 3)
- "Rain begins to fall."
- "A storm is coming — seek shelter!"
- "Snow blankets the ground."
```
- [ ] Create `systems/weather.py` with `WeatherManager` class
- [ ] Weather states: CLEAR, CLOUDY, RAIN, STORM, SNOW, FOG
- [ ] State transitions with weighted randomness
- [ ] `tick(characters, time_engine)` — called each tick
- [ ] Apply weather effects to character decay_needs multipliers
- [ ] Update `main.py` `decay_needs` call: pass weather state
- [ ] Update `config.py`: weather transition probabilities, multipliers

#### 3.3 Disasters — enhance `systems/storyteller.py`
```
Add to existing Storyteller EVENTS dict:
- "wildfire": spreads from fire tiles to adjacent grass/trees (5% per tick)
- "flood": water tiles expand 2 tiles outward for 100 ticks
- "plague": 20% of tribe members get "sick" status (hunger decays 3x faster for 200 ticks)
- "predator_attack": wolves actively hunt the nearest character

Disaster aftermath:
- Characters remember disasters as high-importance memories
- Tribe may create taboos ("don't build fire near dry grass")
- Chronicle records disasters
```
- [ ] Add disaster event types to `Storyteller.EVENTS`
- [ ] Implement `_process_wildfire()`, `_process_flood()` in `_process_storyteller_event()`
- [ ] Add "sick" status to Character: `self.is_sick: bool = False`, `self.sick_ticks: int = 0`
- [ ] Sick characters: decay needs 3x faster, can't hunt/craft, need medicine
- [ ] Update `config.py`: DISASTER_WILDFIRE_SPREAD_CHANCE, DISASTER_FLOOD_DURATION, etc.

#### 3.4 Deeper World Generation — enhance `engine/world.py`
```
Biome system:
- Forest: dense trees, deer/rabbits common, mushrooms (new resource)
- Plains: grass, scattered berries, rabbits common
- Mountains: stone-rich, caves (new tile type), goats (new animal)
- Swamp: water-heavy, reeds (new resource), frogs (new animal), disease risk
- Desert: sparse resources, sand tiles, cacti (new resource), snakes (new animal)

Rivers:
- Replace static water column with flowing river path (snake algorithm)
- River tiles provide infinite drinking water
- Fish resource (new animal, swims in river, drops raw_fish)

Elevation:
- Each tile gets height value (0.0-1.0)
- Mountains have height > 0.8
- Elevation affects movement (takes 2 ticks to move uphill)
- Visual: slight color variation at tile level (darker = higher)

Caves:
- 3-5 cave entrances scattered on mountain tiles
- Cave tiles are underground rooms (5-8 connected tiles each)
- Caves have: flint deposits, mushrooms, shelter from weather
- Characters can discover caves by exploring mountain tiles
```
- [ ] Add `Biome` enum and `Tile.biome` attribute
- [ ] Add `Tile.height` attribute
- [ ] Add `Tile.is_cave` attribute and cave generation
- [ ] Add river generation (replace static water column)
- [ ] Add new animals: goat, frog, snake, fish
- [ ] Add new resources: mushroom, reed, cactus, flint_deposit
- [ ] Update `renderer/tile_renderer.py` for biome-aware coloring
- [ ] Update `config.py`: biome distribution weights, cave count, river width

---

### PHASE 4 — THE CHARACTER (Life Depth, Health, Identity)
**Goal:** Every character is a unique individual with full life story.

#### 4.1 Health System — `systems/health.py`
```
Wound tracking:
- Characters can get injured from: hunting (20% chance), wolf attacks (80%), falling (5% explore mountain)
- Wound severity: minor (heals 50 ticks), moderate (200 ticks, -20% energy), severe (500 ticks, -40% energy, death risk)
- Wounds stored as list: [{"type": "cut", "severity": "moderate", "ticks_remaining": 200, "cause": "wolf"}]

Illness:
- Sick from: plague (storyteller), drinking dirty water (5% chance if no tribe), eating raw meat (15% chance)
- Illness effects: hunger/thirst/energy decay 2-3x faster
- Recovery: rest + time, or medicine skill character treats them

Treatment:
- Characters with medicine skill >= 2.0 can treat wounds (reduces remaining ticks by 50%)
- Herbal remedy crafting: combine "herb" (new resource) with water = remedy_item
- Tribe members with healer specialization auto-treat nearby wounded

Death rites:
- When character dies, tribe members within 5 tiles gain "mourning" mood
- Chronicle records death with full context
- Tribe may create burial tradition after 3+ deaths
```
- [ ] Create `systems/health.py` with `HealthManager` class
- [ ] Add to Character: `self.wounds: list[dict]`, `self.is_sick`, `self.sick_ticks`
- [ ] `tick(characters, time_engine)` — heal wounds over time, sickness progression
- [ ] Injury events in `execute_action`: hunting accidents, exploration falls
- [ ] Treatment actions in `execute_action`: "treat <name>" social action
- [ ] Update `config.py`: wound severities, illness durations, treatment effectiveness

#### 4.2 Skill Trees — enhance `entities/character.py`
```
Deepen the flat 9 skills into specialties:

foraging  ─┬─ botany (identify edible plants, +20% berry yield)
           └─ tracking (find animals, +30% hunt range)

hunting   ─┬─ archery (ranged attacks, +50% damage)
           └─ trapping (passive food, spawn trap items)
           └─ butchering (+50% meat from kills)

crafting  ─┬─ stoneworking (better tools, +30% durability)
           ├─ woodworking (better shelter, bows)
           └─ weaving (clothing from fur, baskets for storage)

building  ─┬─ carpentry (faster building)
           └─ masonry (stone walls, permanent structures)

farming   ─┬─ crop_rotation (higher yield)
           └─ animal_husbandry (tame animals)

medicine  ─┬─ herbalism (find herbs, craft remedies)
           └─ surgery (treat severe wounds)

cooking   ─┬─ preservation (food lasts longer)
           └─ fermentation (new recipes)

social    ─┬─ persuasion (better trade deals)
           └─ leadership (tribe morale bonus)
           └─ teaching (faster skill transfer)

fire      ─┬─ fire_starting (90% success rate)
           └─ fire_keeping (fires last 2x longer)
```
- [ ] Add `Skill.specialties: dict[str, float]` (specialty_name → level)
- [ ] When skill reaches level 3: unlock first specialty, level 5: second
- [ ] Apply specialty bonuses in relevant action handlers
- [ ] Update `get_state_summary()` to show specialties
- [ ] Add `config.SKILL_SPECIALTIES` dict defining available specialties per skill
- [ ] Add `config.SKILL_SPECIALTY_UNLOCK_LEVELS = [3, 5]`

#### 4.3 Appearance & Reputation — `systems/reputation.py`
```
Physical traits (inheritable, set at birth):
- height: float (gaussian centered on 1.0, ±0.2)
- build: "slight" | "average" | "stocky"
- hair_color: "black" | "brown" | "red" | "blonde" (from parents or random)
- Children inherit blend of parent traits

Reputation system:
- Each character tracks how others perceive them
- `self.reputation: dict[str, float]` — character_name → reputation score (-100 to 100)
- Actions affect reputation:
  - Sharing food: +10
  - Healing someone: +20
  - Hunting for tribe: +5
  - Hoarding food while others starve: -15
  - Attacking tribe member: -50
- High reputation → more likely to be chosen as chief/shaman
- Low reputation → social isolation, relationship decay

Name changes:
- Characters earn titles at milestones:
  - "the Elder" at age 50
  - "the Brave" after 5+ successful hunts
  - "the Wise" after discovering 3+ recipes
  - "the Healer" after treating 5+ wounds
```
- [ ] Create `systems/reputation.py` with `ReputationManager`
- [ ] Add to Character: `self.height`, `self.build`, `self.hair_color`, `self.title`
- [ ] Add to Character: `self.reputation: dict[str, float]`
- [ ] Inherit physical traits in reproduction
- [ ] Track reputation changes in `execute_action`
- [ ] Apply title logic in `run_simulation_tick` age/discovery checks
- [ ] Update `config.py`: reputation deltas per action, title requirements

---

### PHASE 5 — THE NARRATIVE (Drama, Quests, Arcs)
**Goal:** The simulation produces compelling emergent stories.

#### 5.1 Character Arcs — `systems/arcs.py`
```
Track and detect narrative arcs:
- "Rags to Riches": gatherer → chief (triggers when tribe_role changes to chief)
- "Redemption": reputation drops below -50 then rises above 50
- "Rivalry": two characters with relationship.affection < 20 compete for same role
- "Mentor": character with skill >= 5 teaches character with skill <= 1
- "Tragedy": beloved character (reputation > 80) dies

Arc state machine:
- Each character tracks active arcs
- Arcs have chapters: beginning, middle, climax, resolution
- Chronicle records arc milestones
- Storyteller can trigger arc-appropriate events
```
- [ ] Create `systems/arcs.py` with `ArcManager` class
- [ ] `Arc` dataclass: type, character_name, stage, started_tick, chapters: list
- [ ] `tick(characters, time_engine, chronicle)` — detect arc state changes
- [ ] Record arc milestones in chronicle
- [ ] Update `config.py`: arc trigger thresholds

#### 5.2 Quest Generation — `systems/quests.py`
```
LLM-generated quests based on current state:
- Periodic check: every 200 ticks, 30% chance to generate a quest
- Quest prompt sent to LLM with tribe context:
  "The tribe needs: [lowest resource]. Someone is: [sick/hurt]. 
   Generate a short quest for the tribe."
- Quest has: title, description, objective, reward, deadline_ticks

Quest types:
- "Find healing herbs for sick [name]"
- "Hunt the wolf that attacked [name]"
- "Build a shrine to honor the fire spirits"
- "Explore the eastern mountains for flint"
- "Teach [young_char] how to hunt"

Quest tracking:
- Active quests stored on Tribe
- Characters can complete quest objectives
- Completion grants: skill XP, reputation, tribe morale
- Failed quests: slight reputation penalty
- Quests displayed in HUD
```
- [ ] Create `systems/quests.py` with `QuestManager` class
- [ ] `Quest` dataclass: title, description, objective, reward, deadline, status
- [ ] LLM integration: generate quest via thread pool (use existing `_sync_get_decision` pattern)
- [ ] `tick(characters, time_engine)` — check quest completion, expire deadlines
- [ ] Display active quests in HUD
- [ ] Update `config.py`: QUEST_GENERATION_INTERVAL, QUEST_DEADLINE_TICKS

---

### PHASE 6 — THE INTERFACE (God Mode, Visualization, Control)
**Goal:** The player feels like a god watching a living world.

#### 6.1 God Mode Panel — enhance `renderer/hud.py`
```
Right-click context menu on entities:
- Character: Inspect (full state), Whisper (inject suggestion), Kill, Heal, Teleport
- Tile: Spawn Resource, Spawn Animal, Set Fire
- Empty: Spawn Character, Drop Item

God mode toggle:
- Press G to enter/exit God Mode
- In God Mode: pause on right-click, time controls active

Spawn panel (bottom of HUD):
- Buttons: Spawn Character, Spawn Animal (select type), Drop Item (select type)
- Spawned entities appear at cursor position

Inspector panel (replaces character panel in God Mode):
- Full attribute dump: all needs, skills, personality, memories, relationships
- Editable fields: needs values (sliders), mood, action override
```
- [ ] Add `renderer/god_panel.py` with `render_god_panel()`, `handle_god_click()`
- [ ] Track `god_mode: bool` and `god_selected_entity` in main.py
- [ ] Right-click context menu with action buttons
- [ ] Spawn panel for entities/items
- [ ] Inspector with editable fields
- [ ] Update `main.py` `handle_events()` for god mode input

#### 6.2 Enhanced Visualization — enhance renderers
```
Minimap:
- Small 160x120 overview in bottom-left corner
- Shows terrain colors, character dots (green=alive, red=injured, gray=dead)
- White rectangle shows current viewport

Relationship web:
- Press R to toggle relationship overlay
- Lines between characters: green=friend, red=rival, gold=partner, blue=child/parent
- Line thickness = affection strength

Timeline scrubber:
- Bottom bar showing game years
- Chronicle entries as dots on the timeline
- Click to "rewind" — shows state at that point (read-only replay)

Character portraits:
- Simple colored circles with faces based on mood:
  - Happy: green circle, upturned arc
  - Sad: blue circle, downturned arc
  - Angry: red circle, angled brows
  - Neutral: gray circle, flat line
- Traits shown as small icons on the circle
```
- [ ] Add `renderer/minimap.py`: `render_minimap(screen, world_map, characters, camera_x, camera_y)`
- [ ] Add `renderer/relationship_web.py`: `render_relationship_web(screen, characters)`
- [ ] Add `renderer/timeline.py`: `render_timeline(screen, chronicle, time_engine)`
- [ ] Update `entity_renderer.py`: character portraits with mood indicators
- [ ] Update `main.py` `render()`: call new renderers conditionally

#### 6.3 Narrative Log (enhance existing)
```
Filter by:
- Event type: All, Danger, Social, Discovery, Death, Birth
- Character: dropdown to filter by specific character
- Importance: slider 0-10

Color coding:
- Danger: red text
- Social: blue text  
- Discovery: gold text
- Death: dark gray text
- Birth: green text

Clickable events:
- Click event → camera pans to event location
- Right-click event → inspect involved characters
```
- [ ] Enhance `renderer/hud.py` `render_event_log()`:
- [ ] Add filter buttons at top of event log panel
- [ ] Color-code event text by type
- [ ] Make events clickable (store location with each event)
- [ ] Update `add_event()` to accept optional type and location params

#### 6.4 Statistics Dashboard — `renderer/stats.py`
```
Toggle with Tab (cycle: character select → stats dashboard → character select)
Stats panel:
- Population: line graph over last 50 years
- Resources: bar chart of current stockpiles
- Skills: heatmap of skills across tribe members
- Health: pie chart of healthy/wounded/sick
- Happiness: average mood over time
- Tech: number of known recipes over time

Data collection:
- StatsManager tracks metrics each year
- Simple arrays for time-series data (last 50 data points)
- Render as simple ASCII/primitive graphs (no matplotlib dependency)
```
- [ ] Create `systems/stats.py` with `StatsManager`
- [ ] `StatsManager.tick(characters, time_engine)` — collect yearly snapshots
- [ ] Create `renderer/stats.py` with `render_stats_dashboard()`
- [ ] Render line charts, bar charts, heatmaps using pygame primitives
- [ ] Toggle with Tab key (cycle: character → stats → character)

---

### PHASE 7 — PERFORMANCE & SCALE
**Goal:** Support 50+ LLM-powered agents smoothly.

#### 7.1 Tiered AI — `systems/ai_tiers.py`
```
Three decision tiers:
- Tier 1 (LLM): Named characters with rich inner lives — full Memory/Reflection/Planning
- Tier 2 (Hybrid): Tribe members with simple AI + occasional LLM calls (every 120 ticks)
  - Uses personality-aware fallback for most decisions
  - LLM called only for major decisions (mate, craft discovery, crisis)
- Tier 3 (Scripted): Animals, weather, plants — pure simulation, no LLM

Tier assignment:
- STARTING_CHARACTERS → Tier 1
- First 5 births → Tier 1
- Births 6-15 → Tier 2
- Births 16+ → Tier 2 (LLM interval = 240 ticks)
- Strangers from storyteller → Tier 2

Tier promotion:
- Tier 2 characters promoted to Tier 1 if they:
  - Become chief/shaman (leadership role)
  - Score a major discovery
  - Survive a major disaster
```
- [ ] Create `systems/ai_tiers.py` with `AITierManager`
- [ ] Add to Character: `self.ai_tier: int = 1`
- [ ] `tick(characters, time_engine)` — promote/demote tiers
- [ ] Update `run_simulation_tick`: skip LLM for Tier 2 characters based on interval
- [ ] Update `config.py`: TIER1_THINK_INTERVAL, TIER2_THINK_INTERVAL, TIER2_LLM_INTERVAL

#### 7.2 LLM Optimization
```
Batch processing:
- Instead of firing LLM calls individually, collect pending Tier 1 decisions
- Every 10 ticks, batch process up to 4 characters in one LLM call
- Prompt: "Character 1 state: ... Decision: ... | Character 2 state: ... Decision: ..."
- Parse batch response into individual decisions

Caching:
- If character state hasn't changed significantly (< 5% need change, same location, same nearby):
  - Reuse last decision for 1-2 extra cycles
  - Cache key: (character_name, rounded_needs, rounded_position, nearby_count)

Priority queue:
- Critical needs → immediate LLM (skip batch)
- Social actions → medium priority
- Exploration/crafting → low priority, can batch

Token budget:
- Each character gets N tokens per game-day
- Track tokens_used today, reset at midnight
- Budget-aware: shorter prompts when budget is low
```
- [ ] Add `_pending_batch_decisions: list` to main.py
- [ ] Implement `_process_batch_decisions()` — single LLM call for multiple characters
- [ ] Add decision caching with change detection
- [ ] Implement priority system in the think loop
- [ ] Add token budget tracking to Character
- [ ] Update `config.py`: BATCH_MAX_CHARACTERS, CACHE_CHANGE_THRESHOLD, TOKEN_BUDGET_PER_DAY

#### 7.3 Spatial Optimization
```
Activity bubbles:
- Characters within 15 tiles share environment context
- Instead of building context for each character, build once per bubble
- Characters in the same bubble get identical world_desc

Chunk-based updates:
- World divided into 20x15 tile chunks (4x4 grid of chunks)
- Only chunks with characters get full ecology/weather updates
- Empty chunks: simplified tick (just animal movement, no plant growth)

LOD for distant entities:
- Characters > 30 tiles from camera: update every 3 ticks instead of every tick
- Animals > 50 tiles from camera: skip movement, just track population counts
```
- [ ] Create `systems/spatial.py` with `SpatialManager`
- [ ] Chunk system: divide world into config.CHUNK_SIZE chunks
- [ ] Activity bubble context sharing
- [ ] LOD system: tag entities with update frequency
- [ ] Integrate into `run_simulation_tick` first (before character loop)
- [ ] Update `config.py`: CHUNK_SIZE, LOD_DISTANCES, BUBBLE_RANGE

---

## IMPLEMENTATION RULES (ALL PHASES)

**Rule 1 — Plan before code.** Before creating each file, trace through the full execution path. What imports what? What depends on what?

**Rule 2 — No regressions.** The 16 existing tests in `tests/` must continue to pass. Run `python3 -m pytest tests/ -q` after EACH file.

**Rule 3 — Every function works on first call.** No stubs. No `pass`. No `# TODO`. If a function exists, it must produce correct output.

**Rule 4 — Constants in config.py.** No magic numbers ANYWHERE. If ecology needs a regrowth timer, it goes in config. If skill trees need unlock levels, config.

**Rule 5 — Use existing infrastructure.** `WorldDatabase` for persistence. `_extract_json()` for LLM output. `add_event()` for logging. `ITEM_REGISTRY` for items. Manager tick pattern for systems.

**Rule 6 — Thread safety.** `_sync_get_decision()` runs in a thread pool. Don't add shared mutable state that isn't thread-safe.

**Rule 7 — LLM aware.** The model is `deepseek-v4-flash` — takes 5-15 seconds per call, uses reasoning tokens. Don't call the LLM more than ~2x per character per minute. Batch when possible.

**Rule 8 — Performance first.** All new tick() methods must be O(n) where n = number of characters. No O(n²) loops over all character pairs per tick.

**Rule 9 — Observer compatible.** `python3 observer.py` must import without errors at every checkpoint. Don't break the observer's imports from `main`.

**Rule 10 — HUD compatible.** All new events use `add_event()`. New visuals extend the render pipeline, don't replace it.

---

## EXECUTION ORDER (Optimized for Parallelism)

```
BATCH A (independent — can be built simultaneously):
  A1. Create systems/ecology.py           (EcologyManager)
  A2. Create systems/weather.py           (WeatherManager)
  A3. Create systems/health.py            (HealthManager)
  A4. Create systems/reputation.py        (ReputationManager)
  A5. Create systems/stats.py             (StatsManager — data collection)
  A6. Create systems/spatial.py           (SpatialManager — chunk/LOD)
  A7. Create systems/ai_tiers.py          (AITierManager)

BATCH B (depends on A1-A7):
  B1. Update entities/character.py        (wounds, sick, height, build, hair, title, reputation, ai_tier)
  B2. Update config.py                    (ALL new constants from all phases)
  B3. Update engine/world.py              (biomes, height, caves, rivers, new animals)

BATCH C (depends on B1-B3):
  C1. Create systems/arcs.py              (narrative arcs)
  C2. Create systems/quests.py            (quest generation)
  C3. Update systems/storyteller.py       (disaster events: wildfire, flood, plague)
  C4. Update systems/crafting.py          (new items: herb, remedy, trap, reed items)

BATCH D (depends on B1-B3, independent of C):
  D1. Create renderer/minimap.py          (minimap rendering)
  D2. Create renderer/relationship_web.py (relationship visualization)
  D3. Create renderer/timeline.py         (timeline scrubber)
  D4. Create renderer/stats.py            (stats dashboard rendering)
  D5. Create renderer/god_panel.py        (god mode panel)

BATCH E (depends on B1-D5):
  E1. Update main.py                      (integrate everything — imports, globals, tick calls, render calls, god mode, batch LLM)
  E2. Update renderer/hud.py              (enhanced event log, filters)
  E3. Update renderer/entity_renderer.py  (character portraits, mood)
  E4. Run tests: python3 -m pytest tests/ -q
  E5. Run observer: python3 observer.py
```

---

## PHASE-BY-PHASE VERIFICATION CHECKLISTS

### Phase 3 Verification
- [ ] `EcologyManager().tick(chars, wm, te)` runs without errors
- [ ] Berries regrow on harvested tiles after 300-500 ticks
- [ ] Wolves hunt rabbits when hungry
- [ ] `WeatherManager().tick(chars, te)` cycles through weather states
- [ ] Storm causes "seek shelter" event log entry
- [ ] `Storyteller` disaster events fire and execute
- [ ] Biomes generate correctly in WorldMap
- [ ] Rivers flow as connected path (not static column)
- [ ] Caves generate on mountain tiles
- [ ] All 16 tests pass

### Phase 4 Verification
- [ ] Characters can receive wounds from hunting
- [ ] `HealthManager` heals wounds over time
- [ ] Sick characters have accelerated need decay
- [ ] Skill specialties unlock at levels 3 and 5
- [ ] Child inherits parent hair color
- [ ] Reputation changes on food sharing
- [ ] Character earns title after milestones
- [ ] All 16 tests pass

### Phase 5 Verification
- [ ] Arc detection triggers on role change
- [ ] Quest generated by LLM has valid objective
- [ ] Quest completion grants rewards
- [ ] Chronicle records arc milestones
- [ ] Quest expires after deadline
- [ ] All 16 tests pass

### Phase 6 Verification
- [ ] God mode toggles with G key
- [ ] Right-click spawn menu works
- [ ] Minimap renders in corner
- [ ] Relationship web shows connections
- [ ] Timeline shows chronicle entries
- [ ] Stats dashboard renders charts
- [ ] Event log filters work
- [ ] All 16 tests pass

### Phase 7 Verification
- [ ] Tier 2 characters use fallback AI most of the time
- [ ] Batch LLM processes multiple characters in one call
- [ ] Decision cache reuses recent decisions
- [ ] Activity bubbles share context
- [ ] Chunk system reduces updates for empty areas
- [ ] 50 characters run without crashing (observer test)
- [ ] All 16 tests pass

---

## FINAL VERIFICATION (Before Declaring Done)

- [ ] `python3 -m pytest tests/ -q` — all 16 tests pass
- [ ] `python3 observer.py` — runs 240 ticks without import errors or crashes
- [ ] `python3 main.py` — launches, renders, characters act, no crashes in first 60 seconds
- [ ] No `# TODO` comments anywhere
- [ ] No unused imports
- [ ] No magic numbers outside config.py
- [ ] All new managers follow the `tick(characters, time_engine)` pattern
- [ ] `config.py` contains ALL new constants (check each system for hardcoded numbers)
- [ ] `get_state_summary()` output includes: health status, reputation, title, specialties

---

## WHAT "GOOD" LOOKS LIKE

```python
# Good — ecology with regrowth
def _regrow_resources(self, world_map, tick):
    for pos, regrow_tick in list(self._regrowth_timers.items()):
        if tick >= regrow_tick:
            tile = world_map.get_tile(pos[0], pos[1])
            if tile and tile.resource == "berries" and tile.resource_amount == 0:
                tile.resource_amount = random.randint(2, 5)

# Bad — static resources
# (no regrowth — berries gone forever after harvest)
```

```python
# Good — tiered AI with fallback
if character.ai_tier == 2 and character._think_counter % TIER2_LLM_INTERVAL != 0:
    decision = _make_survival_fallback(character.get_state_summary(""))
    await execute_action(character, decision, db, time_engine)
    continue

# Bad — every character gets full LLM every cycle
# (burns API budget, blocks rendering, doesn't scale)
```

```python
# Good — batch LLM for efficiency
batch_state = "\n---\n".join(states)
batch_decision = _sync_get_batch_decision(batch_state)
for i, char in enumerate(batch_chars):
    await execute_action(char, batch_decision[i], db, te)

# Bad — sequential individual LLM calls
# (4x the latency, 4x the cost)
```
