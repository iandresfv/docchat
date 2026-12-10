import { useEffect } from "react"
import { useLocation, useNavigate } from "react-router"
import { toast } from "sonner"

import { messages } from "@/i18n/messages"
import { currentLocale } from "@/i18n/use-t"
import { useSession } from "@/stores/session"

/** Sends the user to /signin when the session ends while inside the app. */
export function SessionWatcher() {
  const status = useSession((s) => s.status)
  const endReason = useSession((s) => s.endReason)
  const navigate = useNavigate()
  const location = useLocation()

  useEffect(() => {
    if (status !== "anonymous") return
    const t = messages[currentLocale()].auth
    if (endReason === "expired") toast.error(t.sessionExpired)
    if (endReason === "deleted") toast.success(t.accountDeleted)
    const returnTo =
      endReason === "expired"
        ? `?returnTo=${encodeURIComponent(location.pathname + location.search)}`
        : ""
    void navigate(`/signin${returnTo}`, { replace: true })
  }, [status, endReason, navigate, location.pathname, location.search])

  return null
}
