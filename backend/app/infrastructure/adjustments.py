"""Durable adjustment history, independent of experiment retention."""

import json

from backend.app.domain.adjustments import changes, conditions, digest, evaluation_key, present_record
from backend.app.infrastructure.user_state_database import UserStateDatabase


class AdjustmentRepository(UserStateDatabase):
    def __init__(self, path):
        super().__init__(path)
        with self._connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS adjustment_rounds (
                id TEXT PRIMARY KEY, scene TEXT, mode TEXT, workspace TEXT, source TEXT, candidate TEXT,
                request_hash TEXT, before_key TEXT, after_key TEXT, document TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS adjustment_scope ON adjustment_rounds(scene,mode,workspace,candidate)")
            for column in ("before_key", "after_key"):
                db.execute(f"CREATE INDEX IF NOT EXISTS adjustment_{column} ON adjustment_rounds({column})")
            # A result may finish between opening the reason form and saving the round.
            db.execute("""CREATE TABLE IF NOT EXISTS adjustment_evaluations (
                evaluation_key TEXT PRIMARY KEY, report TEXT NOT NULL)""")

    def save(self, item):
        delta = changes(item)
        if not delta or not item.reason.strip():
            raise ValueError("请填写理由并确认方案有实际变化")
        document = item.model_dump(mode="json")
        signature = digest(document)
        document.update(created_at=self._now(), changes=delta)
        scope = (item.scene_name, item.problem_type, item.workspace_id, item.candidate_id)
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT request_hash,document FROM adjustment_rounds WHERE id=?", (item.id,)).fetchone()
            if existing:
                if existing[0] != signature:
                    raise ValueError("同一记录编号已经用于其他内容")
                return present_record(json.loads(existing[1]))
            keys = []
            for side in (document["before"], document["after"]):
                side["conditions"] = conditions(item.problem_type, side["conditions"])
                key = evaluation_key(*scope, item.frame_id, side["scene_revision"], side["conditions"], side["geometry"])
                cached = db.execute("SELECT report FROM adjustment_evaluations WHERE evaluation_key=?", (key,)).fetchone()
                if cached:
                    side["evaluation"] = json.loads(cached[0])
                keys.append(key if side["evaluation"] is None else None)
            db.execute("INSERT INTO adjustment_rounds VALUES (?,?,?,?,?,?,?,?,?,?)", (
                item.id, item.scene_name, item.problem_type, item.workspace_id, item.source_experiment_id, item.candidate_id,
                signature, *keys, json.dumps(document, ensure_ascii=False, allow_nan=False)))
        return present_record(document)

    def history(self, scene, mode, workspace=None, candidate=None):
        sql = "SELECT document FROM adjustment_rounds WHERE scene=? AND mode=?"
        params = [scene, mode]
        if workspace is not None and candidate is not None:
            sql += " AND workspace=?"
            params.append(workspace)
        elif workspace is not None:
            sql += " AND (workspace=? OR source=?)"
            params.extend([workspace, workspace])
        if candidate is not None:
            sql += " AND candidate=?"
            params.append(candidate)
        with self._connection() as db:
            return [present_record(json.loads(row[0])) for row in db.execute(sql + " ORDER BY rowid", params)]

    def observe(self, mode, form, version, rows):
        scene = form["scene_name"]
        with self._connection() as db:
            for row in rows:
                if mode == "site":
                    geometry, metrics = row["pose"], row["metrics"]
                    workspace = geometry.get("adjustment_workspace") or form.get("source_experiment_id")
                    values = {k: v for k, v in metrics.items() if k in SITE_METRICS and type(v) in (int, float)}
                    report = {"metrics": values, "feasible": metrics["is_feasible"]}
                else:
                    geometry = row
                    workspace = form.get("source_experiment_id")
                    values = {**row["objectives"], **{k: row[k] for k in ROUTE_METRICS if k in row}}
                    report = {"metrics": {k: v for k, v in values.items() if type(v) in (int, float)}, "feasible": row["is_feasible"]}
                if not workspace or not row.get("id"):
                    continue
                scope = (scene, mode, workspace, row["id"])
                settings = conditions(mode, form, row.get("excluded_favorite_line_id"), row.get("points"))
                key = evaluation_key(*scope, version["frame_id"], version["scene_revision"], settings, geometry)
                encoded = json.dumps(report, allow_nan=False)
                db.execute("INSERT OR REPLACE INTO adjustment_evaluations VALUES (?,?)", (key, encoded))
                pending = db.execute("SELECT id,before_key,after_key,document FROM adjustment_rounds WHERE before_key=? OR after_key=?",
                                     (key, key)).fetchall()
                for rid, before, after, raw in pending:
                    document = json.loads(raw)
                    for name, pending_key in (("before", before), ("after", after)):
                        if pending_key == key:
                            document[name]["evaluation"] = report
                    db.execute("UPDATE adjustment_rounds SET before_key=?,after_key=?,document=? WHERE id=?",
                               (None if before == key else before, None if after == key else after, json.dumps(document), rid))

    def job_result(self, plugin_id, config, data):
        if plugin_id == "site.reevaluate_poses":
            self.observe("site", config, data["data_version"], data["items"])
        elif plugin_id == "routing.reevaluate_routes":
            self.observe("routing", {**config, **data["evaluation"]}, data["data_version"], data["routes"])


SITE_METRICS = {"dem_soft", "road_distance", "demand_distance", "road_haul_m", "offroad_haul_m", "haul_rise_m", "obstacle_hard_count"}
ROUTE_METRICS = ("max_turn_deg", "min_building_clearance_m", "tortuosity_k", "existing_line_crossing_count")
