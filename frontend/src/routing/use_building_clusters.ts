import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiRequestError, previewBuildingClusters, publishBuildingClusters } from "../api";
import type { LocalPoint } from "../map/site_frame";
import type { SceneRegions } from "../map/scene_regions";
import type { BuildingCluster, ClusterOverlay, ClusterPreview } from "./building_cluster_types";

const NONE: BuildingCluster[] = [];

export function useBuildingClusters(store: SceneRegions, locateRegion: (points: LocalPoint[]) => void,
                                    scene: string | null, sceneRevision: string | undefined) {
  const key = JSON.stringify([scene, sceneRevision]);
  const current = useRef(key);
  current.current = key;
  const data = scene && store.snapshot().ready ? store.snapshot().clusterState : null;
  const [preview, setPreview] = useState<(ClusterPreview & { key: string }) | null>(null);
  const [ids, setIds] = useState<string[]>([]);
  const [work, setWork] = useState<"preview" | "save" | null>(null);
  const [error, setError] = useState("");
  const [savedRevision, setSavedRevision] = useState<string | null>(null);
  const message = savedRevision && data?.revision === savedRevision
    ? (data.pin ? `已将 ${data.pin.zones.length} 片楼群加入选线禁区。` : "已撤销场景楼群禁区。") : "";
  const [inspected, setInspected] = useState("");
  const visiblePreview = data && preview?.key === key && preview.revision === data.revision ? preview : null;
  const refresh = useCallback(() => {
    setPreview(null); setError("");
    void store.reload();
  }, [store]);

  useEffect(() => {
    setPreview(null); setIds([]); setWork(null); setInspected(""); setSavedRevision(null); setError("");
    if (scene && store.snapshot().ready) void store.reload();
  }, [key, scene, store]);

  async function generate(gap?: number, density?: number) {
    if (!scene || !data || work) return;
    setError(""); setSavedRevision(null); setWork("preview");
    try {
      const value = await previewBuildingClusters(scene, gap, density);
      if (current.current !== key) return;
      if (store.snapshot().clusterState?.revision !== value.revision) await store.reload();
      if (current.current !== key) return;
      if (store.snapshot().clusterState?.revision !== value.revision) throw new Error("场景禁区已变化，请重新预览。");
      const applied = new Set(value.pin?.zones.map(zone => zone.id));
      setPreview({ ...value, key }); setIds(value.zones.filter(zone => applied.has(zone.id)).map(zone => zone.id));
      setInspected("");
    } catch (reason) { if (current.current === key) setError(reason instanceof Error ? reason.message : String(reason)); }
    finally { if (current.current === key) setWork(null); }
  }

  async function apply() {
    if (!scene || !visiblePreview || work) return;
    setWork("save"); setError(""); setSavedRevision(null);
    try {
      const value = await publishBuildingClusters(scene, visiblePreview.generation, visiblePreview.revision, ids);
      if (current.current !== key) return;
      setPreview(null);
      if (!await store.reload() || current.current !== key) return;
      setSavedRevision(value.revision);
    } catch (reason) {
      if (current.current !== key) return;
      if (reason instanceof ApiRequestError && reason.status === 409) {
        setPreview(null); await store.reload();
      }
      if (current.current === key) setError(reason instanceof Error ? reason.message : String(reason));
    } finally { if (current.current === key) setWork(null); }
  }

  const toggle = useCallback((id: string) => {
    setInspected(id); setSavedRevision(null);
    setIds(items => items.includes(id) ? items.filter(item => item !== id) : [...items, id]);
  }, []);
  const locate = (zone: BuildingCluster) => { setInspected(zone.id); locateRegion(zone.rings[0].map(([x, y]) => ({ x, y }))); };
  const applied = data?.pin?.zones ?? NONE;
  const selected = useMemo(() => new Set(ids), [ids]);
  const appliedIds = useMemo(() => new Set(applied.map(zone => zone.id)), [applied]);
  const overlay = useMemo<ClusterOverlay[]>(() => {
    if (!visiblePreview) return applied.map(zone => ({ zone, stage: "active", pendingRemoval: false, selectable: false }));
    const candidates = new Set(visiblePreview.zones.map(zone => zone.id));
    return [...applied.filter(zone => !candidates.has(zone.id)), ...visiblePreview.zones].map(zone => ({
      zone, stage: appliedIds.has(zone.id) ? "active" : selected.has(zone.id) ? "selected" : "candidate",
      pendingRemoval: appliedIds.has(zone.id) && !selected.has(zone.id), selectable: candidates.has(zone.id),
    }));
  }, [visiblePreview, applied, selected, appliedIds]);
  const dirty = !!data?.needs_review || selected.size !== applied.length || applied.some(zone => !selected.has(zone.id));
  return { data, preview: visiblePreview, ids, selected, appliedIds, overlay, work, inspected, error, message, dirty,
    refresh, toggle, locate, apply, generate, blocked: !data || data.needs_review || work === "save",
    chooseAll: (checked: boolean) => { setIds(checked ? visiblePreview?.zones.map(zone => zone.id) ?? [] : []); setSavedRevision(null); },
    close: () => { setPreview(null); setSavedRevision(null); } };
}
