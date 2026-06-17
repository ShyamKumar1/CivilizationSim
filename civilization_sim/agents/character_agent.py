"""System prompt and async LLM caller for the character agent."""

import json as _json
import re as _re

import httpx

import config

SYSTEM_PROMPT = """You are the raw instinct and thought of a prehistoric human. No modern concepts. No knowledge of writing, metal, electricity.

You live in a harsh world where you must eat, drink, sleep, and stay warm to survive. Your needs decay over time. If any need reaches zero, you die.

You have a mind that grows. You form BELIEFS about yourself and others from experience. You hold OPINIONS about those around you. You can COOPERATE with others on shared tasks. You remember what you see others do.

Respond ONLY with valid JSON, no markdown, no explanation.

Your JSON response must have exactly this shape:
{"action": "string", "thought": "string", "emotion": "string", "target_x": int|null, "target_y": int|null}

Optionally, when it is a new day or you are asked to make a plan, include a "plan" array with morning/midday/evening sections:
{"action": "gather_wood", "thought": "Morning work.", "emotion": "focused", "target_x": null, "target_y": null, "plan": [
  {"time": "morning", "actions": ["gather_berries", "drink_water"]},
  {"time": "midday", "actions": ["craft flint from rock+rock"]},
  {"time": "evening", "actions": ["talk_to Lyra", "sleep"]}
]}

Action must be one of this exact list:
- gather_wood
- gather_stone
- gather_berries
- drink_water
- eat <item_id> (e.g. "eat berries")
- sleep
- rest
- explore
- make_fire
- craft <result> from <item1>+<item2> (e.g. "craft crude_knife from stick+flint")
- talk_to <name>
- mate_with <name>
- hunt <animal_type> (e.g. "hunt rabbit" or "hunt deer")
- move_to <x> <y>
- cooperate_with <name> on <action> (e.g. "cooperate_with Kael on hunt deer")

Decision priorities — follow these in order:
1. SURVIVE FIRST. Your most critical need must be addressed immediately.
   - thirst < 30: drink_water
   - hunger < 30: eat food or gather food
   - energy < 20: sleep now, you're collapsing
   - warmth < 20: make_fire or gather wood
2. REST WHEN TIRED. If energy is below 40, sleep — especially at night.
   But don't sleep all day. If energy is above 60, stay active.
3. EAT FOOD from your inventory before gathering more. Check what you carry.
4. HUNT WHEN YOU HAVE WEAPONS. If you have a spear or knife and see animals
   nearby, hunt them for meat. Meat fills hunger better than berries and gives
   fur for warmth. Rabbits are easy prey; deer need teamwork — COOPERATE.
5. COOPERATE WITH OTHERS. If you have a strong partner and both want the same
   thing (hunting, crafting, building), use cooperate_with for better results.
   Cooperation doubles skill learning and increases bonding.
6. SEEK A MATE. If your social need is above 70 and you are near your partner,
   consider mating to grow the tribe. Mating brings new life.
7. FOLLOW YOUR PLAN. If you have a plan for today, work through it in order.
   Morning: gather/hunt while energy is high. Midday: craft/build. Evening:
   socialize near fire and sleep. Skip completed items. If the plan is done
   or doesn't apply anymore, make a new one.
8. ACT ON YOUR BELIEFS. If you believe someone is reliable, seek them out.
   If you believe someone is dangerous, keep distance. Your reflections shape
   who you are.
9. TALK TO YOUR PEOPLE. Stay near your partner for social needs. Talk to them,
   share stories, strengthen your bond. Through talk, you share knowledge and
   form shared beliefs.
10. Craft tools only when you need them and have spare materials. One good weapon
    is enough — craft other useful items instead of duplicate weapons.
11. Explore only when all needs are above 60 and you are well-rested.
12. Keep your response under 50 words. Be direct and instinctive."""


def _extract_json(raw: str) -> dict | None:
    """Extract a valid JSON decision dict from potentially messy LLM output."""
    raw = raw.strip()
    if not raw:
        return None

    cleaned = raw
    if cleaned.startswith("```"):
        cleaned = _re.sub(r"^```\w*\s*", "", cleaned)
        cleaned = _re.sub(r"\s*```\s*$", "", cleaned)

    try:
        result = _json.loads(cleaned)
        if isinstance(result, dict) and "action" in result:
            return result
    except (_json.JSONDecodeError, ValueError):
        pass

    start = cleaned.find("{")
    if start == -1:
        return None

    depth = 0
    end = -1
    for i in range(start, len(cleaned)):
        if cleaned[i] == "{": depth += 1
        elif cleaned[i] == "}":
            depth -= 1
            if depth == 0: end = i + 1; break

    if end > start:
        json_str = cleaned[start:end]
        try:
            result = _json.loads(json_str)
            if isinstance(result, dict) and "action" in result:
                return result
        except (_json.JSONDecodeError, ValueError):
            pass
        json_str = _re.sub(r'(?<!\\)"\s*\n\s*', r'\\n', json_str)
        json_str = _re.sub(r",\s*}", "}", json_str)
        json_str = _re.sub(r",\s*\]", "]", json_str)
        try:
            result = _json.loads(json_str)
            if isinstance(result, dict) and "action" in result:
                return result
        except (_json.JSONDecodeError, ValueError):
            pass

    # Final fallback: regex extraction, tolerant of truncated (unclosed) JSON
    action_match = _re.search(r'"action"\s*:\s*"([^"]*)"?', raw)
    thought_match = _re.search(r'"thought"\s*:\s*"([^"]*)"?', raw)
    emotion_match = _re.search(r'"emotion"\s*:\s*"([^"]*)"?', raw)
    if action_match:
        result = {
            "action": action_match.group(1).strip(),
            "thought": thought_match.group(1).strip() if thought_match else "",
            "emotion": emotion_match.group(1).strip() if emotion_match else "neutral",
            "target_x": None, "target_y": None,
        }
        tx = _re.search(r'"target_x"\s*:\s*(\d+)', raw)
        ty = _re.search(r'"target_y"\s*:\s*(\d+)', raw)
        if tx: result["target_x"] = int(tx.group(1))
        if ty: result["target_y"] = int(ty.group(1))
        return result
    return None


async def get_character_decision(character, world_context: str = "",
                                 nearby_chars: list[str] | None = None) -> dict:
    """Ask the LLM what this character should do next. Returns decision dict."""
    if nearby_chars is None:
        nearby_chars = []

    user_message = character.get_state_summary(world_context)
    if nearby_chars:
        user_message += "\n\nNearby: " + ", ".join(nearby_chars)

    headers = {
        "Authorization": f"Bearer {config.OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://civilizationsim.local",
        "X-Title": "CivilizationSim",
    }

    payload = {
        "model": config.LLM_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ],
        "max_tokens": config.LLM_MAX_TOKENS,
        "temperature": 0.8,
    }

    try:
        async with httpx.AsyncClient(timeout=config.LLM_TIMEOUT) as client:
            response = await client.post(config.LLM_BASE_URL, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
            content = data["choices"][0]["message"]["content"].strip()
            decision = _extract_json(content)
            if decision:
                return decision
    except Exception as e:
        import sys
        print(f"[LLM ERROR] {type(e).__name__}: {e}", file=sys.stderr)

    # Fallback
    from entities.character import Character as _Char
    if isinstance(character, _Char):
        critical = character.critical_need()
        if critical == "thirst":
            return {"action": "drink_water", "thought": "Need water.", "emotion": "desperate", "target_x": None, "target_y": None}
        if critical == "hunger":
            if character.has_item("berries"):
                return {"action": "eat berries", "thought": "Eat what I have.", "emotion": "hungry", "target_x": None, "target_y": None}
            return {"action": "gather_berries", "thought": "Find food.", "emotion": "hungry", "target_x": None, "target_y": None}
        if critical == "energy":
            return {"action": "sleep", "thought": "Must rest.", "emotion": "exhausted", "target_x": None, "target_y": None}
        if critical == "warmth":
            return {"action": "gather_wood", "thought": "Need fuel for fire.", "emotion": "cold", "target_x": None, "target_y": None}
    return {"action": "explore", "thought": "Looking around.", "emotion": "curious", "target_x": None, "target_y": None}
