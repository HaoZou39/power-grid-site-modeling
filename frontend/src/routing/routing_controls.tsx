import type { SceneRecord } from "../api";
import { OptimizationPanel } from "../map/optimization_panel";
import { formatElapsedTime, jobElapsedSeconds, JOB_STATUS_LABEL } from "../run_status";
import { PRICING_LABELS, ROUTING_FIELD_LABELS } from "./routing_edit";
import { powerLayerLabel } from "../map/power_lines";
import { RouteFavoritesList } from "./route_favorite_details";
import { TOWER_COST_SCOPE } from "./routing_result";
import { BuildingClusterPanel } from "./building_cluster_panel";
import { RoutingAlgorithmControls } from "./routing_algorithm_controls";
import type { RoutingEdit, RoutingFields } from "./routing_edit";
import type { RoutingController } from "./use_routing_controller";
import { validIcingPeriod, validVoltage } from "./routing_engineering";
import type { ReactNode } from "react";

type Controls = Pick<RoutingController, "edit" | "checkpointLineDistanceM" | "checkpointEligible" | "engineering" | "forkEngineering" | "selectVoltage" | "selectPeriod" | "saveProfile" | "resultTask" | "historicalRules" | "clusters" | "beginClusterReview" | "sharedPower" | "computeInventory" | "pick" | "draft" | "busy" | "endpointsLocked" | "resultRead" | "jobId" | "job" | "error" | "notice" |
  "update" | "beginPick" | "removeRegion" | "removeExistingLine" | "start" | "landuseStartBlocked" | "locateRegion" | "savedRegions" | "outsideRegions" | "regionProblem" | "cancel" | "clearRoutes" | "clearRoutesDisabled" |
  "routeFavorites" | "constraintsPending" | "catalog" | "batchReviewRoutes" | "reviewRoutes" | "reviewJob" | "reviewJobId" | "towerEditRouteId" | "sketchPending">;

export function RoutingControls({ open, onClose, state, scene, landuseBlocked, resizeHandle, buildingMaskControl, terrainControl, children }: {
  open: boolean; onClose: () => void;
  state: Controls; scene: SceneRecord | null;
  landuseBlocked: boolean; buildingMaskControl: ReactNode; terrainControl: ReactNode; resizeHandle?: ReactNode; children?: ReactNode;
}) {
  const { edit, computeInventory, pick, draft, busy, endpointsLocked, resultRead, jobId, job, error, notice, update,
    beginPick, removeRegion, removeExistingLine, start, cancel, clearRoutes, clearRoutesDisabled,
    constraintsPending, catalog, batchReviewRoutes, reviewRoutes, reviewJob, reviewJobId, towerEditRouteId, sketchPending } = state;
  const shownJob = reviewJobId ? reviewJob : job;
  const shownJobId = reviewJobId ?? jobId;
  const reviewingLines = shownJob?.plugin_id === "routing.reevaluate_routes";
  const elapsed = shownJob ? jobElapsedSeconds(shownJob) : null;
  const parameterInputs = (pricing: boolean) => (Object.keys(ROUTING_FIELD_LABELS) as RoutingFields[])
    .filter(name => name !== "mountain_slope_deg" && (name in PRICING_LABELS) === pricing && (name !== "icing_elevation_m" || (state.historicalRules && !edit.voltage)))
    .map(name => <label key={name}>{ROUTING_FIELD_LABELS[name]}
      <input aria-label={ROUTING_FIELD_LABELS[name]} value={edit.values[name]}
        onChange={event => update(edit.copy({ values: { ...edit.values, [name]: event.target.value } }))} />
    </label>);
  return <OptimizationPanel mode="routing" open={open} onClose={onClose} resizeHandle={resizeHandle} footer={children}>
      <RouteFavoritesList favorites={state.routeFavorites} readOnly={busy || !scene?.ready || scene.read_only === true} />
      <fieldset disabled={busy || state.engineering.saving || !scene?.ready || scene.read_only === true}>
        <BuildingClusterPanel buildingMaskControl={buildingMaskControl} clusters={state.clusters} beginReview={state.beginClusterReview} locked={landuseBlocked || busy || !!state.regionProblem} />
        {state.savedRegions.length > 0 && <section className="routing-zone-list" aria-label="选线禁区">
          <strong>选线禁区（{state.savedRegions.length}）</strong>
          <div>{state.savedRegions.map((region, index) => <div key={`${region.kind}:${region.id}`} className="routing-region-row">
            <span>{region.kind === "building_cluster" ? `区域 ${index + 1} · 楼群识别 · 禁止建塔、禁止跨越`
              : `${region.kind === "no_cross" ? "禁跨越" : "禁落塔"}区域 ${index + 1} · 手绘${state.outsideRegions.has(region.id) ? "（当前范围外）" : ""}`}</span>
            <button type="button" onClick={() => state.locateRegion(region.points)}>定位</button>
            <button type="button" disabled={!!state.clusters.work} onClick={() => removeRegion(region.id, region.kind)}>删除</button>
          </div>)}</div>
        </section>}
        {(["start", "end"] as const).map((which) => <section key={which} className="routing-connection">
          <div className="routing-connection-head">
            <strong>{which === "start" ? "起点" : "终点"} · 固定接入点</strong>
            <button type="button" disabled={endpointsLocked} aria-pressed={pick === which} onClick={() => { beginPick(which); }}>地图点选{which === "start" ? "起点" : "终点"}</button>
          </div>
          <div className="routing-pair">
            <label>经度<input disabled={endpointsLocked} aria-label={`${which === "start" ? "起点" : "终点"}经度`} value={edit[which].lng}
              onChange={(event) => update(edit.connection(which, { ...edit[which], lng: event.target.value }))} /></label>
            <label>纬度<input disabled={endpointsLocked} aria-label={`${which === "start" ? "起点" : "终点"}纬度`} value={edit[which].lat}
              onChange={(event) => update(edit.connection(which, { ...edit[which], lat: event.target.value }))} /></label>
          </div>
        </section>)}
        <details className="routing-constraints" open={Boolean(edit.checkpoint)}>
          <summary>长线路卡口（固定两基塔）{edit.checkpoint ? " · 已设置" : ""}</summary>
          <p className="hud-note">
            {edit.checkpointMinLineDistanceM === null ? "尚未加载卡口距离门槛，请稍后重试。" : state.checkpointEligible
              ? `当前起终点直线距离约 ${Math.round(state.checkpointLineDistanceM ?? 0)} m（≥ ${edit.checkpointMinLineDistanceM} m），可固定一对相邻塔位按「入口塔 → 出口塔」顺序通过。`
              : `仅长距离选线（起终点直线距离 ≥ ${edit.checkpointMinLineDistanceM} m）可启用卡口${state.checkpointLineDistanceM === null ? "，请先设置起终点。" : `（当前约 ${Math.round(state.checkpointLineDistanceM)} m）。`}`}
          </p>
          {(["entry", "exit"] as const).map((which) => {
            const label = which === "entry" ? "入口塔" : "出口塔";
            const tool = which === "entry" ? "checkpoint-entry" : "checkpoint-exit";
            const value = edit.checkpoint?.[which] ?? { lng: "", lat: "" };
            const disabled = endpointsLocked || !state.checkpointEligible;
            return <div key={which} className="routing-connection">
              <div className="routing-connection-head">
                <strong>卡口{label}</strong>
                <button type="button" disabled={disabled} aria-pressed={pick === tool} onClick={() => { beginPick(tool); }}>地图点选{label}</button>
              </div>
              <div className="routing-pair">
                <label>经度<input disabled={disabled} aria-label={`卡口${label}经度`} value={value.lng}
                  onChange={(event) => update(edit.checkpointEndpoint(which, { ...value, lng: event.target.value }))} /></label>
                <label>纬度<input disabled={disabled} aria-label={`卡口${label}纬度`} value={value.lat}
                  onChange={(event) => update(edit.checkpointEndpoint(which, { ...value, lat: event.target.value }))} /></label>
              </div>
            </div>;
          })}
          {edit.checkpoint && <div className="hud-actions">
            <button type="button" disabled={endpointsLocked} onClick={() => update(edit.clearCheckpoint())}>清空卡口</button>
          </div>}
          <p className="hud-note">卡口两基塔豁免常规落塔禁区与退距，卡口档豁免最大档距、禁跨区及楼群/并行退距；仍校核有效高程、进出转角与防重叠，长度与计价照常计入整线。</p>
        </details>
        <section className="routing-constraints" aria-label="选线工程规则">
          <strong>线路工程参数</strong>
          <div className="routing-pair">
            <label>本次电压等级<select value={state.engineering.voltage ?? ""} disabled={!state.engineering.settings || state.engineering.saving}
              onChange={event => { const v = Number(event.target.value); if (validVoltage(v)) state.selectVoltage(v); }}>
              <option value="" disabled>请选择电压等级</option><option value="110">110 kV</option><option value="220">220 kV</option>
            </select></label>
            <label>覆冰重现期<select value={state.engineering.period ?? ""} disabled={!state.engineering.settings || state.engineering.saving}
              onChange={event => { const p = Number(event.target.value); state.selectPeriod(validIcingPeriod(p) ? p : null); }}>
              <option value="" disabled>请选择年限</option>{[30,50,100].map(p => <option key={p} value={p}>{p} 年</option>)}
            </select></label>
          </div>
          {state.engineering.error && <p role="alert">{state.engineering.error} <button type="button" onClick={state.engineering.retry}>重新读取</button></p>}
          {state.engineering.voltage && <label>已确认高层楼群中心线退距（m）<input type="number" min="0" step="any" value={edit.highriseClearance}
            onChange={event => update(edit.copy({highriseClearance: event.target.value}))} /></label>}
          <p className="hud-note">地图彩带表示已确认楼群的平面退距。退距为 0 时仍须避开楼群边界和内部。边导线风偏后的净距需另行校核。</p>
          <button type="button" disabled={!state.engineering.voltage || !state.engineering.period || state.engineering.saving} onClick={() => void state.saveProfile()}>保存本场景工程参数</button>
          {state.historicalRules && <p className="hud-note">当前案例采用历史规则。选择电压和重现期后，可保留塔位并另存新版评价。</p>}
        </section>
        <section className="routing-constraints">
          <strong>工程约束</strong>
          <div className="routing-pair">
            {parameterInputs(false)}
          </div>
          <p className="hud-note">道路控制距离同时影响塔基避让与跨越长度。</p>
          <p className="hud-note">夹角不大于设定值时，两线水平间距须达到并行退距；退距填 0 可关闭。较大夹角允许交叉。</p>
          <label>建筑净距
            <select value={edit.clearanceMode} onChange={event => update(edit.copy({
              buildingClearanceMode: event.target.value as "off" | "objective" | "filter",
            }))}>
              <option value="off">关闭</option><option value="objective">作为第四目标</option><option value="filter">搜索后筛选</option>
            </select>
          </label>
          {edit.clearanceMode !== "off" && <label>{edit.clearanceMode === "filter" ? "逐塔净距门槛（m）" : "建筑期望退距（m）"}
            <input type="number" min="0" step="any" value={edit.buildingClearance ?? ""}
              onChange={event => update(edit.copy({ buildingClearance: event.target.value }))} />
          </label>}
          {edit.clearanceMode === "objective" && <p className="hud-note">按离建筑最近的一基新增塔计算，达到期望净距时缺口为零。</p>}
          {edit.clearanceMode === "filter" && <p className="hud-note">搜索完成后筛选每基新增塔都达标的路线，精修后再次核对。</p>}
          <label>既有线路跨越影响距离（m）
            <input aria-label="既有线路跨越影响距离（m）" value={edit.existingLineBuffer}
              onChange={(event) => update(edit.copy({ existingLineBuffer: event.target.value }))} />
          </label>
          <p className="hud-note">该距离控制中心线两侧计入跨越长度的范围。绘有既有线路时，搜索也尽量减少与中心线的平面交叉次数，影响距离为 0 m 时仍计次。</p>
        </section>
        {terrainControl}
        <details className="routing-constraints"><summary>杆塔造价估算</summary>
          <div className="routing-pair">{parameterInputs(true)}</div>
          <p className="hud-note">{TOWER_COST_SCOPE}</p>
          <p className="hud-note">{state.historicalRules && !edit.voltage ? "历史评价按覆冰海拔阈值计价。" : (state.resultTask?.engineering_rules_version === 1 && !state.resultTask.icing_cost_multipliers && !state.engineering.voltage) ? "该历史案例记录推定冰厚，按原塔价计价。" : "逐塔造价为本场景塔型基价乘以覆冰系数。系数在「设置 → 默认参数」中维护。"} </p>
        </details>
        <div className="routing-adjust">
          <div className="hud-actions"><button type="button" disabled={endpointsLocked} aria-pressed={pick === "adjust-endpoints"} onClick={() => beginPick("adjust-endpoints")}>调整起终点</button></div>
          {endpointsLocked && <p className="hud-note">当前线路已绑定起终点，请先清空线路后再修改。</p>}
          {pick && <p role="status">{pick === "start" || pick === "end" ? "请在地图范围内点选接入点，光标旁显示当前位置。"
            : pick === "checkpoint-entry" || pick === "checkpoint-exit" ? `请在地图范围内点选${pick === "checkpoint-entry" ? "卡口入口塔" : "卡口出口塔"}，光标旁显示当前位置。`
            : pick === "adjust-endpoints" ? "拖动地图上的起点或终点，松开后更新坐标。"
            : pick === "existing_line" ? (draft.length < 2 ? "单击添加顶点，至少两个点。双击或 Enter 完成，Esc 取消。平移和缩放仍可使用。" : "双击或 Enter 完成当前线路，Esc 取消。")
            : pick.endsWith("-box") ? (draft.length ? "请单击对角点完成方框。" : "请单击方框第一个角点。")
            : "按住鼠标画圈，松开后自动闭合。"}</p>}
          {pick && <button type="button" onClick={() => { beginPick(null); }}>取消点选</button>}
          {edit.existingLines.filter((line) => !line.id.startsWith("favorite-route:")).map((line) => <div key={line.id} className="routing-region-row">
            <span>既有线路 {line.id}</span>
            <button type="button" onClick={() => removeExistingLine(line.id)}>删除</button>
          </div>)}
        </div>
        <p className="hud-note" aria-label="本次选线电力线来源">{state.sharedPower.error || powerLayerLabel(state.sharedPower.layer)}</p>
        <RoutingAlgorithmControls edit={edit} update={update} budget={routingBudget(edit)} inventory={computeInventory} />
      </fieldset>
      <div className="routing-actions">
        <button type="button" className="primary" onClick={() => void start()} disabled={busy || !state.engineering.readyToRun || !scene?.ready || scene?.read_only === true || !!state.regionProblem || state.landuseStartBlocked || state.sharedPower.blocked || state.clusters.blocked || !state.routeFavorites.ready || state.routeFavorites.saving}>开始选线</button>
        {(constraintsPending || state.forkEngineering) && <button type="button" onClick={() => void reviewRoutes(state.forkEngineering ? catalog : batchReviewRoutes)} disabled={busy || sketchPending || Boolean(towerEditRouteId) || (Boolean(state.engineering.voltage) && !state.engineering.period) || !scene?.ready || scene?.read_only === true || landuseBlocked || state.sharedPower.blocked || state.clusters.blocked || !state.routeFavorites.ready || state.routeFavorites.saving}>{state.forkEngineering ? "按新规则重评并另存" : "重新评价旧方案"}</button>}
        {constraintsPending && sketchPending && <p className="hud-note" role="status">请先完成或取消当前绘制</p>}
        <button type="button" onClick={clearRoutes} disabled={clearRoutesDisabled}>清空方案</button>
        {busy && shownJobId && <button type="button" disabled={shownJob?.status === "cancelling"} onClick={cancel}>
          {shownJob?.status === "cancelling" ? "等待取消完成…" : reviewingLines ? "取消评价" : "取消选线"}</button>}
      </div>
      {(landuseBlocked || job || error || notice) && <section className="routing-status">
        {landuseBlocked && <p className="hud-note">开始选线时会先自动保存土地类型修改；保存失败或冲突时不会启动选线。</p>}
        {shownJob && <>
          <p role="status">{reviewingLines ? "正在重新评价已有线路" : JOB_STATUS_LABEL[shownJob.status]} · {Math.round(shownJob.progress * 100)}%
            {elapsed === null ? "" : ` · 已用时 ${formatElapsedTime(elapsed)}`}</p>
          <div className="build-progress" aria-hidden="true"><span style={{ width: `${Math.round(shownJob.progress * 100)}%` }} /></div>
          {routingJobDetail(shownJob, error) && <p className="hud-note">{routingJobDetail(shownJob, error)}</p>}
        </>}
        {resultRead === "loading" && <p className="hud-note" role="status">正在读取选线结果。</p>}
        {error && <p className="error" role="alert">{error}</p>}
        {notice && <p className="hud-note">{notice}</p>}
      </section>}
    </OptimizationPanel>;
}

function routingBudget(edit: RoutingEdit): string | undefined {
  const popsize = edit.algorithm.popsize;
  if (edit.generationLimit === null || popsize === "" || popsize == null) return undefined;
  return `${edit.generationLimit} 代 · ${String(popsize)} 候选/代`;
}

function routingJobDetail(job: { status: string; message: string }, error: string | null): string {
  if (!job.message || job.message === error || (job.status === "succeeded" && job.message === "Job completed")) return "";
  return job.message;
}
