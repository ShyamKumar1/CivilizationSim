You are a top 0.1% AI engineer and Python architect. You are implementing Phase 1 of the GOD_TIER_PLAN for CivilizationSim — a living prehistoric civilization simulator where every human character is powered by an LLM brain.

READ THE ENTIRE PROMPT BEFORE WRITING ANY CODE.

---

## PROJECT CONTEXT

**Current state:** The simulation works. Two characters (Kael, Lyra) survive, gather, craft, eat, drink, sleep, make fire, talk, mate, and reproduce. Skills progress. The LLM (`deepseek-v4-flash` via OpenCode Go API) makes decisions. A fallback survival AI handles critical needs. 16 unit tests pass.

**Current files you'll modify:**
- `entities/character.py` — Character class, needs, inventory, skills, memory
- `main.py` — Game loop, execute_action, fallback AI
- `agents/character_agent.py` — System prompt, LLM call, JSON extraction
- `config.py` — All constants

**Current files you'll create:**
- `systems/personality.py` — Personality trait system
- `systems/memory_stream.py` — Memory Stream with reflection
- `systems/storyteller.py` — AI Storyteller event scheduler
- `systems/chronicle.py` — Civilization history chronicle

**Key architectural patterns in the codebase:**
- Characters are regular classes (not dataclasses) with typed attributes
- Systems are stateless functions in `systems/` modules
- LLM calls use `httpx` with the OpenCode Go API at `https://opencode.ai/zen/go/v1/chat/completions`
- The model is `deepseek-v4-flash` — a REASONING model that needs `max_tokens >= 2000`
- JSON extraction uses `_extract_json()` from `agents/character_agent.py` — a 5-strategy parser
- The fallback AI is `_make_survival_fallback()` in `main.py` — parses character state string
- Auto-survival runs in `run_simulation_tick()` in `main.py` — handles critical needs before LLM
- Database is SQLite via `WorldDatabase` in `agents/memory.py`
- Config lives in `config.py` with all constants

---

## WHAT YOU ARE BUILDING (Phase 1 — The Mind)

### 1. PERSONALITY TRAITS SYSTEM

Create `systems/personality.py` with:

```python
@dataclass
class PersonalityTraits:
    openness: float = 0.5          # 0.0-1.0: curiosity, creativity, exploration drive
    conscientiousness: float = 0.5  # 0.0-1.0: diligence, planning, organization
    extraversion: float = 0.5       # 0.0-1.0: social drive, talkativeness
    agreeableness: float = 0.5      # 0.0-1.0: cooperation, trust, helpfulness
    neuroticism: float = 0.5        # 0.0-1.0: anxiety, fear response, stress sensitivity

    @staticmethod
    def random() -> 'PersonalityTraits':
        """Generate random traits using Gaussian distribution centered at 0.5."""
        import random
        def gauss(): return max(0.0, min(1.0, random.gauss(0.5, 0.15)))
        return PersonalityTraits(gauss(), gauss(), gauss(), gauss(), gauss())

    def to_dict(self) -> dict: ...
    def describe(self) -> str:
        """Return a natural-language description of the personality."""
        # e.g. "curious, diligent, reserved, cooperative, calm"
```

**How traits affect behavior:**
- High `openness` → more likely to explore, try new crafting combos, wander far
- High `conscientiousness` → more likely to gather before hungry, stockpile resources, build shelter
- High `extraversion` → lower social threshold (talk at social ≤ 60 instead of 50), initiates conversation more
- High `agreeableness` → more likely to share food, help injured tribe members, avoid conflict
- High `neuroticism` → more likely to flee danger, sleep at higher energy, hoard food

**Integration into Character:**
Add `self.personality: PersonalityTraits = PersonalityTraits.random()` to `Character.__init__()`.

---

### 2. MEMORY STREAM

Replace the current `memory_log: list[str]` (FIFO, 20 entries) with a proper Memory Stream. Create `systems/memory_stream.py`:

```python
@dataclass
class Memory:
    content: str           # What happened
    timestamp: int         # Game tick when it occurred
    importance: float      # 0.0-1.0: how significant is this memory?
    tags: list[str]        # e.g. ["social", "danger", "discovery", "survival"]
    location: tuple | None # (x, y) where it happened

class MemoryStream:
    def __init__(self, max_size: int = 100):
        self.memories: list[Memory] = []
        self.max_size = max_size

    def add(self, content: str, tick: int, tags: list[str] = None,
            location: tuple = None, importance: float = None) -> None:
        """Add a memory. Auto-calculate importance if not provided."""
        # Importance heuristics based on tags:
        #   "death" → 1.0, "birth" → 0.95, "discovery" → 0.9
        #   "danger" → 0.8, "social" → 0.5, "craft" → 0.4, "gather" → 0.2
        # Evict lowest-importance memory when over max_size

    def retrieve(self, query_tags: list[str] = None, limit: int = 5,
                 min_importance: float = 0.0, recency_bias: bool = True) -> list[Memory]:
        """Retrieve relevant memories by tag, importance, and recency."""

    def recent(self, n: int = 10) -> list[Memory]:
        """Get the n most recent memories."""

    def reflect(self, character_name: str) -> str:
        """Generate a reflection prompt for the LLM about recent significant memories."""

    def to_summary(self, max_items: int = 10) -> str:
        """Format the most important recent memories for LLM consumption."""
```

**Integration into Character:**
Replace `self.memory_log: list[str]` and `self.MAX_MEMORY = 20` with `self.memory_stream: MemoryStream = MemoryStream()`.
Update `remember()` to call `self.memory_stream.add(event, tick, tags, location)`.
Update `get_state_summary()` to call `self.memory_stream.to_summary(10)`.

---

### 3. LIFE STAGES

Add proper life stage behavior to `Character`:

```python
LIFE_STAGES = {
    "infant":  (0, 2),     # Can only eat, drink, sleep. Needs mother nearby.
    "child":   (3, 8),     # Can gather berries, learn skills from parents, play. No crafting/fire/hunting.
    "adolescent": (9, 14), # Can do most things except mate. Develops personality traits.
    "adult":   (15, 45),   # Full capability. Reproduction possible.
    "elder":   (46, 100),  # Physical decline (energy decays faster). Wisdom bonus (teaches others).
}

@property
def life_stage(self) -> str: ...
```

**Effects by stage:**
- Infant: double hunger decay (growing), can't act independently, must stay near mother
- Child: learns skills 50% faster from observing adults, restricted actions
- Adolescent: personality traits can shift ±0.1 based on experiences
- Adult: normal
- Elder: energy decays 1.5x faster, warmth decays 1.3x faster, gains "teaching" ability

**Already age-gated in `execute_action()`** — enhance the existing gates to use `life_stage` instead of raw age checks.

---

### 4. AI STORYTELLER

Create `systems/storyteller.py`:

```python
class StorytellerMode(Enum):
    BUILDER = "builder"     # Peaceful, fewer disasters, focus on growth
    CLASSIC = "classic"     # Balanced, rising challenge
    CHAOS = "chaos"         # Frequent disasters, conflict, high drama

class Storyteller:
    def __init__(self, mode: StorytellerMode = StorytellerMode.CLASSIC):
        self.mode = mode
        self.dramatic_tension = 0.5  # 0.0 = boring, 1.0 = overwhelming
        self.ticks_since_last_event = 0
        self.event_history: list[dict] = []

    def tick(self, characters: list, time_engine, world_map) -> str | None:
        """Called each simulation tick. May return an event string to execute."""
        # Adjust dramatic tension:
        #   - Characters thriving → tension decreases
        #   - Characters struggling → tension increases
        #   - Long time without event → tension increases
        #
        # When tension crosses thresholds based on mode:
        #   - High tension: introduce challenge (predator, storm, resource depletion)
        #   - Low tension: introduce opportunity (migration, discovery, visitor)
        #
        # Returns event description string or None.
```

**Event types (prehistoric-appropriate):**
- `wolf_pack` — wolves appear near tribe, threaten characters
- `storm` — heavy rain/wind, damages shelters, extinguishes fires
- `bounty` — berries in abundance this season
- `migration_herd` — deer herd passes through, easy hunting
- `stranger` — a lone wanderer appears (potential tribe member)
- `earthquake` — terrain changes, resources revealed or destroyed
- `drought` — water sources dry up temporarily
- `discovery` — character finds something unusual (cave, hot spring, mineral deposit)

---

### 5. CHRONICLE SYSTEM

Create `systems/chronicle.py`:

```python
class Chronicle:
    def __init__(self, filepath: str = "chronicle.md"):
        self.entries: list[dict] = []
        self.filepath = filepath

    def record(self, tick: int, year: int, event_type: str,
               description: str, importance: float, characters: list[str]) -> None:
        """Record a major event in the civilization's history."""

    def generate_history(self) -> str:
        """Generate a readable markdown history from all entries."""

    def get_chapter(self, year: int) -> str:
        """Get the events for a specific year."""

    def save(self) -> None:
        """Write the chronicle to disk as a markdown file."""
```

**What qualifies as a chronicle entry (importance ≥ 0.7):**
- First fire made
- First birth
- First death
- First tool crafted
- Tribe formation
- Major disaster
- Discovery of new technology/crafting recipe
- Character becomes elder/dies of old age
- First shelter built

**Integration:**
- Call `chronicle.record()` from `execute_action()` when a significant event occurs
- Display recent chronicle entries in the HUD
- Save chronicle to `chronicle.md` file

---

## IMPLEMENTATION RULES

**Rule 1 — Plan before code.** Before creating each file, trace through the full execution path. What imports what? What depends on what?

**Rule 2 — No regressions.** The 16 existing tests in `tests/` must continue to pass. Run `python3 -m pytest tests/ -q` after each file.

**Rule 3 — Every function works on first call.** No stubs. No `pass`. No `# TODO`. If a function exists, it must produce correct output.

**Rule 4 — Constants in config.py.** No magic numbers anywhere. If personality traits need a threshold, put it in config.

**Rule 5 — Age gates already exist.** `execute_action()` in main.py already filters actions by age. Enhance, don't duplicate.

**Rule 6 — Use existing infrastructure.** `WorldDatabase` for persistence. `_extract_json()` for LLM output. `add_event()` for logging. `ITEM_REGISTRY` for items.

**Rule 7 — Thread safety.** `_sync_get_decision()` runs in a thread pool. Don't add shared mutable state that isn't thread-safe.

**Rule 8 — LLM aware.** The model is `deepseek-v4-flash` — takes 5-15 seconds per call, uses reasoning tokens. Don't call the LLM more than ~2x per character per minute.

---

## EXECUTION ORDER

```
1. Create systems/personality.py          (PersonalityTraits dataclass)
2. Update entities/character.py           (add self.personality, update __init__)
3. Create systems/memory_stream.py        (Memory, MemoryStream classes)
4. Update entities/character.py           (replace memory_log with memory_stream)
5. Update entities/character.py           (add life_stage property, LIFE_STAGES)
6. Update main.py execute_action()        (use life_stage instead of raw age)
7. Create systems/storyteller.py          (Storyteller class)
8. Update main.py run_simulation_tick()   (call storyteller.tick())
9. Create systems/chronicle.py            (Chronicle class)
10. Update main.py execute_action()       (call chronicle.record() for major events)
11. Update config.py                      (add any new constants)
12. Run tests: python3 -m pytest tests/ -q
13. Run observer: python3 observer.py     (verify no crashes, behavior changes)
```

---

## VERIFICATION CHECKLIST

Before declaring done:
- [ ] `from systems.personality import PersonalityTraits` works
- [ ] `Character("Test", "male", 0, 0).personality` returns a valid PersonalityTraits
- [ ] `Character("Test", "male", 0, 0).memory_stream.add("event", 0, ["survival"])` works
- [ ] `Character("Test", "male", 0, 0).memory_stream.retrieve(["survival"])` returns the memory
- [ ] `Character("Test", "male", 0, 0).life_stage` returns "adult" for age 18
- [ ] `Character("Test", "male", 0, 0).life_stage` returns "infant" for age 1
- [ ] `Storyteller().tick(chars, te, wm)` returns None or a string
- [ ] `Chronicle("test.md").record(0, 1, "birth", "Born", 0.95, ["Baby"])` works
- [ ] `Chronicle("test.md").generate_history()` returns readable text
- [ ] `python3 -m pytest tests/ -q` — all 16 tests pass
- [ ] `python3 observer.py` — runs without import errors or crashes
- [ ] No `# TODO` comments anywhere
- [ ] No unused imports
- [ ] No magic numbers outside config.py
- [ ] `get_state_summary()` output includes personality traits and memory stream summary

---

## WHAT "GOOD" LOOKS LIKE

```python
# Good — personality influences behavior
def _make_survival_fallback(character_state: str) -> dict:
    ...
    # Extraverted characters talk sooner
    talk_threshold = 50 if "extraverted" in character_state else 60
    if social <= talk_threshold and nearby_name:
        return {"action": f"talk_to {nearby_name}", ...}

# Bad — hardcoded behavior
def _make_survival_fallback(character_state: str) -> dict:
    ...
    if social <= 60 and nearby_name:  # same for everyone
        return {"action": f"talk_to {nearby_name}", ...}
```

```python
# Good — memory stream with retrieval
recent_dangers = char.memory_stream.retrieve(tags=["danger"], limit=3)
if recent_dangers:
    decision["thought"] += " I remember the danger near here."

# Bad — FIFO memory that loses important events
recent = char.memory_log[-5:]  # might all be "gathered wood"
```

---

## FINAL INSTRUCTION

Read the existing codebase files before modifying them. Understand the patterns. Build cleanly. Test after each step. The definition of done: `python3 main.py` runs, characters have personalities, memories persist, the storyteller creates events, and the chronicle records history — with zero regressions.

Begin with Step 1: `systems/personality.py`.
