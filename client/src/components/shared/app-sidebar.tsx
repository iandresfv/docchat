import { FileText } from "lucide-react"
import type { ReactNode } from "react"
import { Link, useMatch } from "react-router"

import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
} from "@/components/ui/sidebar"
import { useT } from "@/i18n/use-t"

import { navItems } from "./nav-items"
import { SupportMenu } from "./support-menu"

export function AppSidebar({ footer }: { footer?: ReactNode }) {
  const t = useT()
  return (
    <Sidebar collapsible="icon">
      <SidebarHeader>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton
              size="lg"
              render={<Link to="/documents" />}
              tooltip={t.app.name}
            >
              <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground">
                <FileText className="size-4" aria-hidden />
              </span>
              <span className="text-base font-semibold">{t.app.name}</span>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupContent>
            <SidebarMenu>
              {navItems.map((item) => (
                <NavItem key={item.to} {...item} />
              ))}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>
      <SidebarFooter>
        <SupportMenu />
        {footer}
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  )
}

function NavItem({ to, label, icon: Icon }: (typeof navItems)[number]) {
  const isActive = useMatch({ path: to, end: false }) !== null
  const text = useT().nav[label]
  return (
    <SidebarMenuItem>
      <SidebarMenuButton
        isActive={isActive}
        tooltip={text}
        render={<Link to={to} aria-current={isActive ? "page" : undefined} />}
      >
        <Icon className="size-5" aria-hidden />
        <span>{text}</span>
      </SidebarMenuButton>
    </SidebarMenuItem>
  )
}
