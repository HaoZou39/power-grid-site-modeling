import { useState } from "react";
import { routeRankingValue, type RoutingSolution } from "./routing_result.js";

export function TortuosityLimit({ routes, value, remaining, onChange }: {
  routes: RoutingSolution[]; value: number | null; remaining: number; onChange: (value: number | null) => void;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  const values = routes.flatMap(route => routeRankingValue(route, "tortuosity_k") ?? []);
  if (!values.length) return null;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const ceiling = Math.ceil(max * 1000) + 1;
  const reset = () => { setDraft(null); onChange(null); };
  return <>
    <div className="routing-k-limit">
      <span>曲折系数上限</span>
      <input aria-label="全局曲折系数滑条" type="range" min={Math.floor(min * 1000)} max={ceiling}
        value={value === null ? ceiling : Math.min(ceiling - 1, Math.round(value * 1000))}
        onChange={e => {
          setDraft(null);
          const tick = e.currentTarget.valueAsNumber;
          onChange(tick === ceiling ? null : tick / 1000);
        }} />
      <input type="number" aria-label="全局曲折系数上限" min={1} step="any" value={draft ?? value ?? ""}
        placeholder="不限" onChange={e => {
          const { value: text, valueAsNumber: k } = e.currentTarget;
          setDraft(text);
          if (text === "") onChange(null);
          else if (Number.isFinite(k) && k >= 1) onChange(k);
        }} onBlur={() => setDraft(null)} />
      <button type="button" onClick={reset} disabled={value === null}>重置</button>
    </div>
    {!remaining && <p className="routing-k-empty" role="status">
      <span>共 {routes.length} 条候选，当前条件下没有保留线路。最小 K 为 {min.toFixed(3)}。</span>
      {value !== null && <button type="button" onClick={reset}>取消曲折系数限制</button>}
    </p>}
  </>;
}
