import { useEffect, useMemo, useRef, useState } from "react";
import { ApiRequestError, applyPowerExclusion, previewPowerExclusion } from "../api";
import { CoordinateDialog } from "./coordinate_dialog";
import type { LocalPoint } from "./site_frame";
import type { PowerLineSelection } from "./power_lines";

export type PowerEditContext = {
  scene: string; frame: string; revision: string; reach: number; mode: string;
  refresh: () => void; notice: (text: string) => void;
};

type Draft = {
  key: string; selection: PowerLineSelection; first?: [number, number]; part?: number;
  stage: "pick" | "loading" | "confirm" | "saving" | "failed";
  preview?: GeoJSON.FeatureCollection; error?: string;
};

export function usePowerLineExclusion(context: PowerEditContext | undefined, base: GeoJSON.FeatureCollection | null) {
  const key = context && JSON.stringify([context.scene, context.frame, context.revision, context.reach, context.mode]);
  const [state, setState] = useState<Draft | null>(null);
  const draft = key && state?.key === key ? state : null;
  const current = useRef(key);
  current.current = key;
  const pending = useRef<AbortController | null>(null);
  const applying = useRef(false);
  useEffect(() => {
    current.current = key;
    setState(null);
    return () => {
      pending.current?.abort();
      if (current.current === key) current.current = undefined;
    };
  }, [key]);

  function cancel() {
    if (applying.current) return;
    pending.current?.abort();
    setState(null);
  }

  function failed(error: unknown, previous: Draft) {
    if (error instanceof ApiRequestError && error.status === 409) {
      context?.notice(error.message);
      context?.refresh();
      setState(null);
    } else {
      setState({ ...previous, stage: previous.preview ? "confirm" : "failed",
        error: error instanceof Error ? error.message : String(error) });
    }
  }

  async function preview(selection: PowerLineSelection) {
    if (!context || !key || current.current !== key || applying.current) return;
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    const next: Draft = { key, selection, stage: "loading" };
    setState(next);
    try {
      const result = await previewPowerExclusion(context.scene, selection, controller.signal);
      if (!controller.signal.aborted && current.current === key) setState({ ...next, stage: "confirm", preview: result.features });
    } catch (error) {
      if (!controller.signal.aborted && current.current === key) failed(error, next);
    }
  }

  function actions(props: Record<string, unknown>, point: LocalPoint) {
    if (!context || !key || (props.kind !== "center" && props.kind !== "edge") || !props.id || !props.version) return;
    const selection: PowerLineSelection = { dataset_id: String(props.id), version: String(props.version),
      record_id: Number(props.record_id), frame_id: context.frame, revision: context.revision, reach_m: context.reach };
    return {
      whole: () => { void preview(selection); },
      section: props.kind === "center" ? () => {
        if (current.current === key && !applying.current) setState({ key, selection, stage: "pick", first: [point.x, point.y], part: Number(props.part) });
      } : undefined,
    };
  }

  function pickEnd(props: Record<string, unknown> | null | undefined, point: LocalPoint) {
    if (draft?.stage !== "pick" || !draft.first) return;
    const selection = draft.selection;
    if (props?.kind !== "center" || props.id !== selection.dataset_id || props.version !== selection.version
        || Number(props.record_id) !== selection.record_id || Number(props.part) !== draft.part) {
      setState({ ...draft, error: "请在同一条连续线路上点选终点。" });
      return;
    }
    void preview({ ...selection, part: draft.part, points: [draft.first, [point.x, point.y]] });
  }

  async function confirm() {
    if (!context || !draft || draft.stage !== "confirm" || applying.current) return;
    applying.current = true;
    setState({ ...draft, stage: "saving", error: undefined });
    try {
      await applyPowerExclusion(context.scene, draft.selection);
      if (current.current === key) {
        setState(null);
        context.notice("已在当前场景排除所选线路。");
      }
      context.refresh();
    } catch (error) {
      if (current.current === key) failed(error, draft);
    } finally { applying.current = false; }
  }

  const highlight = draft?.preview;
  const features = useMemo(() => !highlight || !base ? base : { ...base, features: [
    ...base.features, ...highlight.features.map(f => ({ ...f, properties: { kind: "exclusion-preview" } })),
  ] }, [base, highlight]);
  const panel = draft && <CoordinateDialog title="排除当前场景的既有线路" onClose={cancel}>
    <p>{draft.stage === "pick" ? "起点已选定，请在同一条线上点击终点。"
      : draft.stage === "loading" ? "正在读取选中范围…"
      : draft.selection.points ? "红色高亮为沿原线选中的区段。" : "选中源记录的所有分段将在当前场景排除。"}</p>
    {draft.preview && <p>确认后，地图和后续选线、重评一起生效。</p>}
    {draft.error && <p role="alert">{draft.error}</p>}
    <div className="hud-actions">
      <button type="button" onClick={cancel} disabled={draft.stage === "saving"}>取消</button>
      {draft.stage === "failed" && <button type="button" onClick={() => void preview(draft.selection)}>重试预览</button>}
      {draft.preview && <button type="button" className="primary" disabled={draft.stage === "saving"} onClick={() => void confirm()}>确认排除</button>}
    </div>
  </CoordinateDialog>;
  return { actions, pickEnd, active: Boolean(draft), features, panel };
}
