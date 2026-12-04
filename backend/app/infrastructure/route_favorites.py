"""Persistent geographic route geometry; submitted tasks retain their own snapshot."""

import json
import uuid

from backend.app.infrastructure.favorite_repository import FavoritePointRepository

PREFIX = "favorite-route:"


class RouteFavoriteRepository(FavoritePointRepository):
    def __init__(self, path):
        super().__init__(path)
        with self._connection() as connection:
            connection.execute("CREATE TABLE IF NOT EXISTS route_favorites "
                               "(id TEXT PRIMARY KEY, scene_id TEXT NOT NULL, points TEXT NOT NULL, created_at TEXT NOT NULL)")
            connection.execute("CREATE INDEX IF NOT EXISTS route_favorites_scene ON route_favorites(scene_id)")

    def list_for_scene(self, scene_id):
        with self._connection() as connection:
            rows = connection.execute("SELECT * FROM route_favorites WHERE scene_id=? ORDER BY created_at,id", (scene_id,)).fetchall()
        return [{**dict(row), "points": json.loads(row["points"])} for row in rows]

    def create(self, scene_id, points):
        encoded = json.dumps(points, separators=(",", ":"))
        with self._connection() as connection:
            # Serialize duplicate detection with insertion across simultaneous clients.
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT * FROM route_favorites WHERE scene_id=? AND points=?", (scene_id, encoded)).fetchone()
            if row:
                return {**dict(row), "points": json.loads(row["points"])}
            result = dict(id=str(uuid.uuid4()), scene_id=scene_id, points=points, created_at=self._now())
            connection.execute("INSERT INTO route_favorites VALUES (?,?,?,?)",
                               (result["id"], scene_id, encoded, result["created_at"]))
        return result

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
    return {**config, "existing_power_lines": lines}
