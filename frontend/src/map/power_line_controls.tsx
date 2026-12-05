import { powerLayerLabel } from "./power_lines";
import type { usePowerLines } from "./use_power_lines";

export function PowerLineControls({ state, visible, onVisible }: {
  state: ReturnType<typeof usePowerLines>; visible: boolean; onVisible: () => void;
}) {
  return <section className="layer-group" aria-label="既有电力线"><h3>既有电力线</h3>
    <label className="layer-switch" title="隐藏后，架空线仍参与选线评价"><input type="checkbox" checked={visible} onChange={onVisible} />
      <i className="layer-swatch power-lines" /><span>显示既有电力线</span></label>
    <p className="layer-note">{state.error || powerLayerLabel(state.layer)}</p>
    {state.error && <button type="button" onClick={state.refresh}>重新读取电力线</button>}
    {visible && <p className="layer-note">橙色实线为架空线，蓝色虚线为电缆。</p>}
  </section>;
}
