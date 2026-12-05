import { manualChoice, measuredChoice, type ParetoChoice, type PoseObjectives } from "./decision_run.js";
import { evaluationKey, type EvaluationInputs } from "./pose_evaluation.js";
import type { SearchConfig } from "./site_edit.js";

export type RecordedSitePose = { id: string; x: number; y: number; theta: number; manual?: boolean;
  pareto_layer?: 1 | 2 | 3; derived_from?: string };

export type SiteEditedResult = {
  format: 1;
  scene_name: string;
  frame_id: string;
  form: SearchConfig;
  records: Record<string, { pose: RecordedSitePose; metrics: PoseObjectives; form: SearchConfig; data_version: EvaluationInputs }>;
};

export function recordedSitePose(pose: ParetoChoice): RecordedSitePose {
  return { id: pose.id, x: pose.x, y: pose.y, theta: pose.theta, manual: pose.manual,
    pareto_layer: pose.paretoLayer, derived_from: pose.derivedFrom };
}

export function mergeSiteEdits(
  choices: readonly ParetoChoice[], saved: SiteEditedResult, sceneId: string, frameId?: string | null,
  currentVersion: EvaluationInputs = {},
): ParetoChoice[] {
  if (saved.format !== 1 || saved.scene_name !== sceneId || (frameId && saved.frame_id !== frameId)) {
    throw new Error("已保存的选址评价与当前坐标网格不一致。");
  }
  const byId = new Map(choices.map(choice => [choice.id, choice]));
  for (const [id, row] of Object.entries(saved.records)) {
    const { x, y, theta } = row.pose;
    const original = byId.get(id) ?? {
      ...manualChoice(id, { x, y }, theta),
      manual: row.pose.manual ? true : undefined,
      paretoLayer: row.pose.pareto_layer,
      derivedFrom: row.pose.derived_from,
    };
    const pose = { ...original, x, y, theta };
    // Scene revision is persisted by the evaluator. Layer metadata fills the optional UI cache fields.
    const key = evaluationKey(sceneId, { ...row.form, ...currentVersion, ...row.data_version }, pose);
    byId.set(id, measuredChoice(pose, row.metrics, key));
  }
  return [...byId.values()];
}
