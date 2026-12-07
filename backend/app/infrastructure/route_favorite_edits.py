"""Recover the SQLite half of a published route edit using its frozen favorite bindings."""

import json
import os
from pathlib import Path

from experiments.experiment_identity import ExperimentEditError
from experiments.route_favorite_snapshot import favorite_snapshot
from experiments.routing_edited_store import read_edited_routes, route_edit_lock

_UNREAD = object()


def update_bound_favorite(db, scene_id, experiment_id, route_id, favorite_id, points, digest, snapshot, timestamp):
    return db.execute("""UPDATE route_favorites SET points=?, geometry_hash=?, snapshot=?, updated_at=?
        WHERE id=? AND scene_id=? AND experiment_id=? AND route_id=?""",
                      (json.dumps(points, separators=(",", ":"), allow_nan=False), digest,
                       json.dumps(snapshot, ensure_ascii=False, allow_nan=False), timestamp,
                       favorite_id, scene_id, experiment_id, route_id)).rowcount > 0


class RouteFavoriteEdits:
    def __init__(self, connection, experiment_root):
        self._connection = connection
        self.root = Path(experiment_root or os.environ.get("EXPERIMENT_OUTPUT_ROOT", "outputs")).resolve()
        with self._connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS route_favorite_edit_journal (
                experiment_id TEXT PRIMARY KEY, scene_id TEXT NOT NULL, edit_key TEXT NOT NULL,
                bindings TEXT NOT NULL, version TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS route_favorite_edit_journal_scene ON route_favorite_edit_journal(scene_id)")

    def recover_scene(self, scene_id):
        with self._connection() as db:
            experiments = [row[0] for row in db.execute(
                "SELECT experiment_id FROM route_favorite_edit_journal WHERE scene_id=?", (scene_id,))]
        for experiment_id in experiments:
            directory = self.root / experiment_id
            try:
                with route_edit_lock(directory, blocking=True):
                    self.finish(directory)
            except FileNotFoundError:
                # A concurrent delete already delivered the edit. A missing mount has not.
                with self._connection() as db:
                    pending = db.execute("SELECT 1 FROM route_favorite_edit_journal WHERE experiment_id=?",
                                         (experiment_id,)).fetchone()
                if pending:
                    raise ExperimentEditError(f"请恢复实验 {experiment_id} 的输出目录后继续同步收藏线路。")

    def stage(self, experiment_id, scene_id, edit_key, bindings, version):
        with self._connection() as db:
            db.execute("INSERT INTO route_favorite_edit_journal VALUES (?, ?, ?, ?, ?)",
                       (experiment_id, scene_id, edit_key, json.dumps(bindings), json.dumps(version)))

    def finish(self, directory, document=_UNREAD):
        """Caller holds the case lock. A missing edit key means publication did not take place."""
        with self._connection() as db:
            pending = db.execute("SELECT * FROM route_favorite_edit_journal WHERE experiment_id=?", (directory.name,)).fetchone()
            if pending is None:
                return
            if document is _UNREAD:
                document = read_edited_routes(directory)
            if document and document.get("favorite_edit_key") == pending["edit_key"]:
                version = json.loads(pending["version"])
                for route_id, binding in json.loads(pending["bindings"]).items():
                    entry = document["routes"][route_id]
                    snapshot = favorite_snapshot(entry["report"], document["evaluation"], version)
                    update_bound_favorite(db, pending["scene_id"], directory.name, route_id, binding["favorite_id"],
                                          binding["points"], entry["geometry_hash"], snapshot, document["updated_at"])
            db.execute("DELETE FROM route_favorite_edit_journal WHERE experiment_id=?", (directory.name,))

    def synced_routes(self, experiment_id, scene_id, bindings, stored):
        with self._connection() as db:
            rows = db.execute("SELECT route_id,id,geometry_hash FROM route_favorites WHERE scene_id=? AND experiment_id=?",
                              (scene_id, experiment_id))
            return [{"route_id": route_id, "geometry_hash": digest} for route_id, identity, digest in rows
                    if route_id in bindings and bindings[route_id]["favorite_id"] == identity
                    and stored[route_id]["geometry_hash"] == digest]
