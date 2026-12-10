import { FileText } from "lucide-react"
import type { ReactNode } from "react"
import { Link, Outlet, useMatch } from "react-router"

import { LanguageSwitch } from "@/components/shared/language-switch"
import { useT } from "@/i18n/use-t"
import { links } from "@/lib/links"

export function AuthLayout() {
  const t = useT()
  // The sign-in card links Privacy in its explanation of why to sign in.
  const onSignin = useMatch("/signin") !== null
  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-6 bg-background p-4">
      <div className="flex flex-col items-center gap-2 text-center">
        <span className="flex size-10 items-center justify-center rounded-xl bg-primary text-primary-foreground">
          <FileText className="size-5" aria-hidden />
        </span>
        <p className="text-xl font-semibold">{t.app.name}</p>
        <p className="max-w-xs text-muted-foreground">{t.app.tagline}</p>
      </div>
      <div className="w-full max-w-[400px] space-y-3">
        <Outlet />
        {import.meta.env.VITE_API_MOCKS === "true" && (
          <p className="rounded-lg border border-dashed px-3 py-2 text-center text-xs text-muted-foreground">
            {t.auth.mockHint}{" "}
            <span className="font-mono whitespace-nowrap">
              demo@docchat.dev
            </span>{" "}
            / <span className="font-mono whitespace-nowrap">docchat-demo</span>
          </p>
        )}
        <div className="space-y-1 pt-2 text-center text-xs text-balance text-muted-foreground">
          <p>
            {t.auth.coffeeQuestion}{" "}
            {/* An emoji stays on the line of the words it ends. */}
            <span className="whitespace-nowrap">
              <ExternalLink href={links.kofi}>{t.support.kofi}</ExternalLink>{" "}
              <span aria-hidden>☕</span>
            </span>
          </p>
          <p>
            {t.auth.codeLine({
              github: (text) => (
                <ExternalLink href={links.source}>{text}</ExternalLink>
              ),
              sponsors: (text) => (
                <ExternalLink href={links.sponsors}>{text}</ExternalLink>
              ),
              ending: (word, emoji) => (
                <span className="whitespace-nowrap">
                  {word} <span aria-hidden>{emoji}</span>
                </span>
              ),
            })}
          </p>
        </div>
        {!onSignin && (
          <p className="text-center text-xs text-muted-foreground">
            <Link to="/privacy" className="underline-offset-4 hover:underline">
              {t.auth.privacy}
            </Link>
          </p>
        )}
        <LanguageSwitch />
      </div>
    </main>
  )
}

function ExternalLink({
  href,
  children,
}: {
  href: string
  children: ReactNode
}) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className="whitespace-nowrap underline underline-offset-4 hover:text-foreground"
    >
      {children}
    </a>
  )
}
