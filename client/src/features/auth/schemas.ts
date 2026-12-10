import { z } from "zod"

import type { Messages } from "@/i18n/messages"

/** The schemas are built per language: their messages are what the form shows. */
export function signinSchema(t: Messages) {
  return z.object({
    email: z.email(t.auth.invalidEmail),
    password: z.string().min(1, t.auth.passwordRequired),
  })
}

export function signupSchema(t: Messages) {
  return z
    .object({
      email: z.email(t.auth.invalidEmail),
      password: z.string().min(10, t.auth.passwordTooShort),
      confirmPassword: z.string(),
    })
    .refine((v) => v.password === v.confirmPassword, {
      path: ["confirmPassword"],
      message: t.auth.passwordsDiffer,
    })
}

export type SigninValues = z.infer<ReturnType<typeof signinSchema>>
export type SignupValues = z.infer<ReturnType<typeof signupSchema>>
