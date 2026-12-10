import { useMutation, useQuery } from "@tanstack/react-query"
import { LogOut, RefreshCw, Trash2 } from "lucide-react"
import { type ReactNode, useState } from "react"
import { Link } from "react-router"

import { usageApi } from "@/api/endpoints/usage"
import { describeError } from "@/api/errors"
import type { UsagePeriod } from "@/api/types"
import { PageHeader } from "@/components/shared/page-header"
import { ShortcutsTable } from "@/components/shared/shortcuts-table"
import { Alert, AlertAction, AlertTitle } from "@/components/ui/alert"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Progress,
  ProgressLabel,
  ProgressValue,
} from "@/components/ui/progress"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { Switch } from "@/components/ui/switch"
import { deleteAccount, signOut } from "@/features/auth/session"
import {
  LANGUAGE_NAMES,
  type LanguagePreference,
  LOCALES,
} from "@/i18n/locales"
import { useLocale, useT } from "@/i18n/use-t"
import { formatCost, formatTokens } from "@/lib/format"
import { useBreadcrumbs } from "@/stores/breadcrumbs"
import { type Theme, usePreferences } from "@/stores/preferences"
import { useSession } from "@/stores/session"

export function SettingsPage() {
  const t = useT()
  useBreadcrumbs([{ label: t.nav.settings }])

  return (
    <div className="p-4 md:p-6">
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
        <PageHeader title={t.nav.settings} />
        <AppearanceSection />
        <ChatSection />
        <UsageSection />
        <AccountSection />
        <Section
          title={t.shortcuts.title}
          description={t.settings.shortcutsHint}
        >
          <ShortcutsTable />
        </Section>
      </div>
    </div>
  )
}

function Section({
  title,
  description,
  children,
}: {
  title: string
  description?: ReactNode
  children: ReactNode
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2 className="text-base font-semibold">{title}</h2>
        </CardTitle>
        {description && <CardDescription>{description}</CardDescription>}
      </CardHeader>
      <CardContent className="space-y-5">{children}</CardContent>
    </Card>
  )
}

function Row({
  label,
  hint,
  htmlFor,
  children,
}: {
  label: string
  hint?: ReactNode
  htmlFor?: string
  children: ReactNode
}) {
  return (
    <div className="flex flex-col gap-2 md:flex-row md:items-center md:justify-between md:gap-6">
      <div className="space-y-0.5">
        <Label htmlFor={htmlFor}>{label}</Label>
        {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
      </div>
      <div className="md:shrink-0">{children}</div>
    </div>
  )
}

function AppearanceSection() {
  const t = useT()
  const theme = usePreferences((s) => s.theme)
  const setTheme = usePreferences((s) => s.setTheme)
  const language = usePreferences((s) => s.language)
  const setLanguage = usePreferences((s) => s.setLanguage)
  return (
    <Section title={t.settings.appearance}>
      <Row label={t.settings.language} hint={t.settings.languageHint}>
        <RadioGroup
          aria-label={t.settings.language}
          value={language}
          onValueChange={(value) => setLanguage(value as LanguagePreference)}
          className="flex gap-4"
        >
          <label className="flex items-center gap-2 text-sm">
            <RadioGroupItem value="system" />
            {t.theme.system}
          </label>
          {LOCALES.map((option) => (
            <label
              key={option}
              lang={option}
              className="flex items-center gap-2 text-sm"
            >
              <RadioGroupItem value={option} />
              {LANGUAGE_NAMES[option]}
            </label>
          ))}
        </RadioGroup>
      </Row>
      <Row label={t.settings.theme} hint={t.settings.themeHint}>
        <RadioGroup
          aria-label={t.settings.theme}
          value={theme}
          onValueChange={(value) => setTheme(value as Theme)}
          className="flex gap-4"
        >
          {(["system", "light", "dark"] as const).map((value) => (
            <label key={value} className="flex items-center gap-2 text-sm">
              <RadioGroupItem value={value} />
              {t.theme[value]}
            </label>
          ))}
        </RadioGroup>
      </Row>
    </Section>
  )
}

function ChatSection() {
  const t = useT().settings
  const streamAnswers = usePreferences((s) => s.streamAnswers)
  const setStreamAnswers = usePreferences((s) => s.setStreamAnswers)
  const showUsage = usePreferences((s) => s.showUsage)
  const setShowUsage = usePreferences((s) => s.setShowUsage)
  return (
    <Section title={t.chat}>
      <Row label={t.streamAnswers} hint={t.streamHint} htmlFor="pref-stream">
        <Switch
          id="pref-stream"
          checked={streamAnswers}
          onCheckedChange={setStreamAnswers}
        />
      </Row>
      <Row label={t.showUsage} hint={t.showUsageHint} htmlFor="pref-usage">
        <Switch
          id="pref-usage"
          checked={showUsage}
          onCheckedChange={setShowUsage}
        />
      </Row>
    </Section>
  )
}

function UsageSection() {
  const usage = useQuery({ queryKey: ["usage", "me"], queryFn: usageApi.me })
  const locale = useLocale()
  const t = useT()

  return (
    <Section title={t.settings.usage} description={t.settings.usageDescription}>
      {usage.isPending ? (
        <div className="space-y-3">
          <Skeleton className="h-16 rounded-lg" />
          <Skeleton className="h-4 rounded" />
        </div>
      ) : usage.isError ? (
        <Alert variant="destructive">
          <AlertTitle>{t.settings.usageFailed}</AlertTitle>
          <AlertAction>
            <Button
              size="sm"
              variant="outline"
              onClick={() => void usage.refetch()}
            >
              <RefreshCw data-icon="inline-start" />
              {t.common.retry}
            </Button>
          </AlertAction>
        </Alert>
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2">
            <UsageTile label={t.settings.today} period={usage.data.today} />
            <UsageTile label={t.settings.month} period={usage.data.month} />
          </div>
          <Progress
            value={Math.min(
              100,
              Math.round(
                (usage.data.today.tokens / usage.data.limits.daily_tokens) * 100
              )
            )}
          >
            <ProgressLabel>
              {t.settings.dailyBudget(
                formatTokens(usage.data.today.tokens, locale),
                formatTokens(usage.data.limits.daily_tokens, locale)
              )}
            </ProgressLabel>
            <ProgressValue />
          </Progress>
        </>
      )}
    </Section>
  )
}

function UsageTile({ label, period }: { label: string; period: UsagePeriod }) {
  const locale = useLocale()
  const t = useT().settings
  return (
    <div className="rounded-lg border p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <dl className="mt-2 grid grid-cols-3 gap-2">
        {[
          [t.tokens, formatTokens(period.tokens, locale)],
          [t.messages, String(period.messages)],
          [t.cost, formatCost(period.cost_usd, locale)],
        ].map(([term, value]) => (
          <div key={term}>
            <dt className="text-xs text-muted-foreground">{term}</dt>
            <dd className="text-base font-semibold tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

function AccountSection() {
  const t = useT()
  const user = useSession((s) => s.user)
  const signOutMutation = useMutation({
    mutationFn: (everywhere: boolean) => signOut({ everywhere }),
  })
  const pending = signOutMutation.isPending

  return (
    <Section title={t.settings.account}>
      <Row label={t.auth.email} htmlFor="account-email">
        <Input
          id="account-email"
          value={user?.email ?? ""}
          readOnly
          className="md:w-72"
        />
      </Row>
      <div className="flex flex-wrap justify-end gap-2">
        <Button
          variant="outline"
          disabled={pending}
          onClick={() => signOutMutation.mutate(false)}
        >
          {pending && !signOutMutation.variables ? <Spinner /> : <LogOut />}
          {t.auth.signOut}
        </Button>
        <Button
          variant="destructive"
          disabled={pending}
          onClick={() => signOutMutation.mutate(true)}
        >
          {pending && signOutMutation.variables && <Spinner />}
          {t.settings.signOutEverywhere}
        </Button>
      </div>
      <DeleteAccountRow />
    </Section>
  )
}

function DeleteAccountRow() {
  const [open, setOpen] = useState(false)
  const remove = useMutation({ mutationFn: deleteAccount })
  const locale = useLocale()
  const t = useT()

  return (
    <div className="flex flex-col gap-3 border-t pt-5 md:flex-row md:items-center md:justify-between md:gap-6">
      <div className="space-y-0.5">
        <p className="text-sm font-medium">{t.settings.deleteAccount}</p>
        <p className="text-xs text-muted-foreground">
          {t.settings.deleteHint(
            <Link to="/privacy" className="underline underline-offset-4">
              {t.settings.deleteHintLink}
            </Link>
          )}
        </p>
      </div>
      <Button
        variant="destructive"
        className="md:shrink-0"
        onClick={() => setOpen(true)}
      >
        <Trash2 />
        {t.settings.deleteAccount}
      </Button>
      <AlertDialog
        open={open}
        onOpenChange={(next) => {
          if (!remove.isPending) setOpen(next)
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t.settings.deleteTitle}</AlertDialogTitle>
            <AlertDialogDescription>
              {t.settings.deleteDescription}
            </AlertDialogDescription>
          </AlertDialogHeader>
          {remove.isError && (
            <p role="alert" className="text-sm text-destructive">
              {describeError(remove.error, locale).detail ??
                describeError(remove.error, locale).title}
            </p>
          )}
          <AlertDialogFooter>
            <AlertDialogCancel disabled={remove.isPending}>
              {t.common.cancel}
            </AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              disabled={remove.isPending}
              onClick={(event) => {
                // Keep the dialog open until the API answers.
                event.preventDefault()
                remove.mutate()
              }}
            >
              {remove.isPending && <Spinner />}
              {t.settings.deleteAccount}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
