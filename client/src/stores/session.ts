import { create } from "zustand"

import type { User } from "@/api/types"

export type SessionStatus = "unknown" | "authenticated" | "anonymous"

export type SessionEndReason = "signout" | "expired" | "deleted"

interface SessionState {
  status: SessionStatus
  /** Access JWT, kept in memory only. */
  accessToken: string | null
  user: User | null
  /** Why the session ended, so the UI can explain it once. */
  endReason: SessionEndReason | null
  setAccessToken: (token: string) => void
  signedIn: (token: string, user: User) => void
  signedOut: (reason: SessionEndReason | null) => void
}

export const useSession = create<SessionState>()((set) => ({
  status: "unknown",
  accessToken: null,
  user: null,
  endReason: null,
  setAccessToken: (accessToken) => set({ accessToken }),
  signedIn: (accessToken, user) =>
    set({ status: "authenticated", accessToken, user, endReason: null }),
  signedOut: (endReason) =>
    set({ status: "anonymous", accessToken: null, user: null, endReason }),
}))
