"""Memory Stream system — importance-weighted, taggable memory management.

Replaces the old FIFO memory_log with a smarter system that:
- Auto-calculates importance from detected event tags
- Evicts low-importance memories when over capacity (not oldest-first)
- Supports tag-based retrieval for context-aware decision-making
- Generates LLM-friendly summaries and reflection prompts
"""

from dataclasses import dataclass, field
from typing import Optional

import config


@dataclass
class Memory:
    """A single memory entry in a character's memory stream."""
    content: str
    timestamp: int
    importance: float
    tags: list[str] = field(default_factory=list)
    location: Optional[tuple] = None


# Keyword sets for auto-tagging memory content
_TAG_KEYWORDS: dict[str, list[str]] = {
    "death": ["died", "killed", "death", "perished", "slain", "has died"],
    "birth": ["born", "birth", "baby", "childbirth", "gives birth"],
    "discovery": ["discovers", "discovery", "found a new", "first time", "new recipe"],
    "danger": ["wolf", "predator", "attacked", "danger", "threat", "mauls"],
    "social": ["talk", "talking", "social", "mate", "relationship", "bond", "share"],
    "craft": ["craft", "crafts", "crafted", "built", "makes a", "made a"],
    "gather": ["gather", "gathered", "collect", "harvest", "forage"],
    "survival": ["hunger", "thirst", "cold", "drinks", "eats", "sleep", "warm", "fire"],
    "exploration": ["explore", "explores", "wander", "discovers", "moving", "moves"],
}


class MemoryStream:
    """Importance-weighted memory store with tag-based retrieval.

    Unlike the old FIFO memory_log, this evicts the lowest-importance
    memory when over capacity, preserving significant events (deaths,
    births, discoveries) even if they happened long ago.
    """

    def __init__(self, max_size: Optional[int] = None):
        self.memories: list[Memory] = []
        self.max_size = max_size if max_size is not None else config.MEMORY_STREAM_MAX_SIZE

    @staticmethod
    def _auto_tag(content: str) -> list[str]:
        """Detect tags from memory content using keyword matching."""
        tags = []
        lower = content.lower()
        for tag, keywords in _TAG_KEYWORDS.items():
            if any(kw in lower for kw in keywords):
                tags.append(tag)
        return tags

    @staticmethod
    def _calc_importance(tags: list[str]) -> float:
        """Calculate memory importance from its tags.

        Returns the maximum importance across all matching tag heuristics.
        Falls back to 0.3 for untagged memories.
        """
        if not tags:
            return 0.3
        importance_map = config.MEMORY_IMPORTANCE
        return max((importance_map.get(t, 0.3) for t in tags), default=0.3)

    def add(self, content: str, tick: int, tags: Optional[list[str]] = None,
            location: Optional[tuple] = None, importance: Optional[float] = None) -> None:
        """Add a memory to the stream.

        If tags are not provided, they are auto-detected from content keywords.
        If importance is not provided, it is calculated from the tags.
        When over max_size, the lowest-importance memory is evicted.
        """
        if tags is None:
            tags = self._auto_tag(content)
        if importance is None:
            importance = self._calc_importance(tags)

        memory = Memory(
            content=content,
            timestamp=tick,
            importance=importance,
            tags=tags,
            location=location,
        )
        self.memories.append(memory)

        # Evict lowest-importance memory if over capacity
        if len(self.memories) > self.max_size:
            lowest = min(self.memories, key=lambda m: m.importance)
            self.memories.remove(lowest)

    def retrieve(self, query_tags: Optional[list[str]] = None, limit: int = 5,
                 min_importance: float = 0.0, recency_bias: bool = True) -> list[Memory]:
        """Retrieve relevant memories filtered by tag, importance, and recency.

        When recency_bias is True, newer memories are weighted higher in the
        combined score (50% importance + 50% recency). This ensures relevant
        old memories still surface but recent events take priority.
        """
        candidates = self.memories

        if query_tags:
            candidates = [m for m in candidates
                         if any(t in m.tags for t in query_tags)]

        if min_importance > 0.0:
            candidates = [m for m in candidates if m.importance >= min_importance]

        if not candidates:
            return []

        # Combine importance and recency into a unified score
        if candidates:
            timestamps = [m.timestamp for m in candidates]
            oldest = min(timestamps)
            newest = max(timestamps)
            ts_range = max(newest - oldest, 1)

            def score(m: Memory) -> float:
                recency_factor = (m.timestamp - oldest) / ts_range
                recency_weight = (0.5 + 0.5 * recency_factor) if recency_bias else 1.0
                return m.importance * recency_weight

            candidates.sort(key=score, reverse=True)

        return candidates[:limit]

    def recent(self, n: int = 10) -> list[Memory]:
        """Get the n most recent memories, newest first."""
        return sorted(self.memories, key=lambda m: m.timestamp, reverse=True)[:n]

    def reflect(self, character_name: str) -> str:
        """Generate a reflection prompt about recent significant memories.

        Useful for periodic LLM self-reflection on character experiences -
        the output can be injected into the system prompt for deeper context.
        """
        important = self.retrieve(min_importance=0.5, limit=8, recency_bias=True)
        recent = self.recent(5)

        lines = [f"{character_name} reflects on recent experiences:"]
        for mem in important:
            lines.append(f"  [{mem.importance:.1f}] {mem.content}")

        if recent:
            lines.append("Most recent events:")
            for mem in recent:
                lines.append(f"  {mem.content}")

        return "\n".join(lines)

    def to_summary(self, max_items: int = 10) -> str:
        """Format the most important recent memories for LLM consumption.

        Returns a compact string suitable for injecting into the character
        state summary that the LLM reads before making decisions.
        """
        important = self.retrieve(min_importance=0.2, limit=max_items, recency_bias=True)
        if not important:
            return ""
        items = [f"[{m.importance:.1f}] {m.content}" for m in important]
        return "Memories: " + " | ".join(items)
