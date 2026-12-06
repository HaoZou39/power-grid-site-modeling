import {useEffect, useRef, useState} from "react";
import {ApiRequestError, getJob, getScenes, type JobRecord, type SceneRecord} from "../api";
import {JobFollowUp} from "./decision_run";
import {evaluationKey, evaluationRequestKey} from "./pose_evaluation";
import {mergeReevaluation, prepareSiteReview, readReevaluation, type PendingReevaluation, type ReviewWorkspace} from "./reevaluation_recovery";
import {requireSolutionContext} from "./solution_context";

const storageKey = "site-pending-reevaluation";
type OpenResult = {sceneId: string; experimentId: string};

type Options = {
  job: JobRecord | null;
  layersReady: boolean;
  routingAtStartup: boolean;
  openResult: OpenResult | null;
  workspace: () => ReviewWorkspace;
  navigation: () => number;
  submitJob: (request: NonNullable<ReturnType<typeof prepareSiteReview>>["request"]) => Promise<JobRecord>;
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
  const [available, setAvailable] = useState(hasSaved && options.routingAtStartup);
  const [error, setError] = useState("");
  const [jobId, setJobId] = useState("");
  const pending = useRef<PendingReevaluation | null>(null);

  function retain(message = "") {
    pending.current = null;
    recoveryBlocking.current = false;
    setAvailable(true);
    setError(message);
  }

  function discard() {
    localStorage.removeItem(storageKey);
    pending.current = null;
    recoveryBlocking.current = false;
    setAvailable(false);
    setError("");
  }

  async function submit(sceneId: string, requested: readonly string[]): Promise<"ok" | "failed" | "empty"> {
    const current = options.workspace();
    if (current.edit.elevationProblem()) return "failed";
    const review = prepareSiteReview(current, sceneId, requested);
    if (!review) return "empty";
    const owner = options.navigation();
    const job = await options.submitJob(review.request);
    const record = {...review.pending, jobId: job.job_id};
    setJobId(job.job_id);
    const count = review.request.config.poses.length;
    const changed = owner !== options.navigation();
    if (!changed) pending.current = record;
    try {
      localStorage.setItem(storageKey, JSON.stringify(record));
    } catch (reason) {
      if (!(reason instanceof DOMException && reason.name === "QuotaExceededError")) throw reason;
      localStorage.removeItem(storageKey);
      options.notice(`已提交 ${count} 个方案重评。浏览器存储空间不足，请保留此页面查看结果。`);
      return "ok";
    }
    if (changed) retain("工作区已变化，重评记录已保留，可显式恢复。");
    else options.notice(`已提交 ${count} 个方案重评，可查看进度或取消。`);
    return "ok";
  }

  async function recover(navigation: number, cancelled: () => boolean, open?: OpenResult | null) {
    const raw = localStorage.getItem(storageKey);
    if (!raw) return;
    const parsed = JSON.parse(raw);
    setJobId(typeof parsed.jobId === "string" ? parsed.jobId : "");
    const saved = readReevaluation(raw);
    if (open && saved.experimentId !== undefined && (saved.sceneId !== open.sceneId || saved.experimentId !== open.experimentId)) {
      retain();
      return;
    }
    const [scenes, job] = await Promise.all([getScenes(), getJob(saved.jobId)]);
    if (cancelled() || localStorage.getItem(storageKey) !== raw) return;
    if (options.navigation() !== navigation) {
      retain("工作区已变化，重评记录已保留，可显式恢复。");
      return;
    }
    if (!options.canRestore(saved.jobId)) throw new Error("请先完成当前任务，再恢复重评工作区。");
    const owner = scenes.find(scene => scene.id === saved.sceneId);
    if (!owner?.frame) throw new Error("重评所属场景不存在或缺少坐标信息，任务记录已保留。");
    requireSolutionContext(saved.context, owner.id, owner.frame);
    options.restore(owner, saved, job, scenes);
    pending.current = {...saved, recovered: true, generation: options.workspace().generation};
    recoveryBlocking.current = false;
    setAvailable(false);
    setError("");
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
      retain("工作区已变化，重评记录已保留，可显式恢复。");
      return;
    }
    if (job.status === "succeeded" && !layersReady) return;
    const requested = new Set(saved.requestedIds);
    const keys = saved.poses.filter(pose => requested.has(pose.id)).map(pose =>
      evaluationRequestKey(saved.experimentId, pose.id, evaluationKey(saved.sceneId, saved.inputs, pose)));
    if (job.status !== "succeeded") {
      if (job.status === "failed") {
        const message = typeof job.error?.message === "string" ? job.error.message : "重评失败，请重试。";
        for (const key of keys) options.failures.set(key, message);
      }
      discard();
      options.notice(job.status === "cancelled" ? "已取消重评。" : "重评失败，可在方案详情中重试。");
      return;
    }
    try {
      options.apply(mergeReevaluation(saved, job.result?.data, live.edit, live.pool, live, live.generation));
    } catch (reason) {
      retain(reason instanceof Error ? reason.message : String(reason));
      return;
    }
    for (const key of keys) options.failures.delete(key);
    discard();
    options.notice(saved.experimentId ? "重评完成，已保存到实验记录。" : "方案重评完成。");
  }, [job, layersReady]);

  async function resume() {
    try { await recover(options.navigation(), () => false); }
    catch (reason) { retain(reason instanceof Error ? reason.message : String(reason)); }
  }
  return {submit, resume, discard, recoveryBlocking, available, error, jobId};
}
