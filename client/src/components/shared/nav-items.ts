import { FlaskConical, Library, Settings } from "lucide-react"

/** `label` names an entry of the dictionaries' `nav` group, read when rendering. */
export const navItems = [
  { to: "/documents", label: "library", icon: Library },
  { to: "/experiments", label: "experiments", icon: FlaskConical },
  { to: "/settings", label: "settings", icon: Settings },
] as const
