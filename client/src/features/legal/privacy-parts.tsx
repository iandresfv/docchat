import { ArrowLeft, FileText } from "lucide-react"
import type { ReactNode } from "react"
import { Link } from "react-router"

import { LanguageSwitch } from "@/components/shared/language-switch"

import { type Processor, PROCESSORS } from "./processors"

export function PrivacyLayout({
  back,
  title,
  intro,
  children,
}: {
  back: string
  title: string
  intro: ReactNode
  children: ReactNode
}) {
  return (
    <main className="min-h-svh bg-background px-4 py-10">
      <article className="mx-auto flex w-full max-w-2xl flex-col gap-8">
        <header className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Link
              to="/"
              className="flex w-fit items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
            >
              <ArrowLeft className="size-4" aria-hidden />
              {back}
            </Link>
            <LanguageSwitch />
          </div>
          <div className="flex items-center gap-3">
            <span className="flex size-9 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <FileText className="size-4" aria-hidden />
            </span>
            <h1 className="text-2xl font-semibold">{title}</h1>
          </div>
          <p className="text-muted-foreground">{intro}</p>
        </header>
        {children}
      </article>
    </main>
  )
}

export function Section({
  title,
  children,
}: {
  title: string
  children: ReactNode
}) {
  return (
    <section className="flex flex-col gap-3 leading-relaxed">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children}
    </section>
  )
}

/** The list of processors, each linked to its own policy and described in `what`. */
export function Processors({ what }: { what: Record<Processor, string> }) {
  return (
    <ul className="list-disc space-y-2 pl-5">
      {PROCESSORS.map((p) => (
        <li key={p.name}>
          <a
            href={p.policy}
            target="_blank"
            rel="noreferrer"
            className="font-medium underline underline-offset-4"
          >
            {p.name}
          </a>
          : {what[p.name]}
        </li>
      ))}
    </ul>
  )
}

export function Code({ children }: { children: ReactNode }) {
  return <code className="font-mono text-sm">{children}</code>
}
