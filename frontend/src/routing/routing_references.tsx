import type { RoutingController } from "./use_routing_controller";
import type { RoutingReference, RoutingRelaxation, RoutingSolution, RoutingViolationDetail } from "./routing_result";
import { routingEndpointNotice } from "./routing_result";
import "./routing_references.css";

type State = Pick<RoutingController, "referenceIndex" | "setReferenceIndex" | "referenceStale" | "locateRegion" | "resultSummary"
  | "resultTask" | "startRelaxation" | "relaxationBlockedReason">;
const blocked: Record<string, string> = {
  building: "建筑", road: "道路控制区", water: "水域", land: "禁落塔地块", zone: "禁落塔区", existing_line: "既有线路保护范围",
};

function measure(value?: number | null) {
  if (value == null) return "—";
  return value > 0 && value < .01 ? "不足 0.01" : String(Number(value.toFixed(2)));
}

export function describe(issue: RoutingViolationDetail): string {
  const meters = (n?: number) => measure(n) + " 米";
  switch (issue.kind) {
    case "blocked": {
      const causes = issue.blocked_by?.map(k => blocked[k] ?? k) ?? [];
      const water = issue.water_gap_m == null ? "" : `距水域 ${meters(issue.water_gap_m)}，要求 ${meters(issue.limit_m)}`;
      return [causes.length ? `塔基进入${causes.join("、")}` : "", water].filter(Boolean).join("，") || "塔基进入禁落塔范围";
    }
    case "forbidden_crossing": return "导线触及或穿过禁跨区";
    case "highrise_clearance":
    case "parallel_clearance": {
      const name = issue.kind === "highrise_clearance" ? "楼群" : "既有平行线";
      if (issue.severe) return `导线触及或穿过楼群，要求退距 ${meters(issue.limit_m)}`;
      return `距${name} ${meters(issue.gap_m)}，要求 ${meters(issue.limit_m)}，还差 ${meters(issue.shortfall_m)}`;
    }
    case "span_excess": return `档距 ${meters(issue.length_m)}，超过上限 ${meters(issue.shortfall_m)}`;
    case "turn_excess": return `转角 ${measure(issue.angle_deg)}°，超过上限 ${measure(issue.shortfall_deg)}°`;
    case "tower_overlap": return `塔基重叠 ${meters(issue.overlap_m)}`;
    default: return "位置或高程无效";
  }
}

function ReferenceDetails({ item, state }: { item: RoutingReference; state: State }) {
  const { points, violation_details, objectives } = item.route;
  const trial = item.kind === "relocated";
  const point = points[trial && item.endpoint === "start" ? 0 : points.length - 1];
  return <>
    {trial ? <div className="reference-trial">
      <strong>仅试移{item.endpoint === "start" ? "起点" : "终点"} {measure(item.distance_m)} 米后通过整线复核</strong>
      <button type="button" onClick={() => state.locateRegion([item.original, point])} title="定位原接入点与试移点">
        <span>试移位置 · WGS84</span><span>定位 ↗</span>
        <b>{point.longitude_deg?.toFixed(9)}, {point.latitude_deg?.toFixed(9)}</b>
      </button>
      <p>白色虚线表示位移，青色为试移线路。原任务保持不变。试到的距离未必最小，接入位置仍需现场确认。</p>
    </div> : <>
      <strong className={item.severe_count ? "reference-alert" : "reference-caution"}>
        不可行 · {item.locations} 处冲突{item.severe_count > 0 && `，其中 ${item.severe_count} 处严重`}
      </strong>
      <div className="reference-issues">
        {violation_details?.map((d, i) => {
          const positions = d.span ? points.slice(d.span - 1, d.span + 1) : (d.towers ?? [d.tower!]).map(n => points[n]);
          const label = d.span ? `第 ${d.span} 档` : `第 ${d.towers?.join("、") ?? d.tower} 基塔`;
          return <button type="button" key={i} title="在地图上定位冲突" data-severe={d.severe}
            onClick={() => state.locateRegion(positions)}>
            <b>{label}{d.severe && " · 严重"}</b><span>定位 ↗</span>
            <span>{describe(d)}</span>
          </button>;
        })}
      </div>
      <p>黄色为参考线，红色标出冲突。请核对对应位置的边界和塔位，调整后重新选线。</p>
    </>}
    <div className="reference-metrics">
      <span>杆塔造价估算 <b>{measure(objectives.tower_investment_wan)} 万元</b></span>
      <span>线长 <b>{(objectives.length_3d_m / 1000).toFixed(2)} 公里</b></span>
      <span><b>{points.length - 2}</b> 基塔</span>
    </div>
    <div className="reference-actions">
      <button type="button" onClick={() => state.locateRegion(points)}>查看全线</button>
      <button type="button" onClick={() => state.setReferenceIndex(null)}>隐藏参考线</button>
    </div>
  </>;
}

const OUTCOMES: Record<string, string> = {
  disconnected: "已证明接不通", not_found: "限时试探内未找到可行线", endpoint_unreachable: "起终点无法接入", source_task: "原任务未找到可行线",
};

export function RelaxationNotice({ relaxation: r, selected }: { relaxation: RoutingRelaxation; selected: RoutingSolution | null }) {
  if (r.cap_m === null) return <section className="routing-relaxation" aria-label="放宽探索结果">
    <strong>放宽探索：楼群与道路退距都降到 0 米仍未找到可行线</strong>
    <p>阻碍不在这两项退距上。请检查禁落塔区、水域、档距或转角等其他条件。</p>
  </section>;
  const issues = selected?.original_issues;
  return <section className="routing-relaxation" aria-label="放宽探索结果">
    <strong>放宽条件下的方案，未达原标准</strong>
    <p>楼群退距 {measure(r.original_highrise_clearance_m)} → {measure(r.highrise_clearance_m)} 米，道路退距 {measure(r.original_road_setback_m)} → {measure(r.road_setback_m)} 米。
      {r.stricter && `再收紧到 ${measure(r.stricter.cap_m)} 米时${OUTCOMES[r.stricter.outcome] ?? r.stricter.outcome}。`}</p>
    <p>该上限按 {measure(r.step_m)} 米一档二分试探得到，是保守上限：更严的值不一定接不通，限时未找到不等于无解。</p>
    {selected && !issues && <p>所选线路的塔位或评价已更新，原标准下的差额未重新计算。</p>}
    {issues && (issues.feasible ? <p>所选线路按原标准也满足要求。</p> : <details>
      <summary>所选线路按原标准有 {issues.locations} 处不满足{issues.severe_count > 0 && `，其中 ${issues.severe_count} 处严重`}</summary>
      <div className="reference-issues">
        {issues.details.map((d, i) => <p key={i}>{d.span ? `第 ${d.span} 档` : `第 ${d.towers?.join("、") ?? d.tower} 基塔`}：{describe(d)}</p>)}
      </div>
    </details>)}
  </section>;
}

export function RoutingReferences({ items, state }: { items: RoutingReference[]; state: State }) {
  const current = state.referenceIndex === null ? null : items[state.referenceIndex];
  const reason = routingEndpointNotice(state.resultSummary) || "本次预算内没有找到可行线路，尚不能判断整个场景无解。";
  if (state.referenceStale) return <p role="status">当前输入已变化或尚未就绪，已隐藏上次的参考线。条件有变时请重新选线。</p>;
  return <section className="routing-references" aria-label="选线参考线">
    <p>{reason}</p>
    {[false, true].map(trial => {
      const choices = items.map((item, i) => ({ item, i })).filter(({ item }) => (item.kind === "relocated") === trial);
      if (!choices.length) return null;
      return <div className="reference-choices" key={String(trial)} data-trial={trial}>
        <span>{trial ? "条件调整" : "原位参考"}</span>
        {choices.map(({ item, i }, j) => <button key={item.route.id} type="button" aria-pressed={item === current}
          onClick={() => state.setReferenceIndex(i)}>
          {item.kind === "near" ? `参考 ${j + 1}` : item.endpoint === "start" ? "试移起点" : "试移终点"}
        </button>)}
      </div>;
    })}
    {current && <ReferenceDetails item={current} state={state} />}
    <small>仅供核查，不参与正式比选或收藏。</small>
    <div className="reference-relax">
      <button type="button" disabled={state.relaxationBlockedReason !== null} title={state.relaxationBlockedReason ?? undefined}
        onClick={() => void state.startRelaxation()}>放宽退距探索</button>
      <p>楼群退距（现为 {measure(state.resultTask?.highrise_clearance_m as number | undefined)} 米）和道路退距（现为 {measure(state.resultTask?.road_setback_m as number | undefined)} 米）一起逐档放宽，
        找出两项都不超过多少米时能接通，再在该档正式选线。结果单独列出并标明未达原标准之处，原任务保持不变。</p>
    </div>
  </section>;
}
