import type { components } from "../generated/api.js";
import type { JobStatusName } from "../run_status.js";
import type { LngLat, SiteFrame } from "../map/site_frame.js";
import type { RoutingEdit } from "../routing/routing_edit.js";
import { routingEndpointNotice } from "../routing/routing_result.js";
import { JOB_STATUS_LABEL, submittedExperimentId } from "../run_status.js";
import type { EditOp } from "./edit_ops.js";

export type RunRouting = { kind: "run_routing"; voltage_kv?: 110 | 220 | null; start?: LngLat | null; end?: LngLat | null };
export type RoutingSearchState = components["schemas"]["RoutingSearchState"];

export function routingSearchState(edit: RoutingEdit, frame: SiteFrame | null, locked: boolean, blocked: string | null): RoutingSearchState {
  const point = (which: "start" | "end") => frame && edit.localPoint(which, frame)
    ? { lng: Number(edit[which].lng), lat: Number(edit[which].lat) } : null;
  return { start: point("start"), end: point("end"), endpoints_locked: locked, blocked_reason: blocked };
}

/** Validate against the live form without changing it. Keep its original precision and all other fields. */
export function proposedRoutingEdit(ops: readonly EditOp[], edit: RoutingEdit, state: RoutingSearchState, frame: SiteFrame | null): RoutingEdit {
  const op = ops[0];
  if (ops.length !== 1 || op?.kind !== "run_routing") throw new Error("选线模式仅支持单独提交一次选线。");
  if (state.blocked_reason) throw new Error(state.blocked_reason);
  if (!frame) throw new Error("选线场景尚未准备完成。");
  let next = edit;
  for (const which of ["start", "end"] as const) {
    const point = op[which];
    if (!point || (point.lng === state[which]?.lng && point.lat === state[which]?.lat)) continue;
    if (state.endpoints_locked) throw new Error("当前线路已绑定起终点，请先清空线路后再修改。");
    next = next.connection(which, { lng: String(point.lng), lat: String(point.lat) });
  }
  next.connectionPoints(frame);
  return next;
}

export type RoutingJobFeedback = { jobId: string; text: string; terminal: boolean };

export function routingJobFeedback(state: {
  jobId: string | null; error: string; resultRead: string;
  job: { job_id: string; status: JobStatusName; progress: number; result: Record<string, unknown> | null; error: Record<string, unknown> | null } | null;
  loadedExperimentId: string | null; resultSummary: Record<string, unknown> | null;
  candidateCount: number; portfolioError?: string;
}): RoutingJobFeedback | null {
  const { jobId, job } = state;
  if (!jobId) return null;
  const feedback = (text: string, terminal = false) => ({ jobId, text, terminal });
  if (!job || job.job_id !== jobId) return feedback(state.error || "等候选线任务状态。");
  if (job.status === "cancelled") return feedback("本次选线已取消。", true);
  if (job.status === "failed") return feedback(`本次选线失败。${job.error?.message ?? state.error}`, true);
  if (job.status !== "succeeded") return feedback(`选线${JOB_STATUS_LABEL[job.status]} · ${Math.round(job.progress * 100)}%`);
  if (state.resultRead === "failed") return feedback(`计算已结束，读取选线结果失败。${state.error}`, true);
  const resultId = submittedExperimentId(job.result);
  if (!resultId || state.resultRead !== "ready" || state.loadedExperimentId !== resultId) return feedback("计算已结束，正在读取本次选线结果。");
  const unreachable = routingEndpointNotice(state.resultSummary);
  if (unreachable) return feedback(unreachable, true);
  if (state.portfolioError) return feedback(`选线计算已结束，筛选方案生成失败。${state.portfolioError}`, true);
  if (state.candidateCount) return feedback(`选线完成，地图已加载 ${state.candidateCount} 条候选线路，可在「方案展示」中查看。`, true);
  return feedback(state.resultSummary?.n_feasible === 0 ? "选线计算已完成，本次搜索没有找到可行线路。"
    : "选线计算已完成，本次没有可展示的筛选线路。", true);
}
