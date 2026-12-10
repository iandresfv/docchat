import { useQuery } from "@tanstack/react-query"

import { experimentsApi } from "@/api/endpoints/experiments"
import type { Arm, Axis, ComponentCatalog } from "@/api/types"
import type { Locale } from "@/i18n/locales"
import { messages } from "@/i18n/messages"
import { formatScore } from "@/lib/format"

export const experimentKeys = {
  all: ["experiments"] as const,
  components: () => [...experimentKeys.all, "components"] as const,
  summary: (includePinned: boolean) =>
    [...experimentKeys.all, "summary", { includePinned }] as const,
}

export function useExperimentSummary(includePinned: boolean) {
  return useQuery({
    queryKey: experimentKeys.summary(includePinned),
    queryFn: () => experimentsApi.summary(includePinned),
  })
}

/** Below this many ratings an arm's mean is shown as unreliable. */
export const LOW_SAMPLE = 5

export function formatMean(mean: number | null, locale: Locale): string {
  if (mean === null) return "—"
  const fixed = formatScore(mean, locale)
  return mean > 0 ? `+${fixed}` : fixed
}

/** The arm catalog rarely changes: cache it for the session. */
export function useComponentCatalog() {
  return useQuery({
    queryKey: experimentKeys.components(),
    queryFn: experimentsApi.components,
    staleTime: Infinity,
  })
}

/** An arm's description in `locale`; the API's English when the dictionary lacks the arm. */
export function armText(arm: Arm, locale: Locale): string {
  return messages[locale].experiments.arms[arm.id] ?? arm.description
}

export function armDescription(
  catalog: ComponentCatalog | undefined,
  axis: Axis,
  id: string,
  locale: Locale
): string | undefined {
  const arm = catalog?.[axis].find((a) => a.id === id)
  return arm && armText(arm, locale)
}
