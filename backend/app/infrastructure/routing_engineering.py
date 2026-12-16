"""Per-scene preferences for voltage-specific routing engineering parameters."""

import json
from copy import deepcopy

from backend.app.infrastructure.user_state_database import UserStateDatabase
from config.project_config import load_default_config
from config.routing_engineering import SceneEngineeringUpdate


class RoutingEngineeringRepository(UserStateDatabase):
    def __init__(self, path):
        super().__init__(path)
        with self._connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS routing_engineering (
                scene TEXT PRIMARY KEY, period INTEGER NOT NULL, profiles TEXT NOT NULL)""")

    def _settings(self, db, scene):
        defaults = load_default_config().routing_engineering
        row = db.execute("SELECT period, profiles FROM routing_engineering WHERE scene=?", (scene,)).fetchone()
        profiles = deepcopy(defaults.profiles)
        if row:
            profiles.update(json.loads(row["profiles"]))
        return {"rules_version": defaults.rules_version, "icing_return_period_years": row["period"] if row else None,
                "profiles": profiles}

    def get(self, scene):
        with self._connection() as db:
            return self._settings(db, scene)

    def set(self, scene, change: SceneEngineeringUpdate):
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT profiles FROM routing_engineering WHERE scene=?", (scene,)).fetchone()
            overrides = json.loads(row["profiles"]) if row else {}
            overrides[str(change.voltage_kv)] = change.profile.model_dump()
            db.execute("""INSERT INTO routing_engineering VALUES (?, ?, ?)
                ON CONFLICT(scene) DO UPDATE SET period=excluded.period, profiles=excluded.profiles""",
                       (scene, change.icing_return_period_years, json.dumps(overrides)))
            return self._settings(db, scene)

    def delete_for_scene(self, scene):
        with self._connection() as db:
            db.execute("DELETE FROM routing_engineering WHERE scene=?", (scene,))
