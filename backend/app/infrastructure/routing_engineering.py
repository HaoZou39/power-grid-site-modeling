"""Scene engineering preferences and shared, voltage-specific icing prices."""

import json
from copy import deepcopy

from backend.app.infrastructure.user_state_database import UserStateDatabase
from config.project_config import load_default_config
from config.routing_engineering import ICING_TOWER_TYPES, IcingPricingUpdate, SceneEngineeringUpdate, SceneTerrainSettings, validate_icing_amounts


class IcingPricingChanged(ValueError):
    """A newer table for the same voltage was saved after the editor loaded."""


class RoutingEngineeringRepository(UserStateDatabase):
    def __init__(self, path):
        super().__init__(path)
        with self._connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS routing_engineering (
                scene TEXT PRIMARY KEY, period INTEGER NOT NULL, profiles TEXT NOT NULL)""")
            columns = {row[1] for row in db.execute("PRAGMA table_info(routing_engineering)")}
            if "selected_voltage_kv" not in columns:
                db.execute("ALTER TABLE routing_engineering ADD COLUMN selected_voltage_kv INTEGER")

            db.execute("""CREATE TABLE IF NOT EXISTS routing_terrain (
                scene TEXT PRIMARY KEY, settings TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS routing_icing_prices (
                voltage_kv TEXT PRIMARY KEY, multipliers TEXT NOT NULL)""")

    def _ice_tables(self, db):
        tables = deepcopy(load_default_config().routing_engineering.icing_cost_multipliers)
        for row in db.execute("SELECT voltage_kv, multipliers FROM routing_icing_prices"):
            tables[row["voltage_kv"]] = json.loads(row["multipliers"])
        return tables

    def _pricing_settings(self, db):
        profiles = load_default_config().routing_engineering.profiles
        return {"tables": self._ice_tables(db), "base_prices_wan": {
            voltage: {kind: profile[f"{kind}_wan"] for kind in ICING_TOWER_TYPES}
            for voltage, profile in profiles.items()}}

    def pricing_settings(self):
        with self._connection() as db:
            return self._pricing_settings(db)

    def set_pricing(self, voltage: str, update: IcingPricingUpdate):
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            current = self._pricing_settings(db)
            validate_icing_amounts(update.multipliers, current["base_prices_wan"][voltage])
            previous = current["tables"][voltage]
            if previous == update.multipliers:
                return current
            if previous != update.expected_multipliers:
                raise IcingPricingChanged("该电压的覆冰计价已被修改，请重新载入后再保存。")
            db.execute("""INSERT INTO routing_icing_prices (voltage_kv, multipliers) VALUES (?, ?)
                ON CONFLICT(voltage_kv) DO UPDATE SET multipliers=excluded.multipliers""",
                       (voltage, json.dumps(update.multipliers, allow_nan=False)))
            current["tables"][voltage] = update.multipliers
            return current

    def for_submission(self, scene):
        with self._connection() as db:
            db.execute("BEGIN")
            return {**self._settings(db, scene), "icing_cost_multipliers": self._ice_tables(db)}

    def _settings(self, db, scene):
        defaults = load_default_config().routing_engineering
        row = db.execute("SELECT period, profiles, selected_voltage_kv FROM routing_engineering WHERE scene=?", (scene,)).fetchone()
        profiles = deepcopy(defaults.profiles)
        if row:
            profiles.update(json.loads(row["profiles"]))
        terrain = db.execute("SELECT settings FROM routing_terrain WHERE scene=?", (scene,)).fetchone()
        settings = SceneTerrainSettings.model_validate_json(terrain["settings"]) if terrain else SceneTerrainSettings.defaults()
        voltage = row["selected_voltage_kv"] if row else None
        return {"terrain": settings.model_dump(),
                "rules_version": defaults.rules_version, "icing_return_period_years": row["period"] if row else None,
                "selected_voltage_kv": voltage if voltage in (110, 220) else None,
                "profiles": profiles}

    def get(self, scene):
        with self._connection() as db:
            return self._settings(db, scene)

    def set(self, scene, change: SceneEngineeringUpdate | SceneTerrainSettings):
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            terrain = change if isinstance(change, SceneTerrainSettings) else change.terrain
            if terrain is not None:
                db.execute("""INSERT INTO routing_terrain VALUES (?, ?)
                    ON CONFLICT(scene) DO UPDATE SET settings=excluded.settings""", (scene, terrain.model_dump_json()))
            if isinstance(change, SceneTerrainSettings):
                return self._settings(db, scene)
            row = db.execute("SELECT profiles FROM routing_engineering WHERE scene=?", (scene,)).fetchone()
            overrides = json.loads(row["profiles"]) if row else {}
            overrides[str(change.voltage_kv)] = change.profile.model_dump()
            db.execute("""INSERT INTO routing_engineering (scene, period, profiles, selected_voltage_kv) VALUES (?, ?, ?, ?)
                ON CONFLICT(scene) DO UPDATE SET period=excluded.period, profiles=excluded.profiles,
                selected_voltage_kv=excluded.selected_voltage_kv""",
                       (scene, change.icing_return_period_years, json.dumps(overrides), change.voltage_kv))
            return self._settings(db, scene)

    def delete_for_scene(self, scene):
        with self._connection() as db:
            db.execute("DELETE FROM routing_engineering WHERE scene=?", (scene,))
            db.execute("DELETE FROM routing_terrain WHERE scene=?", (scene,))
