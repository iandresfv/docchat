// Applies the theme and the language before first paint, to avoid a flash (see lib/theme.ts
// and i18n/use-t.ts). A file, not an inline script, so the Content-Security-Policy can forbid
// inline scripts.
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
  try {
    // The same choice as resolveLocale() in src/i18n/locales.ts, with the same offered list.
    const offered = ["en"]
    const language = localStorage.getItem("docchat.lang") ?? "system"
    const primaries = (
      language === "system" ? navigator.languages : [language]
    ).map((tag) => tag.split("-")[0].toLowerCase())
    document.documentElement.lang =
      primaries.find((primary) => offered.includes(primary)) ?? "en"
  } catch {
    // Storage is blocked: the app sets the language once it loads.
  }
}
