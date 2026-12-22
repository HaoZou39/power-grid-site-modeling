import type { RoutingJobFeedback } from "./routing_search.js";
import type { RoutingEdit, SavedRoutingRegion } from "../routing/routing_edit.js";
import type { RoutingSolution } from "../routing/routing_result.js";
import type { AgentChatMessage } from "./agent_api.js";
import type { RoutingPreference } from "./routing_preference.js";
import type { RoutingInspection } from "../routing/routing_layer.js";
import { routeMetricsPending, routingMetricValue } from "../routing/routing_result.js";

/** Inspection data can be attached to a message. Launch validation uses the live workspace snapshot. */
export function routingContext(input: {
  sceneName: string;
  edit: RoutingEdit;
  regions?: readonly SavedRoutingRegion[];
  selected: RoutingSolution | null;
  resultStale: boolean;
  jobStatus: string | null;
  clusterReview?: { active: number | null; candidates: number | null; selected_for_review: number | null; needs_review: boolean };
  regionVisibility: { no_tower: boolean; no_cross: boolean };
}) {
  const { edit, selected } = input;
  const regions = (input.regions ?? edit.regions).map(region => {
    const id = "id" in region ? region.id : undefined;
    if (region.kind === "building_cluster") return { id, kind: region.kind, source: "building_cluster",
      rules: ["no_tower", "no_cross"], points: region.points, holes: region.holes };
    return { id, kind: region.kind, source: "hand_drawn", rules: [region.kind], points: region.points };
  });
  return {
    scene_name: input.sceneName,
    coordinates: "WGS84 经度和纬度，空字符串表示尚未填写",
    start: { ...edit.start }, end: { ...edit.end },
    constraints: { ...edit.values },
    building_clearance_target_m: edit.clearanceMode === "objective" && edit.buildingClearance ? Number(edit.buildingClearance) : null,
    building_clearance_filter_m: edit.clearanceMode === "filter" && edit.buildingClearance ? Number(edit.buildingClearance) : null,
    algorithm: edit.algorithm,
    existing_line_count: edit.existingLines.length,
    no_tower_count: regions.filter(region => region.rules.includes("no_tower")).length,
    no_cross_count: regions.filter(region => region.rules.includes("no_cross")).length,
    region_visibility: { ...input.regionVisibility },
    building_clusters: input.clusterReview,
    regions_local_m: regions,
    job_status: input.jobStatus,
    selected_route: selected ? pendingRouteContext(selected, input.resultStale) : null,
    objective_units: { tower_investment_wan: "万元", length_3d_m: "米", ...(selected?.objectives && "bend_sum_rad" in selected.objectives ? { bend_sum_rad: "弧度" } : {}), crossing_3d_m: "米", ...((edit.existingLines.length || selected?.objectives?.existing_line_crossing_count != null) ? { existing_line_crossing_count: "次" } : {}), ...(selected?.objectives?.building_clearance_deficit_m != null ? { building_clearance_deficit_m: "米" } : {}) },
    clearance_status: "净空未校核",
  };
}

function pendingRouteContext(route: RoutingSolution, resultStale: boolean) {
  const pending = routeMetricsPending(route);
  return {
    id: route.id,
    metrics_pending: pending,
    tortuosity_k: routingMetricValue(route, "tortuosity_k"),
    manual_edit_pending_evaluation: !!route.manual_edit_pending_evaluation,
    is_feasible: pending ? null : route.is_feasible,
    is_pareto: pending ? null : route.is_pareto,
    objectives: pending ? Object.fromEntries(Object.entries(route.objectives).map(([key, value]) => [key, key === "tower_count" ? value : null])) : route.objectives,
    points_local_m: route.points,
    building_clearance: pending ? undefined : route.building_clearance,
    min_building_clearance_m: pending ? undefined : route.min_building_clearance_m,
    existing_line_crossing_count: pending ? undefined : route.existing_line_crossing_count,
    max_turn_deg: pending ? undefined : route.max_turn_deg, max_turn_tower: pending ? undefined : route.max_turn_tower,
    spans: pending ? route.spans.map((span) => ({ horizontal_m: span.horizontal_m, length_3d_m: null, crossing_3d_m: null })) : route.spans,
    turns_deg: pending ? [] : route.turns_deg,
    tower_ranges_m: pending ? [] : route.tower_ranges_m,
    terrain_refinement: pending ? undefined : route.terrain_refinement,
    tower_costs: pending ? [] : route.tower_costs,
    tower_slopes_deg: pending ? [] : route.tower_slopes_deg,
    violations: pending ? null : route.violations,
    violation_details: pending ? null : route.violation_details ?? null,
    result_stale: resultStale,
  };
}

export type RoutingAssistantContext = ReturnType<typeof routingContext>;

export function routingAttachment(context: RoutingAssistantContext, target: RoutingInspection) {
  // Freeze the visible result and clicked object even if the user changes selection before sending.
  return JSON.parse(JSON.stringify({ ...context, inspected_target: {
    kind: target.kind, point_index: target.pointIndex, span_index: target.spanIndex, endpoint: target.endpoint,
  } })) as RoutingAssistantContext & { inspected_target: { kind: string; point_index?: number; span_index?: number; endpoint?: string } };
}

/** Add current data to the request only; keep the user's visible message unchanged. */
export function routingMessages(messages: readonly AgentChatMessage[], context: RoutingAssistantContext, preference: RoutingPreference | null = null, job: RoutingJobFeedback | null = null): AgentChatMessage[] {
  if (!messages.length || messages[messages.length - 1].role !== "user") return [...messages];
  const last = messages[messages.length - 1];
  const activePreference = preference && context.building_clearance_target_m == null
    ? { tower_investment_wan: preference.tower_investment_wan, length_3d_m: preference.length_3d_m, crossing_3d_m: preference.crossing_3d_m }
    : preference;
  return [...messages.slice(0, -1), {
    role: "user",
    content: `${last.content}\n\n【界面提供的当前选线信息，仅供本次对话参考】\n${JSON.stringify(context)}\n${job ? `当前选线任务：${job.text}\n` : ""}${preference ? `用户设置的选线目标重要程度（0 为不关注，5 为最看重）：${JSON.stringify(activePreference)}。仅供解释和讨论，不会改变搜索或自动排序。\n` : ""}inspected_target 如存在则为用户附上的点击对象，其中 point_index 和 span_index 从 0 开始。新增塔按 point_index 减一读取 tower_ranges_m（当前塔基高差，米）及 tower_slopes_deg（最大坡度，度），缺值表示暂无数据。附件保存点击时的快照。走廊概览和线路表默认全选并显示当前保留线路，取消全选后只显示再勾选的线路；没有改过勾选时筛选仍更新地图。标题中的方案数量是普通文本，点击不改变显示。线路表「全选」与「只看前十」互斥，只控制地图显示；保留不足十条时仍按模式互斥。「全选」不绕过全局曲折系数上限。「只看前十」按当前排序和筛选显示前十条保留线路，不受分页影响。手动案例还保留重评后不可行的线路；用户点击线路或塔位时，详情卡顶部说明本次评价的不可行原因，地图标红相应塔位和档段。解释原因时依据 violation_details 或历史报告的 violations。待重评或评价失败时提示当前状态。未达到净距筛选条件单独说明。可行线路可加入对比。对比图的基础轴是线路曲折系数 K、杆塔造价估算（万元）、线路长度和跨越长度。各轴按全部可行线路分别归一化，线越低表示该项越小。选线结果表的指标表头直接切换升序、降序和载入顺序（按载入时编号排列，保留筛选条件），每次排序即时写入轮次；当前指标表头保留小滑条，点击或拖动时在上方展开放大的完整分布明细，随指标和区间实时更新。轮次记录保留修改、移除、撤销和清空，并用上移、下移按钮调整顺序；表头不再支持拖动换序。选线列表中的选中和对比项不置顶，按当前排序及分页显示，不补入其他显示档的线路；列表与 CSV 使用数字编号，详情和对比图的“线路 X”使用同一编号；JSON 和案例持久化 number，重开或筛选不重新编号，原始 route id 只用于内部关联；选址与选线之间切换保留各自筛选并隐藏非活动浮层；新任务的筛选方案从每基新增塔的原坐标逐圈向外找较平位置，优先降低每基塔自身占地内的高差。线路详情可点开当前塔基高差最大的塔，塔位详情可比较生成前后高差、水平位移与当前最大坡度。建筑净距可关闭、作为第四目标，或在搜索后从全部可行候选中按门槛筛选。有既有线路时，交叉次数是独立的最小化目标，精修的每次移动都保持或降低次数。结果表可按次数升序和整数上限筛选。结果表的「最小建筑净距（m）」可按实际净距排序或输入任意米数筛选。第四目标按最靠近已识别建筑的中间塔计算，塔基外缘达标后缺口为零。总览可设置曲折系数上限，默认不限。各走廊分别保留轮次、排序和区间，并与总览上限取交集。另存当前实验和 CSV 导出包含生成时筛选方案目录中的全部未删除候选及各自的筛选状态；场景、楼群或共享电力线版本和工程约束变化后，可在工作栏重评生成时筛选方案目录中的全部代表线路，不受当前走廊、分页、临时筛选或地图显示影响；没有筛选清单的历史案例仍评价当前工作区线路。结束塔位编辑会重评该线。violation_details 是当前评价给出的塔位和档段约束违反，塔号从 1 计新增塔、不含起终点，档号从起点连接段起算；没有该字段时只能依据 violations 汇总。待评价时这两项为空。请求错误和评价失败不是工程约束违反。完成评价后，普通另存使用当前约束与几何匹配的报告。地图默认显示全部保留项；结果栏角落的「只看前十」与「全部方案」互斥，分别显示保留项前十、当前结果范围的所有候选（包括筛除项），都不勾选时显示全部保留项，不改变筛选、列表或保存范围。文件栏可另存当前实验、导出 CSV 或导出 PNG。保存前完成待评价线路的重评。案例保存全部候选、各走廊的条件和当前打开的走廊，重新导入可继续调整。助手不能查看或代为操作这些筛选与保存。选址和选线都可通过地图左上角的透明「优化参数设置」按钮展开或收起下方的工作栏。地图右上角的「定位选线区」回到选线范围。楼群避让从场景建筑类别生成候选。用户在此工作栏核对预览并确认后，选中范围同时禁跨、禁落塔。building_clusters.active 表示场景当前生效数，selected_for_review 是待确认勾选数。选线禁区清单和 regions_local_m 都只含生效区域。楼群保留内部空地，每片同时计入禁塔、禁跨。新版工程规则按所选电压检查每一档线路中心线与已确认高层楼群的净距。边导线风偏净距单独待核。场景已保存电压等级时沿用该电压，否则默认 110 kV；覆冰重现期从场景读取，没有保存值时默认 30 年。保存本场景工程参数或提交选线后写入该场景的电压和重现期。加载历史案例不改写场景已保存的电压。新任务使用「设置 → 默认参数」保存的该电压覆冰系数；逐塔预算为场景基础塔价乘冰厚和塔型对应系数。icing_cost_provisional 为 true 的费用为暂估，历史报告按其快照解释。可在清单或用橡皮擦点击并确认删除，同时解除该楼群的两条规则。用户可通过编辑工具绘制两类区域；已有线路时必须先清空线路才能调整起终点。自动结果保存在后端，用户点击文件里的另存当前实验才能创建案例。助手可在用户确认后代为启动选线。清空线路、绘制区域和手动另存由用户在地图完成。区域和线路点使用场景局部米坐标，x 向东、y 向南。兼容快照中的建筑尺寸、站址策略与选址方案不适用于选线。result_stale 为 true 时，线路指标属于修改前的配置。`,
  }];
}
