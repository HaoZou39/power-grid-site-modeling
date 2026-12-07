import { manualChoice, measuredChoice, type ParetoChoice, type PoseObjectives } from "./decision_run.js";
import { canonicalFrameId, type SceneFrameInfo } from "./site_frame.js";
import { archivedEvaluationInputs, evaluationKey, type EvaluationInputs } from "./pose_evaluation.js";
import type { SearchConfig } from "./site_edit.js";

export type RecordedSitePose = { adjustment_workspace?: string; id: string; x: number; y: number; theta: number; manual?: boolean;
  pareto_layer?: 1 | 2 | 3; derived_from?: string; original?: ParetoChoice["original"] | null };

export type SiteEditedResult = {
  format: 1;
  scene_name: string;
  frame_id: string;
  form: SearchConfig;
  records: Record<string, { pose: RecordedSitePose; metrics: PoseObjectives; original_metrics?: PoseObjectives;
    form: SearchConfig; data_version: EvaluationInputs }>;
};

export function recordedSitePose(pose: ParetoChoice): RecordedSitePose {
  return { ...(pose.adjustment_workspace ? { adjustment_workspace: pose.adjustment_workspace } : {}), id: pose.id, x: pose.x, y: pose.y, theta: pose.theta, manual: pose.manual,
    pareto_layer: pose.paretoLayer, derived_from: pose.derivedFrom,
    original: pose.manual || pose.derivedFrom ? pose.original : undefined };
}

export function mergeSiteEdits(
  choices: readonly ParetoChoice[], saved: SiteEditedResult, sceneId: string, frameId?: string | null,
  currentVersion: EvaluationInputs = {}, frame?: SceneFrameInfo | null,
): ParetoChoice[] {
  if (saved.format !== 1 || saved.scene_name !== sceneId || (frameId && canonicalFrameId(saved.frame_id, frame) !== canonicalFrameId(frameId, frame))) {
    throw new Error("已保存的选址评价与当前坐标网格不一致。");
  }
  const byId = new Map(choices.map(choice => [choice.id, choice]));
  for (const [id, row] of Object.entries(saved.records)) {
    const { x, y, theta } = row.pose;
    let source = byId.get(id);
    if (!source) {
      const origin = row.pose.original ?? row.pose;
      source = manualChoice(id, { x: origin.x, y: origin.y }, origin.theta);
      if (row.original_metrics) source = measuredChoice(source, row.original_metrics);
      source = { ...source, manual: row.pose.manual ? true : undefined,
        paretoLayer: row.pose.pareto_layer, derivedFrom: row.pose.derived_from };
    }
    const pose = { ...source, x, y, theta, adjustment_workspace: row.pose.adjustment_workspace ?? source.adjustment_workspace };
    // Scene revision is persisted by the evaluator. Layer metadata fills the optional UI cache fields.
    const key = evaluationKey(sceneId, { ...row.form, ...currentVersion, ...archivedEvaluationInputs(row.data_version, frame) }, pose);
    byId.set(id, measuredChoice(pose, row.metrics, key));
  }
  return [...byId.values()];
}
