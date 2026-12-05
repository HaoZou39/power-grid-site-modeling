/** Browser-only recovery for one routing scene. Job ids die with the API process; a completed result is restored only by its own experiment id. */

export const ROUTING_JOB_INTERRUPTED = "选线任务已中断（服务可能已重启）。已加载的线路仍保留；未完成的这次运行需要重新开始。";

export function routingJobKey(sceneId: string): string {
  return `routing-job:${sceneId}`;
}

export function routingExperimentKey(sceneId: string): string {
  return `routing-experiment:${sceneId}`;
}

const ROUTING_WORKSPACE_SCENE = "routing-workspace-scene";

export function rememberRoutingWorkspace(storage: Pick<Storage, "setItem" | "removeItem">, sceneId: string | null): void {
  if (sceneId) storage.setItem(ROUTING_WORKSPACE_SCENE, sceneId);
  else storage.removeItem(ROUTING_WORKSPACE_SCENE);
}

export function routingWorkspaceToResume(storage: Pick<Storage, "getItem">): string | null {
  const sceneId = storage.getItem(ROUTING_WORKSPACE_SCENE);
  if (!sceneId) return null;
  return storage.getItem(routingJobKey(sceneId)) || storage.getItem(routingExperimentKey(sceneId)) ? sceneId : null;
}

export function rememberRoutingJob(storage: Pick<Storage, "setItem" | "removeItem">, sceneId: string, jobId: string): void {
  storage.setItem(routingJobKey(sceneId), jobId);
  storage.removeItem(routingExperimentKey(sceneId));
}

export function rememberCompletedRouting(storage: Pick<Storage, "setItem" | "removeItem">, sceneId: string, experimentId: string): void {
  storage.setItem(routingExperimentKey(sceneId), experimentId);
  storage.removeItem(routingJobKey(sceneId));
}

export function clearRoutingRecovery(storage: Pick<Storage, "removeItem">, sceneId: string): void {
  storage.removeItem(routingJobKey(sceneId));
  storage.removeItem(routingExperimentKey(sceneId));
}

/** A job this page has already seen queued, running, or cancelling is a live interruption. An id only read back from storage is historical and stays silent. */
export function missingRoutingJob(observedLive: boolean): { message: string | null } {
  return { message: observedLive ? ROUTING_JOB_INTERRUPTED : null };
}

export function routingExperimentMatches(
  record: { id: string; summary: { problem_type?: unknown; scene_name?: unknown } },
  sceneId: string,
  experimentId: string,
): boolean {
  return record.id === experimentId
    && record.summary.problem_type === "routing"
    && record.summary.scene_name === sceneId;
}
