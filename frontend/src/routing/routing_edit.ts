import type { CheckSchema as JsonSchema } from "../config_check.js";
import type { LngLat, LocalPoint, SiteFrame } from "../map/site_frame.js";
import { isIcingMultipliers, type IcingMultipliers } from "./icing_pricing.js";
import { isIcingThresholds, isTerrainOptions, profileUpdate, validIcingPeriod, validVoltage } from "./routing_engineering.js";
import type { IcingPeriod, IcingThresholds, Voltage, TerrainOptions, SceneTerrain } from "./routing_engineering.js";
import { validateRoutingPolygon } from "./routing_polygon.js";

export type ExistingPowerLine = { id: string; points: LocalPoint[] };
export const EXISTING_LINE_COLOR = "#e6a817";

export type RegionKind = "no_tower" | "no_cross";
export type RoutingRegion = { kind: RegionKind; points: LocalPoint[] };
export type ClusterMapRegion = { id: string; kind: "building_cluster"; points: LocalPoint[]; holes: LocalPoint[][]; revision: string };
export type SavedRoutingRegion = (RoutingRegion & { id: string }) | ClusterMapRegion;
export type ConnectionInput = { lng: string; lat: string };
export type CheckpointInput = { entry: ConnectionInput; exit: ConnectionInput };
export const PRICING_LABELS = {
  flat_straight_wan: "平地直线塔（万元/基）",
  flat_turn_wan: "平地转角塔（万元/基）",
  mountain_straight_wan: "山地直线塔（万元/基）",
  mountain_turn_wan: "山地转角塔（万元/基）",
  steel_pipe_wan: "钢管塔（万元/基）",
  straight_turn_limit_deg: "直线塔转角分界（°）",
  mountain_slope_deg: "山地坡度分界（°）",
  icing_elevation_m: "覆冰海拔分界（m）",
} as const;

export type RoutingFields = "max_span_m" | "tower_radius_m" | "max_turn_deg" | "road_setback_m" | "highway_setback_m" | "water_setback_m" | "parallel_line_clearance_m" | "parallel_line_angle_deg" | keyof typeof PRICING_LABELS;
export const ROUTING_FIELD_LABELS: Record<RoutingFields, string> = { ...PRICING_LABELS, max_span_m: "最大档距（m）", tower_radius_m: "塔基控制半径（m）",
  max_turn_deg: "最大允许转角（°）", road_setback_m: "普通道路控制距离（m）", highway_setback_m: "高速及匝道控制距离（m）", water_setback_m: "塔基外缘距水体（m）",
  parallel_line_clearance_m: "既有线路并行退距（m）", parallel_line_angle_deg: "并行判定夹角（°）" };
export const ROUTING_ALGORITHM_LABELS: Record<string, string> = { seed: "随机种子", popsize: "种群数量", max_generations: "迭代次数",
  search_strategy: "搜索策略",
  evolution_backend: "演化后端", evaluation_backend: "评价后端", devices: "计算设备", cpu_threads: "CPU计算线程数",
  evaluation_batch_size: "评价批次大小", gpu_memory_budget_mib: "每卡显存预算（MiB）", context_cache_mib: "上下文缓存上限（MiB）",
  reference_count: "参考曲线数量", mutation_scale: "移动尺度比例", expansion_interval: "塔数扩展周期（代）",
  expansion_step: "每次扩展塔数", repair_attempts: "塔位修复尝试次数", navigation_step_m: "初始化导航步长（m）" };

const MECHANISM_LABELS: Record<string, string> = {
  cpu_driver: "独立搜索驱动", astar: "多尺度 A*", rrt: "RRT", nearby_crossover: "邻近交叉",
  distinct_parents: "父代重选", path_mutation: "多次变异", shorten: "删塔", preserve_shortens: "保留少塔子代",
  smooth: "转角平滑", straighten: "塔位拉直", elite_local_search: "精英 VNS", preserve_vns: "保留精英原塔位",
  corridor_bispace: "走廊双空间选择", cd_rl: "走廊与塔数前瞻调度", cd_ql: "走廊与塔数 Q-learning",
  ctx_ql: "上下文塔数 Q-learning",
  global_injection: "全局注入", population_dedup: "精确去重",
};

const CORRIDOR_SCHEDULERS = ["cd_rl", "cd_ql", "ctx_ql"] as const;
type CorridorScheduler = typeof CORRIDOR_SCHEDULERS[number];
function isCorridorScheduler(name: string): name is CorridorScheduler {
  return CORRIDOR_SCHEDULERS.some((scheduler) => scheduler === name);
}

function number(value: string, name: string): number {
  if (!value.trim() || !Number.isFinite(Number(value))) throw new Error(`${name}必须填写有限数值。`);
  return Number(value);
}

function positiveLength(value: unknown): number | null {
  if (typeof value !== "number" && (typeof value !== "string" || !value.trim())) return null;
  const length = Number(value);
  return Number.isFinite(length) && length > 0 ? length : null;
}

export class RoutingEdit {
  start: ConnectionInput = { lng: "", lat: "" };
  end: ConnectionInput = { lng: "", lat: "" };
  checkpoint: CheckpointInput | null = null;
  checkpointMinLineDistanceM: number | null = null;
  values: Record<RoutingFields, string> = { max_span_m: "", tower_radius_m: "", max_turn_deg: "", road_setback_m: "", highway_setback_m: "", water_setback_m: "",
    parallel_line_clearance_m: "", parallel_line_angle_deg: "",
    flat_straight_wan: "", flat_turn_wan: "", mountain_straight_wan: "", mountain_turn_wan: "", steel_pipe_wan: "",
    straight_turn_limit_deg: "", mountain_slope_deg: "", icing_elevation_m: "" };
  regions: RoutingRegion[] = [];
  existingLines: ExistingPowerLine[] = [];
  existingLineBuffer = "";
  voltage: Voltage | null = null;
  icingPeriod: IcingPeriod | null = null;
  highriseClearance = "";
  icingMultipliers: IcingMultipliers | null = null;
  icingSnapshot: { icing_map_version: string; icing_thresholds_m: IcingThresholds } | null = null;
  // undefined is waiting for scene settings, null keeps the historical task unchanged.
  terrainOptions?: TerrainOptions | null;
  terrainClassificationMode: "disk_max_slope" | "dem_semantic_fusion" | null = null;
  buildingClearance: string | undefined;
  buildingClearanceMode?: "off" | "objective" | "filter";

  get clearanceMode() {
    return this.buildingClearanceMode ?? (this.buildingClearance ? "objective" : "off");
  }
  algorithm: Record<string, unknown> = {};
  algorithmDefaults: Record<string, unknown> = {};
  algorithmSchema: JsonSchema = {};

  copy(patch: Partial<RoutingEdit>): RoutingEdit { return Object.assign(new RoutingEdit(), this, patch); }

  get generationLimit(): number | null {
    const generations = Number(this.algorithm.max_generations);
    return Number.isSafeInteger(generations) && generations >= 1 ? generations : null;
  }

  get generationPresets(): { quick: number; refinement: number } | null {
    const quick = this.algorithmSchema["x-quick-generations"];
    const refinement = this.algorithmDefaults.max_generations;
    return typeof quick === "number" && typeof refinement === "number" ? { quick, refinement } : null;
  }

  useGenerationPreset(preset: "quick" | "refinement"): RoutingEdit {
    const generations = this.generationPresets?.[preset];
    return generations === undefined ? this : this.copy({
      algorithm: { ...this.algorithm, max_generations: generations },
    });
  }

  withTerrain(terrain: SceneTerrain): RoutingEdit {
    return this.copy({terrainOptions: terrain.terrain_options, terrainClassificationMode: "dem_semantic_fusion",
      values: {...this.values, mountain_slope_deg: String(terrain.mountain_slope_deg)}});
  }

  resetAlgorithm(): RoutingEdit { return this.copy({ algorithm: { ...this.algorithmDefaults } }); }

  algorithmParameter(name: string, value: unknown): RoutingEdit {
    const algorithm = { ...this.algorithm, [name]: value };
    if (name === "search_strategy" && value === "pilot_reference") {
      if (this.algorithm.search_strategy === "standard") {
        algorithm.pilot = { ...this.algorithmDefaults.pilot as Record<string, unknown> };
      }
      Object.assign(algorithm, { evolution_backend: "numpy", devices: ["cpu"],
        evaluation_backend: this.algorithm.evaluation_backend === "reference" ? "reference" : "compiled_cpu" });
    }
    if (algorithm.search_strategy === "pilot_reference") {
      if (name === "evolution_backend") {
        if (value === "tensor") algorithm.evaluation_backend = "tensor";
        else Object.assign(algorithm, { devices: ["cpu"], evaluation_backend: algorithm.evaluation_backend === "reference" ? "reference" : "compiled_cpu" });
      }
      if (name === "evaluation_backend") {
        if (value === "tensor") algorithm.evolution_backend = "tensor";
        else Object.assign(algorithm, { evolution_backend: "numpy", devices: ["cpu"] });
      }
    }
    if (name === "search_strategy" && value === "standard" && algorithm.pilot) {
      const pilot = { ...algorithm.pilot as Record<string, unknown>, enabled_mechanisms: [] };
      if ("initialization_mode" in pilot) pilot.initialization_mode = "legacy";
      algorithm.pilot = pilot;
    }
    let next = this.copy({ algorithm });
    const mechanisms = next.pilotParameters.enabled_mechanisms as string[] ?? [];
    if ((algorithm.evolution_backend !== "tensor" || algorithm.evaluation_backend !== "tensor")
        && mechanisms.some(isCorridorScheduler)) {
      next = next.pilotParameter("enabled_mechanisms", mechanisms.filter((name) => !isCorridorScheduler(name)));
    }
    const mode = next.flowMatchingParameters.mode;
    if (!next.tensorPilot && mode && mode !== "off") {
      next = next.flowMatchingParameter("mode", "off");
    }
    return next;
  }

  get tensorPilot(): boolean {
    return this.algorithm.search_strategy === "pilot_reference"
      && this.algorithm.evolution_backend === "tensor" && this.algorithm.evaluation_backend === "tensor";
  }

  get flowMatchingParameters(): Record<string, unknown> {
    return { ...this.algorithmDefaults.flow_matching as Record<string, unknown>,
      ...this.algorithm.flow_matching as Record<string, unknown> };
  }

  flowMatchingParameter(name: "mode" | "min_length_m", value: string): RoutingEdit {
    const profile = { ...this.flowMatchingParameters, [name]: value };
    if (name === "mode" && value !== "auto" && positiveLength(profile.min_length_m) === null) {
      const defaults = this.algorithmDefaults.flow_matching as Record<string, unknown> | undefined;
      profile.min_length_m = defaults?.min_length_m;
    }
    return this.copy({ algorithm: { ...this.algorithm, flow_matching: profile } });
  }

  get lookaheadEnabled(): boolean {
    return (this.pilotParameters.enabled_mechanisms as string[] ?? []).includes("cd_rl");
  }

  get qLearningEnabled(): boolean {
    return (this.pilotParameters.enabled_mechanisms as string[] ?? []).includes("cd_ql");
  }

  get contextualQLearningEnabled(): boolean {
    return (this.pilotParameters.enabled_mechanisms as string[] ?? []).includes("ctx_ql");
  }

  get mechanismSummary(): string {
    const mechanisms = this.pilotParameters.enabled_mechanisms as string[] ?? [];
    return mechanisms.length ? mechanisms.map((name) => MECHANISM_LABELS[name] ?? name).join("、") : "未启用迁移组件";
  }

  get rrtEnabled(): boolean {
    return ((this.algorithm.pilot as { enabled_mechanisms?: string[] } | undefined)?.enabled_mechanisms ?? []).includes("rrt");
  }

  get pilotParameters(): Record<string, unknown> {
    return { ...this.algorithmDefaults.pilot as Record<string, unknown>, ...this.algorithm.pilot as Record<string, unknown> };
  }

  pilotParameter(name: string, value: unknown): RoutingEdit {
    let mechanisms = [...this.pilotParameters.enabled_mechanisms as string[] ?? []];
    if (name === "initialization_mode") {
      if (value === "hybrid") mechanisms = [...new Set([...mechanisms, "astar"])];
      else if (this.pilotParameters.initialization_mode === "hybrid") mechanisms = mechanisms.filter((item) => item !== "astar");
    }
    return this.copy({ algorithm: { ...this.algorithm, pilot: { ...this.pilotParameters,
      enabled_mechanisms: mechanisms, [name]: value } } });
  }

  toggleRrt(enabled: boolean): RoutingEdit {
    return this.toggleMechanism("rrt", enabled);
  }

  toggleMechanism(name: "rrt" | CorridorScheduler, enabled: boolean): RoutingEdit {
    const current = this.pilotParameters.enabled_mechanisms as string[] ?? [];
    const mechanisms = enabled && isCorridorScheduler(name)
      ? current.filter((item) => item === name || !isCorridorScheduler(item)) : [...current];
    const index = mechanisms.indexOf(name);
    if (enabled && index < 0) mechanisms.push(name);
    if (!enabled && index >= 0) mechanisms.splice(index, 1);
    return this.copy({ algorithm: { ...this.algorithm,
      pilot: { ...this.pilotParameters, enabled_mechanisms: mechanisms } } });
  }

  defaults(schema: JsonSchema): RoutingEdit {
    const properties = schema.properties ?? {};
    const values = { ...this.values };
    for (const name of Object.keys(ROUTING_FIELD_LABELS) as RoutingFields[]) {
      if (!values[name] && typeof properties[name]?.default === "number") values[name] = String(properties[name].default);
    }
    const algorithmDefaults = properties.algorithm?.default as Record<string, unknown> | undefined;
    const bufferDefault = properties.existing_line_crossing_buffer_m?.default ?? algorithmDefaults?.existing_line_crossing_buffer_m;
    if (!this.existingLineBuffer && typeof bufferDefault !== "number") throw new Error("既有线路跨越影响距离缺少默认值。");
    const buffer = this.existingLineBuffer || String(bufferDefault);
    const minCheckpoint = (schema as Record<string, unknown>)["x-checkpoint-min-line-distance-m"];
    const checkpointMinLineDistanceM = typeof minCheckpoint === "number" && Number.isFinite(minCheckpoint) && minCheckpoint > 0
      ? minCheckpoint : null;
    return this.copy({ values, existingLineBuffer: buffer, checkpointMinLineDistanceM,
      buildingClearance: this.buildingClearance ?? String(properties.building_clearance_filter_m?.default ?? properties.building_clearance_target_m?.default ?? ""),
      buildingClearanceMode: this.buildingClearanceMode ?? (properties.building_clearance_filter_m?.default != null ? "filter" : undefined), algorithmDefaults, algorithmSchema: properties.algorithm ?? {},
      algorithm: { ...algorithmDefaults, ...this.algorithm } });
  }

  connection(which: "start" | "end", input: ConnectionInput): RoutingEdit { return this.copy({ [which]: input }); }

  checkpointEndpoint(which: "entry" | "exit", input: ConnectionInput): RoutingEdit {
    const base: CheckpointInput = this.checkpoint ?? { entry: { lng: "", lat: "" }, exit: { lng: "", lat: "" } };
    const next: CheckpointInput = { ...base, [which]: input };
    const empty = !next.entry.lng.trim() && !next.entry.lat.trim() && !next.exit.lng.trim() && !next.exit.lat.trim();
    return this.copy({ checkpoint: empty ? null : next });
  }

  clearCheckpoint(): RoutingEdit { return this.copy({ checkpoint: null }); }

  private parseLocal(value: ConnectionInput | null | undefined, frame: SiteFrame): LocalPoint | null {
    if (!value || !value.lng.trim() || !value.lat.trim()) return null;
    const lng = Number(value.lng), lat = Number(value.lat);
    if (!Number.isFinite(lng) || !Number.isFinite(lat) || Math.abs(lng) > 180 || Math.abs(lat) > 90) return null;
    const point = frame.lngLatToLocal({ lng, lat });
    return Number.isFinite(point.x) && Number.isFinite(point.y) && frame.inside(point) ? point : null;
  }

  localPoint(which: "start" | "end", frame: SiteFrame): LocalPoint | null {
    return this.parseLocal(this[which], frame);
  }

  checkpointLocalPoint(which: "entry" | "exit", frame: SiteFrame): LocalPoint | null {
    return this.parseLocal(this.checkpoint?.[which], frame);
  }

  lineDistanceM(frame: SiteFrame): number | null {
    const s = this.localPoint("start", frame), e = this.localPoint("end", frame);
    return s && e ? Math.hypot(e.x - s.x, e.y - s.y) : null;
  }

  checkpointEligible(frame: SiteFrame): boolean {
    const distance = this.lineDistanceM(frame);
    return distance !== null && this.checkpointMinLineDistanceM !== null && distance >= this.checkpointMinLineDistanceM;
  }

  picked(which: "start" | "end", point: LocalPoint, frame: SiteFrame): RoutingEdit {
    if (!frame.inside(point)) throw new Error("接入点必须位于当前场景内。");
    const { lng, lat } = frame.localToLngLat(point);
    return this.connection(which, { lng: lng.toFixed(9), lat: lat.toFixed(9) });
  }

  pickedCheckpoint(which: "entry" | "exit", point: LocalPoint, frame: SiteFrame): RoutingEdit {
    if (!frame.inside(point)) throw new Error("卡口塔位必须位于当前场景内。");
    const { lng, lat } = frame.localToLngLat(point);
    return this.checkpointEndpoint(which, { lng: String(lng), lat: String(lat) });
  }

  connectionPoints(frame: SiteFrame): { start: LngLat; end: LngLat } {
    if (!this.localPoint("start", frame) || !this.localPoint("end", frame)) throw new Error("请为起终点填写场景内有效的经纬度，或在地图点选。");
    const start: LngLat = { lng: Number(this.start.lng), lat: Number(this.start.lat) };
    const end: LngLat = { lng: Number(this.end.lng), lat: Number(this.end.lat) };
    if (start.lng === end.lng && start.lat === end.lat) throw new Error("起终点不能重合。");
    return { start, end };
  }

  task(sceneName: string, experimentName: string, frame: SiteFrame): Record<string, unknown> {
    const { start, end } = this.connectionPoints(frame);
    const values = Object.fromEntries(Object.entries(this.values).map(([name, value]) => [name, number(value, ROUTING_FIELD_LABELS[name as RoutingFields])]));
    if (values.steel_pipe_wan < 0) throw new Error("钢管塔单价须非负。");
    if (values.max_span_m <= 0 || values.tower_radius_m <= 0) throw new Error("最大档距和塔基控制半径必须大于零。");
    if (values.max_turn_deg < 0 || values.max_turn_deg > 180) throw new Error("最大允许转角须在 0–180° 内。");
    if (!(0 <= values.flat_straight_wan && values.flat_straight_wan < values.flat_turn_wan &&
        0 <= values.mountain_straight_wan && values.mountain_straight_wan < values.mountain_turn_wan)) {
      throw new Error("塔型单价须非负，同地形的转角塔单价须高于直线塔。");
    }
    if (values.straight_turn_limit_deg < 0 || values.straight_turn_limit_deg > 180 ||
        values.mountain_slope_deg < 0 || values.mountain_slope_deg > 90) throw new Error("转角分界须在 0–180° 内，坡度分界须在 0–90° 内。");
    if (values.parallel_line_clearance_m < 0) throw new Error("既有线路并行退距不能小于零。");
    if (values.parallel_line_angle_deg < 0 || values.parallel_line_angle_deg > 90) throw new Error("并行判定夹角须在 0–90° 内。");
    if (values.water_setback_m < 0) throw new Error("塔基外缘距水体不能小于零。");
    if (values.road_setback_m < 0 || values.highway_setback_m < 0) throw new Error("道路控制距离不能小于零。");
    const input = this.clearanceMode === "off" ? "" : this.buildingClearance?.trim();
    const target = input ? positiveLength(input) : null;
    if (this.clearanceMode !== "off" && target === null) throw new Error("建筑期望退距必须为有限正数。");
    const buffer = number(this.existingLineBuffer, "既有线路跨越影响距离（m）");
    if (buffer < 0) throw new Error("既有线路跨越影响距离不能小于零。");
    const seen = new Set<string>();
    const lines = this.existingLines.map((line) => {
      if (!line.id || seen.has(line.id)) throw new Error("既有线路编号不能为空或重复。");
      seen.add(line.id);
      const points = commitExistingLine(line.points, frame);
      return { id: line.id, points: points.map(({ x, y }) => [x, y]) };
    });
    if (!Object.keys(this.algorithm).length) throw new Error("算法默认配置尚未读取完成。");
    this.regions.forEach((region, index) => {
      try { validateRoutingPolygon(region.points); }
      catch (reason) {
        const name = region.kind === "no_tower" ? "禁落塔" : "禁跨越";
        throw new Error(`${name}区域 ${index + 1} 无效：${reason instanceof Error ? reason.message : String(reason)}请删除该区域后重新绘制。`);
      }
    });
    const rings = (kind: RegionKind) => this.regions.filter((item) => item.kind === kind).map((item) => item.points.map(({ x, y }) => [x, y]));
    const algorithm = Object.fromEntries(Object.entries(this.algorithm).map(([name, value]) => {
      const original = this.algorithmDefaults[name];
      if (typeof value !== "string" || typeof original === "string") return [name, value];
      if (Array.isArray(original)) return [name, value.split(",").map((item) => item.trim())];
      return [name, number(value, ROUTING_ALGORITHM_LABELS[name] ?? name)];
    }));
    const threads = algorithm.cpu_threads;
    if (threads !== undefined) {
      const parsed = typeof threads === "number" ? threads : number(String(threads), "CPU计算线程数");
      if (!Number.isInteger(parsed) || parsed < 1) throw new Error("CPU计算线程数须为不小于 1 的整数。");
      algorithm.cpu_threads = parsed;
    }
    if (algorithm.flow_matching) {
      const profile = this.flowMatchingParameters;
      const minLength = positiveLength(profile.min_length_m);
      if (minLength === null) throw new Error("FM 自动启用阈值必须为有限的正数。");
      algorithm.flow_matching = { ...profile, min_length_m: minLength };
    }
    const engineering = this.voltage == null ? {} : this.engineeringTask();
    let checkpointPayload: { entry: LngLat; exit: LngLat } | undefined;
    if (this.checkpoint) {
      const entryLocal = this.checkpointLocalPoint("entry", frame);
      const exitLocal = this.checkpointLocalPoint("exit", frame);
      if (!entryLocal || !exitLocal) {
        throw new Error("请完整填写卡口入口塔与出口塔场景内有效的经纬度，或清空卡口。");
      }
      if (this.checkpointMinLineDistanceM === null) throw new Error("尚未加载卡口距离门槛，请稍后重试。");
      const lineDist = this.lineDistanceM(frame);
      if (lineDist === null || lineDist < this.checkpointMinLineDistanceM) {
        throw new Error(`起终点直线距离不足 ${this.checkpointMinLineDistanceM} m，不可启用长线路卡口。`);
      }
      const entry: LngLat = { lng: Number(this.checkpoint.entry.lng), lat: Number(this.checkpoint.entry.lat) };
      const exit: LngLat = { lng: Number(this.checkpoint.exit.lng), lat: Number(this.checkpoint.exit.lat) };
      const same = (a: LngLat, b: LngLat) => a.lng === b.lng && a.lat === b.lat;
      if (same(entry, exit)) throw new Error("卡口两基塔坐标不能重合。");
      if (same(entry, start) || same(entry, end) || same(exit, start) || same(exit, end)) {
        throw new Error("卡口塔位不能与起终点重合。");
      }
      const radius = values.tower_radius_m;
      // Let the server decide sub-micrometre differences after the UTM round trip.
      const tolerance = 1e-7;
      if (Math.hypot(entryLocal.x - exitLocal.x, entryLocal.y - exitLocal.y) < 2 * radius - tolerance)
        throw new Error(`卡口两基塔中心至少相距 ${2 * radius} m，请调整塔位。`);
      for (const [name, p] of [["入口塔", entryLocal], ["出口塔", exitLocal]] as const) {
        if (Math.min(p.x, p.y, frame.widthM - p.x, frame.heightM - p.y) < radius - tolerance)
          throw new Error(`卡口${name}半径 ${radius} m 的塔基控制圆超出场景边界，请调整塔位。`);
      }
      checkpointPayload = { entry, exit };
    }
    return { scene_name: sceneName, experiment_name: experimentName, start, end,
      ...(checkpointPayload ? { checkpoint: checkpointPayload } : {}), ...values,
      ...engineering,
      ...(this.terrainOptions && { terrain_options: this.terrainOptions }),
      ...(this.terrainClassificationMode && { terrain_classification_mode: this.terrainClassificationMode }),
      algorithm, no_tower_zones: rings("no_tower"), no_cross_zones: rings("no_cross"),
      existing_power_lines: lines, existing_line_crossing_buffer_m: buffer,
      building_clearance_target_m: this.clearanceMode === "objective" ? target : null,
      building_clearance_filter_m: this.clearanceMode === "filter" ? target : null };
  }

  private engineeringTask() {
    const {voltage_kv, icing_return_period_years, profile} = profileUpdate(this);
    return {engineering_rules_version: 1, voltage_kv, icing_return_period_years, highrise_clearance_m: profile.highrise_clearance_m, ...this.icingSnapshot,
      ...(this.icingMultipliers && {icing_cost_multipliers: this.icingMultipliers})};
  }

  searchTask(sceneName: string, experimentName: string, frame: SiteFrame): Record<string, unknown> {
    const mechanisms = (this.pilotParameters.enabled_mechanisms as string[] ?? []).filter((name) => name !== "cd_rl" && name !== "cd_ql");
    return this.copy({ icingMultipliers: null, icingSnapshot: null, terrainClassificationMode: "dem_semantic_fusion", algorithm: { ...this.algorithm,
      seed: this.algorithmDefaults.seed,
      pilot: { ...this.pilotParameters, enabled_mechanisms: mechanisms },
      flow_matching: { ...this.flowMatchingParameters, mode: this.tensorPilot ? "auto" : "off" },
    } }).task(sceneName, experimentName, frame);
  }

  static fromTask(task: Record<string, unknown>): RoutingEdit {
    const edit = new RoutingEdit();
    if (task.terrain_classification_mode === "disk_max_slope" || task.terrain_classification_mode === "dem_semantic_fusion") {
      edit.terrainClassificationMode = task.terrain_classification_mode;
    } else if (task.terrain_classification_mode !== undefined) {
      throw new Error("选线配置的山地/平地判定口径无效。");
    }
    if (task.terrain_options != null && (!isTerrainOptions(task.terrain_options) ||
        edit.terrainClassificationMode !== "dem_semantic_fusion")) throw new Error("案例的地形参数无效。");
    edit.terrainOptions = task.terrain_options ?? null;
    if (task.engineering_rules_version === 1) {
      if (!validVoltage(task.voltage_kv) || !validIcingPeriod(task.icing_return_period_years) ||
        typeof task.highrise_clearance_m !== "number" || !Number.isFinite(task.highrise_clearance_m) || task.highrise_clearance_m < 0)
        throw new Error("案例的电压等级、覆冰重现期或楼群退距无效。");
      if (task.icing_cost_multipliers != null) {
        if (!isIcingMultipliers(task.icing_cost_multipliers)) throw new Error("案例的覆冰计价表无效。");
        edit.icingMultipliers = task.icing_cost_multipliers;
      }
      edit.voltage = task.voltage_kv;
      edit.icingPeriod = task.icing_return_period_years;
      edit.highriseClearance = String(task.highrise_clearance_m);
      if (typeof task.icing_map_version === "string" && isIcingThresholds(task.icing_thresholds_m)) {
        edit.icingSnapshot = {icing_map_version:task.icing_map_version, icing_thresholds_m:task.icing_thresholds_m};
      }
    }
    for (const which of ["start", "end"] as const) {
      const point = task[which] as LngLat;
      if (!point || !Number.isFinite(point.lng) || !Number.isFinite(point.lat)) throw new Error("选线配置的接入点无效。");
      edit[which] = { lng: String(point.lng), lat: String(point.lat) };
    }
    if (task.checkpoint != null) {
      const cp = task.checkpoint as { entry?: LngLat; exit?: LngLat };
      if (!cp || !cp.entry || !cp.exit
          || !Number.isFinite(cp.entry.lng) || !Number.isFinite(cp.entry.lat)
          || !Number.isFinite(cp.exit.lng) || !Number.isFinite(cp.exit.lat)) {
        throw new Error("选线配置的卡口塔位坐标无效。");
      }
      edit.checkpoint = {
        entry: { lng: String(cp.entry.lng), lat: String(cp.entry.lat) },
        exit: { lng: String(cp.exit.lng), lat: String(cp.exit.lat) },
      };
    }
    for (const name of Object.keys(edit.values) as RoutingFields[]) {
      if ((["water_setback_m", "parallel_line_clearance_m", "parallel_line_angle_deg"].includes(name) || name in PRICING_LABELS) && task[name] === undefined) continue;
      if (typeof task[name] !== "number" || !Number.isFinite(task[name])) throw new Error(`选线配置的${ROUTING_FIELD_LABELS[name]}无效。`);
      edit.values[name] = String(task[name]);
    }
    if (!task.algorithm || typeof task.algorithm !== "object" || Array.isArray(task.algorithm)) throw new Error("选线算法配置无效。");
    edit.algorithm = { ...task.algorithm as Record<string, unknown> };
    edit.algorithmDefaults = { ...edit.algorithm };
    for (const kind of ["no_tower", "no_cross"] as const) {
      const rings = task[`${kind}_zones`] as number[][][] | undefined;
      if (rings !== undefined && (!Array.isArray(rings) || rings.some((ring) => !Array.isArray(ring)
        || ring.some((point) => !Array.isArray(point) || point.length !== 2 || !point.every(Number.isFinite))))) {
        throw new Error("选线配置的区域坐标无效。");
      }
      for (const ring of rings ?? []) edit.regions.push({ kind, points: ring.map(([x, y]) => ({ x, y })) });
    }
    const lines = task.existing_power_lines;
    if (lines !== undefined) {
      if (!Array.isArray(lines)) throw new Error("既有输电线路配置无效。");
      const seen = new Set<string>();
      for (const line of lines) {
        if (!line || typeof line.id !== "string" || !line.id || seen.has(line.id)) {
          throw new Error("既有输电线路配置无效。");
        }
        seen.add(line.id);
        if (line.id.startsWith("favorite-route:")) continue;
        const points = line.points as number[][] | undefined;
        if (!Array.isArray(points) || points.length < 2
          || points.some((point) => !Array.isArray(point) || point.length !== 2 || !point.every(Number.isFinite))) {
          throw new Error("既有输电线路配置无效。");
        }
        edit.existingLines.push({ id: line.id, points: points.map(([x, y]) => ({ x, y })) });
      }
    }
    if (task.building_clearance_filter_m != null && task.building_clearance_target_m != null) throw new Error("建筑净距模式冲突。");
    const target = task.building_clearance_filter_m ?? task.building_clearance_target_m;
    edit.buildingClearanceMode = task.building_clearance_filter_m != null ? "filter" : target == null ? "off" : "objective";
    if (target != null && (typeof target !== "number" || !Number.isFinite(target) || target <= 0)) throw new Error("建筑期望退距无效。");
    edit.buildingClearance = String(target ?? "");
    if (task.existing_line_crossing_buffer_m !== undefined) {
      if (typeof task.existing_line_crossing_buffer_m !== "number" || !Number.isFinite(task.existing_line_crossing_buffer_m)
        || task.existing_line_crossing_buffer_m < 0) throw new Error("既有线路跨越影响距离无效。");
      edit.existingLineBuffer = String(task.existing_line_crossing_buffer_m);
    }
    return edit;
  }
}

/** Drop a repeated click, then require an open polyline inside the scene. */
export function commitExistingLine(points: readonly LocalPoint[], frame: SiteFrame): LocalPoint[] {
  const kept: LocalPoint[] = [];
  for (const point of points) {
    if (!Number.isFinite(point.x) || !Number.isFinite(point.y) || !frame.inside(point)) {
      throw new Error("请在当前场景范围内绘制既有线路。");
    }
    const last = kept.at(-1);
    if (last && last.x === point.x && last.y === point.y) continue;
    kept.push({ x: point.x, y: point.y });
  }
  if (kept.length < 2) throw new Error("既有线路至少需要两个不同的顶点。");
  return kept;
}

export type ComputeGpu = { index: number; name: string; total_memory_mib: number };
export type ComputeInventory = { logical_cpus: number; available_cpus: number; cpu_quota: number | null;
  cuda: boolean; gpus: ComputeGpu[] };

export function normalizeDevices(value: unknown): string[] {
  const items = Array.isArray(value) ? value : typeof value === "string" ? value.split(",") : [];
  return items.map((item) => String(item).trim()).filter(Boolean);
}

export function workerAlgorithmDefaults(defaults: Record<string, unknown>, inventory: ComputeInventory): Record<string, unknown> {
  const gpu = inventory.cuda && defaults.evolution_backend === "tensor" && defaults.evaluation_backend === "tensor"
    ? inventory.gpus[0] : undefined;
  return { ...defaults, devices: [gpu ? `cuda:${gpu.index}` : "cpu"],
    cpu_threads: defaultCpuThreads(Number(defaults.cpu_threads), inventory.available_cpus) };
}

export function defaultCpuThreads(configured: number, available: number): number {
  return Math.max(1, Math.min(configured, available));
}

function gpuOptionLabel(group: ComputeGpu[]): string {
  if (group.length === 1) return `GPU ${group[0].index} — ${group[0].name}`;
  const names = new Set(group.map((gpu) => gpu.name));
  const indexes = group.map((gpu) => gpu.index).join("+");
  return names.size === 1 ? `GPU ${indexes} — ${[...names][0]}` : `GPU ${indexes}`;
}

function gpuGroups(gpus: ComputeGpu[]): ComputeGpu[][] {
  const ordered = [...gpus].sort((left, right) => left.index - right.index);
  if (ordered.length > 6) return [...ordered.map((gpu) => [gpu]), ordered];
  const groups: ComputeGpu[][] = [];
  for (let mask = 1; mask < (1 << ordered.length); mask += 1) {
    groups.push(ordered.filter((_, index) => mask & (1 << index)));
  }
  return groups.sort((left, right) => left.length - right.length || left[0].index - right[0].index);
}

export function deviceChoices(inventory: ComputeInventory, gpuAllowed: boolean, current: string[]): { value: string; label: string }[] {
  const cpu = { value: "cpu", label: `CPU（${inventory.logical_cpus}逻辑核心）` };
  const groups = gpuAllowed && inventory.cuda ? gpuGroups(inventory.gpus) : [];
  const choices = [cpu, ...groups.map((group) => ({ value: group.map((gpu) => `cuda:${gpu.index}`).join(","), label: gpuOptionLabel(group) }))];
  const key = current.join(",");
  if (key && !choices.some((choice) => choice.value === key)) choices.push({ value: key, label: current.join("、") });
  return choices;
}

export function routingRunCheck(algorithm: Record<string, unknown>, inventory: ComputeInventory | null): string | null {
  const devices = normalizeDevices(algorithm.devices);
  if (!devices.length || new Set(devices).size !== devices.length || devices.includes("cpu") && devices.length > 1
    || devices.some((device) => device !== "cpu" && !/^cuda:[0-9]+$/.test(device))) {
    return "计算设备须为单独的 CPU，或若干不重复的 GPU。";
  }
  const threads = typeof algorithm.cpu_threads === "number" ? algorithm.cpu_threads : Number(algorithm.cpu_threads);
  if (!Number.isInteger(threads) || threads < 1) return "CPU计算线程数须为不小于 1 的整数。";
  if (!inventory) return null;
  if (threads > inventory.available_cpus) return `CPU计算线程数须为 1 到 ${inventory.available_cpus} 的整数。`;
  const present = new Set(["cpu", ...inventory.gpus.map((gpu) => `cuda:${gpu.index}`)]);
  const missing = devices.filter((device) => !present.has(device));
  if (missing.length) return `当前计算环境没有设备 ${missing.join("、")}，请重新选择计算设备后再运行。`;
  if ((algorithm.evolution_backend !== "tensor" || algorithm.evaluation_backend !== "tensor") && devices.some((device) => device !== "cpu")) {
    return "当前演化与评价后端只能使用 CPU。";
  }
  return null;
}

export function nextExistingLineId(lines: readonly { id: string }[]): string {
  const used = new Set(lines.map((line) => line.id));
  let index = lines.length + 1;
  let id = `existing-line-${String(index).padStart(3, "0")}`;
  while (used.has(id)) {
    index += 1;
    id = `existing-line-${String(index).padStart(3, "0")}`;
  }
  return id;
}
