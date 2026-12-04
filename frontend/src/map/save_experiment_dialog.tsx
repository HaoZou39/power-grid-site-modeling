import { useState } from "react";

export function SaveExperimentDialog({ count, busy, error, defaultName, routing = false, routingFiltered = false, filtered = false, statusText, onClose, onSave }: {
  count: number; busy: boolean; error: string; defaultName: string; routing?: boolean;
  filtered?: boolean;
  routingFiltered?: boolean;
  statusText?: string;
  onClose: () => void; onSave: (name: string) => void;
}) {
  const [name, setName] = useState(defaultName);
  return <div className="scene-build-backdrop" onClick={() => { if (!busy) onClose(); }}>
    <section className="scene-build-dialog" role="dialog" aria-modal="true" aria-label="另存当前实验"
      onClick={(event) => event.stopPropagation()} onKeyDown={(event) => { if (event.key === "Escape" && !busy) onClose(); }}>
      <form onSubmit={(event) => { event.preventDefault(); onSave(name); }}>
        <div className="scene-build-head"><h2>另存当前实验</h2>
          <button type="button" disabled={busy} onClick={onClose}>关闭</button></div>
        <div className="scene-build-body">
          <label>实验名称<input autoFocus value={name} maxLength={120} disabled={busy}
            onChange={(event) => setName(event.target.value)} placeholder="例如：楠溪江筛选结果" /></label>
          <p>{filtered ? `保存全部 ${count} 个方案及筛选记录；选线包含全部走廊，再次导入恢复最后打开的走廊。` : routingFiltered ? `保存“筛选方案”中的全部 ${count} 条线路，采用生成结果时的曲折系数限制和去重规则，不受手动多轮筛选影响。` : routing ? `保存来源结果中的全部 ${count} 条线路，不随当前显示档或区间筛选变化。` : `保存全部 ${count} 个保留方案，包含暂时隐藏的方案，不含已删除方案。`}</p>
          <p className="hud-note">保存后可从「导入案例」重新打开。同名保存会新建案例。</p>
          {busy && <p role="status">{statusText ?? (filtered ? "正在保存筛选版，请稍候…" : "正在评价并保存方案，请稍候…")}</p>}
          {error && <p className="scene-build-error" role="alert">{error}</p>}
        </div>
        <div className="scene-build-actions"><button type="button" disabled={busy} onClick={onClose}>取消</button>
          <button type="submit" className="primary" disabled={busy || !name.trim() || !count}>保存实验</button></div>
      </form>
    </section>
  </div>;
}
