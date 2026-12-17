import defaults from "../../../config/default_config.json";
import type { RoutingController } from "./use_routing_controller";
import type { SceneTerrain, TerrainOptions } from "./routing_engineering";

const rules = defaults.routing_terrain_classification;
const base: SceneTerrain = {
  mountain_slope_deg: defaults.routing_tower_pricing.mountain_slope_deg,
  terrain_options: { relief_factor: rules.relief_factors[0],
    valley_strength: rules.default_valley_strength as TerrainOptions["valley_strength"] },
};
const strengths = {off: "关闭", conservative: "保守", standard: "标准", enhanced: "增强"} as const;

export function TerrainControls({state, visible, toggle, percent, preparing, error}: {
  state: Pick<RoutingController, "edit" | "update" | "saveTerrain" | "engineering">;
  visible: boolean; toggle: () => void; percent?: number; preparing: boolean; error: string;
}) {
  const { edit, update, engineering } = state;
  const options = edit.terrainOptions;
  const legacy = options === null;
  const set = (change: Partial<TerrainOptions>) => {
    if (options) update(edit.copy({terrainOptions: {...options, ...change}}));
  };
  return <details className="routing-constraints routing-terrain">
    <summary>山地判定</summary>
    <div className="routing-pair">
      <label>山地坡度分界（°）
        <input aria-label="山地坡度分界（°）" disabled={options === undefined && !engineering.legacyTerrainApi} value={edit.values.mountain_slope_deg}
          onChange={event => update(edit.copy({values: {...edit.values, mountain_slope_deg: event.target.value}}))} />
      </label>
      <label>周边高差门槛
        <select disabled={!options} value={options?.relief_factor ?? rules.relief_factors[0]}
          onChange={event => set({relief_factor: Number(event.target.value)})}>
          {rules.relief_factors.map((v, i) => <option key={v} value={v}>{i === 0 ? "原值" : `${v} 倍`}</option>)}
        </select>
      </label>
      <label>谷地识别
        <select disabled={!options} value={options?.valley_strength ?? "off"}
          onChange={event => set({valley_strength: event.target.value as TerrainOptions["valley_strength"]})}>
          {Object.entries(strengths).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      <div className="terrain-preview">
        <button type="button" aria-pressed={visible} onClick={toggle}>{visible ? "隐藏预览" : "预览山地"}</button>
      </div>
    </div>
    {visible && <p role="status" className="hud-note">{error || (preparing ? "正在计算山地范围…" :
      percent != null ? `图中山地占比 ${percent.toFixed(2)}%` : engineering.legacyTerrainApi ? "" : "正在读取地形参数…")}</p>}
    <p className="hud-note">{engineering.legacyTerrainApi ? "当前服务仅支持调节坡度。更新后端后可使用谷地识别和场景保存。" :
      legacy ? "沿用历史计价。预览展示原融合地形，选择电压可按新版重评并另存。" :
      "提高门槛可减小中远处高差的影响。谷地识别只校正两侧较高、连片平缓的谷底。"}</p>
    <div className="hud-actions">
      <button type="button" disabled={!options} onClick={() => update(edit.withTerrain(base))}>恢复默认</button>
      <button type="button" disabled={!options || !engineering.settings || engineering.saving}
        onClick={() => void state.saveTerrain()}>保存到本场景</button>
    </div>
  </details>;
}
