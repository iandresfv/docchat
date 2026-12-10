/**
 * `Mod` renders as ⌘ on Apple, Ctrl elsewhere. `action` names an entry of the dictionaries'
 * `shortcuts.actions`.
 */
export const shortcuts = [
  { keys: ["Enter"], action: "send" },
  { keys: ["Shift", "Enter"], action: "newLine" },
  { keys: ["Mod", "K"], action: "focus" },
  { keys: ["Esc"], action: "stop" },
  { keys: ["["], action: "previous" },
  { keys: ["]"], action: "next" },
  { keys: ["Mod", "B"], action: "sidebar" },
  { keys: ["?"], action: "help" },
] as const

export function displayKey(key: string): string {
  if (key !== "Mod") return key
  const apple = /Mac|iPhone|iPad/.test(
    navigator.platform || navigator.userAgent
  )
  return apple ? "⌘" : "Ctrl"
}
