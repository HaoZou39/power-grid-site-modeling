import { useEffect, useRef, useState } from "react";
import { ApiRequestError, getIcingPricing, putIcingPricing } from "../api";
import { editedMultipliers, icingRows, towerColumns } from "./icing_pricing";
import type { IcingPricingSettings, PriceEdits, PricingUnit } from "./icing_pricing";
import type { Voltage } from "./routing_engineering";

export function IcingPricingDialog({ onClose }: { onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [settings, setSettings] = useState<IcingPricingSettings | null>(null);
  const [voltage, setVoltage] = useState<Voltage>(110);
  const [unit, setUnit] = useState<PricingUnit>("multiplier");
  const [edits, setEdits] = useState<PriceEdits>({});
  const [refresh, setRefresh] = useState(0);
  const [saving, setSaving] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    setError(""); setNotice("");
    getIcingPricing(controller.signal).then(value => {
      if (controller.signal.aborted) return;
      setSettings(value); setEdits({}); setConflict(false);
    }).catch(reason => { if (!controller.signal.aborted) setError(String(reason.message ?? reason)); });
    return () => controller.abort();
  }, [refresh]);

  const original = settings?.tables[voltage];
  const prices = settings?.base_prices_wan[voltage];
  const factors = original && prices ? editedMultipliers(original, prices, edits) : null;
  const dirty = Object.keys(edits).length > 0;
  const invalid = Boolean(settings && !factors);

  async function save() {
    if (!original || !factors || saving || conflict) return;
    setSaving(true); setError(""); setNotice("");
    try {
      const latest = await putIcingPricing(voltage, factors, original);
      setSettings(latest); setEdits({}); setNotice(`已保存 ${voltage} kV 默认覆冰计价。`);
    } catch (reason) {
      setConflict(reason instanceof ApiRequestError && reason.status === 409);
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally { setSaving(false); }
  }
  return <dialog ref={dialog} className="icing-pricing-dialog" aria-labelledby="icing-pricing-title"
    onCancel={event => { event.preventDefault(); if (!saving) onClose(); }}>
    <form onSubmit={event => { event.preventDefault(); void save(); }}>
      <header className="agent-settings-head">
        <h2 id="icing-pricing-title">默认参数</h2>
        <button type="button" disabled={saving} onClick={onClose} aria-label="关闭默认参数">关闭</button>
      </header>
      <h3>覆冰建塔成本</h3>
      <p>每基塔按场景基础塔价 × 对应冰厚系数计价。此处参考金额按系统默认基价换算，保存后用于各场景的新选线。</p>
      {original && prices ? <>
        <div className="icing-pricing-controls">
          <label>规划电压 <select value={voltage} disabled={saving || dirty} onChange={e => {
            setVoltage(Number(e.target.value) as Voltage); setNotice(""); setError("");
          }}><option value={110}>110 kV</option><option value={220}>220 kV</option></select></label>
          <label>表格单位 <select value={unit} disabled={saving || invalid} onChange={e => setUnit(e.target.value as PricingUnit)}>
            <option value="multiplier">计价倍数</option><option value="amount">参考金额（万元/基）</option>
          </select></label>
        </div>
        <div className="icing-pricing-scroll">
          <table aria-label={`${voltage} kV 覆冰建塔成本`}>
            <thead><tr><th scope="col">冰厚（mm）</th>{towerColumns.map(([key,label]) =>
              <th key={key} scope="col">{label}<small>基价 {prices[key]} 万元</small></th>)}</tr></thead>
            <tbody>{icingRows.map((band, row) => <tr key={band}><th scope="row">{band}</th>{towerColumns.map(([key,label]) => {
              const id = `${key}-${row}`;
              const entry = edits[id];
              const factor = entry ? Number(entry.text) / (entry.unit === "amount" ? prices[key] : 1) : original[key][row];
              const display = entry?.unit === unit ? entry.text : String(Number((factor * (unit === "amount" ? prices[key] : 1)).toPrecision(15)));
              return <td key={key}><input type="number" step="any" min="0" required disabled={saving || conflict || (unit === "amount" && prices[key] === 0)}
                title={unit === "amount" && prices[key] === 0 ? "基础塔价为零，请切换到计价倍数编辑。" : undefined}
                aria-label={`${label} ${band} ${unit === "amount" ? "万元/基" : "倍数"}`} value={display}
                onChange={event => { const text = event.target.value; setEdits(old => ({ ...old, [id]: {text, unit} })); setNotice(""); }} /></td>;
            })}</tr>)}</tbody>
          </table>
        </div>
      </> : !error && <p role="status">正在读取默认参数…</p>}
      <footer>
        {invalid && <p role="alert">请为每个单元格填写有限的非负数值。</p>}
        {error && <p role="alert">{error} {(!settings || conflict) &&
          <button type="button" onClick={() => setRefresh(n => n + 1)}>{dirty ? "放弃修改并重新读取" : "重新读取"}</button>}</p>}
        {notice && <p role="status">{notice}</p>}
        {dirty && !error && !notice && !invalid && <p>保存或撤销本档修改后可切换电压。</p>}
        <div className="hud-actions">
          {dirty && <button type="button" disabled={saving || conflict} onClick={() => { setEdits({}); setError(""); }}>撤销本档修改</button>}
          <button type="button" disabled={saving} onClick={onClose}>取消</button>
          <button className="primary" type="submit" disabled={!dirty || !factors || saving || conflict}>{saving ? "正在保存…" : "保存本档"}</button>
        </div>
      </footer>
    </form>
  </dialog>;
}
