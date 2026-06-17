"""Governance system — tribal rules, social enforcement, and elder councils.

Rules emerge from collective experience. Violations trigger social pressure
through relationship decay. Elders periodically convene councils to discuss
major decisions affecting the tribe.
"""

from dataclasses import dataclass
import random

import config


@dataclass
class TribalRule:
    content: str
    created_tick: int = 0
    violation_count: int = 0


class GovernanceManager:
    def __init__(self):
        self.rules: dict[str, list[TribalRule]] = {}  # tribe_name -> rules

    def tick(self, characters: list, time_engine) -> None:
        if time_engine.total_ticks % config.GOVERNANCE_COUNCIL_INTERVAL != 0:
            return
        for tribe_name in list(self.rules.keys()):
            members = [c for c in characters
                      if c.is_alive and c.tribe_name == tribe_name]
            if not members:
                continue
            elders = [c for c in members if c.age_years >= config.GOVERNANCE_ELDER_MIN_AGE]
            if len(members) >= 3 and elders:
                self._council_decide(tribe_name, members, time_engine)

    def _council_decide(self, tribe_name: str, members: list, time_engine) -> None:
        if len(members) >= 4 and random.random() < 0.3:
            self.propose_rule(tribe_name, "Share food with hungry tribe members",
                            time_engine.total_ticks)
        if time_engine.total_ticks > 500 and random.random() < 0.2:
            self.propose_rule(tribe_name, "Defend the tribe from threats",
                            time_engine.total_ticks)
        if any(c for c in members if c.skills.get("crafting", 0) and
               hasattr(c.skills["crafting"], "level") and
               c.skills["crafting"].level >= 2):
            if random.random() < 0.25:
                self.propose_rule(tribe_name, "Teach crafting to the young",
                                time_engine.total_ticks)

    def propose_rule(self, tribe_name: str, content: str, tick: int) -> None:
        if tribe_name not in self.rules:
            self.rules[tribe_name] = []
        existing = [r.content for r in self.rules[tribe_name]]
        if content not in existing:
            self.rules[tribe_name].append(TribalRule(content=content, created_tick=tick))

    def enforce(self, tribe_name: str, violator, characters: list) -> str | None:
        rules = self.rules.get(tribe_name, [])
        if not rules:
            return None
        for rule in rules:
            if self._is_violation(rule.content, violator):
                rule.violation_count += 1
                for c in characters:
                    if c.is_alive and c.tribe_name == tribe_name and c.name != violator.name:
                        for rel in c.relationships:
                            if rel.character_name == violator.name:
                                rel.affection = max(0, rel.affection - 5)
                return f"{violator.name} violates tribal rule: {rule.content}"
        return None

    def _is_violation(self, rule_content: str, character) -> bool:
        if "share food" in rule_content.lower():
            return (character.hunger < 20 and
                   any(e["item_id"] in ("berries", "cooked_meat", "raw_meat")
                       and e["quantity"] >= 3 for e in character.inventory))
        return False

    def get_tribe_rules(self, tribe_name: str) -> list[str]:
        return [r.content for r in self.rules.get(tribe_name, [])]
