import { ROUTING_ALGORITHM_LABELS, defaultCpuThreads, deviceChoices, normalizeDevices } from "./routing_edit";
import type { ComputeInventory, RoutingEdit } from "./routing_edit";

const FLOW_MODE_LABELS: Record<string, string> = { off: "关闭", auto: "按长度自动", on: "始终启用" };

/** The advanced form edits the same task state as the main routing controls. */
export function RoutingAlgorithmControls({ edit, update, budget, inventory }: {
  edit: RoutingEdit; update: (edit: RoutingEdit) => void; budget?: string; inventory?: ComputeInventory | null;
}) {
  const flow = edit.flowMatchingParameters;
  const presets = edit.generationPresets;
  const flowModes = edit.algorithmSchema.properties?.flow_matching?.properties?.mode?.enum ?? Object.keys(FLOW_MODE_LABELS);
  return <details className="routing-algorithm">
    <summary>
      <span className="routing-algorithm-title">算法参数</span>
      {budget && <span className="routing-budget" aria-label="选线计算预算">{budget}</span>}
    </summary>
    <div className="routing-algorithm-body">
      <button type="button" onClick={() => {
        const next = edit.resetAlgorithm();
        const configured = Number(next.algorithm.cpu_threads);
        if (!inventory || !Number.isInteger(configured)) { update(next); return; }
        const allowed = defaultCpuThreads(configured, inventory.available_cpus);
        update(allowed === configured ? next : next.algorithmParameter("cpu_threads", allowed));
      }}>恢复当前算法默认参数</button>
      {presets && <div className="routing-budget-presets" role="group" aria-label="搜索预算">
        {(["quick", "refinement"] as const).map((preset) => <button key={preset} type="button"
          aria-pressed={edit.generationLimit === presets[preset]} onClick={() => update(edit.useGenerationPreset(preset))}>
          {preset === "quick" ? "快跑" : "精修"}（{presets[preset]} 代）
        </button>)}
        <p className="hud-note">快跑用于初筛，搜索代数较少，可能得到较少的可行线路。</p>
      </div>}
      {edit.algorithm.search_strategy === "pilot_reference" && <p className="hud-note">支持 CPU 参考执行或张量演化与评价；CUDA 设备需显式填写。初始化与规划器仍在 CPU，启用机制以本次配置为准。</p>}
      {edit.algorithm.search_strategy === "pilot_reference" && <p className="hud-note" aria-label="已启用选线机制">{edit.mechanismSummary}</p>}
      {edit.algorithm.search_strategy === "pilot_reference" && "rrt_goal_bias" in (edit.algorithmDefaults.pilot as Record<string, unknown> ?? {}) && <label className="hud-check"><input type="checkbox" checked={edit.rrtEnabled}
        onChange={(event) => update(edit.toggleRrt(event.target.checked))} />RRT 初始化（默认启用，可关闭）</label>}
      {edit.algorithm.search_strategy === "pilot_reference" && edit.algorithm.evolution_backend === "tensor" && Boolean(edit.pilotParameters.lookahead) &&
        <label className="hud-check"><input type="checkbox" checked={edit.lookaheadEnabled}
          onChange={(event) => update(edit.toggleMechanism("cd_rl", event.target.checked))} />走廊与塔数前瞻调度（CD-RL）</label>}
      {edit.algorithm.search_strategy === "pilot_reference" && edit.algorithm.evolution_backend === "tensor" && Boolean(edit.pilotParameters.q_learning) &&
        <label className="hud-check"><input type="checkbox" checked={edit.qLearningEnabled}
          onChange={(event) => update(edit.toggleMechanism("cd_ql", event.target.checked))} />走廊与塔数 Q-learning（CD-QL）</label>}
      {edit.algorithm.search_strategy === "pilot_reference" && edit.algorithm.evolution_backend === "tensor"
        && edit.algorithm.evaluation_backend === "tensor" && Boolean(edit.pilotParameters.contextual_q_learning) &&
        <label className="hud-check"><input type="checkbox" checked={edit.contextualQLearningEnabled}
          onChange={(event) => update(edit.toggleMechanism("ctx_ql", event.target.checked))} />上下文塔数 Q-learning（CTX-QL）</label>}
      {edit.tensorPilot && typeof flow.mode === "string" && <>
        <label>局部流匹配（FM-Steer）<select className="routing-algorithm-control" value={String(flow.mode)}
          onChange={(event) => update(edit.flowMatchingParameter("mode", event.target.value))}>
          {flowModes.map((mode) => <option key={String(mode)} value={String(mode)}>
            {FLOW_MODE_LABELS[String(mode)] ?? String(mode)}
          </option>)}
        </select></label>
        {flow.mode === "auto" && <>
          <label>FM 自动启用阈值（m）<input className="routing-algorithm-control" type="number" min="0" step="any"
            value={String(flow.min_length_m ?? "")}
            onChange={(event) => update(edit.flowMatchingParameter("min_length_m", event.target.value))} /></label>
          <p className="hud-note">端点直线距离达到阈值且已配置 CUDA 时启用 FM。短线或 CPU 配置沿用本次选线策略。</p>
        </>}
        {flow.mode === "on" && <p className="hud-note">所有长度均使用 FM，支持张量 CPU 或 CUDA。</p>}
      </>}
      {edit.algorithm.search_strategy === "pilot_reference" && "initialization_mode" in edit.pilotParameters && <>
        <label>初始化模式<select className="routing-algorithm-control" value={String(edit.pilotParameters.initialization_mode)}
          onChange={(event) => update(edit.pilotParameter("initialization_mode", event.target.value))}>
          {edit.algorithmSchema.properties?.pilot?.properties?.initialization_mode?.enum?.map((mode) =>
            <option key={String(mode)} value={String(mode)}>{{ legacy: "原始参考", pruned: "种子删塔", balanced: "删塔并补齐种群", bounded: "补齐并控制上界扩展", hybrid: "PILOT 混合初始化" }[String(mode)] ?? String(mode)}</option>)}
        </select></label>
        {edit.pilotParameters.initialization_mode === "hybrid" && <p className="hud-note">混合初始化使用多尺度 A* 和 RRT；可在此关闭 RRT。</p>}
        <label>初始化评价上限（种群倍数）<input className="routing-algorithm-control" type="number" min="1" step="1"
          value={String(edit.pilotParameters.initialization_budget_factor)}
          onChange={(event) => update(edit.pilotParameter("initialization_budget_factor", Number(event.target.value)))} /></label>
        {edit.rrtEnabled && <>
              <label>RRT 终点采样概率<input className="routing-algorithm-control" type="number" min="0" max="1" step="any" value={String(edit.pilotParameters.rrt_goal_bias)}
            onChange={(event) => update(edit.pilotParameter("rrt_goal_bias", Number(event.target.value)))} /></label>
              <label>RRT 最小扩展与档距比例<input className="routing-algorithm-control" type="number" min="0" max="1" step="any" value={String(edit.pilotParameters.rrt_min_step_ratio)}
            onChange={(event) => update(edit.pilotParameter("rrt_min_step_ratio", Number(event.target.value)))} /></label>
        </>}
      </>}
      {Object.entries(ROUTING_ALGORITHM_LABELS).filter(([name]) => name in edit.algorithm).map(([name, label]) => name === "devices" ? <DeviceChoice key={name} edit={edit} update={update} inventory={inventory ?? null} />
        : name === "cpu_threads" ? <label key={name}>{label}<input className="routing-algorithm-control" type="number" min={1}
          max={inventory?.available_cpus} step={1} aria-label={label} value={String(edit.algorithm.cpu_threads ?? "")}
          onChange={(event) => update(edit.algorithmParameter(name, event.target.value))} /></label>
        : <label key={name}>{label}
          {edit.algorithmSchema.properties?.[name]?.enum ? <select className="routing-algorithm-control" value={String(edit.algorithm[name] ?? "")}
            onChange={(event) => update(edit.algorithmParameter(name, event.target.value))}>
            {edit.algorithmSchema.properties[name].enum?.map((option) => <option key={String(option)} value={String(option)}>{name === "search_strategy"
              ? (option === "pilot_reference" ? "PILOT 选线策略" : "标准选线策略") : String(option)}</option>)}
          </select> : <input className="routing-algorithm-control" value={String(edit.algorithm[name] ?? "")}
            onChange={(event) => update(edit.algorithmParameter(name, event.target.value))} />}
        </label>)}
    </div>
  </details>;
}

function DeviceChoice({ edit, update, inventory }: { edit: RoutingEdit; update: (edit: RoutingEdit) => void; inventory: ComputeInventory | null }) {
  const current = normalizeDevices(edit.algorithm.devices);
  const gpuAllowed = edit.algorithm.evolution_backend === "tensor" && edit.algorithm.evaluation_backend === "tensor";
  const choices = inventory ? deviceChoices(inventory, gpuAllowed, current) : [{ value: current.join(","), label: current.join("、") || "CPU" }];
  return <label>计算设备<select className="routing-algorithm-control" aria-label="计算设备" value={current.join(",")}
    onChange={(event) => update(edit.algorithmParameter("devices", event.target.value.split(",").filter(Boolean)))}>
    {choices.map((choice) => <option key={choice.value} value={choice.value}>{choice.label}</option>)}
  </select></label>;
}
