import { Link, useMatch } from "react-router"

import { useT } from "@/i18n/use-t"
import { cn } from "@/lib/utils"

import { navItems } from "./nav-items"

export function MobileNav() {
  const t = useT()
  return (
    <nav
      aria-label={t.shell.primaryNav}
      className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-3 border-t bg-card pb-[env(safe-area-inset-bottom)] md:hidden"
    >
      {navItems.map((item) => (
        <MobileNavItem key={item.to} {...item} />
      ))}
    </nav>
  )
}

function MobileNavItem({ to, label, icon: Icon }: (typeof navItems)[number]) {
  const isActive = useMatch({ path: to, end: false }) !== null
  const t = useT()
  return (
    <Link
      to={to}
      aria-current={isActive ? "page" : undefined}
      className={cn(
        "flex h-14 flex-col items-center justify-center gap-0.5 text-xs text-muted-foreground",
        isActive && "text-primary"
      )}
    >
      <Icon className="size-5" aria-hidden />
      {t.nav[label]}
    </Link>
  )
}
