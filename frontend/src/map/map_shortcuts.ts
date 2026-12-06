export type MapCommands = {
  drawing: boolean;
  pan: () => void;
  draw: () => void;
  focus: () => void;
  closeDraft: () => void;
  cancelDraft: () => void;
  undoPoint: () => void;
  previous: () => void;
  next: () => void;
  optimize: () => void;
};

const EDITABLE = new Set(["INPUT", "TEXTAREA", "SELECT"]);

type ShortcutEvent = { key: string; target: unknown; preventDefault(): void };

export function isEditingText(target: unknown): boolean {
  return typeof target === "object" && target !== null && (
    ("tagName" in target && EDITABLE.has(String(target.tagName)))
    || ("isContentEditable" in target && target.isContentEditable === true)
  );
}

/** Keyboard commands for the decision map. The handler list is the extension point. */
export class MapShortcuts {
  constructor(private readonly commands: () => MapCommands) {}

  handle(event: ShortcutEvent): void {
    if (isEditingText(event.target)) return;
    const key = event.key.toLowerCase();
    const commands = this.commands();
    if (key === "v") commands.pan();
    if (key === "b") commands.draw();
    if (key === "f") commands.focus();
    if (event.key === "Enter" && commands.drawing) {
      event.preventDefault();
      commands.closeDraft();
    }
    if (key === "escape") commands.cancelDraft();
    if (event.key === "Backspace" && commands.drawing) {
      event.preventDefault();
      commands.undoPoint();
    }
    if (key === "[") commands.previous();
    if (key === "]") commands.next();
    if (key === "p") commands.optimize();
  }
}
