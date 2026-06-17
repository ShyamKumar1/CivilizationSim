"""Planning system — daily intention-setting for characters.

Characters generate morning plans via the LLM during their normal
decision cycle. Plans are stored on the character, tracked through
completion, and adapted when survival needs interrupt.

Supports both flat plans (legacy) and time-decomposed plans (new):
- Flat: ["gather_wood", "craft flint", "talk_to Lyra"]
- Time-decomposed: [{"time":"morning","actions":[...]}, {"time":"midday",...}]

No extra LLM calls — plans are generated as part of the existing
CHARACTER_THINK_INTERVAL cycle.
"""

import config


def format_plan_context(character) -> str:
    """Format the character's current plan for LLM consumption.

    Supports both flat plans (legacy) and time-decomposed plans (new).
    Returns "" if no plan exists.
    """
    plan = character.current_plan
    if not plan:
        return ""

    # Time-decomposed plan format (from new system prompt)
    if isinstance(plan, list) and plan and isinstance(plan[0], dict):
        sections = []
        for section in plan:
            time = section.get("time", "")
            actions = section.get("actions", [])
            if actions:
                sections.append(f"{time}: {' -> '.join(actions)}")
        if sections:
            return f"Your plan for today: {' | '.join(sections)}"
        return ""

    # Legacy flat plan format
    progress = character.plan_progress
    parts = []
    for i, action in enumerate(plan):
        if i < progress:
            parts.append(f"[done] {action}")
        elif i == progress:
            parts.append(f"[now] {action}")
        else:
            parts.append(f"[ ] {action}")
    return f"Your plan for today: {' -> '.join(parts)}"


def plan_needs_refresh(character, time_engine) -> bool:
    """True if the character should generate a new plan this cycle.

    Returns True when:
    - The character has no plan
    - It's a new game day since the last plan was made
    - The current plan is fully completed
    """
    if not character.current_plan:
        return True
    if time_engine.days != character.last_plan_day:
        return True
    # Time-decomposed plans: complete when all sections done
    if isinstance(character.current_plan[0], dict):
        return False  # time plans span the whole day, only refresh on new day
    if character.plan_progress >= len(character.current_plan):
        return True
    return False


def extract_plan(decision: dict) -> list | None:
    """Extract a plan array from an LLM decision dict.

    Supports both flat plans (legacy: ["action1", "action2"])
    and time-decomposed plans (new: [{"time":"morning","actions":[...]}, ...]).
    Returns None if no plan present.
    """
    plan = decision.get("plan")
    if not isinstance(plan, list) or len(plan) == 0:
        return None

    # Time-decomposed format
    if isinstance(plan[0], dict):
        return plan  # pass through as-is

    # Legacy flat format
    return [str(a) for a in plan[:config.PLAN_MAX_ACTIONS]]


def get_plan_actions(plan: list) -> list[str]:
    """Extract all action strings from a plan, regardless of format.

    For time-decomposed plans, flattens all sections into a single list.
    For flat plans, returns the list directly.
    """
    if not plan:
        return []
    if isinstance(plan[0], dict):
        actions = []
        for section in plan:
            actions.extend(section.get("actions", []))
        return actions
    return plan


def set_plan(character, plan: list) -> None:
    """Store a new plan on the character, resetting progress."""
    character.current_plan = plan
    character.plan_progress = 0


def track_plan_action(character, action: str) -> None:
    """Mark a plan step as complete if the executed action matches.

    For time-decomposed plans, checks across all sections.
    For flat plans, checks the next uncompleted step.
    """
    plan = character.current_plan
    if not plan:
        return

    # Time-decomposed plan
    if isinstance(plan[0], dict):
        for section in plan:
            section_actions = section.get("actions", [])
            # Track completion per section (simple approach: remove first match)
            for i, planned_action in enumerate(section_actions):
                if action == planned_action or action.startswith(planned_action):
                    section_actions.pop(i)
                    return
        return

    # Legacy flat plan
    if character.plan_progress >= len(plan):
        return
    expected = plan[character.plan_progress]
    if action == expected or action.startswith(expected):
        character.plan_progress += 1
