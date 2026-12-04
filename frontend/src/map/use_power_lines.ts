import { useEffect, useRef, useState } from "react";
import { choosePowerSource, getScenePowerLines } from "../api";
import type { PowerLayer } from "./power_lines";

export function usePowerLines(scene: string | null, frameId: string | undefined, reach: number) {
  const [revision, setRevision] = useState(0);
  const [preview, setPreview] = useState<{ scope: string; id: string } | null>(null);
  const scope = JSON.stringify([scene, frameId, reach, revision]);
  const previewId = preview?.scope === scope ? preview.id : null;
  const key = JSON.stringify([scope, previewId]);
  const [response, setResponse] = useState<{ key: string; value?: PowerLayer; error?: string } | null>(null);
  const current = useRef(key);
  current.current = key;
  const [saving, setSaving] = useState<string | null>(null);
  function refresh() { setRevision(value => value + 1); }

  useEffect(() => {
    if (!scene) return;
    const controller = new AbortController();
    void getScenePowerLines(scene, reach, previewId, controller.signal).then(value => {
      if (!controller.signal.aborted) setResponse({ key, value });
    }).catch(error => { if (!controller.signal.aborted) setResponse({ key, error: error.message }); });
    return () => controller.abort();
  }, [scene, key, reach, previewId]);

  async function choose(id: string) {
    if (!scene || saving === key) return;
    setSaving(key);
    try {
      await choosePowerSource(scene, id, reach);
      if (key === current.current) refresh();
    } catch (error) {
      if (key === current.current) setResponse({ key, error: error instanceof Error ? error.message : String(error) });
    } finally {
      setSaving(value => value === key ? null : value);
    }
  }
  const result = response?.key === key ? response : null;
  const layer = result?.value;
  return { layer, error: result?.error, reach, previewId, refresh, choose, saving: saving === key,
    preview: (id: string) => setPreview({ scope, id }),
    blocked: !layer || layer.status === "choose" || saving === key };
}
