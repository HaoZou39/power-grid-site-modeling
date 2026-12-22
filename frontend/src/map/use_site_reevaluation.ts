import {useEffect, useRef, useState} from "react";
import {ApiRequestError, getJob, getScenes, type JobRecord, type SceneRecord} from "../api";
import {JobFollowUp} from "./decision_run";
import {evaluationKey, evaluationRequestKey} from "./pose_evaluation";
import {matchesReviewWorkspace, mergeReevaluation, prepareSiteReview, readReevaluation, type PendingReevaluation, type ReviewWorkspace} from "./reevaluation_recovery";
import {requireSolutionContext} from "./solution_context";

const storageKey = "site-pending-reevaluation";
const archivePrefix = "site-pending-reevaluation-archive:";
type OpenResult = {sceneId: string; experimentId: string};

function compatibleReview(raw: string | null) {
  if (!raw) return null;
  try { return readReevaluation(raw); }
  catch { return null; }
}

function archiveReview(raw: string, jobId = "unreadable") {
  const base = archivePrefix + jobId;
  let key = base;
  for (let index = 1; localStorage.getItem(key) !== null; index++) key = base + ":" + index;
  localStorage.setItem(key, raw);
}

type Options = {
  job: JobRecord | null;
  layersReady: boolean;
  routingAtStartup: boolean;
  openResult: OpenResult | null;
  workspace: () => ReviewWorkspace;
  navigation: () => number;
  submitJob: (request: NonNullable<ReturnType<typeof prepareSiteReview>>["request"]) => Promise<JobRecord>;
  trackJob: (job: JobRecord) => void;
  canRestore: (jobId: string) => boolean;
  restore: (owner: SceneRecord, saved: PendingReevaluation, job: JobRecord, scenes: SceneRecord[]) => void;
  apply: (result: ReturnType<typeof mergeReevaluation>) => void;
  failures: Map<string, string>;
  onStartupError: (navigation: number) => void;
  notice: (text: string) => void;
};

export function useSiteReevaluation(options: Options) {
  const [hasSaved] = useState(() => Boolean(localStorage.getItem(storageKey)));
  const recoveryBlocking = useRef(hasSaved && !options.routingAtStartup);
  const [error, setError] = useState("");
  const pending = useRef<PendingReevaluation | null>(null);
  const rejectedJob = useRef<string | null>(null);
  const continuation = useRef<{sceneId: string; ids: readonly string[]; navigation: number; retryCancelled: boolean} | null>(null);

  function retain(message = "") {
    pending.current = null;
    continuation.current = null;
    recoveryBlocking.current = false;
    setError(message);
  }

  function discard(jobId: string) {
    // Another tab can move our record into the archive and start a different job.
    for (let i = localStorage.length - 1; i >= 0; i--) {
      const key = localStorage.key(i);
      if (key && (key === storageKey || key.startsWith(archivePrefix + jobId))
        && compatibleReview(localStorage.getItem(key))?.jobId === jobId) localStorage.removeItem(key);
    }
    pending.current = null;
    recoveryBlocking.current = false;
    setError("");
  }

  function belongsToWorkspace(saved: PendingReevaluation, workspace: ReviewWorkspace) {
    if (saved.sceneId !== workspace.sceneId || saved.experimentId !== workspace.experimentId) return false;
    // Scene data and shared regions stay live when a pose snapshot is restored.
    const form = workspace.edit.searchConfig();
    if (saved.inputs.scene_revision !== workspace.dataVersion.scene_revision
      || JSON.stringify(saved.inputs.exclusion_zones) !== JSON.stringify(form.exclusion_zones)
      || JSON.stringify(saved.inputs.feasible_zones) !== JSON.stringify(form.feasible_zones)) return false;
    if (saved.experimentId) return true;
    const ids = new Set([...workspace.pool, ...workspace.edit.poses].map(pose => pose.id));
    return saved.poses.some(pose => ids.has(pose.id));
  }

  async function submit(sceneId: string, requested: readonly string[]): Promise<"ok" | "failed" | "empty"> {
    setError("");
    try {
      return await resumeOrSubmit(sceneId, requested);
    } catch (reason) {
      setError(reason instanceof TypeError ? "无法连接重评服务，请检查连接后重试。"
        : reason instanceof Error ? reason.message : "无法提交方案重评，请稍后重试。");
      throw reason;
    }
  }

  function findSavedReview() {
    let raw = localStorage.getItem(storageKey);
    const saved = compatibleReview(raw);
    if (raw !== null && (!saved || !belongsToWorkspace(saved, options.workspace()))) {
      // Only an explicit submission archives an incompatible startup record.
      try { archiveReview(raw, saved?.jobId); }
      catch { throw new Error("无法归档旧重评记录，原记录已保留。请检查浏览器存储空间后重试。"); }
      localStorage.removeItem(storageKey);
      raw = null;
    }
    if (!raw) {
      for (let index = 0; index < localStorage.length; index += 1) {
        const key = localStorage.key(index);
        if (!key?.startsWith(archivePrefix)) continue;
        const candidate = localStorage.getItem(key);
        if (!candidate) continue;
        const saved = compatibleReview(candidate);
        if (!saved || !belongsToWorkspace(saved, options.workspace())) continue;
        localStorage.setItem(storageKey, candidate);
        localStorage.removeItem(key);
        raw = candidate;
        break;
      }
    }
    return raw;
  }

  async function resumeOrSubmit(sceneId: string, requested: readonly string[]): Promise<"ok" | "failed" | "empty"> {
    const raw = findSavedReview();
    if (!raw) return submitFresh(sceneId, requested);
    const saved = readReevaluation(raw);
    if (saved.jobId === rejectedJob.current) return submitFresh(sceneId, requested);
    const before = options.workspace();
    const restorePose = !matchesReviewWorkspace(saved, before);
    const owner = options.navigation();
    let oldJob: JobRecord | null;
    try {
      oldJob = await getJob(saved.jobId);
    } catch (reason) {
      if (!(reason instanceof ApiRequestError && reason.status === 404)) throw reason;
      oldJob = null;
    }
    const live = options.workspace();
    if (owner !== options.navigation() || localStorage.getItem(storageKey) !== raw || !belongsToWorkspace(saved, live)
      || (!restorePose && !matchesReviewWorkspace(saved, live))) {
      throw new Error("工作区已变化，保留的重评记录未应用。");
    }
    if (oldJob && (restorePose || JobFollowUp.isActive(oldJob.status) || oldJob.status === "succeeded")) {
      if (restorePose) {
        const restored = await recover(owner, () => false, null, oldJob);
        if (!restored) throw new Error("无法恢复上次重评工作区，记录已保留。");
      } else {
        pending.current = {...saved, generation: live.generation};
        options.trackJob(oldJob);
      }
      continuation.current = {sceneId, ids: requested, navigation: options.navigation(), retryCancelled: oldJob.status === "cancelled"};
      return "ok";
    }
    return submitFresh(sceneId, requested);
  }

  async function submitFresh(sceneId: string, requested: readonly string[]): Promise<"ok" | "failed" | "empty"> {
    const current = options.workspace();
    if (current.edit.elevationProblem()) return "failed";
    const review = prepareSiteReview(current, sceneId, requested);
    if (!review) return "empty";
    const owner = options.navigation();
    const previous = localStorage.getItem(storageKey);
    const job = await options.submitJob(review.request);
    const record = {...review.pending, jobId: job.job_id};
    const count = review.request.config.poses.length;
    const changed = owner !== options.navigation();
    if (!changed) pending.current = record;
    try {
      if (localStorage.getItem(storageKey) === previous) localStorage.setItem(storageKey, JSON.stringify(record));
      else archiveReview(JSON.stringify(record), record.jobId);
    } catch (reason) {
      if (!(reason instanceof DOMException && reason.name === "QuotaExceededError")) throw reason;
      options.notice(`已提交 ${count} 个方案重评。浏览器存储空间不足，请保留此页面查看结果。`);
      return "ok";
    }
    if (changed) retain("工作区已变化，重评记录已保留。");
    else options.notice(`已提交 ${count} 个方案重评，可查看进度或取消。`);
    return "ok";
  }

  async function recover(navigation: number, cancelled: () => boolean, open?: OpenResult | null, knownJob?: JobRecord) {
    const raw = localStorage.getItem(storageKey);
    if (!raw) throw new Error("重评记录已清除，未恢复旧工作区。");
    const saved = readReevaluation(raw);
    if (open && saved.experimentId !== undefined && (saved.sceneId !== open.sceneId || saved.experimentId !== open.experimentId)) {
      retain();
      return;
    }
    const [scenes, job] = await Promise.all([getScenes(), knownJob ?? getJob(saved.jobId)]);
    if (cancelled()) return;
    if (localStorage.getItem(storageKey) !== raw) throw new Error("重评记录已变化，未恢复旧工作区。");
    if (options.navigation() !== navigation) {
      retain("工作区已变化，重评记录已保留。");
      return;
    }
    if (!options.canRestore(saved.jobId)) throw new Error("请先完成当前任务，再恢复重评工作区。");
    const owner = scenes.find(scene => scene.id === saved.sceneId);
    if (!owner?.frame) throw new Error("重评所属场景不存在或缺少坐标信息，任务记录已保留。");
    requireSolutionContext(saved.context, owner.id, owner.frame);
    options.restore(owner, saved, job, scenes);
    pending.current = {...saved, recovered: true, generation: options.workspace().generation};
    recoveryBlocking.current = false;
    setError("");
    return true;
  }

  useEffect(() => {
    if (!recoveryBlocking.current) return;
    let disposed = false;
    let timer = 0;
    const navigation = options.navigation();
    async function start() {
      try { await recover(navigation, () => disposed, options.openResult); }
      catch (reason) {
        if (disposed) return;
        const transient = reason instanceof TypeError || (reason instanceof ApiRequestError && reason.status >= 500);
        if (transient && navigation === options.navigation()) timer = window.setTimeout(start, 1000);
        else {
          retain(reason instanceof Error ? reason.message : String(reason));
          options.onStartupError(navigation);
        }
      }
    }
    void start();
    return () => { disposed = true; window.clearTimeout(timer); };
  }, []);

  const {job, layersReady} = options;
  useEffect(() => {
    const saved = pending.current;
    if (!saved || !job || job.job_id !== saved.jobId || JobFollowUp.isActive(job.status)) return;
    const live = options.workspace();
    if (saved.sceneId !== live.sceneId || saved.generation !== live.generation || saved.experimentId !== undefined && saved.experimentId !== live.experimentId) {
      retain("工作区已变化，重评记录已保留。");
      return;
    }
    if (!layersReady && (job.status === "succeeded" || continuation.current)) return;
    const requested = new Set(saved.requestedIds ?? saved.poses.map(pose => pose.id));
    const next = continuation.current;
    continuation.current = null;
    const keys = saved.poses.filter(pose => requested.has(pose.id)).map(pose =>
      evaluationRequestKey(saved.experimentId, pose.id, evaluationKey(saved.sceneId, saved.inputs, pose)));
    if (job.status !== "succeeded") {
      if (job.status === "failed") {
        const message = typeof job.error?.message === "string" ? job.error.message : "重评失败，请重试。";
        for (const key of keys) options.failures.set(key, message);
      }
      retain();
      options.notice(job.status === "cancelled" ? "已取消重评。" : "重评失败，可在方案详情中重试。");
      if (job.status === "cancelled" && !next?.retryCancelled) return;
    } else {
      try {
        options.apply(mergeReevaluation(saved, job.result?.data, live.edit, live.pool, live, live.generation));
      } catch (reason) {
        // Preserve the snapshot until a new submission succeeds, but don't replay this result.
        rejectedJob.current = saved.jobId;
        retain(reason instanceof Error ? reason.message : "无法应用上次重评结果。");
        return;
      }
      for (const key of keys) options.failures.delete(key);
      discard(saved.jobId);
      options.notice(saved.experimentId ? "重评完成，已保存到实验记录。" : "方案重评完成。");
    }
    if (next && next.navigation === options.navigation()) {
      if (!matchesReviewWorkspace(saved, live)) {
        setError("当前方案或约束已变化，请按当前条件重新评价。");
        return;
      }
      const remaining = job.status === "succeeded" ? next.ids.filter(id => !requested.has(id)) : next.ids;
      if (!remaining.length) return;
      void submitFresh(next.sceneId, remaining).catch(reason =>
        setError(reason instanceof Error ? reason.message : "无法继续重评，请重试。"));
    }
  }, [job, layersReady]);

  return {submit, recoveryBlocking, error, stopContinuation: () => { continuation.current = null; }};
}
