import { useCallback, useEffect, useRef, useState } from "react";
import { getRoutingEngineering, putRoutingEngineering } from "../api";
import { applyProfile, profileUpdate } from "./routing_engineering";
import type { IcingPeriod, SceneEngineering, Voltage } from "./routing_engineering";
import type { RoutingEdit } from "./routing_edit";

export function useSceneEngineering(sceneId: string | null) {
  const [record, setRecord] = useState<{id: string; settings: SceneEngineering} | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [voltage, setVoltage] = useState<Voltage | null>(null);
  const [periodDraft, setPeriod] = useState<IcingPeriod | null | undefined>(undefined);
  const [saving, setSaving] = useState(false);
  const liveScene = useRef(sceneId);
  liveScene.current = sceneId;
  const settings = sceneId && record?.id === sceneId ? record.settings : null;
  const period = periodDraft === undefined ? settings?.icing_return_period_years ?? null : periodDraft;
  const reset = useCallback(() => { setVoltage(null); setPeriod(undefined); }, []);

  useEffect(() => {
    reset(); setError(""); setSaving(false); setRecord(null);
    if (!sceneId) return;
    const controller = new AbortController();
    getRoutingEngineering(sceneId, controller.signal).then(value => {
      if (!controller.signal.aborted) setRecord({id: sceneId, settings: value});
    }).catch(reason => { if (!controller.signal.aborted) setError(String(reason.message ?? reason)); });
    return () => controller.abort();
  }, [sceneId, retry, reset]);

  function resolve(edit: RoutingEdit, requested: Voltage | null = voltage) {
    if (!requested) throw new Error("请明确选择本次选线的电压等级。");
    if (!settings) throw new Error(error || "正在读取场景工程参数。");
    if (requested === voltage && edit.voltage === voltage) return edit.copy({icingPeriod: period});
    return applyProfile(edit, requested, period, settings.profiles[requested]);
  }
  function select(edit: RoutingEdit, value: Voltage) {
    if (!settings) throw new Error(error || "正在读取场景工程参数。");
    setVoltage(value);
    return applyProfile(edit, value, period, settings.profiles[value]);
  }
  async function save(edit: RoutingEdit) {
    if (!sceneId) throw new Error("请先选择场景。");
    const body = profileUpdate(edit);
    setSaving(true);
    try {
      const latest = await putRoutingEngineering(sceneId, body);
      if (liveScene.current === sceneId) setRecord({id: sceneId, settings: latest});
    } finally { if (liveScene.current === sceneId) setSaving(false); }
  }
  return {settings, error, voltage, period, saving, readyToRun: Boolean(settings && voltage && period && !saving), reset, setPeriod, resolve, select, save, retry: () => setRetry(n => n + 1)};
}
