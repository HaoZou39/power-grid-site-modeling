import { powerLayerLabel, type PowerLayer } from "./power_lines";
import type { usePowerLines } from "./use_power_lines";

export function PowerLineControls({ state, visible, onVisible, disabled, archived, historical, showHistory }: {
  state: ReturnType<typeof usePowerLines>; visible: boolean; onVisible: () => void; disabled: boolean;
  archived: boolean; historical: PowerLayer | null; showHistory: ((show: boolean) => void) | null;
}) {
  const layer = state.layer;
  const sources = layer?.sources.filter(s => s.line_count) ?? [];
  const shown = layer?.shown ?? sources[0]?.id;
  return <section className="layer-group" aria-label="既有电力线"><h3>既有电力线</h3>
    <label className="layer-switch"><input type="checkbox" checked={visible} onChange={onVisible} />
      <i className="layer-swatch power-lines" /><span>显示既有电力线</span></label>
    {showHistory && <label>地图来源<select aria-label="地图来源" value={archived ? "history" : "current"} onChange={e => showHistory(e.target.value === "history")}>
      <option value="history">案例版本</option><option value="current">当前数据集</option></select></label>}
    {archived ? <p className="layer-note">{historical ? powerLayerLabel(historical) : "该案例未使用共享电力线。"}</p> : <>
      <p className="layer-note">{state.error || powerLayerLabel(layer)}</p>
      {state.error && <button type="button" onClick={state.refresh}>重新读取电力线</button>}
      {sources.length > 1 && <><label>预览来源<select aria-label="预览来源" disabled={disabled || state.saving} value={shown}
        onChange={e => state.preview(e.target.value)}>{sources.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
        {layer?.selected && layer.selected !== shown && <p className="layer-note">地图正在预览其他来源。选线继续使用已选来源，直到确认切换。</p>}
        <button type="button" disabled={disabled || !shown || layer?.selected === shown || state.saving}
          onClick={() => { if (shown) void state.choose(shown); }}>使用此来源选线</button></>}
    </>}
    {visible && <p className="layer-note">橙色实线为架空线，蓝色虚线为电缆。隐藏图层后仍按任务来源评价。</p>}
  </section>;
}
