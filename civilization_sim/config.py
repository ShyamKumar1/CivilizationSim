import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from the same directory as this config file
dotenv_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path)

# Display
SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 800
TILE_SIZE = 32
FPS = 60
WINDOW_TITLE = "CivilizationSim"

# ── Asset Paths ─────────────────────────────────────────────────────
ASSET_DIR = "assets"
TILE_SPRITES_ENABLED = True      # False = fall back to colored rects
FONT_PATH = "assets/PublicPixel.ttf"
FONT_SIZE_SMALL = 8
FONT_SIZE_NORMAL = 12

# ── Visual Effects ──────────────────────────────────────────────────
NIGHT_OVERLAY_ALPHA = 80         # blue tint at night (0-255)
DAWN_DUSK_OVERLAY_ALPHA = 30    # warm orange at dawn/dusk
PARTICLES_ENABLED = True
FIRE_EMBER_COUNT = 3            # embers per fire tile per frame
GATHER_SPARKLE_COUNT = 5        # sparkles per gather action
TILE_GRID_COLOR = (0, 0, 0, 40) # RGBA, grid line color
TILE_VARIANT_STRENGTH = 12      # ± brightness for checkerboard grass
EVENT_LOG_HEIGHT = 140          # reduced from original 240

# World
WORLD_WIDTH_TILES = 80
WORLD_HEIGHT_TILES = 60

# Time — 1 tick = 10 sim-seconds, 1 real second = 1 sim-minute
TICK_RATE = 6  # simulation ticks per real second
SECONDS_PER_TICK = 10
AGING_INTERVAL_TICKS = 30  # age 1 day every ~5 real seconds (1 year ~ 30 real min)

# LLM — OpenCode Go API (OpenAI-compatible)
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
LLM_MODEL = "deepseek-v4-flash"
LLM_BASE_URL = "https://opencode.ai/zen/go/v1/chat/completions"
LLM_MAX_TOKENS = 2000  # reasoning model needs headroom for thought + output
LLM_TIMEOUT = 60.0  # reasoning models can take 10-30s for full state prompts
CHARACTER_THINK_INTERVAL_TICKS = 120  # think every ~20 real seconds (matches LLM latency 8-18s)

# Need maximums
MAX_HUNGER = 100.0
MAX_THIRST = 100.0
MAX_ENERGY = 100.0
MAX_WARMTH = 100.0
MAX_SOCIAL = 100.0

# Critical thresholds
HUNGER_CRITICAL = 20.0
THIRST_CRITICAL = 15.0
ENERGY_CRITICAL = 10.0
WARMTH_CRITICAL = 15.0
SOCIAL_LOW = 30.0

# Need decay per tick — calibrated for ~10-15 min real time to reach critical from 70
HUNGER_DECAY = 0.01     # ~14 min from 70 to critical (20)
THIRST_DECAY = 0.01     # matches hunger — ~14 min from 70 to critical (15)
ENERGY_DECAY = 0.006    # ~28 min from 70 to critical (10)
WARMTH_DECAY = 0.004    # ~38 min from 70 to critical (15) — slower, weather driven
SOCIAL_DECAY = 0.005    # ~22 min from 70 to low (30)

# Colors
COLOR_GRASS = (86, 125, 70)
COLOR_DIRT = (139, 115, 85)
COLOR_WATER = (64, 120, 180)
COLOR_STONE = (160, 160, 155)
COLOR_TREE = (40, 80, 40)
COLOR_FIRE = (220, 100, 30)
COLOR_BG_PANEL = (20, 18, 25)
COLOR_TEXT = (230, 225, 210)
COLOR_TEXT_DIM = (140, 135, 120)
COLOR_ACCENT = (200, 140, 60)
COLOR_DANGER = (200, 60, 60)
COLOR_GOOD = (80, 180, 100)
COLOR_HIGHLIGHT = (240, 200, 80)
COLOR_POPUP_TEXT = (0, 0, 0)

# Starting characters
STARTING_CHARACTERS = [
    {"name": "Kael", "sex": "male", "x": 38, "y": 28},
    {"name": "Lyra", "sex": "female", "x": 40, "y": 28},
]

# ── Personality System ───────────────────────────────────────────────
# Thresholds for personality trait keyword detection in fallback AI
PERSONALITY_EXTRAVERT_THRESHOLD = 0.65
PERSONALITY_NEUROTIC_THRESHOLD = 0.65
PERSONALITY_OPEN_THRESHOLD = 0.7
PERSONALITY_CONSCIENTIOUS_THRESHOLD = 0.7
PERSONALITY_AGREEABLE_THRESHOLD = 0.7
PERSONALITY_RESERVED_THRESHOLD = 0.35

# ── Memory Stream ────────────────────────────────────────────────────
MEMORY_STREAM_MAX_SIZE = 100

# Importance heuristics based on memory tags (0.0-1.0)
MEMORY_IMPORTANCE = {
    "death": 1.0,
    "birth": 0.95,
    "discovery": 0.9,
    "danger": 0.8,
    "social": 0.5,
    "craft": 0.4,
    "gather": 0.2,
    "survival": 0.5,
    "exploration": 0.3,
}

# ── Life Stages ──────────────────────────────────────────────────────
LIFE_STAGE_RANGES = {
    "infant": (0, 2),
    "child": (3, 8),
    "adolescent": (9, 14),
    "adult": (15, 45),
    "elder": (46, 100),
}

# Life stage need decay multipliers
INFANT_HUNGER_DECAY_MULT = 2.0
ELDER_ENERGY_DECAY_MULT = 1.5
ELDER_WARMTH_DECAY_MULT = 1.3
CHILD_SKILL_LEARN_MULT = 1.5

# ── Storyteller ──────────────────────────────────────────────────────
STORYTELLER_TENSION_HIGH = 0.7
STORYTELLER_TENSION_LOW = 0.3
STORYTELLER_TENSION_RATE = 0.005
STORYTELLER_EVENT_COOLDOWN_MIN = 80
STORYTELLER_EVENT_COOLDOWN_MAX = 200

# ── Chronicle ────────────────────────────────────────────────────────
CHRONICLE_MIN_IMPORTANCE = 0.7
CHRONICLE_FILEPATH = "chronicle.md"

# ── Reflection System ──────────────────────────────────────────────────
REFLECTION_INTERVAL_TICKS = 360   # synthesize reflections every ~1 game day
REFLECTION_MIN_MEMORIES = 8       # need this many memories before reflecting
REFLECTION_COOLDOWN_TICKS = 360  # min ticks between reflection attempts
REFLECTION_MAX_REFLECTIONS = 15  # cap stored reflections per character
REFLECTION_DECAY_TICKS = 1080    # ticks before unreinforced reflections start decaying (3 days)

# ── Evolving Identity ──────────────────────────────────────────────────
IDENTITY_EVOLUTION_INTERVAL = 600  # check for personality shifts every ~600 ticks
IDENTITY_SPECIALIZATION_THRESHOLD = 0.25  # ratio of dominant action to specialize
IDENTITY_MIN_ACTIONS = 100        # min total actions before specialization possible

# ── Agent Observation ──────────────────────────────────────────────────
OBSERVATION_RANGE = 6             # tiles within which a character can observe others
OBSERVATION_MAX_BUFFER = 50       # max raw observations stored

# ── Cooperation ────────────────────────────────────────────────────────
COOPERATION_BONUS_XP = 2.0        # skill XP multiplier when cooperating
COOPERATION_SOCIAL_BOOST = 10.0   # extra social gain from cooperation
COOPERATION_HUNT_DAMAGE = 3       # damage when cooperating on hunt (vs 2 solo)
COOPERATION_AFFECTION_GAIN = 5.0  # affection increase from cooperating

# ── Social Contagion ────────────────────────────────────────────────────
CONTAGION_BELIEFS_PER_TALK = 2    # max beliefs shared per conversation
CONTAGION_TRUST_CONVERGE = 0.3    # weight of partner's opinion on trust update
# Personality-modified social thresholds
SOCIAL_TALK_THRESHOLD_EXTRAVERT = 50.0
SOCIAL_TALK_THRESHOLD_DEFAULT = 60.0
NEUROTIC_SLEEP_ENERGY_THRESHOLD = 60.0

# ── Planning ────────────────────────────────────────────────────────
PLAN_MAX_ACTIONS = 5
PLAN_IMPORTANCE = 0.6
PLAN_NEW_DAY_PROMPT = "It is a new day. Make a brief plan for today: include a \"plan\" array in your JSON with 2-5 things you intend to do."

# ── Tribe ────────────────────────────────────────────────────────────
TRIBE_FORMATION_MIN_MEMBERS = 3
TRIBE_PROXIMITY_RANGE = 10
TRIBE_FORMATION_TICKS = 120
TRIBE_KNOWLEDGE_SHARE_TICKS = 30

# ── Culture ──────────────────────────────────────────────────────────
CULTURE_SPREAD_RANGE = 8
CULTURE_TRADITION_THRESHOLD = 5
CULTURE_MEME_LIFESPAN = 2000

# ── Economy ──────────────────────────────────────────────────────────
ECONOMY_SHARE_HUNGER_THRESHOLD = 30.0
ECONOMY_BASE_ITEM_VALUES = {
    "berries": 1.0, "raw_meat": 3.0, "cooked_meat": 5.0,
    "wood_log": 0.5, "stick": 0.3, "rock": 0.4, "flint": 2.0,
    "crude_knife": 4.0, "fur": 2.5,
    "bone": 0.8, "herb": 1.5, "remedy": 4.0, "trap": 3.0,
    "reed_basket": 2.0, "rope": 1.5, "cactus_water": 1.5,
    "mushroom_stew": 5.0, "raw_fish": 2.0, "cooked_fish": 6.0,
}

# ── Governance ───────────────────────────────────────────────────────
GOVERNANCE_ELDER_MIN_AGE = 46
GOVERNANCE_COUNCIL_INTERVAL = 600

# ── Religion ─────────────────────────────────────────────────────────
RELIGION_RITUAL_INTERVAL = 500
RELIGION_SHAMAN_SKILL_MIN = 3.0

# ── AI Tiers ─────────────────────────────────────────────────────────
TIER1_THINK_INTERVAL = 30          # Tier 1: think every 30 ticks (~5 real seconds)
TIER2_THINK_INTERVAL = 120         # Tier 2: think every 120 ticks (~20 real seconds)
TIER2_LLM_INTERVAL = 4             # Tier 2: call LLM every Nth think cycle (every ~480 ticks)
TIER1_MAX_BIRTHS = 5               # First N births start as Tier 1; subsequent births Tier 2
TIER_PROMOTION_RECIPE_COUNT = 5    # Tier 2 → 1 if character knows this many recipes
TIER_PROMOTION_ELDER_AGE = 40      # Tier 2 → 1 if character reaches this age

# ── Health ───────────────────────────────────────────────────────────
HEALTH_WOUND_MINOR = 50
HEALTH_WOUND_MODERATE = 200
HEALTH_WOUND_SEVERE = 500
HEALTH_MODERATE_ENERGY_PENALTY = 0.20   # 20% max-energy reduction
HEALTH_SEVERE_ENERGY_PENALTY = 0.40     # 40% max-energy reduction
HEALTH_TREATMENT_REDUCTION = 0.50       # 50% wound-time reduction on treat
HEALTH_TREATMENT_SKILL_MIN = 2.0        # minimum medicine level to treat
HEALTH_SICK_DURATION = 200              # default sickness length in ticks
HEALTH_SICK_NEED_MULT = 3.0             # need-decay multiplier while sick
HEALTH_DEATH_RISK_THRESHOLD = 500       # severe wound age (ticks) before
                                        #   mortality check starts

# ── Skills & Specialties ────────────────────────────────────────────
SKILL_SPECIALTIES = {
    "foraging": ["botany", "tracking"],
    "hunting": ["archery", "trapping", "butchering"],
    "crafting": ["stoneworking", "woodworking", "weaving"],
    "building": ["carpentry", "masonry"],
    "farming": ["crop_rotation", "animal_husbandry"],
    "medicine": ["herbalism", "surgery"],
    "cooking": ["preservation", "fermentation"],
    "social": ["persuasion", "leadership", "teaching"],
    "fire_making": ["fire_starting", "fire_keeping"],
}
SKILL_SPECIALTY_UNLOCK_LEVELS = [3, 5]

# ── Stats ────────────────────────────────────────────────────────────
STATS_MAX_YEARS = 50            # max data points retained per time-series
STATS_COLLECTION_AGE_MIN = 9    # min age for skill metric tracking

# ── Weather ──────────────────────────────────────────────────────────
WEATHER_TRANSITION_MIN = 300
WEATHER_TRANSITION_MAX = 800
WEATHER_RAIN_THIRST_BOOST = 1.0
WEATHER_STORM_WARMTH_MULT = 3.0
WEATHER_SNOW_WARMTH_MULT = 2.0
WEATHER_SNOW_MOVEMENT_MULT = 0.5
WEATHER_FOG_VISIBILITY_MULT = 0.5
WEATHER_SPRING_GROWTH_MULT = 2.0
WEATHER_SUMMER_THIRST_MULT = 1.5

# ── Reputation ────────────────────────────────────────────────────────
REP_SHARE_FOOD = 10
REP_HEAL = 20
REP_HUNT_TRIBE = 5
REP_HOARD_FOOD = -15
REP_ATTACK = -50
REP_ELDER_AGE = 50
REP_BRAVE_HUNT_SKILL = 3.0
REP_WISE_RECIPES = 3
REP_HEALER_MEDICINE_SKILL = 2.0
REP_ISOLATION_THRESHOLD = -30

# ── Ecology ────────────────────────────────────────────────────────────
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

# ── Seasonal Ecology ────────────────────────────────────────────────────
ECOLOGY_SPRING_BERRY_REGROW_MULT = 2.0
ECOLOGY_SUMMER_BERRY_REGROW_MULT = 1.0
ECOLOGY_AUTUMN_BERRY_REGROW_MULT = 0.5
ECOLOGY_WINTER_BERRY_REGROW_MULT = 0.0
ECOLOGY_SPRING_BREED_MULT = 2.0
ECOLOGY_WINTER_BREED_MULT = 0.25
ECOLOGY_SPRING_TREE_SPREAD_MULT = 2.0
ECOLOGY_WINTER_TREE_SPREAD_MULT = 0.3

# ── Spatial / Performance ──────────────────────────────────────────────
CHUNK_SIZE = 20
BUBBLE_RANGE = 15
LOD_NEAR = 30
LOD_MEDIUM = 50
LOD_NEAR_INTERVAL = 1
LOD_MEDIUM_INTERVAL = 3
LOD_FAR_INTERVAL = 5

# ── Disasters ──────────────────────────────────────────────────────────
DISASTER_WILDFIRE_SPREAD_CHANCE = 0.05
DISASTER_FLOOD_DURATION = 100
DISASTER_PLAGUE_CHANCE = 0.20
DISASTER_PLAGUE_DURATION = 200
DISASTER_PREDATOR_ATTACK_RANGE = 8

# ── Narrative Arcs ─────────────────────────────────────────────────────
ARC_RAGS_TO_RICHES_TRIGGER = "chief"
ARC_REDEMPTION_LOW = -50
ARC_REDEMPTION_HIGH = 50
ARC_RIVALRY_AFFECTION_MAX = 20
ARC_MENTOR_SKILL_HIGH = 5
ARC_MENTOR_SKILL_LOW = 1
ARC_TRAGEDY_REP_MIN = 80
ARC_STAGE_DURATION = 200       # ticks between narrative arc stage transitions

# ── Quests ─────────────────────────────────────────────────────────────
QUEST_GENERATION_INTERVAL = 200
QUEST_GENERATION_CHANCE = 0.30
QUEST_DEADLINE_TICKS = 600

# ── LLM Batch / Cache ──────────────────────────────────────────────────
BATCH_MAX_CHARACTERS = 4
BATCH_TICK_INTERVAL = 10
CACHE_CHANGE_THRESHOLD = 5  # percent
TOKEN_BUDGET_PER_DAY = 2000

# ── God Mode ───────────────────────────────────────────────────────────
GOD_PANEL_WIDTH = 300
