import { API_BASE } from "@/lib/env"

import { http } from "../http"
import type {
  AccessToken,
  AuthResponse,
  Credentials,
  IdentityProvider,
  SignInMethods,
  User,
} from "../types"

/**
 * Where the browser goes to sign in with a provider: a page navigation, not a
 * fetch. The API redirects to the provider and, afterwards, to `returnTo`.
 */
export function providerSignInUrl(
  provider: IdentityProvider,
  returnTo: string
): string {
  const query = new URLSearchParams({ returnTo })
  return `${API_BASE}/auth/oauth/${provider}/start?${query.toString()}`
}

export const authApi = {
  methods: () =>
    http.get<SignInMethods>("/auth/providers", { anonymous: true }),
  signup: (body: Credentials) =>
    http.post<AuthResponse>("/auth/signup", body, { anonymous: true }),
  signin: (body: Credentials) =>
    http.post<AuthResponse>("/auth/signin", body, { anonymous: true }),
  /** Uses the HttpOnly refresh cookie; rotates it. */
  refresh: () =>
    http.post<AccessToken>("/auth/refresh", undefined, { anonymous: true }),
  signout: (options?: { everywhere?: boolean }) =>
    http.post<undefined>(
      "/auth/signout",
      options?.everywhere ? { scope: "all" } : undefined
    ),
  me: () => http.get<User>("/auth/me"),
  /** Deletes the account and everything in it. */
  deleteAccount: () => http.delete("/auth/me"),
}
