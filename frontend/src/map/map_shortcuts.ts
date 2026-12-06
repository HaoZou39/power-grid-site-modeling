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

type ShortcutEvent = Pick<KeyboardEvent, "key" | "target" | "ctrlKey" | "metaKey" | "altKey" | "preventDefault">;

export function isEditingText(target: unknown): boolean {
  return typeof target === "object" && target !== null && (
    ("tagName" in target && EDITABLE.has(String(target.tagName)))
    || ("isContentEditable" in target && target.isContentEditable === true)
  );
}

export function acceptsMapShortcut(event: ShortcutEvent): boolean {
  return !event.ctrlKey && !event.metaKey && !event.altKey && !isEditingText(event.target);
}

/** Keyboard commands for the decision map. The handler list is the extension point. */
export class MapShortcuts {
  constructor(private readonly commands: () => MapCommands) {}

  handle(event: ShortcutEvent): void {
    if (!acceptsMapShortcut(event)) return;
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
