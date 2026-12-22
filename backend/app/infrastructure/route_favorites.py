"""SQLite route favorites with independently readable geometry and engineering reports."""

import json
import uuid

from backend.app.infrastructure.route_favorite_edits import RouteFavoriteEdits, update_bound_favorite
from backend.app.infrastructure.user_state_database import UserStateDatabase, favorites_db_path as favorites_db_path
from config.routing_task import FAVORITE_LINE_PREFIX as PREFIX

_INSERTED = "id, scene_id, points, created_at, experiment_id, route_id, geometry_hash, updated_at"
_COLUMNS = _INSERTED + ", as_existing_line"


def _record(row):
    record = dict(row)
    record["points"] = json.loads(record["points"])
    record["as_existing_line"] = bool(record["as_existing_line"])
    if record.get("snapshot") is not None:
        record["snapshot"] = json.loads(record["snapshot"])
    return record


def _encoded(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


class RouteFavoriteRepository(UserStateDatabase):
    def __init__(self, path, experiment_root=None):
        super().__init__(path)
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS route_favorites "
                       "(id TEXT PRIMARY KEY, scene_id TEXT NOT NULL, points TEXT NOT NULL, created_at TEXT NOT NULL)")
            names = {row[1] for row in db.execute("PRAGMA table_info(route_favorites)")}
            for column in ("experiment_id", "route_id", "geometry_hash", "updated_at", "snapshot"):
                if column not in names:
                    db.execute(f"ALTER TABLE route_favorites ADD COLUMN {column} TEXT")
            # 同一任务的备选共用起终点，自动参与约束会把其余备选判为不可行；已有收藏也从关闭开始。
            if "as_existing_line" not in names:
                db.execute("ALTER TABLE route_favorites ADD COLUMN as_existing_line INTEGER NOT NULL DEFAULT 0")
            db.execute("CREATE INDEX IF NOT EXISTS route_favorites_scene ON route_favorites(scene_id)")
            db.execute("CREATE INDEX IF NOT EXISTS route_favorites_binding ON route_favorites(scene_id, experiment_id, route_id)")
        self.edits = RouteFavoriteEdits(self._connection, experiment_root)

    def list_for_scene(self, scene_id):
        self.edits.recover_scene(scene_id)
        with self._connection() as db:
            rows = db.execute(f"SELECT {_COLUMNS} FROM route_favorites WHERE scene_id=? ORDER BY created_at,id", (scene_id,))
            return [_record(row) for row in rows]

    def detail(self, scene_id, favorite_id):
        self.edits.recover_scene(scene_id)
        with self._connection() as db:
            row = db.execute(f"SELECT {_COLUMNS}, snapshot FROM route_favorites WHERE scene_id=? AND id=?", (scene_id, favorite_id)).fetchone()
            return _record(row) if row else None

    def find_binding(self, scene_id, experiment_id, route_id):
        self.edits.recover_scene(scene_id)
        with self._connection() as db:
            row = db.execute(f"SELECT {_COLUMNS} FROM route_favorites WHERE scene_id=? AND experiment_id=? AND route_id=?",
                             (scene_id, experiment_id, route_id)).fetchone()
            return _record(row) if row else None

    def create(self, scene_id, points, *, experiment_id=None, route_id=None, geometry_hash=None, snapshot=None):
        self.edits.recover_scene(scene_id)
        encoded = _encoded(points)
        now = self._now()
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            bound = db.execute("SELECT id FROM route_favorites WHERE scene_id=? AND experiment_id=? AND route_id=?",
                               (scene_id, experiment_id, route_id)).fetchone()
            if bound is None:
                # A geometry-only favorite can acquire its original binding when saved from a result.
                bound = db.execute("SELECT id FROM route_favorites WHERE scene_id=? AND points=? AND (experiment_id IS NULL OR ? IS NULL)",
                                   (scene_id, encoded, experiment_id)).fetchone()
            if bound:
                identity = bound["id"]
                if experiment_id or snapshot is not None:
                    db.execute("UPDATE route_favorites SET experiment_id=COALESCE(?, experiment_id), route_id=COALESCE(?, route_id), "
                               "snapshot=COALESCE(?, CASE WHEN points=? THEN snapshot END), "
                               "geometry_hash=COALESCE(?, CASE WHEN points=? THEN geometry_hash END), points=?, updated_at=? WHERE id=?",
                               (experiment_id, route_id, _encoded(snapshot) if snapshot is not None else None, encoded,
                                geometry_hash, encoded, encoded, now, identity))
            else:
                identity = str(uuid.uuid4())
                db.execute(f"INSERT INTO route_favorites ({_INSERTED}, snapshot) VALUES (?,?,?,?,?,?,?,?,?)",
                           (identity, scene_id, encoded, now, experiment_id, route_id, geometry_hash, now,
                            _encoded(snapshot) if snapshot is not None else None))
            return _record(db.execute(f"SELECT {_COLUMNS} FROM route_favorites WHERE id=?", (identity,)).fetchone())

    def sync_bound(self, scene_id, experiment_id, route_id, points, geometry_hash, *, favorite_id, snapshot):
        with self._connection() as db:
            return update_bound_favorite(db, scene_id, experiment_id, route_id, favorite_id, points,
                                         geometry_hash, snapshot, self._now())

    def restore_snapshot(self, record, snapshot):
        with self._connection() as db:
            db.execute("UPDATE route_favorites SET snapshot=? WHERE id=? AND scene_id=? AND snapshot IS NULL "
                       "AND updated_at IS ? AND experiment_id IS ? AND route_id IS ? AND json(points)=json(?)",
                       (_encoded(snapshot), record["id"], record["scene_id"], record["updated_at"], record["experiment_id"],
                        record["route_id"], _encoded(record["points"])))
        return self.detail(record["scene_id"], record["id"])

    def set_existing_line(self, scene_id, favorite_id, enabled):
        with self._connection() as db:
            db.execute("UPDATE route_favorites SET as_existing_line=? WHERE scene_id=? AND id=?", (int(enabled), scene_id, favorite_id))
            row = db.execute(f"SELECT {_COLUMNS} FROM route_favorites WHERE scene_id=? AND id=?", (scene_id, favorite_id)).fetchone()
            return _record(row) if row else None

    def delete(self, scene_id, favorite_id):
        with self._connection() as db:
            return db.execute("DELETE FROM route_favorites WHERE scene_id=? AND id=?", (scene_id, favorite_id)).rowcount > 0

    def delete_for_scene(self, scene_id):
        with self._connection() as db:
            db.execute("DELETE FROM route_favorite_edit_journal WHERE scene_id=?", (scene_id,))
            return db.execute("DELETE FROM route_favorites WHERE scene_id=?", (scene_id,)).rowcount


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
    rows = repository.list_for_scene(scene_id)
    favorites = [row for row in rows if row["as_existing_line"]]
    lines = [line.model_dump(mode="json") for line in parsed.existing_power_lines if not line.id.startswith(PREFIX)]
    if favorites:
        frame = scene_routing_frame(scene_id)
        for favorite in favorites:
            try:
                points = [frame.to_local(point["lng"], point["lat"]).tolist() for point in favorite["points"]]
            except ValueError as exc:
                raise ValueError("作为既有线路的收藏超出当前场景范围，请取消勾选或删除该收藏，或恢复场景范围后再计算。") from exc
            lines.append({"id": PREFIX + favorite["id"], "points": points})
    result = {**config, "existing_power_lines": lines}
    if config_model is not None and "favorite_line_by_route" in config_model.model_fields:
        route_ids = {route.id for route in parsed.routes}
        # 未勾选的收藏也要登记：重评按这张表把新几何同步回收藏，排除只作用于已在快照里的收藏。
        result["favorite_line_by_route"] = {
            row["route_id"]: PREFIX + row["id"] for row in rows
            if parsed.source_experiment_id and row["experiment_id"] == parsed.source_experiment_id and row["route_id"] in route_ids
        }
    return result
