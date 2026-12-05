import { useCallback, useEffect, useRef, useState } from "react";
import { getScenePowerLines } from "../api";
import type { PowerLayer } from "./power_lines";

export function usePowerLines(scene: string | null, frameId: string | undefined, reach: number) {
  const [revision, setRevision] = useState(0);
  const key = JSON.stringify([scene, frameId, reach, revision]);
  const [response, setResponse] = useState<{ key: string; value?: PowerLayer; error?: string } | null>(null);
  const channel = useRef<BroadcastChannel | null>(null);
  const refresh = useCallback(() => setRevision(value => value + 1), []);

  useEffect(() => {
    if (!scene) return;
    const controller = new AbortController();
    void getScenePowerLines(scene, reach, controller.signal).then(value => {
      if (!controller.signal.aborted) setResponse({ key, value });
    }).catch(error => { if (!controller.signal.aborted) setResponse({ key, error: error.message }); });
    return () => controller.abort();
  }, [scene, key, reach]);

  useEffect(() => {
    if (!scene) return;
    window.addEventListener("focus", refresh);
    const updates = typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel("power-line-publications");
    if (updates) updates.onmessage = refresh;
    channel.current = updates;
    return () => {
      window.removeEventListener("focus", refresh);
      updates?.close();
      channel.current = null;
    };
  }, [scene, refresh]);

  function published() {
    refresh();
    channel.current?.postMessage("published");
  }
  const current = response?.key === key ? response : null;
  return { layer: current?.value, error: current?.error, reach, refresh, published, blocked: !current?.value };
}
