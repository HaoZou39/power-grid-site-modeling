import { useEffect, useRef, useState } from "react";
import { confirmPowerDataset, getPowerDatasets, isPowerLineSourceChanged, previewPowerDataset } from "../api";
import type { PowerDataset, PowerPreview } from "./power_lines";

export function PowerLineImport({ scene, reach, disabled, onBusy, onPreview, onPublished }: {
  scene: string; reach: number; disabled: boolean; onBusy: (busy: boolean) => void;
  onPreview: (value: GeoJSON.FeatureCollection | null) => void; onPublished: () => void;
}) {
  const [items, setItems] = useState<PowerDataset[]>([]);
  const [source, setSource] = useState("");
  const [name, setName] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<PowerPreview | null>(null);
  const [error, setError] = useState("");
  const live = useRef(false);
  useEffect(() => {
    live.current = true;
    let active = true;
    void getPowerDatasets().then(value => { if (active) setItems(value.items); })
      .catch(reason => { if (active) setError(reason.message); });
    return () => { live.current = false; active = false; onPreview(null); };
  }, [scene, onPreview]);

  function invalidate() { setError(""); setPreview(null); onPreview(null); }
  async function submit(confirm: boolean) {
    if (!file || (confirm && !preview)) return;
    onBusy(true); setError("");
    try {
      if (confirm) {
        await confirmPowerDataset(preview!.token);
        if (live.current) onPublished();
      } else {
        invalidate();
        const body = new FormData();
        body.set("file", file); body.set("scene_id", scene); body.set("reach_m", String(reach));
        if (source) body.set("dataset_id", source);
        else body.set("name", name.trim());
        const result = await previewPowerDataset(body);
        if (live.current) { setPreview(result); onPreview(result.features); }
      }
    } catch (reason) {
      if (live.current) {
        if (confirm && isPowerLineSourceChanged(reason, true)) invalidate();
        setError(reason instanceof Error ? reason.message : String(reason));
      }
    } finally { if (live.current) onBusy(false); }
  }
  return <section className="import-section" aria-label="共享电力线数据集">
    <div className="import-section-head"><h3>共享电力线数据集</h3></div>
    <label>数据集<select aria-label="数据集" value={source} disabled={disabled} onChange={e => { invalidate(); setSource(e.target.value); }}>
      <option value="">新建数据集</option>{items.map(item => <option key={item.id} value={item.id}>更新 · {item.name}</option>)}
    </select></label>
    {!source && <label>数据集名称<input value={name} disabled={disabled} onChange={e => { invalidate(); setName(e.target.value); }} /></label>}
    <label>电力线 Shapefile ZIP<input type="file" accept=".zip" disabled={disabled} onChange={e => {
      invalidate(); const upload = e.target.files?.[0] ?? null; setFile(upload);
      if (upload && !name.trim()) setName(upload.name.replace(/\.zip$/i, ""));
    }} /></label>
    <div className="import-action-row"><button type="button" disabled={disabled || !file || (!source && !name.trim())}
      onClick={() => void submit(false)}>预览电力线</button>
      {preview && <button type="button" disabled={disabled} onClick={() => void submit(true)}>确认发布共享数据集</button>}</div>
    {preview && <div role="status"><p>{preview.dataset.source_crs} · {preview.dataset.records} 条源记录 · {preview.dataset.parts} 个分段</p>
      <p>{Object.entries(preview.dataset.types).map(([kind, count]) => `${kind || "空类型"} ${count}`).join("，")}。未知电压 {preview.dataset.unknown_voltage} 条。</p>
      <p>当前场景内架空线 {preview.counts.inside_count} 条，界外邻线 {preview.counts.line_count - preview.counts.inside_count} 条，电缆 {preview.counts.cable_count} 条。预览已叠加到地图。</p>
    </div>}
    {error && <p role="alert" className="scene-build-error">{error}</p>}
  </section>;
}
