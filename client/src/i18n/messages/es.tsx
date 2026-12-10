import type { Messages } from "./en"

/** The client's Spanish text: neutral Latin American Spanish, addressed as "tú". */
export const es: Messages = {
  app: {
    name: "DocChat",
    tagline:
      "Conversa con tus PDF y mide qué configuración de RAG funciona de verdad.",
  },
  nav: {
    library: "Biblioteca",
    experiments: "Experimentos",
    settings: "Ajustes",
  },
  support: {
    label: "Apoya DocChat",
    kofi: "Invítame un café",
    sponsors: "GitHub Sponsors",
  },
  notFound: {
    title: "Página no encontrada",
    description: "La página que buscas no existe o se movió.",
    action: "Ir a la biblioteca",
  },
  routeError: {
    title: "Algo salió mal",
    description: "Esta página no se pudo cargar. Recargarla suele arreglarlo.",
    action: "Recargar",
  },
  theme: {
    label: "Cambiar el tema",
    system: "Sistema",
    light: "Claro",
    dark: "Oscuro",
  },
  time: {
    justNow: "hace un momento",
    minutesAgo: (n: number) => `hace ${n} min`,
    hoursAgo: (n: number) => `hace ${n} h`,
    daysAgo: (n: number) => `hace ${n} d`,
  },
}
