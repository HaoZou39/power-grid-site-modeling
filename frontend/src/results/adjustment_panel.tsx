import { useEffect, useState } from "react";
import { ApiRequestError, adjustmentHistory, previewAdjustment, saveAdjustment } from "../api";
import { adjustmentId, geometryEqual, type AdjustmentBook, type AdjustmentIdentity, type AdjustmentSide,
  type AdjustmentRecord, type AdjustmentRound, type Change } from "./adjustment_round";

function detail(change: Change) {
  const distance = `${change.distance_m?.toFixed(2)} m`;
  switch (change.kind) {
    case "move_site": return `站址平移 ${distance}`;
    case "rotate_site": return `建筑${change.direction ?? ""}旋转 ${Math.abs(change.rotation_deg ?? 0).toFixed(2)}°`;
    case "move_tower": return `原 ${change.before_number} 号塔 → 现 ${change.after_number} 号塔，移动 ${distance}`;
    case "add_tower": return `新增 ${change.after_number} 号塔`;
    default: return `删除原 ${change.before_number} 号塔`;
  }
}

const metricLabels: Record<string, string> = { dem_soft: "地形平整度", road_distance: "道路距离（m）", offroad_haul_m: "进站长度（m）",
  road_haul_m: "沿路运输（m）", haul_rise_m: "累计高差（m）", obstacle_hard_count: "禁建覆盖格数", demand_distance: "需求距离（m）",
  tower_count: "塔数", tower_investment_wan: "杆塔造价估算（万元）", length_3d_m: "线路长度（m）", max_turn_deg: "最大转角（°）",
  bend_sum_rad: "累计转角（rad）", min_building_clearance_m: "最小建筑净距（m）", building_clearance_deficit_m: "建筑退距缺口（m）",
  tortuosity_k: "曲折系数", existing_line_crossing_count: "跨线次数", crossing_3d_m: "跨越长度（m）" };

function EvaluationChange({ record }: { record: AdjustmentRecord }) {
  const { before, after, metric_changes } = record;
  const status = (side: AdjustmentSide) => side.evaluation ? side.evaluation.feasible ? "可行" : "不可行" : "待评价";
  return <details><summary>评价 · {status(before)} → {status(after)}</summary>
    {Array.from(new Set([...Object.keys(before.evaluation?.metrics ?? {}), ...Object.keys(after.evaluation?.metrics ?? {})])).map(key =>
      <div key={key}>{metricLabels[key] ?? key}　{before.evaluation?.metrics[key]?.toFixed(2) ?? "—"} → {after.evaluation?.metrics[key]?.toFixed(2) ?? "—"}</div>)}
    {!metric_changes && before.evaluation && after.evaluation && <p>两次评价条件不同。</p>}
  </details>;
}

export function AdjustmentPanel({ identity, current, book, disabled = false, frozen = [] }: {
  identity: AdjustmentIdentity; current: AdjustmentSide | null; book: AdjustmentBook; disabled?: boolean; frozen?: AdjustmentRecord[];
}) {
  const key = JSON.stringify([identity.workspace_id, identity.candidate_id]);
  const draft = book.drafts.get(key);
  const [round, setRound] = useState<AdjustmentRound | null>(null);
  const [reason, setReason] = useState(draft?.reason ?? "");
  const [preview, setPreview] = useState<Change[] | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [records, setRecords] = useState<AdjustmentRecord[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const currentStatus = !!current?.evaluation;
  useEffect(() => {
    if (!historyOpen) return;
    let live = true;
    adjustmentHistory(identity).then(rows => {
      if (live) setRecords(rows);
    }).catch(e => { if (live) setError(String(e.message)); });
    return () => { live = false; };
  }, [key, historyOpen, revision, currentStatus]);
  useEffect(() => {
    if (!round) return;
    let live = true;
    previewAdjustment(round).then(rows => { if (live) setPreview(rows); }).catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [round]);
  const changed = !!draft && !!current && !geometryEqual(draft.before, current);
  function open() {
    if (!draft || !current) return;
    setError(""); setPreview(null); setReason(draft.submission?.reason ?? draft.reason);
    setRound(draft.submission ?? { ...identity, before: draft.before, after: current });
  }
  async function save() {
    if (!round || !draft || draft.saving || !reason.trim()) return;
    draft.submission ??= { ...round, reason, id: adjustmentId() };
    draft.saving = true; setBusy(true); setError("");
    try {
      const row = await saveAdjustment(draft.submission);
      book.drafts.set(key, { before: row.after, reason: "" });
      setRound(null); setReason(""); setHistoryOpen(true); setRevision(v => v + 1);
    } catch (e) {
      if (e instanceof ApiRequestError && e.status >= 400 && e.status < 500) draft.submission = undefined;
      setError(e instanceof Error ? e.message : String(e));
    }
    finally { draft.saving = false; setBusy(false); }
  }
  const history = new Map([...frozen, ...(records ?? [])].map(row => [row.id, row]));
  return <section className="adjustment-history" aria-label="方案调整记录">
    <div className="hud-actions">
      <button type="button" disabled={disabled || (!changed && !draft?.submission) || busy} onClick={open}>记录调整理由</button>
      <button type="button" aria-expanded={historyOpen} onClick={() => { setHistoryOpen(!historyOpen); setError(""); }}>调整历史</button>
    </div>
    {round && <div>
      <strong>本轮变动</strong>{preview?.map((change, i) => <div key={i}>{detail(change)}</div>)}
      <label>调整理由<textarea rows={3} value={reason} disabled={busy || !!draft?.submission}
        onChange={e => { setReason(e.target.value); if (draft) draft.reason = e.target.value; }} /></label>
      <div className="hud-actions"><button type="button" disabled={busy || !preview?.length || !reason.trim()
        || !draft?.submission && (!current || !geometryEqual(round.after, current))}
        onClick={() => void save()}>{busy ? "保存中…" : draft?.submission ? "重试保存" : "保存调整记录"}</button>
        <button type="button" disabled={busy} onClick={() => setRound(null)}>关闭</button></div>
      {current && !geometryEqual(round.after, current) && !draft?.submission && <p>方案已变化，请再次点击「记录调整理由」核对。</p>}
    </div>}
    {error && <p role="alert">{error}</p>}
    {historyOpen && <div>{!history.size && <p>{records === null && !error ? "正在读取调整记录…" : "暂无调整记录。"}</p>}
      {[...history.values()].sort((a, b) => b.created_at.localeCompare(a.created_at)).map(row => <article key={row.id}>
        <small>{new Date(row.created_at).toLocaleString()} · {row.id}</small>
        <p>{row.reason}</p>
        {row.changes.map((change, i) => <div key={i}>{detail(change)}</div>)}<EvaluationChange record={row} />
      </article>)}</div>}
  </section>;
}
