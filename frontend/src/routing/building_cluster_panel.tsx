import { useEffect, useState, type ReactNode } from "react";
import type { useBuildingClusters } from "./use_building_clusters";

const PAGE = 8;

export function BuildingClusterPanel({ clusters, locked, beginReview, buildingMaskControl }: {
  buildingMaskControl: ReactNode; clusters: ReturnType<typeof useBuildingClusters>; locked: boolean; beginReview: () => void;
}) {
  const { data, preview, work, inspected } = clusters;
  const [gap, setGap] = useState("");
  const [coverage, setCoverage] = useState("");
  const [page, setPage] = useState(0);
  const settings = data?.pin?.parameters ?? data?.defaults;
  useEffect(() => {
    if (settings) { setGap(String(settings.gap_m)); setCoverage(String(Math.round(settings.min_coverage * 100))); }
  }, [settings?.gap_m, settings?.min_coverage, !!settings]);
  useEffect(() => { setPage(0); }, [preview?.generation]);
  useEffect(() => {
    const index = preview?.zones.findIndex(zone => zone.id === inspected) ?? -1;
    if (index >= 0) setPage(Math.floor(index / PAGE));
  }, [inspected, preview]);
  const valid = Number(gap) > 0 && Number(gap) <= 100 && Number(coverage) > 0 && Number(coverage) <= 100;
  const changes = preview && (preview.parameters.gap_m !== Number(gap) || Math.abs(preview.parameters.min_coverage * 100 - Number(coverage)) > 1e-9);
  function generate() { beginReview(); void clusters.generate(Number(gap), Number(coverage) / 100); }
  return <section className="cluster-review" aria-label="楼群避让">
    <div className="cluster-heading"><strong>楼群避让</strong><span>{clusters.inspectingHistory ? `方案快照 · ${clusters.effective.length} 片` : `已生效 ${data?.pin?.zones.length ?? 0} 片`}</span></div>
    {(!preview || data?.needs_review) && <p className="hud-note">{data?.needs_review ? "场景数据已更新，原选区需要重新核对。" : "按建筑分布圈选楼群，确认后同时禁跨和禁落塔。"}</p>}
    {!preview && <button type="button" disabled={locked || !!work || !data} onClick={generate}>{work === "preview" ? "正在识别…" : "预览楼群"}</button>}
    {preview && <>
      <details className="cluster-parameters"><summary>识别参数 · {preview.parameters.gap_m} m / {Math.round(preview.parameters.min_coverage * 100)}%</summary>
        <div className="routing-pair">
          <label>聚合间距（m）<input type="number" min="1" max="100" step="1" value={gap} onChange={e => setGap(e.target.value)} /></label>
          <label>最低覆盖率（%）<input type="number" min="1" max="100" step="1" value={coverage} onChange={e => setCoverage(e.target.value)} /></label>
        </div>
        <button type="button" disabled={locked || !!work || !valid} onClick={generate}>{work === "preview" ? "正在识别…" : "重新识别"}</button>
      </details>
      {buildingMaskControl}
      <div className="cluster-legend"><span>候选</span><span>待确认</span><span>已生效</span></div>
      <div className="cluster-summary"><strong>{preview.zones.length} 片候选</strong><span>已选 {clusters.ids.length} 片</span></div>
      {preview.zones.length > 0 ? <>
        <p className="hud-note">点击地图或勾选清单。覆盖率是圈内已识别建筑的占地比例。</p>
        <div className="cluster-bulk"><button type="button" disabled={!!work} onClick={() => clusters.chooseAll(true)}>全选</button>
          <button type="button" disabled={!!work} onClick={() => clusters.chooseAll(false)}>清空选择</button></div>
        <div className="cluster-list">{preview.zones.slice(page * PAGE, (page + 1) * PAGE).map((zone, i) => {
          const name = `楼群 ${page * PAGE + i + 1}`;
          return <div key={zone.id} className={inspected === zone.id ? "cluster-row inspecting" : "cluster-row"}>
            <label><input type="checkbox" checked={clusters.selected.has(zone.id)} disabled={!!work} aria-label={name} onChange={() => clusters.toggle(zone.id)} />
              <span><b>{name}</b><small>{(zone.area_m2 / 10000).toFixed(2)} ha · 覆盖 {Math.round(zone.coverage * 100)}% · {zone.patches} 个斑块</small></span></label>
            <button type="button" onClick={() => clusters.locate(zone)} aria-label={`定位${name}`}>定位</button>
          </div>;
        })}</div>
        {preview.zones.length > PAGE && <div className="cluster-pages"><button type="button" disabled={!page} onClick={() => setPage(page - 1)}>上一页</button>
          <span>{page + 1} / {Math.ceil(preview.zones.length / PAGE)}</span>
          <button type="button" disabled={(page + 1) * PAGE >= preview.zones.length} onClick={() => setPage(page + 1)}>下一页</button></div>}
      </> : <p className="hud-note">当前参数下未识别到楼群，可核对建筑图层或调整识别参数。</p>}
      {clusters.dirty && <p className="hud-note">确认后场景使用勾选的 {clusters.ids.length} 片，当前生效 {data?.pin?.zones.length ?? 0} 片。</p>}
      {changes && <p className="hud-note">参数已修改，请重新识别。</p>}
      <div className="hud-actions"><button type="button" className="primary" disabled={locked || !!work || !clusters.dirty || !!changes} onClick={() => void clusters.apply()}>
        {work === "save" ? "正在保存…" : clusters.ids.length ? "确认禁跨与禁落塔" : "确认撤销禁区"}</button>
        <button type="button" disabled={!!work} onClick={clusters.close}>结束预览</button></div>
    </>}
    {clusters.message && <p role="status">{clusters.message}</p>}
    {clusters.error && <p className="error" role="alert">{clusters.error} <button type="button" onClick={clusters.refresh}>刷新</button></p>}
  </section>;
}
