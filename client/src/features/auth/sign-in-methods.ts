import { useQuery } from "@tanstack/react-query"

import { authApi } from "@/api/endpoints/auth"
import type { SignInMethods } from "@/api/types"

/** What an API that cannot be asked is assumed to offer: the password form. */
const FALLBACK: SignInMethods = { password: true, oauth: [] }

/** The sign-in methods the API offers; `undefined` until it has answered. */
export function useSignInMethods(): SignInMethods | undefined {
  const query = useQuery({
    queryKey: ["auth", "methods"],
    queryFn: authApi.methods,
    staleTime: Infinity,
  })
  if (query.isError) return FALLBACK
  return query.data
}
