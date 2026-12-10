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
import { links } from "@/lib/links"
import { strings } from "@/lib/strings"

const OPTIONS = [
  {
    href: links.kofi,
    label: strings.support.kofi,
    host: "Ko-fi",
    Icon: Coffee,
  },
  {
    href: links.sponsors,
    label: strings.support.sponsors,
    host: "GitHub",
    Icon: Heart,
  },
] as const

/** A quiet line above the account menu, opening the ways to donate. */
export function SupportMenu() {
  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <DropdownMenu>
          <DropdownMenuTrigger
            render={
              <SidebarMenuButton
                size="sm"
                tooltip={strings.support.label}
                className="text-sidebar-foreground/70"
              />
            }
          >
            <HandHeart aria-hidden />
            <span>{strings.support.label}</span>
          </DropdownMenuTrigger>
          <DropdownMenuContent side="top" align="start" className="min-w-52">
            {OPTIONS.map(({ href, label, host, Icon }) => (
              <DropdownMenuItem
                key={href}
                render={<a href={href} target="_blank" rel="noreferrer" />}
              >
                <Icon />
                {label}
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
