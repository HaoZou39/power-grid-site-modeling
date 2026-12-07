import { failurePresentation, submittedExperimentId } from "../run_status.js";
import { NOT_PROVIDED, adaptSolutions, selectResultArtifacts } from "../solution_record.js";
import type { ResultArtifact, SolutionRecord } from "../solution_record.js";
import type { SiteEdit } from "./site_edit.js";
import { clampFootprintCenter, footprintInsideSite, localToLngLat, siteFrame } from "./site_frame.js";
import type { LocalPoint } from "./site_frame.js";
import { solutionLayers } from "./solution_diversity.js";
import type { ParetoLayer } from "./solution_diversity.js";
import { siteExperimentName } from "../experiment_name.js";
import { contextFromMetadata, requireSolutionContext } from "./solution_context.js";
import type { SceneFrameInfo } from "./site_frame.js";
import type { SiteEditedResult } from "./site_edited_result.js";

export type SitePose = { x: number; y: number; theta: number };

export type SiteResultSummary = {
  nSolutions: number;
  nFeasible: number;
  nPareto: number;
  noFeasibleSolution: boolean;
};

export type SiteRunKind =
  | "success_with_solutions"
  | "completed_no_feasible"
  | "completed_no_pareto"
  | "stats_unavailable"
  | "result_load_failed"
  | "job_failed"
  | "cancelled"
  | "refine_no_feasible";

export class SiteResultLoadError extends Error {
  readonly reason: "empty" | "missing";

  constructor(message: string, reason: "empty" | "missing") {
    super(message);
    this.name = "SiteResultLoadError";
    this.reason = reason;
  }
}

function countField(value: unknown): number | null {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 0) return null;
  return value;
}

/** Counts already stored in run_summary.json. Incomplete or contradictory rows are not a verdict. */
export function siteSummaryFromFields(row: Record<string, unknown> | null | undefined): SiteResultSummary | null {
  if (!row) return null;
  const nSolutions = countField(row.n_solutions);
  const nFeasible = countField(row.n_feasible);
  const nPareto = countField(row.n_pareto);
  if (nSolutions === null || nFeasible === null || nPareto === null) return null;
  if (nFeasible > nSolutions || nPareto > nSolutions) return null;
  if (typeof row.no_feasible_solution !== "boolean" || row.no_feasible_solution !== (nFeasible === 0)) return null;
  return { nSolutions, nFeasible, nPareto, noFeasibleSolution: row.no_feasible_solution };
}

/** Job result counts copied from run_summary.json. Incomplete or contradictory rows are not a verdict. */
export function readSiteResultSummary(result: Record<string, unknown> | null): SiteResultSummary | null {
  const data = result?.data;
  if (!data || typeof data !== "object" || Array.isArray(data)) return null;
  const summary = (data as Record<string, unknown>).result_summary;
  if (!summary || typeof summary !== "object" || Array.isArray(summary)) return null;
  return siteSummaryFromFields(summary as Record<string, unknown>);
}

export function classifySiteRun(summary: SiteResultSummary | null): "success_with_solutions" | "completed_no_feasible" | "completed_no_pareto" | "stats_unavailable" {
  if (!summary) return "stats_unavailable";
  if (summary.noFeasibleSolution || summary.nFeasible === 0) return "completed_no_feasible";
  if (summary.nPareto === 0) return "completed_no_pareto";
  return "success_with_solutions";
}

export type SiteOutcomeView = {
  tone: "success" | "warning" | "danger" | "muted";
  title: string;
  lines: string[];
  retry: boolean;
};

function countLine(summary: SiteResultSummary): string {
  return `候选方案 ${summary.nSolutions} · 可行方案 ${summary.nFeasible} · Pareto 方案 ${summary.nPareto}`;
}

/** Persistent sidebar copy. Counts come only from the finished task's summary. */
export function presentSiteOutcome(
  kind: SiteRunKind,
  summary: SiteResultSummary | null,
  options: { message?: string; retainedPrior?: boolean; loaded?: boolean } = {},
): SiteOutcomeView {
  const retained = options.retainedPrior
    ? "地图上仍是此前的方案，不计入本次可行方案数，也不代表满足本次约束。"
    : "";
  if (kind === "success_with_solutions" && summary) {
    return {
      tone: "success",
      title: `优化完成 · 找到 ${summary.nFeasible} 个可行站址`,
      lines: [countLine(summary)],
      retry: false,
    };
  }
  if (kind === "completed_no_feasible" && summary) {
    return {
      tone: "warning",
      title: "计算已完成 · 未找到可行站址",
      lines: [
        "本次优化正常结束，但没有方案满足全部建设约束。",
        countLine(summary),
        "请检查最高海拔限制、变电站占地尺寸、道路及水体退距、禁区和可行域等条件。",
        retained,
      ].filter(Boolean),
      retry: false,
    };
  }
  if (kind === "completed_no_pareto" && summary) {
    return {
      tone: "warning",
      title: "计算已完成 · 未生成可展示的 Pareto 方案",
      lines: [
        "本次优化找到了可行方案，但没有可展示的 Pareto 结果。",
        countLine(summary),
        retained,
      ].filter(Boolean),
      retry: false,
    };
  }
  if (
    kind === "stats_unavailable"
    || kind === "success_with_solutions"
    || kind === "completed_no_feasible"
    || kind === "completed_no_pareto"
  ) {
    return {
      tone: "muted",
      title: options.loaded ? "优化完成" : "结果统计不可用",
      lines: [
        options.loaded
          ? "结果统计不可用。"
          : "本次任务没有可用的结果统计，不能据此判断是否找到可行站址。",
        retained,
      ].filter(Boolean),
      retry: false,
    };
  }
  if (kind === "result_load_failed") {
    return {
      tone: "danger",
      title: "计算已完成，但结果加载失败。",
      lines: [options.message?.trim() || "无法读取这次结果。"],
      retry: true,
    };
  }
  if (kind === "job_failed") {
    return {
      tone: "danger",
      title: "优化失败",
      lines: [options.message?.trim() || "运行失败"],
      retry: false,
    };
  }
  if (kind === "cancelled") {
    return { tone: "muted", title: "任务已终止", lines: [], retry: false };
  }
  return {
    tone: "warning",
    title: "本次局部优化未找到新的可行站址",
    lines: ["原有方案仍保留。"],
    retry: false,
  };
}

export type ChoiceBaseline = {
  rawMetrics?: Record<string, number | null>;
  rawRecord?: Record<string, unknown>;
  demSoft: string;
  roadDistance: string;
  demandDistance: string;
  roadHaul: string;
  offroadHaul: string;
  haulRise: string;
  obstacleHardCount: string;
  feasible: string;
};

export type { FieldPolicy, MountainPolicy } from "./site_edit.js";

export type ParetoChoice = {
  adjustment_workspace?: string;
  /** Numeric source values are independent of rounded display cells. */
  rawMetrics?: Record<string, number | null>;
  rawRecord?: Record<string, unknown>;
  evaluatedFor?: string;
  reevaluated?: true;
  manual?: true;
  paretoLayer?: ParetoLayer;
  id: string;
  x: number;
  y: number;
  theta: number;
  demSoft: string;
  roadDistance: string;
  demandDistance: string;
  roadHaul: string;
  offroadHaul: string;
  haulRise: string;
  obstacleHardCount: string;
  feasible: string;
  original: SitePose;
  baseline: ChoiceBaseline;
  /** Set on schemes found by a local re-search around another scheme. */
  derivedFrom?: string;
};

/** One `solutions.csv` row from `POST /scenes/{id}/pose-objectives`. */
export type PoseObjectives = {
  dem_soft: number;
  road_distance: number;
  demand_distance: number;
  road_haul_m: number | "";
  offroad_haul_m: number;
  haul_rise_m: number;
  obstacle_hard_count: number;
  is_feasible: boolean;
};

export const UNMEASURED = "重算中";
export const STALE = "待重评";

export type DecisionJobRequest = {
  plugin_id: string;
  refine_within_scene?: boolean;
  config: {
    experiment_name: string;
    rect_w_m: number;
    rect_h_m: number;
    scene_name: string;
    field_policy: "blocked" | "allowed" | "costly";
    mountain_policy: "blocked" | "allowed";
    field_cost: number;
    exclusion_zones: { points: [number, number][] }[];
    feasible_zones: { points: [number, number][] }[];
    include_demand: boolean;
    diagonal_access: boolean;
    origin_x?: number;
    origin_y?: number;
  };
};

export type ScenePreparationRequest = {
  plugin_id: string;
  config: { scene_name: string };
};

export type ExperimentCatalog = {
  getExperiments(): Promise<{ id: string; artifacts: ResultArtifact[]; summary?: Record<string, unknown> }[]>;
  fetchArtifactText(url: string): Promise<string>;
};

type FollowedJob = {
  job_id: string;
  status: "queued" | "running" | "cancelling" | "succeeded" | "failed" | "cancelled";
  message: string;
  result: Record<string, unknown> | null;
  error: Record<string, unknown> | null;
};

/** Rectangle size submitted with one run. The drawn footprint keeps this size after the inputs change. */
export class BuildingSize {
  constructor(readonly widthM: number, readonly heightM: number) {}

  static parse(widthText: string, heightText: string): BuildingSize {
    const widthM = Number(widthText);
    const heightM = Number(heightText);
    if (!Number.isFinite(widthM) || widthM <= 0 || !Number.isFinite(heightM) || heightM <= 0) {
      throw new Error("变电站长度和宽度必须是大于 0 的米数。");
    }
    return new BuildingSize(widthM, heightM);
  }
}

/** One guided-search decision run. The compared objectives are minimized directly, without weights. */
export class GuidedDecisionRun {
  static readonly pluginId = "site.guided_search";

  constructor(private readonly catalog: ExperimentCatalog) {}

  createRequest(edit: SiteEdit, now = new Date(), sceneTitle = edit.sceneName): DecisionJobRequest {
    return {
      plugin_id: GuidedDecisionRun.pluginId,
      config: {
        experiment_name: `${siteExperimentName(sceneTitle, edit.widthM, edit.heightM)}_${stamp(now)}`,
        ...edit.searchConfig(),
      },
    };
  }

  /** The same search limited to one square around `center`. Admission intersects the window with the saved feasible areas. */
  createRefineRequest(edit: SiteEdit, center: LocalPoint, halfWidthM: number, now = new Date(), sceneTitle = edit.sceneName): DecisionJobRequest {
    return {
      plugin_id: GuidedDecisionRun.pluginId,
      refine_within_scene: true,
      config: {
        ...edit.searchConfig(),
        experiment_name: `${siteExperimentName(sceneTitle, edit.widthM, edit.heightM)}_局部优化_${stamp(now)}`,
        feasible_zones: [{ points: refineSquare(center, halfWidthM) }],
      },
    };
  }

  async experimentSummary(experimentId: string): Promise<SiteResultSummary | null> {
    const experiments = await this.catalog.getExperiments();
    return siteSummaryFromFields(experiments.find((item) => item.id === experimentId)?.summary);
  }

  async loadBoundSolutions(experimentId: string, sceneId: string, frame: SceneFrameInfo | undefined,
    includeLayers: boolean, isCurrent: () => boolean) {
    const experiments = await this.catalog.getExperiments();
    if (!isCurrent()) return null;
    const experiment = experiments.find((item) => item.id === experimentId);
    const url = experiment?.artifacts.find((item) => item.name === "data_metadata.json")?.url;
    if (!experiment || !url) throw new Error("结果缺少原始坐标元数据。");
    const metadata = await this.catalog.fetchArtifactText(url);
    if (!isCurrent()) return null;
    const context = contextFromMetadata(sceneId, JSON.parse(metadata));
    requireSolutionContext(context, sceneId, frame);
    const pool = await this.readSolutions(experiment.artifacts, includeLayers);
    const edited = await this.readEdits(experiment.artifacts);
    return isCurrent() ? { context, pool, edited } : null;
  }

  async readEdits(files: readonly ResultArtifact[]): Promise<SiteEditedResult | null> {
    const url = files.find(item => item.name === "site_poses_edited.json")?.url;
    return url ? JSON.parse(await this.catalog.fetchArtifactText(url)) as SiteEditedResult : null;
  }

  async loadPareto(experimentId: string, includeLayers = false): Promise<ParetoChoice[]> {
    const experiments = await this.catalog.getExperiments();
    const experiment = experiments.find((item) => item.id === experimentId);
    if (!experiment) {
      throw new SiteResultLoadError(`实验 ${experimentId} 已完成，但目录里还没有可读取的产物。`, "missing");
    }
    return this.readSolutions(experiment.artifacts, includeLayers);
  }

  async readSolutions(files: readonly ResultArtifact[], includeLayers: boolean): Promise<ParetoChoice[]> {
    const workspaceUrl = files.find((item) => item.name === "workspace_solutions.json")?.url;
    if (workspaceUrl) {
      const saved = JSON.parse(await this.catalog.fetchArtifactText(workspaceUrl)) as {
        format: string;
        solutions: (SitePose & PoseObjectives & { id: string; manual: boolean; pareto_layer: ParetoLayer; derived_from?: string })[];
      };
      if (saved.format !== "workspace-solutions-v1" || !saved.solutions.length) throw new Error("保存的案例格式不正确。");
      // A saved workspace includes retained infeasible/manual poses, not just a Pareto front.
      return saved.solutions.map((row): ParetoChoice => {
        const measured = measuredChoice(manualChoice(row.id, row, row.theta), row);
        return { ...measured, manual: row.manual ? true : undefined, paretoLayer: row.pareto_layer,
          ...(row.derived_from ? { derivedFrom: row.derived_from } : {}) };
      }).filter((choice) => includeLayers || (choice.paretoLayer ?? 1) === 1 || choice.manual);
    }
    const artifacts = selectResultArtifacts(files);
    if (!artifacts.solutionsUrl) throw new SiteResultLoadError("这次实验没有方案表。", "missing");
    const paretoCsv = artifacts.paretoSolutionsUrl
      ? await this.catalog.fetchArtifactText(artifacts.paretoSolutionsUrl)
      : null;
    const solutions = adaptSolutions(await this.catalog.fetchArtifactText(artifacts.solutionsUrl), paretoCsv);
    let choices: ParetoChoice[] = feasibleParetoChoices(solutions).map((choice) => ({ ...choice, paretoLayer: 1 }));
    if (choices.length === 0) {
      const formUrl = files.find((item) => item.name === "site_form_snapshot.json")?.url;
      let limited = false;
      if (formUrl) {
        const savedForm = JSON.parse(await this.catalog.fetchArtifactText(formUrl)) as { max_elevation_m?: unknown };
        limited = typeof savedForm.max_elevation_m === "number" && Number.isFinite(savedForm.max_elevation_m);
      }
      throw new SiteResultLoadError(limited
        ? "当前海拔限制下未找到满足条件的可行站址，请检查最高允许海拔和其他建设约束。"
        : "这次搜索没有画出可行的帕累托方案。", "empty");
    }
    const formUrl = files.find((item) => item.name === "site_form_snapshot.json")?.url;
    if (includeLayers && formUrl) {
      const layers = solutionLayers(solutions, JSON.parse(await this.catalog.fetchArtifactText(formUrl)));
      const extra = solutions.filter((item) => (layers.get(item.id) ?? 0) > 1);
      choices = [...choices, ...feasibleParetoChoices(extra.map((item) => ({ ...item, isPareto: true })))
        .map((choice) => ({ ...choice, paretoLayer: layers.get(choice.id)! }))];
    }
    return choices;
  }
}

/** Remembers which finished job already loaded its Pareto table. */
export class JobFollowUp {
  private claimed = "";

  static isActive(status: FollowedJob["status"]): boolean {
    return status === "queued" || status === "running" || status === "cancelling";
  }

  failureNotice(record: FollowedJob): string | null {
    if (record.status !== "failed") return null;
    return failurePresentation({ message: record.message, error: record.error }).summary;
  }

  opened(jobId: string, status: FollowedJob["status"]): boolean {
    if (status !== "succeeded" || this.claimed === jobId) return false;
    this.claimed = jobId;
    return true;
  }

  claimExperiment(record: FollowedJob): string | null {
    if (!this.opened(record.job_id, record.status)) return null;
    const experimentId = submittedExperimentId(record.result);
    if (!experimentId) throw new Error("任务已完成，但没有返回实验目录。");
    return experimentId;
  }
}

/** The Pareto row currently shown on the map. */
export class ParetoSelection {
  constructor(readonly choices: readonly ParetoChoice[], readonly index: number) {}

  get selected(): ParetoChoice | null {
    return this.choices[this.index] ?? null;
  }

  step(delta: number): ParetoSelection {
    if (this.choices.length === 0) return this;
    const span = this.choices.length;
    const index = ((this.index + delta) % span + span) % span;
    return new ParetoSelection(this.choices, index);
  }

  select(id: string): ParetoSelection {
    const index = this.choices.findIndex((item) => item.id === id);
    if (index < 0) return this;
    return new ParetoSelection(this.choices, index);
  }

  moveSelected(dx: number, dy: number, size: BuildingSize): ParetoSelection {
    const choice = this.selected;
    if (!choice) return this;
    const choices = this.choices.slice();
    choices[this.index] = moveChoice(choice, dx, dy, size);
    return new ParetoSelection(choices, this.index);
  }

  rotateSelected(theta: number, size: BuildingSize): ParetoSelection {
    const choice = this.selected;
    if (!choice) return this;
    const choices = this.choices.slice();
    choices[this.index] = rotateChoice(choice, theta, size);
    return new ParetoSelection(choices, this.index);
  }

  restoreSelected(): ParetoSelection {
    const choice = this.selected;
    if (!choice) return this;
    const choices = this.choices.slice();
    choices[this.index] = restoreChoice(choice);
    return new ParetoSelection(choices, this.index);
  }
}

export type ChoiceReport = {
  offroadHaulM: number | null;
  haulRiseM: number | null;
  accessSlopeDeg: number | null;
  accessWarning: boolean;
  roadHaulM?: number | null;
};

export type StatusRow = { label: string; value: string };

/** Local meters plus longitude and latitude. Any later click uses this one conversion. */
export function placeDescription(point: LocalPoint): { local: string; lng: string; lat: string } {
  const lngLat = localToLngLat(point);
  return {
    local: `${point.x.toFixed(0)}, ${point.y.toFixed(0)}`,
    lng: lngLat.lng.toFixed(6),
    lat: lngLat.lat.toFixed(6),
  };
}

/** Compass bearing of the rectangle's width axis. North is 0°, clockwise, in degrees. */
export function widthAzimuthDeg(theta: number, point?: LocalPoint): number {
  if (point) return siteFrame.widthBearing(theta, point);
  const degrees = (theta * 180) / Math.PI;
  return ((degrees + 90) % 360 + 360) % 360;
}

export function schemeCard(
  choice: ParetoChoice,
  report: ChoiceReport | null,
  hasOrigin: boolean,
  includeDemand = false,
): { decisions: StatusRow[]; objectives: StatusRow[] } {
  const place = placeDescription(choice);
  const status = choiceStatus(choice, report);
  const decisionLabels = ["位置（m）", "旋转角度（°）", "可行性"];
  const objectives = status.filter((row) => !decisionLabels.includes(row.label));
  if (!includeDemand) {
    const demand = objectives.findIndex((row) => row.label === "需求点距离（m）");
    if (demand >= 0) objectives.splice(demand, 1);
  }
  if (hasOrigin) {
    const stale = choice.roadHaul === STALE;
    const road = !stale && report?.roadHaulM != null ? formatHaulMetric(report.roadHaulM) : choice.roadHaul;
    const roadBaseline = choice.baseline?.roadHaul ?? choice.roadHaul;
    const slopeIndex = objectives.findIndex((row) => row.label === "进站坡度（°）");
    objectives.splice(slopeIndex < 0 ? objectives.length : slopeIndex, 0, {
      label: "沿路长度（m）",
      value: shownObjective(roadBaseline, road, isChoiceEdited(choice), stale),
    });
  }
  const feasibility = status.find((row) => row.label === "可行性")?.value ?? choice.feasible;
  return {
    decisions: [
      { label: "经度", value: place.lng },
      { label: "纬度", value: place.lat },
      { label: "方位角（宽边）", value: `${widthAzimuthDeg(choice.theta, choice).toFixed(1)}°` },
      { label: "可行性", value: feasibility },
    ],
    objectives,
  };
}

const COMPARE_AXES: { key: keyof ParetoChoice; label: string }[] = [
  { key: "demSoft", label: "地形" },
  { key: "demandDistance", label: "需求" },
  { key: "offroadHaul", label: "进站长度" },
  { key: "haulRise", label: "进站累计高差" },
  { key: "roadHaul", label: "沿路" },
];

export type CompareChart = {
  labels: string[];
  series: { id: string; name: string; values: (number | null)[] }[];
};

/**
 * Each axis is stretched across `scale`, normally every Pareto scheme from this run.
 * 0 is the best value on that axis. Adding a line does not move the lines already drawn.
 */
export function compareChart(
  items: readonly { id: string; name: string; choice: ParetoChoice }[],
  scale: readonly ParetoChoice[] = items.map((item) => item.choice),
  includeDemand = false,
  hasOrigin = true,
): CompareChart {
  const axes = COMPARE_AXES.filter((axis) => (
    (includeDemand || axis.key !== "demandDistance")
    && (hasOrigin || axis.key !== "roadHaul")
  ));
  const columns = axes.flatMap((axis) => {
    const plotted = items.map((item) => finiteObjective(item.choice[axis.key]));
    if (!plotted.some((value) => value !== null)) return [];
    const reference = scale.map((choice) => finiteObjective(choice[axis.key])).filter((value): value is number => value !== null);
    const basis = reference.length > 0 ? reference : plotted.filter((value): value is number => value !== null);
    return [{ label: axis.label, plotted, low: Math.min(...basis), high: Math.max(...basis) }];
  });
  return {
    labels: columns.map((column) => column.label),
    series: items.map((item, itemIndex) => ({
      id: item.id,
      name: item.name,
      values: columns.map((column) => normalizeLow(column.plotted[itemIndex], column.low, column.high)),
    })),
  };
}

function finiteObjective(value: ParetoChoice[keyof ParetoChoice]): number | null {
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

function normalizeLow(value: number | null, low: number, high: number): number | null {
  if (value === null) return null;
  if (high === low) return 0;
  return (value - low) / (high - low);
}

/** One status card for the selected footprint. Adjusted values never masquerade as original CSV metrics. */
export function choiceStatus(choice: ParetoChoice, report: ChoiceReport | null): StatusRow[] {
  const edited = isChoiceEdited(choice);
  const stale = choice.demSoft === STALE;
  const origin = choice.original ?? { x: choice.x, y: choice.y, theta: choice.theta };
  const baseline = choice.baseline ?? {
    demSoft: choice.demSoft, roadDistance: choice.roadDistance, demandDistance: choice.demandDistance,
    roadHaul: choice.roadHaul, offroadHaul: choice.offroadHaul, haulRise: choice.haulRise,
    obstacleHardCount: choice.obstacleHardCount, feasible: choice.feasible,
  };
  const originalPosition = `${origin.x.toFixed(0)}, ${origin.y.toFixed(0)}`;
  const currentPosition = `${choice.x.toFixed(0)}, ${choice.y.toFixed(0)}`;
  const originalAngle = formatObjective(String(radiansToDegrees(origin.theta)));
  const currentAngle = formatObjective(String(radiansToDegrees(choice.theta)));
  const offroad = !stale && report?.offroadHaulM != null ? formatHaulMetric(report.offroadHaulM) : choice.offroadHaul;
  const rise = !stale && report?.haulRiseM != null ? formatHaulMetric(report.haulRiseM) : choice.haulRise;
  const rows: StatusRow[] = [
    { label: "位置（m）", value: changedMetric(originalPosition, currentPosition, edited) },
    { label: "旋转角度（°）", value: changedMetric(originalAngle, currentAngle, edited) },
    { label: "可行性", value: shownObjective(baseline.feasible, choice.feasible, edited, stale) },
    { label: "地形平整度", value: shownObjective(baseline.demSoft, choice.demSoft, edited, stale) },
    { label: "需求点距离（m）", value: shownObjective(baseline.demandDistance, choice.demandDistance, edited, stale) },
    { label: "进站长度（m）", value: shownObjective(baseline.offroadHaul, offroad, edited, stale) },
    { label: "进站累计高差（m）", value: shownObjective(baseline.haulRise, rise, edited, stale) },
    { label: "禁建覆盖格数", value: shownObjective(baseline.obstacleHardCount, choice.obstacleHardCount, edited, stale) },
  ];
  if (report?.accessSlopeDeg != null) {
    const slope = formatObjective(String(report.accessSlopeDeg));
    rows.push({ label: "进站坡度（°）", value: report.accessWarning ? `${slope} · 偏陡` : slope });
  }
  return rows;
}

function changedMetric(original: string, current: string, edited: boolean): string {
  return edited ? `${original} → ${current}` : current;
}

function shownObjective(original: string, current: string, edited: boolean, stale: boolean): string {
  if (!stale) return changedMetric(original, current, edited);
  return edited ? `原始结果／旧约束 ${original} → ${current}` : current;
}

const STALE_FIELDS = [
  "feasible", "demSoft", "roadDistance", "demandDistance", "roadHaul",
  "offroadHaul", "haulRise", "obstacleHardCount",
] as const;

/** Display copy. The stored evaluation stays intact so a matching undo is current again. */
export function presentChoice(choice: ParetoChoice, freshness: "current" | "zone-stale" | "history-stale" | "revision-stale" | "pending"): ParetoChoice {
  if (freshness !== "zone-stale" && freshness !== "history-stale" && freshness !== "revision-stale") return choice;
  const shown = { ...choice };
  for (const field of STALE_FIELDS) shown[field] = STALE;
  return shown;
}

export function isChoiceEdited(choice: ParetoChoice): boolean {
  const original = choice.original;
  if (!original) return false;
  return Math.abs(choice.x - original.x) > 1e-9
    || Math.abs(choice.y - original.y) > 1e-9
    || Math.abs(choice.theta - original.theta) > 1e-9;
}

/** Rebuild identity fields older filter snapshots may omit. */
export function restoreFilterChoice(data: Record<string, unknown>): ParetoChoice {
  const coordinate = (value: unknown): number | null => {
    const number = typeof value === "string" && value.trim() ? Number(value) : value;
    return typeof number === "number" && Number.isFinite(number) ? number : null;
  };
  const x = coordinate(data.x), y = coordinate(data.y), theta = coordinate(data.theta);
  if (x === null || y === null || theta === null || typeof data.id !== "string" || !data.id) {
    throw new Error("筛选案例候选缺少有效坐标或编号。");
  }
  const text = (key: keyof ChoiceBaseline) => {
    const value = data[key];
    return typeof value === "string" ? value : NOT_PROVIDED;
  };
  const originalRaw = data.original && typeof data.original === "object" && !Array.isArray(data.original)
    ? data.original as Record<string, unknown> : null;
  const original: SitePose = {
    x: coordinate(originalRaw?.x) ?? x,
    y: coordinate(originalRaw?.y) ?? y,
    theta: coordinate(originalRaw?.theta) ?? theta,
  };
  const fromBaseline = data.baseline && typeof data.baseline === "object" && !Array.isArray(data.baseline)
    ? data.baseline as Partial<ChoiceBaseline> : null;
  const unchanged = x === original.x && y === original.y && theta === original.theta;
  const baselineText = (key: keyof ChoiceBaseline) => {
    const value = fromBaseline?.[key];
    return typeof value === "string" ? value : (unchanged ? text(key) : NOT_PROVIDED);
  };
  const baseline: ChoiceBaseline = {
    // Only an unchanged pose can safely reuse current precision for an incomplete legacy baseline.
    rawMetrics: (fromBaseline?.rawMetrics ?? (unchanged ? data.rawMetrics : undefined)) as ChoiceBaseline["rawMetrics"],
    rawRecord: (fromBaseline?.rawRecord ?? (unchanged ? data.rawRecord : undefined)) as ChoiceBaseline["rawRecord"],
    demSoft: baselineText("demSoft"),
    roadDistance: baselineText("roadDistance"),
    demandDistance: baselineText("demandDistance"),
    roadHaul: baselineText("roadHaul"),
    offroadHaul: baselineText("offroadHaul"),
    haulRise: baselineText("haulRise"),
    obstacleHardCount: baselineText("obstacleHardCount"),
    feasible: baselineText("feasible"),
  };
  return {
    id: data.id,
    x, y, theta,
    // Saved measurements belong to the current pose; baseline is only for explicit reset.
    demSoft: text("demSoft"),
    roadDistance: text("roadDistance"),
    demandDistance: text("demandDistance"),
    roadHaul: text("roadHaul"),
    offroadHaul: text("offroadHaul"),
    haulRise: text("haulRise"),
    obstacleHardCount: text("obstacleHardCount"),
    feasible: text("feasible"),
    rawMetrics: data.rawMetrics as ChoiceBaseline["rawMetrics"],
    rawRecord: data.rawRecord as ChoiceBaseline["rawRecord"],
    original,
    baseline,
    manual: data.manual === true ? true : undefined,
    paretoLayer: typeof data.paretoLayer === "number" ? data.paretoLayer as ParetoLayer : undefined,
    derivedFrom: typeof data.derivedFrom === "string" && data.derivedFrom ? data.derivedFrom : undefined,
  };
}

/** Move one scheme. Orientation and size stay unchanged; all four corners remain inside. */
export function moveChoice(choice: ParetoChoice, dx: number, dy: number, size: BuildingSize): ParetoChoice {
  const center = clampFootprintCenter(
    choice.x + dx,
    choice.y + dy,
    choice.theta,
    size.widthM,
    size.heightM,
  );
  return {
    ...choice,
    ...center,
  };
}

/** Rotate one scheme only when its actual rotated footprint remains inside. */
export function rotateChoice(choice: ParetoChoice, theta: number, size: BuildingSize): ParetoChoice {
  if (!Number.isFinite(theta)) throw new Error("旋转角度必须是有限数字。");
  if (!footprintInsideSite(choice.x, choice.y, theta, size.widthM, size.heightM)) {
    throw new Error("这个角度会让建筑超出规划区域，请先向区域内部移动。");
  }
  return { ...choice, theta };
}

export function restoreChoice(choice: ParetoChoice): ParetoChoice {
  const { evaluatedFor: _key, reevaluated: _status, ...rest } = choice;
  const original = choice.original ?? { x: choice.x, y: choice.y, theta: choice.theta };
  const baseline = choice.baseline ?? {
    demSoft: choice.demSoft, roadDistance: choice.roadDistance, demandDistance: choice.demandDistance,
    roadHaul: choice.roadHaul, offroadHaul: choice.offroadHaul, haulRise: choice.haulRise,
    obstacleHardCount: choice.obstacleHardCount, feasible: choice.feasible,
    rawMetrics: choice.rawMetrics, rawRecord: choice.rawRecord,
  };
  return { ...rest, ...original, ...baseline, original, baseline };
}

/** Normalize user-facing degrees before converting to the internal radians pose. */
export function angleDegreesToRadians(degrees: number): number {
  if (!Number.isFinite(degrees)) throw new Error("旋转角度必须是有限数字。");
  const normalized = ((degrees + 180) % 360 + 360) % 360 - 180;
  return normalized * Math.PI / 180;
}

export function radiansToDegrees(radians: number): number {
  if (!Number.isFinite(radians)) throw new Error("候选方案角度必须是有限数字。");
  return radians * 180 / Math.PI;
}

/** One decimal for a decision maker. Full precision stays in the CSV. */
export function formatObjective(value: string, digits = 3): string {
  const number = Number(value);
  if (!Number.isFinite(number)) return value;
  return number.toFixed(digits).replace(/\.0$/, "");
}

export function formatHaulMetric(value: number | string): string {
  const number = Number(value);
  if (!Number.isFinite(number)) return String(value);
  return number.toFixed(3).replace(/\.?0+$/, "");
}

export function feasibleParetoChoices(solutions: readonly SolutionRecord[]): ParetoChoice[] {
  return solutions.flatMap((item) => {
    const x = Number(item.x);
    const y = Number(item.y);
    const theta = Number(item.theta);
    if (item.isPareto !== true || item.isFeasible !== true) return [];
    if (![x, y, theta].every((value) => Number.isFinite(value))) return [];
    const baseline: ChoiceBaseline = {
      rawRecord: item.raw,
      rawMetrics: Object.fromEntries(["demSoft", "roadDistance", "demandDistance", "roadHaul", "offroadHaul", "haulRise", "obstacleHardCount"].map((key) => {
        const value = Number(item[key as keyof SolutionRecord]);
        return [key, Number.isFinite(value) ? value : null];
      })),
      demSoft: formatObjective(item.demSoft),
      roadDistance: formatObjective(item.roadDistance),
      demandDistance: formatObjective(item.demandDistance),
      roadHaul: formatObjective(item.roadHaul),
      offroadHaul: formatObjective(item.offroadHaul),
      haulRise: formatObjective(item.haulRise),
      obstacleHardCount: formatObjective(item.obstacleHardCount),
      feasible: "可行",
    };
    return [{
      id: item.id,
      x,
      y,
      theta,
      ...baseline,
      original: { x, y, theta },
      baseline,
    }];
  });
}

/** Objectives the guided search compares, in the order of markdown/GUIDED_SEARCH.md. road_distance is not compared. */
export function comparedFields(hasOrigin: boolean, includeDemand: boolean): (keyof ParetoChoice)[] {
  return [
    "demSoft",
    ...(includeDemand ? ["demandDistance" as const] : []),
    "offroadHaul",
    "haulRise",
    ...(hasOrigin ? ["roadHaul" as const] : []),
  ];
}

/** Square around `center`, edges parallel to the study domain, clipped to that domain. */
export function refineSquare(center: LocalPoint, halfWidthM: number): [number, number][] {
  const { center: origin, u, v, halfU, halfV } = siteFrame.studyBox();
  const along = (x: number, y: number, axis: LocalPoint) => (x - origin.x) * axis.x + (y - origin.y) * axis.y;
  const clip = (low: number, high: number, min: number, max: number): [number, number] => {
    const start = Math.max(min, low);
    const end = Math.min(max, high);
    if (start <= end) return [start, end];
    const edge = low > max ? max : min;
    return [edge, edge];
  };
  const [s0, s1] = clip(along(center.x, center.y, u) - halfWidthM, along(center.x, center.y, u) + halfWidthM, -halfU, halfU);
  const [t0, t1] = clip(along(center.x, center.y, v) - halfWidthM, along(center.x, center.y, v) + halfWidthM, -halfV, halfV);
  const corner = (s: number, t: number): [number, number] => [
    origin.x + s * u.x + t * v.x,
    origin.y + s * u.y + t * v.y,
  ];
  return [corner(s0, t0), corner(s1, t0), corner(s1, t1), corner(s0, t1)];
}

/** Display fields go blank until the recomputed row arrives, so nobody reads the old place's numbers. */
export function unmeasured(choice: ParetoChoice): ParetoChoice {
  return {
    ...choice,
    evaluatedFor: undefined,
    reevaluated: undefined,
    demSoft: UNMEASURED,
    roadDistance: UNMEASURED,
    demandDistance: UNMEASURED,
    roadHaul: UNMEASURED,
    offroadHaul: UNMEASURED,
    haulRise: UNMEASURED,
    obstacleHardCount: UNMEASURED,
    feasible: UNMEASURED,
  };
}

export function measuredChoice(choice: ParetoChoice, row: PoseObjectives, evaluatedFor?: string): ParetoChoice {
  const cell = (value: number | "") => value === "" ? NOT_PROVIDED : formatObjective(String(value));
  const measured: ChoiceBaseline = {
    rawRecord: { ...row },
    rawMetrics: { demSoft: row.dem_soft, roadDistance: row.road_distance, demandDistance: row.demand_distance,
      roadHaul: row.road_haul_m === "" ? null : row.road_haul_m, offroadHaul: row.offroad_haul_m,
      haulRise: row.haul_rise_m, obstacleHardCount: row.obstacle_hard_count },
    demSoft: cell(row.dem_soft),
    roadDistance: cell(row.road_distance),
    demandDistance: cell(row.demand_distance),
    roadHaul: cell(row.road_haul_m),
    offroadHaul: cell(row.offroad_haul_m),
    haulRise: cell(row.haul_rise_m),
    obstacleHardCount: cell(row.obstacle_hard_count),
    feasible: row.is_feasible ? "可行" : "不可行",
  };
  return {
    ...choice, ...measured, evaluatedFor, reevaluated: true,
    baseline: choice.manual && choice.baseline.demSoft === UNMEASURED && !isChoiceEdited(choice)
      ? measured : choice.baseline,
  };
}

export function manualChoice(id: string, center: LocalPoint, theta: number): ParetoChoice {
  const baseline: ChoiceBaseline = {
    demSoft: UNMEASURED, roadDistance: UNMEASURED, demandDistance: UNMEASURED,
    roadHaul: UNMEASURED, offroadHaul: UNMEASURED, haulRise: UNMEASURED,
    obstacleHardCount: UNMEASURED, feasible: UNMEASURED,
  };
  const original = { x: center.x, y: center.y, theta };
  return { id, ...original, original, baseline, ...baseline, manual: true };
}

/**
 * Pick what a local re-search adds to the map, at most one per compared objective. For objective k, take the
 * scheme that beats `original` on k and gets worse on the others by the least, measured as the largest rise
 * divided by that objective's span over `local` and `original`; ties go to the smaller k. `improved` means at
 * least one pick is no worse than `original` anywhere. An unmeasured original falls back to the best on each k.
 */
export function refinedChoices(
  original: ParetoChoice,
  local: readonly ParetoChoice[],
  fields: readonly (keyof ParetoChoice)[],
): { choices: ParetoChoice[]; improved: boolean } {
  const rows = local.map((choice) => fields.map((field) => Number(choice[field])));
  const own = fields.map((field) => Number(original[field]));
  const measured = own.every((value) => Number.isFinite(value));
  const span = fields.map((_, j) => {
    const column = [...rows.map((row) => row[j]), ...(measured ? [own[j]] : [])];
    return Math.max(...column) - Math.min(...column) || 1;
  });
  const loss = (row: number[], k: number) => measured
    ? Math.max(0, ...row.map((value, j) => j === k ? 0 : (value - own[j]) / span[j]))
    : 0;
  const picks: number[] = [];
  fields.forEach((_, k) => {
    let best = -1;
    rows.forEach((row, i) => {
      if (measured && !(row[k] < own[k])) return;
      if (best < 0 || loss(row, k) < loss(rows[best], k) || (loss(row, k) === loss(rows[best], k) && row[k] < rows[best][k])) best = i;
    });
    if (best >= 0 && !picks.includes(best)) picks.push(best);
  });
  return {
    choices: picks.map((i) => local[i]),
    improved: measured && picks.some((i) => rows[i].every((value, j) => value <= own[j])),
  };
}

/** Rectangle size stored with a completed run. Missing or invalid sizes stay unset. */
export function buildingSizeFromResolvedConfig(value: unknown): BuildingSize | null {
  if (!value || typeof value !== "object") return null;
  const modeling = (value as { modeling?: unknown }).modeling;
  if (!modeling || typeof modeling !== "object") return null;
  const widthM = Number((modeling as { rect_w_m?: unknown }).rect_w_m);
  const heightM = Number((modeling as { rect_h_m?: unknown }).rect_h_m);
  if (!Number.isFinite(widthM) || widthM <= 0 || !Number.isFinite(heightM) || heightM <= 0) return null;
  return new BuildingSize(widthM, heightM);
}

function stamp(now: Date): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
}
