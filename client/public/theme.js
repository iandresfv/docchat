// Applies the theme before first paint to avoid a flash (see lib/theme.ts). A file, not an
// inline script, so the Content-Security-Policy can forbid inline scripts.
{
  try {
    const theme = localStorage.getItem("docchat.theme") ?? "system"
    const dark =
      theme === "dark" ||
      (theme === "system" && matchMedia("(prefers-color-scheme: dark)").matches)
    document.documentElement.classList.toggle("dark", dark)
  } catch {
    // Storage is blocked: the app applies the theme once it loads.
  }
}
