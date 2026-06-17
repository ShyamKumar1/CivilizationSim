import json

import httpx

import config

SYSTEM_PROMPT = """You are a prehistoric technology logic engine. Decide what combining two items produces.

Respond ONLY with valid JSON, no markdown, no preamble.

Your JSON response must have exactly this shape:
{"success": bool, "result_item_id": str, "result_item_name": str, "result_description": str, "category": str, "is_edible": bool, "nutrition": float, "hydration": float, "is_tool": bool, "tool_type": str|null, "is_fuel": bool, "burn_duration_ticks": int, "is_wearable": bool, "warmth_rating": float, "weight": float, "fail_reason": str|null}

Rules:
- Only accept combinations that make physical sense in prehistoric times
- No metal smelting, no electricity, no reading/writing, no plastics
- If the combination makes no sense: {"success": false, "fail_reason": "explanation"}
- Be inventive but grounded. Examples:
  - fire + clay = fired_pot
  - bone + stick = bone_spear
  - hide + plant_fiber = crude_clothing
- Categories: food, tool, material, fuel, clothing, medicine, weapon, building_material
- For failed combinations, fail_reason must be a string explaining why"""


async def evaluate_crafting_combination(
    item1_id: str,
    item2_id: str,
    known_item_ids: list[str],
    character_name: str,
) -> dict:
    """Ask the LLM what combining two items produces.

    Returns a dict with success flag and item fields or fail_reason.
    Falls back to failure response on any error.
    """
    user_message = (
        f"Combine '{item1_id}' with '{item2_id}'.\n"
        f"Already known items: {', '.join(known_item_ids)}\n"
        f"Maker: {character_name}\n"
        "What do they produce?"
    )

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
        "max_tokens": 2000,
        "temperature": 0.7,
    }

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                config.LLM_BASE_URL, headers=headers, json=payload
            )
            response.raise_for_status()
            data = response.json()
            content = data["choices"][0]["message"]["content"].strip()
            if content.startswith("```"):
                content = content.split("\n", 1)[-1]
                content = content.rsplit("```", 1)[0]
            result = json.loads(content)
            return result
    except Exception:
        return {"success": False, "fail_reason": "Agent unavailable"}
