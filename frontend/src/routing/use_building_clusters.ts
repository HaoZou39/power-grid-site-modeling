import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiRequestError, getBuildingClusters, previewBuildingClusters, publishBuildingClusters } from "../api";
import type { BuildingCluster, BuildingClusterPin, ClusterOverlay, ClusterPreview, ClusterState } from "./building_cluster_types";

const NONE: BuildingCluster[] = [];

export function useBuildingClusters(scene: string | null, revision: string | undefined, historical?: BuildingClusterPin | null) {
  const [reload, setReload] = useState(0);
  const key = JSON.stringify([scene, revision, reload]);
  const current = useRef(key);
  current.current = key;
  const [response, setResponse] = useState<{ key: string; data: ClusterState } | null>(null);
  const [preview, setPreview] = useState<ClusterPreview | null>(null);
  const [ids, setIds] = useState<string[]>([]);
  const [reviewing, setReviewing] = useState(false);
  const [work, setWork] = useState<"preview" | "save" | null>(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [focus, setFocus] = useState<{ zone: BuildingCluster } | null>(null);
  const [inspected, setInspected] = useState("");
  const data = response?.key === key ? response.data : null;
  const refresh = useCallback(() => setReload(value => value + 1), []);

  useEffect(() => {
    setPreview(null); setReviewing(false); setIds([]); setWork(null); setInspected(""); setFocus(null); setMessage(""); setError("");
    if (!scene) return;
    const abort = new AbortController();
    getBuildingClusters(scene, abort.signal).then(value => {
      if (!abort.signal.aborted) setResponse({ key, data: value });
    }).catch(reason => { if (!abort.signal.aborted) setError(reason.message); });
    return () => abort.abort();
  }, [scene, key]);

  async function generate(gap?: number, density?: number) {
    if (!scene || !data || work) return;
    setError(""); setMessage(""); setWork("preview");
    try {
      const value = await previewBuildingClusters(scene, gap, density);
      if (current.current !== key) return;
      const applied = new Set(value.pin?.zones.map(zone => zone.id));
      setResponse({ key, data: { ...data, revision: value.revision, pin: value.pin, needs_review: value.needs_review } });
      setPreview(value); setIds(value.zones.filter(zone => applied.has(zone.id)).map(zone => zone.id));
      setReviewing(true); setInspected(""); setFocus(null);
    } catch (reason) { if (current.current === key) setError(reason instanceof Error ? reason.message : String(reason)); }
    finally { if (current.current === key) setWork(null); }
  }
  async function apply() {
    if (!scene || !data || !preview || work) return;
    setWork("save"); setError(""); setMessage("");
    try {
      const value = await publishBuildingClusters(scene, preview.generation, data.revision, ids);
      if (current.current !== key) return;
      setResponse({ key, data: value });
      setMessage(value.pin ? `已生效 ${value.pin.zones.length} 片。新选线将避开这些区域。` : "已撤销场景楼群禁跨区。");
    } catch (reason) {
      if (current.current !== key) return;
      if (reason instanceof ApiRequestError && reason.status === 409) {
        setPreview(null); setReviewing(false);
        try { const value = await getBuildingClusters(scene); if (current.current === key) setResponse({ key, data: value }); }
        catch { if (current.current === key) setResponse(null); }
      }
      if (current.current === key) setError(reason instanceof Error ? reason.message : String(reason));
    } finally { if (current.current === key) setWork(null); }
  }
  const toggle = useCallback((id: string) => {
    setInspected(id); setMessage("");
    setIds(items => items.includes(id) ? items.filter(item => item !== id) : [...items, id]);
  }, []);
  const locate = (zone: BuildingCluster) => { setInspected(zone.id); setFocus({ zone }); };
  const visiblePreview = data && reviewing ? preview : null;
  const applied = data?.pin?.zones ?? NONE;
  const effective = historical === undefined ? applied : historical?.zones ?? NONE;
  const selected = useMemo(() => new Set(ids), [ids]);
  const appliedIds = useMemo(() => new Set(applied.map(zone => zone.id)), [applied]);
  const overlay = useMemo<ClusterOverlay[]>(() => {
    if (!visiblePreview) return effective.map(zone => ({ zone, stage: "active", pendingRemoval: false, selectable: false }));
    const candidates = new Set(visiblePreview.zones.map(zone => zone.id));
    return [...applied.filter(zone => !candidates.has(zone.id)), ...visiblePreview.zones].map(zone => ({
      zone, stage: appliedIds.has(zone.id) ? "active" : selected.has(zone.id) ? "selected" : "candidate",
      pendingRemoval: appliedIds.has(zone.id) && !selected.has(zone.id), selectable: candidates.has(zone.id),
    }));
  }, [visiblePreview, effective, applied, selected, appliedIds]);
  const dirty = !!data?.needs_review || selected.size !== applied.length || applied.some(zone => !selected.has(zone.id));
  return { data, preview: visiblePreview, ids, selected, appliedIds, inspectingHistory: !visiblePreview && historical !== undefined,
    effective, overlay, reviewing, work, focus, inspected, error, message, dirty, refresh, toggle, locate, apply, generate,
    blocked: !data || data.needs_review || work === "save",
    chooseAll: (checked: boolean) => { setIds(checked ? preview?.zones.map(zone => zone.id) ?? [] : []); setMessage(""); },
    close: () => { setReviewing(false); setFocus(null); setMessage(""); } };
}
