import type { ReactNode } from "react";

export function OptimizationPanel({ mode, open, onClose, resizeHandle, footer, children }: {
  mode: "site" | "routing";
  open: boolean;
  onClose: () => void;
  resizeHandle?: ReactNode;
  footer?: ReactNode;
  children: ReactNode;
}) {
  const label = mode === "site" ? "选址" : "选线";
  const className = ["hud-panel", mode === "routing" && "routing-controls", !open && "minimized"].filter(Boolean).join(" ");
  return <aside className={className} hidden={!open && !footer} aria-label={open ? `${label}配置` : "土地类型修改"}>
    {open && <>
      {resizeHandle}
      <div className="hud-panel-head">
        <p className="hud-kicker">{label}优化</p>
        <button type="button" className="work-panel-collapse" aria-label="收起优化参数设置" onClick={onClose}>收起</button>
      </div>
    </>}
    <div id={`${mode}-controls-body`} className="hud-panel-body" hidden={!open}>{children}</div>
    {footer}
  </aside>;
}
