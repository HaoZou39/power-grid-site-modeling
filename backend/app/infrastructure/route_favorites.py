"""Persistent geographic route geometry; submitted tasks retain their own snapshot."""

import json
import uuid

from backend.app.infrastructure.favorite_repository import FavoritePointRepository
from backend.app.infrastructure.user_state_database import favorites_db_path as favorites_db_path

PREFIX = "favorite-route:"


class RouteFavoriteRepository(FavoritePointRepository):
    def __init__(self, path):
        super().__init__(path)
        with self._connection() as connection:
            connection.execute("CREATE TABLE IF NOT EXISTS route_favorites "
                               "(id TEXT PRIMARY KEY, scene_id TEXT NOT NULL, points TEXT NOT NULL, created_at TEXT NOT NULL)")
            names = {row[1] for row in connection.execute("PRAGMA table_info(route_favorites)")}
            for column in ("experiment_id", "route_id", "geometry_hash", "updated_at"):
                if column not in names:
                    connection.execute(f"ALTER TABLE route_favorites ADD COLUMN {column} TEXT")
            connection.execute("CREATE INDEX IF NOT EXISTS route_favorites_scene ON route_favorites(scene_id)")
            connection.execute("CREATE INDEX IF NOT EXISTS route_favorites_binding ON route_favorites(scene_id, experiment_id, route_id)")

    def list_for_scene(self, scene_id):
        with self._connection() as connection:
            rows = connection.execute("SELECT * FROM route_favorites WHERE scene_id=? ORDER BY created_at,id", (scene_id,)).fetchall()
        return [{**dict(row), "points": json.loads(row["points"])} for row in rows]

    def find_binding(self, scene_id, experiment_id, route_id):
        if not experiment_id or not route_id:
            return None
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM route_favorites WHERE scene_id=? AND experiment_id=? AND route_id=?",
                (scene_id, experiment_id, route_id)).fetchone()
        return None if row is None else {**dict(row), "points": json.loads(row["points"])}

    def create(self, scene_id, points, *, experiment_id=None, route_id=None, geometry_hash=None):
        encoded = json.dumps(points, separators=(",", ":"))
        now = self._now()
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if experiment_id and route_id:
                bound = connection.execute(
                    "SELECT * FROM route_favorites WHERE scene_id=? AND experiment_id=? AND route_id=?",
                    (scene_id, experiment_id, route_id)).fetchone()
                if bound:
                    connection.execute(
                        "UPDATE route_favorites SET points=?, geometry_hash=?, updated_at=? WHERE id=?",
                        (encoded, geometry_hash, now, bound["id"]))
                    return {**dict(bound), "points": points, "geometry_hash": geometry_hash, "updated_at": now}
            row = connection.execute("SELECT * FROM route_favorites WHERE scene_id=? AND points=?", (scene_id, encoded)).fetchone()
            if row:
                return {**dict(row), "points": json.loads(row["points"])}
            result = dict(id=str(uuid.uuid4()), scene_id=scene_id, points=points, created_at=now,
                          experiment_id=experiment_id, route_id=route_id, geometry_hash=geometry_hash, updated_at=now)
            connection.execute(
                "INSERT INTO route_favorites (id, scene_id, points, created_at, experiment_id, route_id, geometry_hash, updated_at) VALUES (?,?,?,?,?,?,?,?)",
                (result["id"], scene_id, encoded, now, experiment_id, route_id, geometry_hash, now))
        return result

    def sync_bound(self, scene_id, experiment_id, route_id, points, geometry_hash):
        """Update one sourced favorite. An unbound favorite is left unchanged."""
        encoded = json.dumps(points, separators=(",", ":"))
        now = self._now()
        with self._connection() as connection:
            row = connection.execute(
                "SELECT id FROM route_favorites WHERE scene_id=? AND experiment_id=? AND route_id=?",
                (scene_id, experiment_id, route_id)).fetchone()
            if row is None:
                return None
            connection.execute(
                "UPDATE route_favorites SET points=?, geometry_hash=?, updated_at=? WHERE id=?",
                (encoded, geometry_hash, now, row["id"]))
            return row["id"]

    def delete(self, scene_id, favorite_id):
        with self._connection() as connection:
            return connection.execute("DELETE FROM route_favorites WHERE scene_id=? AND id=?", (scene_id, favorite_id)).rowcount > 0

    def delete_for_scene(self, scene_id):
        with self._connection() as connection:
            return connection.execute("DELETE FROM route_favorites WHERE scene_id=?", (scene_id,)).rowcount


def scene_routing_frame(scene_id):
    from experiments.scene_store import scene_directory, scenes_root
    from modeling.routing.types import RoutingFrame
    metadata = json.loads((scene_directory(scenes_root(), scene_id) / "data_metadata.json").read_text(encoding="utf-8"))
    return RoutingFrame.from_metadata(metadata)


def with_route_favorites(config, repository, config_model=None):
    """Replace historic favorite snapshots, then freeze current geometry in task config."""
    from config.routing_task import RoutingRunConfig
    parsed = (config_model or RoutingRunConfig).model_validate(config)
    # Only replace line geometry. Omitted source pins and algorithm parameters carry meaning at submission.
    scene_id = parsed.scene_name
    favorites = repository.list_for_scene(scene_id)
    lines = [line.model_dump(mode="json") for line in parsed.existing_power_lines if not line.id.startswith(PREFIX)]
    if favorites:
        frame = scene_routing_frame(scene_id)
        for favorite in favorites:
            try:
                points = [frame.to_local(point["lng"], point["lat"]).tolist() for point in favorite["points"]]
            except ValueError as exc:
                raise ValueError("收藏线路超出当前场景范围，请删除该收藏或恢复场景范围后再计算。") from exc
            lines.append({"id": PREFIX + favorite["id"], "points": points})
    result = {**config, "existing_power_lines": lines}
    if config_model is not None and "favorite_line_by_route" in config_model.model_fields:
        route_ids = {route.id for route in parsed.routes}
        result["favorite_line_by_route"] = {
            row["route_id"]: PREFIX + row["id"] for row in favorites
            if parsed.source_experiment_id and row["experiment_id"] == parsed.source_experiment_id and row["route_id"] in route_ids
        }
    return result
