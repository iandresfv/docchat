import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation } from "@tanstack/react-query"
import { CircleAlert } from "lucide-react"
import { useMemo, useState } from "react"
import { type Path, useForm } from "react-hook-form"
import { Link, Navigate, useNavigate, useSearchParams } from "react-router"

import { authApi } from "@/api/endpoints/auth"
import { type ApiError, describeError, isApiError } from "@/api/errors"
import type { AuthResponse } from "@/api/types"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  Field,
  FieldError,
  FieldGroup,
  FieldLabel,
  FieldSeparator,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { useCountdown } from "@/hooks/use-countdown"
import type { Locale } from "@/i18n/locales"
import { messages } from "@/i18n/messages"
import { useLocale } from "@/i18n/use-t"
import { useSession } from "@/stores/session"

import {
  signinSchema,
  type SigninValues,
  signupSchema,
  type SignupValues,
} from "../schemas"
import { safeReturnTo } from "../session"
import { useSignInMethods } from "../sign-in-methods"
import { PasswordInput } from "./password-input"
import { ProviderButtons } from "./provider-buttons"

type Mode = "signin" | "signup"
type Values = SigninValues & Partial<Pick<SignupValues, "confirmPassword">>

const switchTo = { signin: "/signup", signup: "/signin" } as const

function serverMessage(error: ApiError, mode: Mode, locale: Locale): string {
  const t = messages[locale].auth
  switch (error.code ?? error.slug) {
    case "invalid-credentials":
    case "unauthorized":
      return t.invalidCredentials
    case "email-taken":
    case "conflict":
      return t.emailTaken
    case "network": {
      const text = describeError(error, locale)
      return text.detail ?? text.title
    }
    default:
      return mode === "signin" ? t.signinFailed : t.signupFailed
  }
}

export function AuthForm({ mode }: { mode: Mode }) {
  const locale = useLocale()
  const t = messages[locale]
  const text = t.auth[mode]
  const schema = useMemo(
    () => (mode === "signup" ? signupSchema(t) : signinSchema(t)),
    [mode, t]
  )
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const signedIn = useSession((s) => s.signedIn)
  const [blockedUntil, setBlockedUntil] = useState<number | null>(null)
  const secondsLeft = useCountdown(blockedUntil)

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    mode: "onSubmit",
    defaultValues: { email: "", password: "", confirmPassword: "" },
  })

  const mutation = useMutation<AuthResponse, unknown, Values>({
    mutationFn: ({ email, password }) =>
      mode === "signup"
        ? authApi.signup({ email, password })
        : authApi.signin({ email, password }),
    meta: { silent: true },
    onSuccess: (res) => {
      signedIn(res.access_token, res.user)
      void navigate(returnTo, { replace: true })
    },
    onError: (error) => {
      if (!isApiError(error)) return
      if (error.slug === "validation-error") {
        for (const field of ["email", "password"] as const) {
          const message = error.fieldError(field)
          if (message) form.setError(field, { message })
        }
      }
      if (error.status === 429) {
        setBlockedUntil(Date.now() + (error.retryAfter ?? 30) * 1000)
      }
      if (error.slug === "unauthorized") {
        form.resetField("password")
        form.setFocus("password")
      }
    },
  })

  const error = isApiError(mutation.error) ? mutation.error : null
  const pending = mutation.isPending
  const showServerAlert =
    error !== null &&
    error.slug !== "validation-error" &&
    !(error.status === 429 && secondsLeft === 0)

  const fieldProps = (name: Path<Values>) => {
    const fieldError = form.formState.errors[name]
    const registered = form.register(name)
    return {
      id: name,
      readOnly: pending,
      "aria-invalid": fieldError ? true : undefined,
      "aria-describedby": fieldError ? `${name}-error` : undefined,
      ...registered,
      // Leaving an empty field is not a mistake (the email field has focus
      // when a provider button is clicked): emptiness is flagged on submit,
      // what was typed is checked on blur.
      onBlur: (event: React.FocusEvent<HTMLInputElement>) => {
        void registered.onBlur(event)
        if (form.getValues(name)) void form.trigger(name)
      },
    }
  }

  const methods = useSignInMethods()
  const returnTo = safeReturnTo(searchParams.get("returnTo"))
  const providerErrorCode = searchParams.get("error")
  const providerError =
    providerErrorCode === null
      ? null
      : (t.auth.providerErrors[providerErrorCode] ?? t.auth.signinFailed)

  // Without passwords there are no accounts to create here: a provider's first
  // sign-in is the sign-up.
  if (mode === "signup" && methods?.password === false) {
    return (
      <Navigate
        to={{ pathname: "/signin", search: searchParams.toString() }}
        replace
      />
    )
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h1 className="text-xl font-semibold">{text.title}</h1>
        </CardTitle>
        <CardDescription>
          {methods?.password === false
            ? t.auth.providersOnly
            : text.description}
        </CardDescription>
      </CardHeader>
      {methods === undefined && (
        <CardContent className="flex justify-center py-6">
          <Spinner aria-label={t.auth.loadingMethods} />
        </CardContent>
      )}
      {methods && (providerError || methods.oauth.length > 0) && (
        <CardContent>
          <FieldGroup>
            {providerError && (
              <Alert variant="destructive">
                <CircleAlert />
                <AlertTitle>{providerError}</AlertTitle>
              </Alert>
            )}
            {methods.oauth.length > 0 && (
              <ProviderButtons offered={methods.oauth} returnTo={returnTo} />
            )}
            {methods.oauth.length > 0 && methods.password && (
              <FieldSeparator className="*:data-[slot=field-separator-content]:bg-card">
                {t.auth.or}
              </FieldSeparator>
            )}
          </FieldGroup>
        </CardContent>
      )}
      {methods?.password && (
        <form
          noValidate
          onSubmit={form.handleSubmit((values) => mutation.mutate(values))}
        >
          <CardContent>
            <FieldGroup>
              {showServerAlert && (
                <Alert variant="destructive">
                  <CircleAlert />
                  <AlertTitle>
                    {error.status === 429
                      ? t.auth.tooManyAttempts(secondsLeft)
                      : serverMessage(error, mode, locale)}
                  </AlertTitle>
                  {error.requestId && error.status >= 500 && (
                    <AlertDescription className="font-mono text-xs">
                      {t.shell.requestId}: {error.requestId}
                    </AlertDescription>
                  )}
                </Alert>
              )}
              <Field data-invalid={!!form.formState.errors.email}>
                <FieldLabel htmlFor="email">{t.auth.email}</FieldLabel>
                <Input
                  type="email"
                  autoComplete="email"
                  autoFocus
                  placeholder={t.auth.emailPlaceholder}
                  {...fieldProps("email")}
                />
                <FieldError
                  id="email-error"
                  errors={[form.formState.errors.email]}
                />
              </Field>
              <Field data-invalid={!!form.formState.errors.password}>
                <FieldLabel htmlFor="password">{t.auth.password}</FieldLabel>
                <PasswordInput
                  autoComplete={
                    mode === "signup" ? "new-password" : "current-password"
                  }
                  {...fieldProps("password")}
                />
                <FieldError
                  id="password-error"
                  errors={[form.formState.errors.password]}
                />
              </Field>
              {mode === "signup" && (
                <Field data-invalid={!!form.formState.errors.confirmPassword}>
                  <FieldLabel htmlFor="confirmPassword">
                    {t.auth.confirmPassword}
                  </FieldLabel>
                  <PasswordInput
                    autoComplete="new-password"
                    {...fieldProps("confirmPassword")}
                  />
                  <FieldError
                    id="confirmPassword-error"
                    errors={[form.formState.errors.confirmPassword]}
                  />
                </Field>
              )}
            </FieldGroup>
          </CardContent>
          <CardFooter className="mt-6 flex-col gap-4">
            <Button
              type="submit"
              className="w-full"
              size="lg"
              disabled={pending || secondsLeft > 0}
            >
              {pending && <Spinner />}
              {text.submit}
            </Button>
            <p className="text-muted-foreground">
              {text.switchText}{" "}
              <Link
                to={{
                  pathname: switchTo[mode],
                  search: searchParams.toString(),
                }}
                className="font-medium text-primary underline-offset-4 hover:underline"
              >
                {text.switchLink}
              </Link>
            </p>
          </CardFooter>
        </form>
      )}
      {mode === "signin" && methods && (
        <CardContent>
          <p className="text-xs leading-relaxed text-muted-foreground">
            {t.auth.why(
              <Link
                to="/privacy"
                className="underline underline-offset-4 hover:text-foreground"
              >
                {t.auth.privacy}
              </Link>
            )}
          </p>
        </CardContent>
      )}
    </Card>
  )
}
