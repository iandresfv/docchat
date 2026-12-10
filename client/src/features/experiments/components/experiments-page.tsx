import { FlaskConical, RefreshCw } from "lucide-react"
import { useEffect, useState } from "react"
import { Link } from "react-router"

import type { Axis, Components } from "@/api/types"
import { PageHeader } from "@/components/shared/page-header"
import { Alert, AlertAction, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import { Switch } from "@/components/ui/switch"
import { useLocale, useT } from "@/i18n/use-t"
import { formatRelative } from "@/lib/format"
import { cn } from "@/lib/utils"
import { useBreadcrumbs } from "@/stores/breadcrumbs"

import { armText, useComponentCatalog, useExperimentSummary } from "../queries"
import { CombinationsTable } from "./combinations-table"
import { MarginalCard } from "./marginal-card"
import { StartPinnedDialog } from "./start-pinned-dialog"

const axes: Axis[] = ["llm", "retriever", "memory"]

/** Re-renders periodically so "Updated 2 min ago" stays true. */
function useNow(intervalMs: number) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = window.setInterval(() => {
      setNow(Date.now())
    }, intervalMs)
    return () => window.clearInterval(id)
  }, [intervalMs])
  return now
}

export function ExperimentsPage() {
  const t = useT()
  const x = t.experiments
  useBreadcrumbs([{ label: t.nav.experiments }])
  const [includePinned, setIncludePinned] = useState(false)
  const [pinning, setPinning] = useState<Components | null>(null)
  const summary = useExperimentSummary(includePinned)
  const catalog = useComponentCatalog()
  const now = useNow(30_000)
  const locale = useLocale()

  const data = summary.data
  const totalRatings =
    data?.combinations.reduce((sum, c) => sum + c.scores, 0) ?? 0

  return (
    <div className="flex flex-col gap-6 p-4 md:p-6">
      <PageHeader
        title={t.nav.experiments}
        description={x.description}
        actions={
          <>
            <label className="flex items-center gap-2 text-sm">
              <Switch
                checked={includePinned}
                onCheckedChange={setIncludePinned}
              />
              {x.includePinned}
            </label>
            <Button
              variant="outline"
              size="sm"
              disabled={summary.isFetching}
              onClick={() => void summary.refetch()}
            >
              <RefreshCw
                data-icon="inline-start"
                className={cn(summary.isFetching && "animate-spin")}
              />
              {data
                ? x.updated(formatRelative(data.generated_at, locale, now))
                : x.refresh}
            </Button>
          </>
        }
      />

      {summary.isPending ? (
        <>
          <div className="grid gap-4 lg:grid-cols-3">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-56 rounded-xl" />
            ))}
          </div>
          <Skeleton className="h-72 rounded-xl" />
        </>
      ) : summary.isError ? (
        <Alert variant="destructive">
          <AlertTitle>{x.loadFailed}</AlertTitle>
          <AlertAction>
            <Button
              size="sm"
              variant="outline"
              onClick={() => void summary.refetch()}
            >
              <RefreshCw data-icon="inline-start" />
              {t.common.retry}
            </Button>
          </AlertAction>
        </Alert>
      ) : !data || totalRatings === 0 ? (
        <Empty className="border">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <FlaskConical />
            </EmptyMedia>
            <EmptyTitle>{x.emptyTitle}</EmptyTitle>
            <EmptyDescription>{x.emptyDescription}</EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <Button render={<Link to="/documents" />} nativeButton={false}>
              {x.goToLibrary}
            </Button>
          </EmptyContent>
        </Empty>
      ) : (
        <>
          <section aria-labelledby="marginals" className="space-y-3">
            <h2 id="marginals" className="sr-only">
              {x.meanPerComponent}
            </h2>
            <div className="grid gap-4 lg:grid-cols-3">
              {axes.map((axis) => (
                <MarginalCard
                  key={axis}
                  title={t.workspace.axes[axis]}
                  stats={data.marginals[axis]}
                  arms={catalog.data?.[axis] ?? []}
                />
              ))}
            </div>
          </section>

          <section aria-labelledby="combinations" className="space-y-3">
            <div className="flex items-baseline justify-between gap-2">
              <h2 id="combinations" className="text-base font-semibold">
                {x.combinations}
              </h2>
              <span className="text-xs text-muted-foreground">{x.dimmed}</span>
            </div>
            <CombinationsTable
              rows={data.combinations}
              onStartPinned={setPinning}
            />
          </section>
        </>
      )}

      {catalog.data && (
        <section aria-labelledby="glossary" className="space-y-3">
          <h2 id="glossary" className="text-base font-semibold">
            {x.components}
          </h2>
          <div className="grid gap-4 md:grid-cols-3">
            {axes.map((axis) => (
              <div
                key={axis}
                className="space-y-2 rounded-xl border bg-card p-4"
              >
                <h3 className="text-sm font-semibold">
                  {t.workspace.axes[axis]}
                </h3>
                <ul className="space-y-2.5">
                  {catalog.data[axis].map((arm) => (
                    <li key={arm.id} className="space-y-0.5">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-medium">
                          {arm.id}
                        </span>
                        <Badge variant={arm.enabled ? "success" : "muted"}>
                          {arm.enabled ? x.enabled : x.disabled}
                        </Badge>
                      </div>
                      <p className="text-xs text-muted-foreground">
                        {armText(arm, locale)}
                      </p>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </section>
      )}

      <StartPinnedDialog
        components={pinning}
        onClose={() => setPinning(null)}
      />
    </div>
  )
}
