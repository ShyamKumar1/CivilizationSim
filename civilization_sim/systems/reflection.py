"""Reflection system — LLM-driven memory synthesis into higher-level beliefs.

Based on the Generative Agents paper (Park et al., 2023), this system
periodically calls the LLM to synthesize raw memories into abstract
reflections — beliefs about self, others, and the world. These reflections
re-enter the memory stream and influence future decision-making.

The three key questions asked during reflection:
1. What have I learned about myself? (self-model)
2. What have I learned about others? (social-model)
3. What have I learned about the world? (world-model)
"""

from dataclasses import dataclass, field
from typing import Optional
import json as _json
import re as _re

import config


@dataclass
class Reflection:
    """A synthesized higher-level thought derived from multiple raw memories."""
    content: str
    timestamp: int
    importance: float          # 0.0-1.0, LLM-assigned
    topic: str = "general"     # self, social, world, craft, danger, goal
    evidence_count: int = 0    # number of source memories this was built from
    last_reinforced: int = 0   # tick when last reinforced by new evidence


# Topic keywords for auto-classification fallback
_TOPIC_KEYWORDS: dict[str, list[str]] = {
    "self": ["i am", "i feel", "i want", "i need", "i should", "my", "myself",
             "i've become", "i have become", "i'm becoming", "i tend to"],
    "social": ["friend", "partner", "tribe", "family", "relationship", "trust",
               "ally", "enemy", "rival", "together", "love", "bond", "mate"],
    "world": ["place", "world", "land", "forest", "river", "dangerous", "safe",
              "season", "weather", "territory", "resource", "abundant", "scarce"],
    "craft": ["craft", "tool", "make", "build", "create", "forge", "weapon",
              "knife", "spear", "invent", "discover recipe"],
    "danger": ["danger", "wolf", "predator", "threat", "attack", "die", "death",
               "risk", "afraid", "fear", "scary", "avoid"],
    "goal": ["plan to", "want to", "need to", "should", "must", "will try",
             "going to", "intend", "hope to", "aim"],
}


def _recover_truncated_json_array(content: str) -> list[dict] | None:
    """Attempt to salvage individual JSON objects from a truncated array.

    Handles cases where the LLM response was cut off mid-output, leaving
    an incomplete JSON array with unterminated strings or missing brackets.
    Returns a list of successfully parsed objects, or None if unrecoverable.
    """
    # Try to extract individual { ... } objects via bracket matching
    items = []
    i = 0
    while i < len(content):
        if content[i] == '{':
            depth, j = 1, i + 1
            in_string, escaped = False, False
            while j < len(content) and depth > 0:
                c = content[j]
                if escaped:
                    escaped = False
                elif c == '\\':
                    escaped = True
                elif c == '"':
                    in_string = not in_string
                elif not in_string:
                    if c == '{':
                        depth += 1
                    elif c == '}':
                        depth -= 1
                j += 1
            if depth == 0:
                obj_str = content[i:j]
                try:
                    obj = _json.loads(obj_str)
                    if isinstance(obj, dict) and "content" in obj:
                        items.append(obj)
                except (_json.JSONDecodeError, ValueError):
                    pass
                i = j
            else:
                i += 1
        else:
            i += 1

    # If bracket-matching found nothing, try regex extracting JSON-like strings
    if not items:
        matches = _re.findall(r'\{\s*"content"\s*:\s*"[^"]*"[^}]*\}', content)
        for match in matches:
            try:
                obj = _json.loads(match)
                if isinstance(obj, dict) and "content" in obj:
                    items.append(obj)
            except (_json.JSONDecodeError, ValueError):
                pass

    return items if items else None


class ReflectionSystem:
    """Manages periodic LLM-driven reflection synthesis for a character.

    Triggers at the end of each game day (when the character sleeps, or at
    dawn of the next day). Collects recent important memories, calls the
    LLM to synthesize them into 2-5 reflections, and stores the results.

    Reflections influence future decisions by appearing in the character's
    state summary and being retrievable via the memory stream.
    """

    def __init__(self):
        self.reflections: list[Reflection] = []
        self.last_reflection_tick: int = -1
        self._reflection_cooldown: int = 360  # ticks between reflections (~1 game day at 6tick/s)

    def needs_reflection(self, current_tick: int, total_ticks: int) -> bool:
        """True if enough time has passed since the last reflection."""
        if self.last_reflection_tick < 0:
            return total_ticks >= self._reflection_cooldown
        return (current_tick - self.last_reflection_tick) >= self._reflection_cooldown

    def _build_reflection_prompt(self, character_name: str,
                                  recent_memories: list[str],
                                  existing_reflections: list[str]) -> str:
        """Build the LLM prompt for synthesizing reflections.

        The prompt mirrors the Generative Agents paper approach:
        ask the model to identify patterns across multiple memories
        and produce high-level insights.
        """
        memories_text = "\n".join(f"- {m}" for m in recent_memories[-20:])

        existing_text = ""
        if existing_reflections:
            existing_text = "\n".join(f"- {r}" for r in existing_reflections[-8:])
            existing_text = f"\nYour existing beliefs (update or add to these):\n{existing_text}\n"

        prompt = f"""{character_name} is reflecting on recent experiences.

Recent memories:
{memories_text}
{existing_text}
Based on these memories, what 2-5 high-level insights has {character_name} formed?
These should be deeper understandings — patterns, beliefs, goals, or opinions
about themselves, others, or the world. Each insight should be specific and
grounded in the memories above.

Respond ONLY with valid JSON — a list of reflection objects:
[
  {{"content": "I am becoming skilled at foraging because I often find berries quickly", "importance": 0.7, "topic": "self"}},
  {{"content": "Lyra is a reliable partner who shares food when I'm hungry", "importance": 0.8, "topic": "social"}},
  {{"content": "The forest east of the river has abundant wood and berries", "importance": 0.6, "topic": "world"}}
]

Importance: 0.0-1.0. Higher = more significant/meaningful insight.
Topic must be one of: self, social, world, craft, danger, goal.

Keep each reflection under 25 words. Be insightful, not obvious."""

        return prompt

    def synthesize(self, character_name: str,
                   recent_memories: list[str],
                   existing_reflections: list[str],
                   current_tick: int) -> list[Reflection]:
        """Call the LLM to synthesize memories into reflections.

        Returns a list of Reflection objects. On failure, returns empty list.
        The caller is responsible for storing these on the character.
        """
        prompt = self._build_reflection_prompt(
            character_name, recent_memories, existing_reflections
        )

        import httpx
        import sys
        import time as _time

        headers = {
            "Authorization": f"Bearer {config.OPENROUTER_API_KEY}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://civilizationsim.local",
            "X-Title": "CivilizationSim-Reflection",
        }

        payload = {
            "model": config.LLM_MODEL,
            "messages": [
                {"role": "system", "content": "You are a reflective AI that synthesizes raw experiences into meaningful insights. Respond only with valid JSON."},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": 800,
            "temperature": 0.6,
        }

        # Retry loop — opencode.ai proxy intermittently returns 500
        max_retries = 1
        for attempt in range(max_retries + 1):
            try:
                with httpx.Client(timeout=config.LLM_TIMEOUT) as client:
                    resp = client.post(config.LLM_BASE_URL, headers=headers, json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                break  # success — exit retry loop
            except (httpx.HTTPStatusError, httpx.ReadTimeout,
                    httpx.ConnectTimeout, httpx.RemoteProtocolError) as e:
                if attempt < max_retries:
                    _time.sleep(3.0)
                    continue
                # All retries exhausted — use fallback
                return self._fallback_reflections(character_name, recent_memories, current_tick)
            except Exception:
                return self._fallback_reflections(character_name, recent_memories, current_tick)

        # ── Parse the LLM response ──
        content = ""
        msg = data["choices"][0]["message"]
        content = msg.get("content") or ""

        # Reasoning model fallback
        if not content:
            reasoning = msg.get("reasoning_content") or ""
            if reasoning:
                json_match = _re.findall(r'\[[\s\S]*?\]', reasoning)
                if json_match:
                    content = json_match[-1]

        if not content:
            return self._fallback_reflections(character_name, recent_memories, current_tick)

        # Extract JSON
        content = content.strip()
        if content.startswith("```"):
            content = _re.sub(r'^```\w*\s*', '', content)
            content = _re.sub(r'\s*```\s*$', '', content)

        # Find the array
        start = content.find('[')
        end = content.rfind(']')
        if start >= 0 and end > start:
            content = content[start:end+1]

        try:
            raw_reflections = _json.loads(content)
        except (_json.JSONDecodeError, ValueError):
            raw_reflections = _recover_truncated_json_array(content)
        if not isinstance(raw_reflections, list):
            return self._fallback_reflections(character_name, recent_memories, current_tick)

        reflections = []
        for item in raw_reflections[:5]:
            if not isinstance(item, dict) or "content" not in item:
                continue
            importance = float(item.get("importance", 0.5))
            topic = str(item.get("topic", "general"))
            if topic not in _TOPIC_KEYWORDS:
                topic = self._guess_topic(item["content"])

            reflections.append(Reflection(
                content=str(item["content"])[:200],
                timestamp=current_tick,
                importance=max(0.0, min(1.0, importance)),
                topic=topic,
                evidence_count=min(20, len(recent_memories)),
                last_reinforced=current_tick,
            ))

        self.last_reflection_tick = current_tick
        return reflections

    def _guess_topic(self, content: str) -> str:
        """Auto-classify a reflection into a topic based on keywords."""
        lower = content.lower()
        scores = {}
        for topic, keywords in _TOPIC_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw in lower)
            if score > 0:
                scores[topic] = score
        if scores:
            return max(scores, key=scores.get)
        return "general"

    def _fallback_reflections(self, character_name: str,
                               recent_memories: list[str],
                               current_tick: int) -> list[Reflection]:
        """Generate simple pattern-based reflections when LLM is unavailable.

        Uses keyword counting to detect patterns in recent memories.
        This ensures characters still develop even without LLM access.
        """
        if not recent_memories:
            return []

        combined = " ".join(recent_memories).lower()
        reflections = []

        # Count action patterns
        action_counts = {}
        for action in ["gather", "craft", "hunt", "talk", "explore", "sleep",
                       "drink", "eat", "make fire", "mate"]:
            count = sum(1 for m in recent_memories if action in m.lower())
            if count >= 3:
                action_counts[action] = count

        # Self-reflections from repeated actions
        top_actions = sorted(action_counts.items(), key=lambda x: x[1], reverse=True)[:3]
        for action, count in top_actions:
            if action in ("gather", "gather_wood", "gather_stone", "gather_berries"):
                reflections.append(Reflection(
                    content=f"I spend much of my time gathering — the land provides for those who work.",
                    timestamp=current_tick, importance=0.5, topic="self",
                    evidence_count=count, last_reinforced=current_tick
                ))
            elif action == "craft":
                reflections.append(Reflection(
                    content=f"I am becoming a capable crafter — my hands know the materials.",
                    timestamp=current_tick, importance=0.5, topic="self",
                    evidence_count=count, last_reinforced=current_tick
                ))
            elif action == "hunt":
                reflections.append(Reflection(
                    content=f"I am a hunter — the thrill of the chase sharpens my instincts.",
                    timestamp=current_tick, importance=0.5, topic="self",
                    evidence_count=count, last_reinforced=current_tick
                ))
            elif action == "talk":
                reflections.append(Reflection(
                    content=f"My bonds with others grow stronger through shared words.",
                    timestamp=current_tick, importance=0.5, topic="social",
                    evidence_count=count, last_reinforced=current_tick
                ))

        # Danger reflection
        danger_words = ["wolf", "predator", "died", "death", "wound", "attack", "danger"]
        danger_count = sum(1 for m in recent_memories for w in danger_words if w in m.lower())
        if danger_count >= 2:
            reflections.append(Reflection(
                content=f"The world is dangerous — I must stay alert and prepared.",
                timestamp=current_tick, importance=0.7, topic="danger",
                evidence_count=danger_count, last_reinforced=current_tick
            ))

        # Social pattern: mentions of specific people
        name_mentions = {}
        import re
        for mem in recent_memories:
            names = re.findall(r'\b([A-Z][a-z]+)\b', mem)
            for name in names:
                if name != character_name and len(name) > 2:
                    name_mentions[name] = name_mentions.get(name, 0) + 1

        top_people = sorted(name_mentions.items(), key=lambda x: x[1], reverse=True)[:3]
        for name, count in top_people:
            if count >= 3:
                if any(w in combined for w in ["share", "help", "give", "kind"]):
                    reflections.append(Reflection(
                        content=f"{name} is generous and helpful — a true ally.",
                        timestamp=current_tick, importance=0.6, topic="social",
                        evidence_count=count, last_reinforced=current_tick
                    ))
                elif any(w in combined for w in ["hunt", "fight", "protect"]):
                    reflections.append(Reflection(
                        content=f"{name} is brave in the hunt — I respect their strength.",
                        timestamp=current_tick, importance=0.6, topic="social",
                        evidence_count=count, last_reinforced=current_tick
                    ))
                else:
                    reflections.append(Reflection(
                        content=f"{name} is often nearby — our paths are intertwined.",
                        timestamp=current_tick, importance=0.5, topic="social",
                        evidence_count=count, last_reinforced=current_tick
                    ))

        self.last_reflection_tick = current_tick
        return reflections[:5]

    def get_context_for_llm(self, limit: int = 8) -> str:
        """Format top reflections for injection into the character state summary."""
        if not self.reflections:
            return ""

        # Sort by importance, most important first
        sorted_refs = sorted(self.reflections, key=lambda r: r.importance, reverse=True)

        lines = []
        for ref in sorted_refs[:limit]:
            lines.append(f"[{ref.importance:.1f}|{ref.topic}] {ref.content}")

        return "Beliefs: " + " | ".join(lines)

    def reinforce(self, reflection_content: str, tick: int) -> None:
        """Reinforce an existing reflection — bump its importance and timestamp."""
        for ref in self.reflections:
            if ref.content == reflection_content:
                ref.importance = min(1.0, ref.importance + 0.05)
                ref.last_reinforced = tick
                ref.evidence_count += 1
                return

    def decay(self, current_tick: int) -> None:
        """Decay old reflections that haven't been reinforced recently.

        Reflections older than 3 game days without reinforcement lose
        0.05 importance per day. Removed when importance drops below 0.15.
        Thread-safe: uses list rebuild instead of remove().
        """
        for ref in self.reflections:
            age_days = (current_tick - ref.last_reinforced) / 360.0
            if age_days > 3:
                ref.importance -= 0.05 * (age_days - 3)
                ref.importance = max(0.0, ref.importance)

        # Rebuild list — thread-safe, no .remove() calls
        self.reflections = [r for r in self.reflections if r.importance >= 0.15]

    def get_topics_summary(self) -> dict[str, int]:
        """Count reflections by topic. Useful for detecting specialization."""
        counts: dict[str, int] = {}
        for ref in self.reflections:
            counts[ref.topic] = counts.get(ref.topic, 0) + 1
        return counts
