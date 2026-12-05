import { useCallback, useState } from "react";
import { CoordinateDialog } from "./coordinate_dialog";
import { ExclusionZone } from "./exclusion_sketch";
import { regionNames, type RemovableRegion, type RegionUndo, type SceneRegions } from "./scene_regions";

export type RequestRegionRemoval = (region: RemovableRegion, onDeleted: (undo: RegionUndo) => void) => void;

export function useRegionRemoval(store: SceneRegions, mode: "site" | "routing", notify: (text: string) => void) {
  const [target, setTarget] = useState<{ store: SceneRegions; mode: string; region: RemovableRegion; onDeleted: (undo: RegionUndo) => void } | null>(null);
  const request: RequestRegionRemoval = useCallback((region, onDeleted) => {
    setTarget({ store, mode, region, onDeleted });
  }, [store, mode]);
  const active = target?.store === store && target.mode === mode ? target : null;
  if (target && !active) setTarget(null);
  const region = active?.region;
  const preview = region ? { zones: [new ExclusionZone(region.id, region.points, "exclusion", region.kind === "building_cluster" ? region.holes : [])], footprints: [], origin: null } : null;
  const dialog = active && region && <CoordinateDialog title={`删除${regionNames[region.kind]}`} onClose={() => setTarget(null)}>
    <p>{region.kind === "building_cluster" ? "删除后，这片楼群的禁止建塔和禁止跨越将同时解除。原始建筑和其他禁区仍然有效。" : "确认删除地图上标出的这块区域？"}</p>
    <button type="button" onClick={() => setTarget(null)}>取消</button>
    <button type="button" className="danger" onClick={() => {
      setTarget(null);
      void store.erase(region, active.onDeleted)
        .catch(err => { if (store.current) notify(err.message); });
    }}>确认删除</button>
  </CoordinateDialog>;
  return { request, preview, dialog };
}

export function RegionStatus({ store, mode }: { store: SceneRegions; mode: "site" | "routing" }) {
  const state = store.snapshot();
  if (!store.sceneId) return null;
  const reason = store.blocked(mode);
  if (!reason) return null;
  return <div className="scene-region-status" role="status">
    {state.error || (state.saving ? "正在保存场景区域…" : reason)}
    {state.error && <>
      <button type="button" onClick={() => void store.retry().catch(() => {})}>重试</button>
      {store.failedWrite && <button type="button" onClick={() => void store.discardFailed()}>放弃此次修改并重载</button>}
    </>}
  </div>;
}
