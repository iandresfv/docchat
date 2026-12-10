import { ChevronsUpDown, LogOut, Settings } from "lucide-react"
import { Link } from "react-router"

import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
} from "@/components/ui/sidebar"
import { useT } from "@/i18n/use-t"
import { useSession } from "@/stores/session"

import { signOut } from "../session"

export function UserMenu() {
  const user = useSession((s) => s.user)
  const t = useT()
  if (!user) return null
  const displayName = user.name ?? user.email
  const initial = displayName.charAt(0).toUpperCase()

  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <DropdownMenu>
          <DropdownMenuTrigger
            render={
              <SidebarMenuButton size="lg" aria-label={t.auth.accountMenu} />
            }
          >
            <Avatar className="size-8 rounded-lg">
              {user.avatar_url && (
                // The picture is the provider's: ask for it without saying
                // which page it is shown on.
                <AvatarImage
                  src={user.avatar_url}
                  alt=""
                  referrerPolicy="no-referrer"
                  className="rounded-lg"
                />
              )}
              <AvatarFallback className="rounded-lg bg-accent text-accent-foreground">
                {initial}
              </AvatarFallback>
            </Avatar>
            <span className="min-w-0 flex-1 truncate text-left">
              {displayName}
            </span>
            <ChevronsUpDown className="ml-auto size-4" aria-hidden />
          </DropdownMenuTrigger>
          <DropdownMenuContent side="top" align="start" className="min-w-56">
            <DropdownMenuGroup>
              <DropdownMenuLabel className="truncate">
                {user.email}
              </DropdownMenuLabel>
            </DropdownMenuGroup>
            <DropdownMenuSeparator />
            <DropdownMenuItem render={<Link to="/settings" />}>
              <Settings />
              {t.nav.settings}
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => void signOut()}>
              <LogOut />
              {t.auth.signOut}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </SidebarMenuItem>
    </SidebarMenu>
  )
}
