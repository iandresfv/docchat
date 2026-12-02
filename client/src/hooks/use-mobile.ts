import { useMediaQuery } from "./use-media-query"

const MOBILE_BREAKPOINT = 768

// Diverges from the shadcn registry hook: no setState in an effect.
export function useIsMobile() {
  return useMediaQuery(`(max-width: ${MOBILE_BREAKPOINT - 1}px)`)
}
