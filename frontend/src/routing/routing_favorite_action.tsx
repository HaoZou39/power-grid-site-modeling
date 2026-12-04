import { useState } from "react";

export function RoutingFavoriteAction({ favoriteId, busy, saving, onSave, onRemove }: {
  favoriteId: string | null; busy: boolean; saving: boolean;
  onSave: () => void; onRemove: (id: string) => void;
}) {
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const confirming = favoriteId !== null && confirmId === favoriteId;
  return <>
    <button type="button" className="legend-toggle" disabled={busy || saving} onClick={() => {
      if (!favoriteId) onSave();
      else if (confirming) onRemove(favoriteId);
      else setConfirmId(favoriteId);
    }}>
      {saving ? favoriteId ? "取消中…" : "收藏中…" : !favoriteId ? "收藏线路" : confirming ? "确认取消" : "取消收藏"}
    </button>
    {confirming && <button type="button" disabled={saving} onClick={() => setConfirmId(null)}>取消</button>}
  </>;
}
