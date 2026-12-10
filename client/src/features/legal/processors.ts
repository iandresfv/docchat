/** The services that process data, named and linked once; each language describes them. */
export const PROCESSORS = [
  { name: "Anthropic", policy: "https://www.anthropic.com/legal/privacy" },
  { name: "Voyage AI", policy: "https://www.voyageai.com/privacy" },
  { name: "Google", policy: "https://policies.google.com/privacy" },
  {
    name: "GitHub",
    policy:
      "https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement",
  },
  { name: "Cloudflare", policy: "https://www.cloudflare.com/privacypolicy/" },
] as const

export type Processor = (typeof PROCESSORS)[number]["name"]
