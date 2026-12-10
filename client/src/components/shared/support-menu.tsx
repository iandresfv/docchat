import { Coffee, HandHeart, Heart } from "lucide-react"

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
} from "@/components/ui/sidebar"
import { useT } from "@/i18n/use-t"
import { links } from "@/lib/links"

/** `label` names an entry of the dictionaries' `support` group. */
const OPTIONS = [
  { href: links.kofi, label: "kofi", host: "Ko-fi", Icon: Coffee },
  { href: links.sponsors, label: "sponsors", host: "GitHub", Icon: Heart },
] as const

/** A quiet line above the account menu, opening the ways to donate. */
export function SupportMenu() {
  const t = useT().support
  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <DropdownMenu>
          <DropdownMenuTrigger
            render={
              <SidebarMenuButton
                size="sm"
                tooltip={t.label}
                className="text-sidebar-foreground/70"
              />
            }
          >
            <HandHeart aria-hidden />
            <span>{t.label}</span>
          </DropdownMenuTrigger>
          <DropdownMenuContent side="top" align="start" className="min-w-52">
            {OPTIONS.map(({ href, label, host, Icon }) => (
              <DropdownMenuItem
                key={href}
                render={<a href={href} target="_blank" rel="noreferrer" />}
              >
                <Icon />
                {t[label]}
                <span className="ml-auto text-xs text-muted-foreground">
                  {host}
                </span>
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
      </SidebarMenuItem>
    </SidebarMenu>
  )
}
