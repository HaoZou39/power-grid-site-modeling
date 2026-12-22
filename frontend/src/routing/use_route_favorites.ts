import { useEffect, useMemo, useRef, useState } from "react";
import { createRouteFavorite, deleteRouteFavorite, getRouteFavorites, setRouteFavoriteExistingLine } from "../api";
import type { SiteFrame } from "../map/site_frame";
import type { RoutingSolution } from "./routing_result";
import { favoriteGeometry, localFavorite, sameFavoriteGeometry, snapshotRoute } from "./route_favorites";
import type { RouteFavorite } from "./route_favorites";

export function useRouteFavorites(sceneId: string | undefined, frame: SiteFrame | null, experimentIdRef: { current: string | null } = { current: null }) {
  const [records, setRecords] = useState<RouteFavorite[]>([]);
  const [loadedScene, setLoadedScene] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [reload, setReload] = useState(0);
  const generation = useRef(0), writing = useRef(false);
  useEffect(() => {
    const token = ++generation.current;
    setRecords([]); setLoadedScene(null); setSelectedId(null); setConfirmDelete(false);
    setError(""); setLoading(Boolean(sceneId)); setSaving(false); writing.current = false;
    if (sceneId) void getRouteFavorites(sceneId).then((items) => {
      if (generation.current === token) { setRecords(items); setLoadedScene(sceneId); }
    }).catch((reason) => { if (generation.current === token) setError(String(reason.message ?? reason)); })
      .finally(() => { if (generation.current === token) setLoading(false); });
    return () => { generation.current++; };
  }, [sceneId, reload]);
  const favorites = loadedScene === sceneId ? records : [];
  const local = useMemo(() => frame && loadedScene === sceneId ? records.map((item) => localFavorite(item, frame)) : [], [records, loadedScene, sceneId, frame]);
  const lines = useMemo(() => local.filter((item) => item.asExistingLine && !item.outside), [local]);
  const references = useMemo(() => local.filter((item) => !item.asExistingLine && !item.outside), [local]);
  const ready = Boolean(sceneId && loadedScene === sceneId && !loading);
  function findFavorite(route: RoutingSolution) {
    const experimentId = experimentIdRef.current;
    const bound = experimentId ? favorites.find((item) => item.experiment_id === experimentId && item.route_id === route.id) : null;
    if (bound) return bound;
    return frame ? favorites.find((item) => !item.experiment_id && sameFavoriteGeometry(item.points, favoriteGeometry(route, frame))) ?? null : null;
  }
  function isFavorite(route: RoutingSolution) { return findFavorite(route) !== null; }
  async function write(action: () => Promise<void>) {
    if (!ready || writing.current) { setError("收藏尚未加载完成或正在保存，请稍后重试。"); return; }
    const token = generation.current;
    writing.current = true; setSaving(true); setError("");
    try { await action(); }
    catch (reason) { if (generation.current === token) setError(String(reason instanceof Error ? reason.message : reason)); }
    finally { if (generation.current === token) { writing.current = false; setSaving(false); } }
  }
  async function save(route: RoutingSolution, task?: Record<string, unknown> | null, version?: Record<string, unknown> | null) {
    if (!frame || !sceneId || isFavorite(route)) return;
    const points = favoriteGeometry(route, frame), token = generation.current;
    const snapshot = snapshotRoute(route, task, version);
    await write(async () => {
      const saved = await createRouteFavorite(sceneId, points, snapshot, experimentIdRef.current ? { experiment_id: experimentIdRef.current, route_id: route.id } : undefined);
      if (generation.current === token) {
        setRecords((items) => [...items.filter((item) => item.id !== saved.id), saved]); setConfirmDelete(false);
      }
    });
  }
  function noteGeometry(routeId: string, geometryHash: string, points?: RoutingSolution["points"]) {
    const experimentId = experimentIdRef.current;
    if (!experimentId) return;
    const geographic = frame && points ? points.map((point) => frame.localToLngLat({ x: point.x, y: point.y })) : null;
    setRecords((items) => items.map((item) => item.experiment_id === experimentId && item.route_id === routeId
      ? { ...item, geometry_hash: geometryHash, ...(geographic ? { points: geographic } : {}) } : item));
  }
  async function setExistingLine(id: string, enabled: boolean) {
    if (!sceneId) return;
    const token = generation.current;
    await write(async () => {
      const saved = await setRouteFavoriteExistingLine(sceneId, id, enabled);
      if (generation.current === token) setRecords((items) => items.map((item) => item.id === saved.id ? { ...item, as_existing_line: saved.as_existing_line } : item));
    });
  }
  async function remove(id: string) {
    if (!sceneId) return;
    const token = generation.current;
    await write(async () => {
      await deleteRouteFavorite(sceneId, id);
      if (generation.current === token) { setRecords((items) => items.filter((item) => item.id !== id)); setSelectedId(null); setConfirmDelete(false); }
    });
  }
  return { favorites, local, lines, references, selectedId, select: (id: string | null) => { setSelectedId(id); setConfirmDelete(false); },
    loading, saving, ready, error, save, remove, setExistingLine, isFavorite, findFavorite, noteGeometry, confirmDelete, setConfirmDelete,
    retry: () => { setLoading(true); setReload((value) => value + 1); } };
}
