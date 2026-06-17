import json
import os
import sqlite3
from typing import Optional


class WorldDatabase:
    """SQLite wrapper for persisting game world state."""

    def __init__(self, db_path: str = "data/world.db"):
        self.db_path = db_path
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self) -> None:
        cursor = self.conn.cursor()
        cursor.executescript("""
            CREATE TABLE IF NOT EXISTS discoveries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id TEXT NOT NULL,
                item_json TEXT NOT NULL,
                recipe_key TEXT,
                discovered_by TEXT,
                sim_day INTEGER,
                sim_year INTEGER,
                created_at TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS world_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sim_day INTEGER,
                sim_year INTEGER,
                sim_hour INTEGER,
                event_type TEXT,
                description TEXT,
                character TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS known_recipes (
                recipe_key TEXT PRIMARY KEY,
                result_item TEXT NOT NULL,
                discovered_by TEXT,
                sim_year INTEGER
            );

            CREATE TABLE IF NOT EXISTS character_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                snapshot_json TEXT NOT NULL,
                sim_year INTEGER,
                sim_day INTEGER,
                created_at TEXT DEFAULT (datetime('now'))
            );
        """)
        self.conn.commit()

    def log_event(self, event_type: str, description: str,
                  character: Optional[str], time_engine) -> None:
        """Insert an event into the world log."""
        try:
            self.conn.execute(
                "INSERT INTO world_log (sim_day, sim_year, sim_hour, event_type, description, character) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (time_engine.days + 1, time_engine.years + 1, time_engine.hours,
                 event_type, description, character),
            )
            self.conn.commit()
        except sqlite3.Error:
            pass

    def log_discovery(self, item, recipe_key: str,
                      discovered_by: str, time_engine) -> None:
        """Log a new item discovery."""
        try:
            self.conn.execute(
                "INSERT INTO discoveries (item_id, item_json, recipe_key, discovered_by, sim_day, sim_year) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (item.id, json.dumps(item.to_dict()), recipe_key,
                 discovered_by, time_engine.days + 1, time_engine.years + 1),
            )
            self.conn.commit()
        except sqlite3.Error:
            pass

    def save_recipe(self, recipe_key: str, result_item: str,
                    discovered_by: str, sim_year: int) -> None:
        """Save a recipe, ignoring if it already exists."""
        try:
            self.conn.execute(
                "INSERT OR IGNORE INTO known_recipes (recipe_key, result_item, discovered_by, sim_year) "
                "VALUES (?, ?, ?, ?)",
                (recipe_key, result_item, discovered_by, sim_year),
            )
            self.conn.commit()
        except sqlite3.Error:
            pass

    def get_all_recipes(self) -> dict[str, str]:
        """Return all known recipes as {recipe_key: result_item}."""
        try:
            cursor = self.conn.execute("SELECT recipe_key, result_item FROM known_recipes")
            return {row["recipe_key"]: row["result_item"] for row in cursor.fetchall()}
        except sqlite3.Error:
            return {}

    def get_all_discoveries(self) -> list[dict]:
        """Return all discovered items as list of dicts."""
        try:
            cursor = self.conn.execute(
                "SELECT * FROM discoveries ORDER BY created_at DESC"
            )
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error:
            return []

    def close(self) -> None:
        """Commit and close the database connection."""
        try:
            self.conn.commit()
            self.conn.close()
        except sqlite3.Error:
            pass
