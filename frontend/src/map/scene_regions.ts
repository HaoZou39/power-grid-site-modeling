import { useEffect, useMemo, useSyncExternalStore } from "react";
import { ApiRequestError, changeSceneRegions, getSceneRegions, type SceneRegionCatalog, type SceneRegionEdit, type StoredSceneRegion } from "../api";
import type { LocalPoint, SiteFrame } from "./site_frame";
import { changedSiteRegions, type SiteRegion } from "./site_edit";
import type { ClusterMapRegion, SavedRoutingRegion } from "../routing/routing_edit";
import type { BuildingCluster, ClusterState } from "../routing/building_cluster_types";

type Kind = StoredSceneRegion["kind"];
export type MapRegion = { id: string; kind: Kind; points: LocalPoint[] };
export type RemovableRegion = MapRegion | ClusterMapRegion;
export type RegionUndo = NonNullable<SceneRegionEdit["restore"]> | NonNullable<SceneRegionEdit["restore_cluster"]>;
type ManualRoutingRegion = MapRegion & { kind: "no_cross" | "no_tower" };
export const regionNames: Record<RemovableRegion["kind"], string> = {
  feasible: "选址可行域", exclusion: "选址禁区", no_cross: "禁止跨越区", no_tower: "禁止建塔区", building_cluster: "楼群禁区",
};

export function regionId(): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), value => value.toString(16).padStart(2, "0")).join("");
}

type State = {
  records: StoredSceneRegion[]; site: SiteRegion[]; manualRouting: ManualRoutingRegion[]; routing: SavedRoutingRegion[];
  clusterState: ClusterState | null;
  ready: boolean; saving: boolean; error: string; outside: Set<string>;
};
const initial: State = { records: [], site: [], manualRouting: [], routing: [], clusterState: null, ready: false, saving: false, error: "", outside: new Set() };

// Match the backend grid-edge tolerance on a geographic round trip.
function atGridEdge(value: number, limit: number) {
  return value >= -1e-6 && value <= limit + 1e-6 ? Math.min(limit, Math.max(0, value)) : value;
}

function geometry(catalog: SceneRegionCatalog, frameId: string | undefined, frame: SiteFrame | null) {
  const { pin, revision } = catalog.building_review;
  const records: StoredSceneRegion[] = [], site: SiteRegion[] = [], manualRouting: ManualRoutingRegion[] = [];
  const groups: ClusterMapRegion[] = [], zones: BuildingCluster[] = [], outside = new Set<string>();
  for (const record of catalog.regions) {
    if (record.kind === "building_cluster") {
      if (!pin || !revision || catalog.cluster_frame_id !== frameId) throw new Error("楼群与当前网格不一致，请重新载入场景。");
      const { kind, ...zone } = record;
      const [points, ...holes] = zone.rings.map(ring => ring.map(([x, y]) => ({ x, y })));
      groups.push({ id: zone.id, kind, points, holes, revision });
      zones.push(zone);
      continue;
    }
    records.push(record);
    const { id, kind, frame_id, points: local, geographic_points } = record;
    if (!frame) throw new Error("当前场景缺少区域的坐标框架。");
    const points = frameId === frame_id ? local.map(([x, y]) => ({ x, y }))
      : geographic_points.map(([lng, lat]) => {
        const p = frame.lngLatToLocal({ lng, lat });
        return { x: atGridEdge(p.x, frame.widthM), y: atGridEdge(p.y, frame.heightM) };
      });
    if (points.some(p => !frame.inside(p))) outside.add(id);
    if (kind === "feasible" || kind === "exclusion") site.push({ id, kind, ring: points });
    else manualRouting.push({ id, kind, points });
  }
  const clusterState = { ...catalog.building_review, pin: pin ? { ...pin, zones } : null };
  return { records, site, manualRouting, routing: [...manualRouting, ...groups], clusterState, outside };
}

export class SceneRegions {
  private state = initial;
  private catalog: SceneRegionCatalog | null = null;
  private readonly listeners = new Set<() => void>();
  private sequence = 0;
  private pending: SceneRegionEdit | null = null;
  private active = false;
  private onSaved?: (operation: string) => void;

  constructor(readonly sceneId: string | null, readonly frameId: string | undefined, readonly frame: SiteFrame | null) {}
  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => { this.listeners.delete(listener); };
  };
  snapshot = () => this.state;

  private publish(changes: Partial<State>) {
    this.state = { ...this.state, ...changes };
    this.listeners.forEach(notify => notify());
  }

  private accept(catalog: SceneRegionCatalog) {
    if (!Array.isArray(catalog.regions) || !catalog.building_review) throw new Error("场景区域列表格式无效。");
    if (JSON.stringify(catalog) !== JSON.stringify(this.catalog)) {
      const next = geometry(catalog, this.frameId, this.frame);
      this.catalog = catalog;
      this.publish({ ...next, ready: true, error: "", saving: false });
    } else if (!this.state.ready || this.state.saving || this.state.error) {
      this.publish({ ready: true, error: "", saving: false });
    }
  }

  activate() { this.active = true; }
  deactivate() { this.active = false; this.sequence++; }
  get current() { return this.active; }

  reload = async () => {
    if (!this.active || !this.sceneId || this.pending) return false;
    const seq = ++this.sequence;
    try {
      const records = await getSceneRegions(this.sceneId);
      if (seq !== this.sequence) return false;
      this.accept(records);
      return true;
    } catch (reason) {
      if (seq === this.sequence) this.publish({ error: "读取场景区域失败：" + message(reason), ready: false });
      return false;
    }
  };

  blocked(mode: "site" | "routing"): string {
    if (this.state.error) return this.state.error;
    if (!this.active || !this.state.ready || this.state.saving) return "请等待场景区域加载或保存完成。";
    if (this.state[mode].some(r => this.state.outside.has(r.id))) return "有区域超出当前场景，请恢复原网格或确认删除该区域。";
    return "";
  }

  async verify(mode: "site" | "routing") {
    const reason = this.blocked(mode);
    if (reason) throw new Error(reason);
    const before = this.state[mode];
    const loaded = await this.reload();
    const blocked = this.blocked(mode);
    if (blocked) throw new Error(blocked);
    if (!loaded || (before !== this.state[mode] && JSON.stringify(before) !== JSON.stringify(this.state[mode]))) {
      throw new Error("场景区域已更新，请核对后重试。");
    }
  }

  change(add: MapRegion[], remove: string[], onSaved?: (operation: string) => void) {
    return this.write({ remove, add: add.map(({ id, kind, points }) => ({ id, kind, points: points.map(p => [p.x, p.y]) })) }, onSaved);
  }

  async erase(region: RemovableRegion, onDeleted: (undo: RegionUndo) => void) {
    if (region.kind === "building_cluster") {
      return this.write({ erase_cluster: { id: region.id, expected_revision: region.revision } },
        operation_id => onDeleted({ operation_id, id: region.id }));
    }
    const saved = this.state.records.find(record => record.id === region.id && record.kind === region.kind);
    if (!saved) throw new Error("区域已变化，请重载后再删除。");
    return this.change([], [region.id], operation_id => onDeleted({ operation_id, region: saved }));
  }

  restore(undo: RegionUndo, onSaved?: () => void) {
    return this.write("region" in undo ? { restore: undo } : { restore_cluster: undo }, onSaved);
  }

  private async write(edit: Omit<SceneRegionEdit, "operation_id" | "frame_id">, onSaved?: (operation: string) => void) {
    if (!this.active || !this.sceneId || !this.frameId || !this.state.ready || this.pending) {
      throw new Error(this.state.error || "请等待场景区域加载或保存完成。");
    }
    this.onSaved = onSaved;
    this.pending = { ...edit, frame_id: this.frameId, operation_id: regionId() };
    await this.send();
  }

  private async send() {
    if (!this.pending || !this.sceneId || !this.active || this.state.saving) return;
    const operation = this.pending.operation_id;
    this.sequence++;
    this.publish({ saving: true, error: "" });
    try {
      const records = await changeSceneRegions(this.sceneId, this.pending);
      this.accept(records);
      this.pending = null;
      window.dispatchEvent(new CustomEvent("scene-regions-saved", { detail: this }));
    } catch (reason) {
      const error = "保存场景区域失败：" + message(reason);
      if (reason instanceof ApiRequestError && reason.code === "building_clusters_changed") {
        this.pending = null;
        this.onSaved = undefined;
        this.publish({ saving: false });
        await this.reload();
      } else {
        this.publish({ saving: false, error });
      }
      throw new Error(error);
    }
    const done = this.onSaved;
    this.onSaved = undefined;
    if (this.active) done?.(operation);
  }

  async retry() {
    if (this.pending) await this.send();
    else await this.reload();
  }

  get failedWrite() { return !!this.pending && !this.state.saving; }
  async discardFailed() {
    if (!this.failedWrite) return;
    this.pending = null;
    this.onSaved = undefined;
    this.publish({ ready: false, error: "" });
    await this.reload();
  }
}

export function siteRegionChange(before: readonly SiteRegion[], after: readonly SiteRegion[]) {
  const { added, removed } = changedSiteRegions(before, after);
  const add: MapRegion[] = added.map(r => {
    if (r.kind !== "exclusion" && r.kind !== "feasible") throw new Error("未知选址区域。");
    return { id: regionId(), kind: r.kind, points: r.ring };
  });
  return { add, remove: removed.map(r => r.id) };
}

function message(reason: unknown) { return reason instanceof Error ? reason.message : String(reason); }

export function useSceneRegions(sceneId: string | null, frameId: string | undefined, frame: SiteFrame | null) {
  const store = useMemo(() => new SceneRegions(sceneId, frameId, frame), [sceneId, frameId, frame]);
  useSyncExternalStore(store.subscribe, store.snapshot);
  useEffect(() => {
    store.activate();
    void store.reload();
    const refresh = () => { void store.reload(); };
    const onSave = (event: Event) => {
      const owner = (event as CustomEvent<SceneRegions>).detail;
      if (owner !== store && owner.sceneId === sceneId) refresh();
    };
    window.addEventListener("focus", refresh);
    window.addEventListener("scene-regions-saved", onSave);
    return () => {
      store.deactivate();
      window.removeEventListener("focus", refresh);
      window.removeEventListener("scene-regions-saved", onSave);
    };
  }, [store, sceneId]);
  return store;
}
