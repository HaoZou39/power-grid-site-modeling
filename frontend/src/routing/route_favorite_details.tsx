import {useEffect, useState} from "react";
import {getRouteFavorite} from "../api";
import {type FavoriteSnapshot, type RelaxationRecord, type RouteFavorite, type RouteFavoriteDetail} from "./route_favorites";
import {TOWER_COST_SCOPE, investmentText, provisionalBudgetNote, towerName, buildingClearanceText, formatFinite, maxTurnText, routingMetricValue, routingViolationLines, visibleSpanColumns} from "./routing_result";
import {icingDetails, worstTowerRelief} from "./routing_hover";
import {RoutingSpanTable} from "./routing_span_table";
import type {useRouteFavorites} from "./use_route_favorites";

function value(v: unknown, unit: string, digits = 2) {
  const text = formatFinite(v, digits);
  return text ? `${text} ${unit}` : "未记录";
}

function EngineeringReport({snapshot}: {snapshot: FavoriteSnapshot}) {
  const {report, parameters} = snapshot;
  const reasons = routingViolationLines(report, parameters);
  const worst = worstTowerRelief(report);
  const turn = maxTurnText(report);
  const terrain = report.terrain_refinement;
  const spans = report.spans ?? [];
  const relaxation = parameters.relaxation as RelaxationRecord | undefined;
  return <section className="favorite-engineering" aria-label="收藏线路工程属性">
    <strong>保存的工程评价 · {report.is_feasible ? "可行" : "不可行"}{relaxation && " · 放宽条件"}</strong>
    {relaxation && <p>放宽探索所得：楼群退距原为 {value(relaxation.original_highrise_clearance_m, "m")}，道路退距原为 {value(relaxation.original_road_setback_m, "m")}。下方「可行」按放宽后的值评价。</p>}
    {!report.is_feasible && <ul>{(reasons.length ? reasons : ["原报告未记录具体原因。"]).map(line => <li key={line}>{line}</li>)}</ul>}
    <dl>
      {parameters.engineering_rules_version === 1 && <><dt>电压等级</dt><dd>{String(parameters.voltage_kv)} kV</dd><dt>楼群中心线退距</dt><dd>{value(parameters.highrise_clearance_m, "m")}</dd><dt>边导线净距</dt><dd>待核</dd><dt>覆冰重现期</dt><dd>{String(parameters.icing_return_period_years)} 年</dd></>}
      <dt>杆塔造价估算（万元）</dt><dd>{investmentText(report)}{provisionalBudgetNote(report)}</dd>
      <dt>新增塔位</dt><dd>{report.points.length - 2} 基</dd>
      <dt>线路长度</dt><dd>{value(report.objectives.length_3d_m, "m")}</dd>
      <dt>跨越长度</dt><dd>{value(report.objectives.crossing_3d_m, "m")}</dd>
      <dt>线路曲折系数 K</dt><dd>{formatFinite(routingMetricValue(report, "tortuosity_k"), 3) || "未记录"}</dd>
      <dt>既有线路交叉</dt><dd>{value(routingMetricValue(report, "existing_line_crossing_count"), "次", 0)}</dd>
      {report.existing_line_crossing_length_m != null && <><dt>既有线路影响带长度</dt><dd>{value(report.existing_line_crossing_length_m, "m")}</dd></>}
      <dt>最近建筑净距</dt><dd>{typeof report.min_building_clearance_m === "number"
        ? value(report.min_building_clearance_m, "m") : buildingClearanceText(report)}</dd>
      {parameters.tower_radius_m != null && <><dt>塔基控制半径</dt><dd>{value(parameters.tower_radius_m, "m")}</dd></>}
      {parameters.water_setback_m != null && <><dt>塔基外缘要求的水体退距</dt><dd>{value(parameters.water_setback_m, "m")}</dd></>}
      {parameters.parallel_line_clearance_m != null && <><dt>既有线路并行退距</dt><dd>{value(parameters.parallel_line_clearance_m, "m")}</dd></>}
      {parameters.parallel_line_angle_deg != null && <><dt>并行判定夹角</dt><dd>{value(parameters.parallel_line_angle_deg, "°")}</dd></>}
    </dl>
    {"tower_investment_wan" in report.objectives && <p className="hud-note">{TOWER_COST_SCOPE}</p>}
    {turn && <p>{turn}</p>}
    {worst && <p>{worst.partial ? "已评价塔位中最大高差" : "最大塔基高差"} {value(worst.rangeM, "m")}（第 {worst.number} 基塔）</p>}
    {report.points.length > 2 && <details><summary>逐塔指标</summary><table>
      <thead><tr><th>塔号</th><th>海拔 m</th><th>塔基高差 m</th><th>最大坡度 °</th><th>转角 °</th><th>塔型</th><th>基础单价（万元）</th><th>计入造价（万元）</th>{parameters.engineering_rules_version === 1 && <th>逐塔覆冰</th>}</tr></thead>
      <tbody>{report.points.slice(1,-1).map((p,i) => <tr key={i}><td>{i+1}{p.fixed_checkpoint ? "（卡口固定）" : ""}</td><td>{formatFinite(p.z,2)}</td>
        <td>{formatFinite(report.tower_ranges_m?.[i],2)}</td><td>{formatFinite(report.tower_slopes_deg?.[i])}</td>
        <td>{formatFinite(report.turns_deg?.[i])}</td><td>{report.tower_costs?.[i] ? towerName(report.tower_costs[i]) : "未按塔型计价"}</td>
        <td>{report.tower_costs?.[i]?.base_wan ?? "—"}</td><td>{report.tower_costs?.[i]?.investment_wan ?? "—"}</td>{parameters.engineering_rules_version === 1 && <td>{icingDetails(report.tower_costs?.[i]).join(" · ")}</td>}</tr>)}</tbody></table></details>}
    {terrain && <details><summary>塔基微调记录</summary><table>
      <thead><tr><th>塔号</th><th>原高差 m</th><th>调整后高差 m</th><th>平移 m</th></tr></thead>
      <tbody>{report.points.slice(1,-1).map((_,i) => <tr key={i}><td>{i+1}</td>
        <td>{formatFinite(terrain.tower_ranges_before_m?.[i],2)}</td><td>{formatFinite(terrain.tower_ranges_after_m?.[i],2)}</td>
        <td>{formatFinite(terrain.tower_displacements_m?.[i],2)}</td></tr>)}</tbody></table></details>}
    {visibleSpanColumns(spans).length > 0 && <details><summary>逐档指标</summary><RoutingSpanTable spans={spans} /></details>}
  </section>;
}

function RouteFavoriteDetails({item}: {item: RouteFavorite}) {
  const [detail, setDetail] = useState<RouteFavoriteDetail | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setDetail(null); setError("");
    void getRouteFavorite(item.scene_id, item.id, abort.signal)
      .then(result => { if (!abort.signal.aborted) setDetail(result); })
      .catch(reason => { if (!abort.signal.aborted) setError(reason instanceof Error ? reason.message : String(reason)); });
    return () => abort.abort();
  }, [item.scene_id, item.id, item.points, item.geometry_hash, attempt]);
  return <>
    {error ? <p role="alert">{error} <button type="button" onClick={() => setAttempt(attempt + 1)}>重新读取属性</button></p>
      : !detail ? <p role="status">正在读取工程属性…</p>
      : detail.snapshot ? <><EngineeringReport snapshot={detail.snapshot} />
        <p className="hud-note">收藏更新时间 <time dateTime={detail.updated_at ?? detail.created_at}>{new Date(detail.updated_at ?? detail.created_at).toLocaleString("zh-CN")}</time></p></>
      : <p>这条收藏只保存了坐标，未找到与塔位吻合的完整工程报告。</p>}
    <details><summary>线路坐标</summary>{(detail?.points ?? item.points).map((p,i) =>
      <p key={i}>{i + 1}：{p.lng.toFixed(7)}, {p.lat.toFixed(7)}</p>)}</details>
  </>;
}

export function RouteFavoritesList({favorites, readOnly}: {favorites: ReturnType<typeof useRouteFavorites>; readOnly: boolean}) {
  if (!favorites.favorites.length && !favorites.loading && !favorites.saving && !favorites.error) return null;
  const locked = readOnly || favorites.saving;
  return <section className="routing-favorites" aria-label="已收藏线路">
    {favorites.loading && <p role="status">正在加载收藏线路…</p>}
    {favorites.saving && <p role="status">正在保存收藏线路…</p>}
    {favorites.error && <p role="alert">{favorites.error} <button type="button" onClick={favorites.retry}>重新加载</button></p>}
    {favorites.favorites.map((item, index) => {
      const open = favorites.selectedId === item.id;
      const outside = favorites.local.find(line => line.id === `favorite-route:${item.id}`)?.outside;
      return <article key={item.id}>
        <button type="button" aria-expanded={open} onClick={() => favorites.select(open ? null : item.id)}>
          收藏线路 {index + 1}{outside ? "（当前范围外）" : ""}
        </button>
        {open && <>
          <p className="hud-note">已永久保存 · {item.as_existing_line ? "作为既有输电线路参与后续计算" : "地图上画虚线，不参与约束"}</p>
          <label className="hud-check">
            <input type="checkbox" checked={item.as_existing_line} disabled={locked}
              onChange={event => void favorites.setExistingLine(item.id, event.target.checked)} />
            作为既有输电线路参与选线和重评
          </label>
          <RouteFavoriteDetails item={item} />
          <div className="hud-actions">
            <button type="button" disabled={locked} onClick={() => favorites.confirmDelete
              ? void favorites.remove(item.id) : favorites.setConfirmDelete(true)}>
              {favorites.confirmDelete ? "确认取消" : "取消收藏"}
            </button>
            {favorites.confirmDelete && <button type="button" disabled={locked} onClick={() => favorites.setConfirmDelete(false)}>取消</button>}
            <button type="button" onClick={() => favorites.select(null)}>收起</button>
          </div>
        </>}
      </article>;
    })}
  </section>;
}
