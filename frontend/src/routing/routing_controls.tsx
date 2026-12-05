import type { SceneRecord } from "../api";
import { OptimizationPanel } from "../map/optimization_panel";
import { formatElapsedTime, jobElapsedSeconds, JOB_STATUS_LABEL } from "../run_status";
import { ROUTING_FIELD_LABELS } from "./routing_edit";
import { powerLayerLabel } from "../map/power_lines";
import { BuildingClusterPanel } from "./building_cluster_panel";
import { RoutingAlgorithmControls } from "./routing_algorithm_controls";
import type { RoutingEdit, RoutingFields } from "./routing_edit";
import type { RoutingController } from "./use_routing_controller";
import type { ReactNode } from "react";

type Controls = Pick<RoutingController, "edit" | "clusters" | "beginClusterReview" | "sharedPower" | "computeInventory" | "pick" | "draft" | "busy" | "endpointsLocked" | "resultRead" | "jobId" | "job" | "error" | "notice" |
  "update" | "beginPick" | "removeRegion" | "removeExistingLine" | "start" | "landuseStartBlocked" | "locateRegion" | "savedRegions" | "outsideRegions" | "regionProblem" | "cancel" | "clearRoutes" | "clearRoutesDisabled" |
  "routeFavorites" | "constraintsPending" | "catalog" | "reviewRoutes" | "reviewJob" | "reviewJobId" | "towerEditRouteId" | "sketchPending">;

export function RoutingControls({ open, onClose, state, scene, landuseBlocked, resizeHandle, buildingMaskControl, children }: {
  open: boolean; onClose: () => void;
  state: Controls; scene: SceneRecord | null;
  landuseBlocked: boolean; buildingMaskControl: ReactNode; resizeHandle?: ReactNode; children?: ReactNode;
}) {
  const { edit, computeInventory, pick, draft, busy, endpointsLocked, resultRead, jobId, job, error, notice, update,
    beginPick, removeRegion, removeExistingLine, start, cancel, clearRoutes, clearRoutesDisabled,
    constraintsPending, catalog, reviewRoutes, reviewJob, reviewJobId, towerEditRouteId, sketchPending } = state;
  const shownJob = reviewJobId ? reviewJob : job;
  const shownJobId = reviewJobId ?? jobId;
  const reviewingLines = shownJob?.plugin_id === "routing.reevaluate_routes";
  const elapsed = shownJob ? jobElapsedSeconds(shownJob) : null;
  return <OptimizationPanel mode="routing" open={open} onClose={onClose} resizeHandle={resizeHandle} footer={children}>
      <fieldset disabled={busy || !scene?.ready || scene.read_only === true}>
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
        <section className="routing-constraints">
          <strong>工程约束</strong>
          <div className="routing-pair">
            {(Object.keys(ROUTING_FIELD_LABELS) as RoutingFields[]).map((name) => <label key={name}>{ROUTING_FIELD_LABELS[name]}
              <input aria-label={ROUTING_FIELD_LABELS[name]} value={edit.values[name]} onChange={(event) => update(edit.copy({ values: { ...edit.values, [name]: event.target.value } }))} />
            </label>)}
          </div>
          <p className="hud-note">道路控制距离同时影响塔基避让与跨越长度。</p>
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
        <div className="routing-adjust">
          <div className="hud-actions"><button type="button" disabled={endpointsLocked} aria-pressed={pick === "adjust-endpoints"} onClick={() => beginPick("adjust-endpoints")}>调整起终点</button></div>
          {endpointsLocked && <p className="hud-note">当前线路已绑定起终点，请先清空线路后再修改。</p>}
          {pick && <p role="status">{pick === "start" || pick === "end" ? "请在地图范围内点选接入点，光标旁显示当前位置。"
            : pick === "adjust-endpoints" ? "拖动地图上的起点或终点，松开后更新坐标。"
            : pick === "existing_line" ? (draft.length < 2 ? "单击添加顶点，至少两个点。双击或 Enter 完成，Esc 取消。平移和缩放仍可使用。" : "双击或 Enter 完成当前线路，Esc 取消。")
            : pick.endsWith("-box") ? (draft.length ? "请单击对角点完成方框。" : "请单击方框第一个角点。")
            : "按住鼠标画圈，松开后自动闭合。"}</p>}
          {pick && <button type="button" onClick={() => { beginPick(null); }}>取消点选</button>}
          {state.routeFavorites.loading && <p role="status">正在加载收藏线路…</p>}
          {state.routeFavorites.saving && <p role="status">正在保存收藏线路…</p>}
          {state.routeFavorites.error && <p role="alert">{state.routeFavorites.error} <button type="button" onClick={state.routeFavorites.retry}>重新加载</button></p>}
          {state.routeFavorites.favorites.map((item, index) => <div key={item.id} className="routing-region-row">
            <button type="button" onClick={() => state.routeFavorites.select(item.id)}>收藏线路 {index + 1}{state.routeFavorites.local.find((line) => line.id.endsWith(item.id))?.outside ? "（当前范围外）" : ""}</button>
            {state.routeFavorites.selectedId === item.id && <div>
              <p>已永久保存 · 作为既有输电线路参与后续计算</p>
              <details><summary>线路坐标</summary>{item.points.map((point, i) => <p key={i}>{i + 1}：{point.lng.toFixed(7)}, {point.lat.toFixed(7)}</p>)}</details>
              <button type="button" disabled={state.routeFavorites.saving} onClick={() => state.routeFavorites.confirmDelete
                ? void state.routeFavorites.remove(item.id) : state.routeFavorites.setConfirmDelete(true)}>
                {state.routeFavorites.confirmDelete ? "确认取消" : "取消收藏"}
              </button>
              {state.routeFavorites.confirmDelete && <button type="button" disabled={state.routeFavorites.saving} onClick={() => state.routeFavorites.setConfirmDelete(false)}>取消</button>}
              <button type="button" onClick={() => state.routeFavorites.select(null)}>收起</button>
            </div>}
          </div>)}
          {edit.existingLines.filter((line) => !line.id.startsWith("favorite-route:")).map((line) => <div key={line.id} className="routing-region-row">
            <span>既有线路 {line.id}</span>
            <button type="button" onClick={() => removeExistingLine(line.id)}>删除</button>
          </div>)}
        </div>
        <p className="hud-note" aria-label="本次选线电力线来源">{state.sharedPower.error || powerLayerLabel(state.sharedPower.layer)}</p>
        <RoutingAlgorithmControls edit={edit} update={update} budget={routingBudget(edit)} inventory={computeInventory} />
      </fieldset>
      <div className="routing-actions">
        <button type="button" className="primary" onClick={() => void start()} disabled={busy || !scene?.ready || scene?.read_only === true || !!state.regionProblem || state.landuseStartBlocked || state.sharedPower.blocked || state.clusters.blocked || !state.routeFavorites.ready || state.routeFavorites.saving}>开始选线</button>
        {constraintsPending && <button type="button" onClick={() => void reviewRoutes(catalog)} disabled={busy || sketchPending || Boolean(towerEditRouteId) || !scene?.ready || scene?.read_only === true || landuseBlocked || state.sharedPower.blocked || state.clusters.blocked || !state.routeFavorites.ready || state.routeFavorites.saving}>重新评价旧方案</button>}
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
