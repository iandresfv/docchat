import { create } from "zustand"
import { createJSONStorage, persist } from "zustand/middleware"

import type { LanguagePreference } from "@/i18n/locales"

export type Theme = "system" | "light" | "dark"

export type LibraryView = "grid" | "table"

interface PreferencesState {
  theme: Theme
  language: LanguagePreference
  libraryView: LibraryView
  viewerCollapsed: boolean
  /** Show "1.8 s · 3.9k in / 412 out · $0.0006" under answers. */
  showUsage: boolean
  /** Stream answers token by token (SSE) instead of waiting for the full reply. */
  streamAnswers: boolean
  setTheme: (theme: Theme) => void
  setLanguage: (language: LanguagePreference) => void
  setLibraryView: (view: LibraryView) => void
  setViewerCollapsed: (collapsed: boolean) => void
  setShowUsage: (show: boolean) => void
  setStreamAnswers: (stream: boolean) => void
}

/** Per-device UI preferences persisted in localStorage. */
export const usePreferences = create<PreferencesState>()(
  persist(
    (set) => ({
      theme: "system",
      language: "system",
      libraryView: "grid",
      viewerCollapsed: false,
      showUsage: true,
      streamAnswers: true,
      setTheme: (theme) => set({ theme }),
      setLanguage: (language) => set({ language }),
      setLibraryView: (libraryView) => set({ libraryView }),
      setViewerCollapsed: (viewerCollapsed) => set({ viewerCollapsed }),
      setShowUsage: (showUsage) => set({ showUsage }),
      setStreamAnswers: (streamAnswers) => set({ streamAnswers }),
    }),
    {
      name: "docchat.preferences",
      version: 1,
      storage: createJSONStorage(() => localStorage),
    }
  )
)
