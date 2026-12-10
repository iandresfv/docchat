import type { TitledSlug } from "@/api/errors"
import type { ErrorCode, ErrorParams } from "@/api/types"

import { count, megabytes, param, wait } from "../numbers"
import { plural } from "../plural"
import type { Messages, SupportLinks } from "./en"

type Worded = Record<ErrorCode, (params: ErrorParams) => string>

const code: Worded = {
  "invalid-credentials": () => "El correo o la contraseña no son correctos.",
  "email-taken": () => "Ese correo ya está registrado.",
  "too-many-attempts": (p) =>
    `Demasiados intentos: vuelve a intentarlo en ${wait(param(p, "retryAfter"))}.`,
  "too-many-messages": (p) =>
    `Demasiadas preguntas seguidas: vuelve a intentarlo en ${wait(param(p, "retryAfter"))}.`,
  "too-many-uploads": (p) =>
    `Demasiadas subidas: vuelve a intentarlo en ${wait(param(p, "retryAfter"))}.`,
  "too-many-requests": (p) =>
    `Demasiadas solicitudes: vuelve a intentarlo en ${wait(param(p, "retryAfter"))}.`,
  "conversation-full": (p) =>
    `Esta conversación llegó a su límite de ${param(p, "limit")} mensajes: empieza una nueva.`,
  "daily-tokens-spent": (p) =>
    `Ya usaste los ${count("es", param(p, "limit"))} tokens de hoy: vuelve después de la medianoche UTC.`,
  "monthly-budget-spent": () =>
    "DocChat ya gastó el presupuesto mensual del modelo: las preguntas vuelven el próximo mes.",
  "file-too-large": (p) =>
    `El archivo pesa más de ${megabytes(param(p, "limit"))}.`,
  "not-a-pdf": () => "El archivo no es un PDF.",
  "too-many-pages": (p) =>
    `El PDF tiene ${param(p, "pages")} páginas; el límite es ${param(p, "limit")}.`,
  "pdf-unreadable": () => "El archivo no es un PDF legible.",
  "pdf-without-text": () =>
    "El PDF no tiene capa de texto; los documentos escaneados no son compatibles.",
  "pdf-encrypted": () => "El PDF está protegido con contraseña.",
  "storage-full": (p) =>
    `Tus documentos ocupan ${megabytes(param(p, "used"))} de tus ${megabytes(param(p, "limit"))}: borra algunos para subir este.`,
  "daily-pages-spent": (p) =>
    `Hoy subiste ${count("es", param(p, "used"))} de tus ${count("es", param(p, "limit"))} páginas diarias: este PDF pasaría el límite. Vuelve después de la medianoche UTC.`,
  "deployment-pages-spent": () =>
    "DocChat ya indexó todas las páginas que puede por hoy: las subidas vuelven después de la medianoche UTC.",
  "uploads-paused": () =>
    "Las subidas están en pausa por un momento: vuelve a intentarlo en unos minutos.",
  "model-unavailable": () =>
    "El modelo o la búsqueda no están disponibles ahora: vuelve a intentarlo en un rato.",
  "answer-in-progress": () =>
    "Todavía se está respondiendo otra pregunta de esta conversación: espera a que termine.",
  "pdf-not-ready": (p) =>
    p.status === "failed"
      ? "No se pudo indexar el PDF: vuelve a subirlo."
      : "El PDF todavía se está indexando: espera a que esté listo.",
  "link-invalid": () => "El enlace no es válido.",
  "link-expired": () => "El enlace expiró: pide uno nuevo.",
  "ingestion-failed": () =>
    "Este PDF no se pudo indexar por un problema de nuestro lado, no del archivo. Bórralo y vuelve a subirlo en unos minutos: este intento no se descontó de tus páginas diarias.",
}

const titles: Record<TitledSlug, string> = {
  "validation-error": "Revisa lo que ingresaste",
  unauthorized: "Tu sesión se cerró",
  forbidden: "No permitido",
  "not-found": "No encontrado",
  conflict: "No es posible por ahora",
  "pdf-not-ready": "El documento todavía se está indexando",
  "payload-too-large": "El archivo es demasiado grande",
  "unsupported-media-type": "Solo se aceptan archivos PDF",
  "rate-limited": "Demasiadas solicitudes",
  "budget-exceeded": "Llegaste al límite",
  "upstream-unavailable": "No disponible por ahora",
}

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
  errors: {
    code,
    titles,
    somethingWentWrong: "Algo salió mal",
    unavailable: "No disponible por ahora",
    onOurSide:
      "El problema es de nuestro lado. Vuelve a intentarlo y, si sigue pasando, menciona el ID de la solicitud.",
    restarting:
      "El servicio está ocupado o reiniciándose. Vuelve a intentarlo en un minuto.",
    network: {
      title: "No se puede conectar con el servidor",
      detail: "Revisa tu conexión y vuelve a intentarlo.",
    },
    aborted: "Solicitud cancelada",
  },
  upload: {
    tooLarge: "El archivo pesa más de 20 MB",
    notPdf: "Solo se aceptan archivos PDF",
    limited: "Llegaste al límite de subidas, vuelve a intentarlo más tarde",
  },
  auth: {
    signin: {
      title: "Iniciar sesión",
      description: "Hola de nuevo. Inicia sesión para ver tus documentos.",
      submit: "Iniciar sesión",
      switchText: "¿No tienes una cuenta?",
      switchLink: "Crear cuenta",
    },
    signup: {
      title: "Crear una cuenta",
      description: "Sube PDF y hazles preguntas con respuestas citadas.",
      submit: "Crear cuenta",
      switchText: "¿Ya tienes una cuenta?",
      switchLink: "Iniciar sesión",
    },
    providersOnly:
      "Usa tu cuenta de Google o de GitHub. No necesitas contraseña.",
    loadingMethods: "Cargando las formas de iniciar sesión",
    or: "o",
    continueWith: (provider: string) => `Continuar con ${provider}`,
    email: "Correo",
    emailPlaceholder: "tu@ejemplo.com",
    password: "Contraseña",
    confirmPassword: "Confirma la contraseña",
    showPassword: "Mostrar la contraseña",
    hidePassword: "Ocultar la contraseña",
    invalidEmail: "Ingresa un correo válido.",
    passwordRequired: "Ingresa tu contraseña.",
    passwordTooShort: "Usa al menos 10 caracteres.",
    passwordsDiffer: "Las contraseñas no coinciden.",
    invalidCredentials: "El correo o la contraseña no son correctos.",
    emailTaken: "Ya existe una cuenta con este correo.",
    signinFailed: "No pudimos iniciar tu sesión. Vuelve a intentarlo.",
    signupFailed: "No pudimos crear tu cuenta. Vuelve a intentarlo.",
    tooManyAttempts: (seconds: number) =>
      `Demasiados intentos, vuelve a intentarlo en ${seconds} s`,
    providerErrors: {
      cancelled: "Se canceló el inicio de sesión.",
      "email-not-verified":
        "Esa cuenta no tiene un correo verificado. Verifícalo con el proveedor y vuelve a intentarlo.",
      "email-in-use":
        "Ese correo ya tiene una cuenta que inicia sesión con contraseña.",
      "rate-limited":
        "Demasiados intentos. Espera un minuto y vuelve a intentarlo.",
    },
    why: (privacy) => (
      <>
        DocChat es gratis y cada respuesta la pago de mi bolsillo. Iniciar
        sesión me permite poner límites diarios justos para que nadie se acabe
        el presupuesto de IA. Tus datos solo se usan para que la app funcione:
        nunca se venden ni se usan para publicidad. Más en {privacy}.
      </>
    ),
    privacy: "Privacidad",
    mockHint: "API simulada · inicia sesión con",
    coffeeQuestion: "¿DocChat te salvó de leer 200 páginas?",
    codeLine: (l: SupportLinks) => (
      <>
        ¿Te gustó el código? Está todo {l.github("en GitHub")}, y los{" "}
        {l.sponsors("sponsors")} lo mantienen {l.ending("vivo", "🌚")}
      </>
    ),
    accountMenu: "Menú de la cuenta",
    signOut: "Cerrar sesión",
    sessionExpired: "Tu sesión expiró",
    accountDeleted: "Tu cuenta se eliminó",
  },
  settings: {
    appearance: "Apariencia",
    theme: "Tema",
    themeHint: "Sistema sigue la configuración de tu sistema operativo.",
    language: "Idioma",
    languageHint: "Sistema sigue el idioma de tu navegador.",
    chat: "Chat",
    streamAnswers: "Mostrar la respuesta mientras se escribe",
    streamHint:
      "Muestra los tokens a medida que llegan. Igual puedes cambiarlo en cada conversación.",
    showUsage: "Mostrar el uso de tokens bajo las respuestas",
    showUsageHint:
      "Latencia, tokens de entrada y de salida, y costo de cada respuesta.",
    usage: "Consumo",
    usageDescription: "Tokens y costo de tus respuestas.",
    usageFailed: "No se pudo cargar el consumo.",
    today: "Hoy",
    month: "Este mes",
    tokens: "Tokens",
    messages: "Mensajes",
    cost: "Costo",
    dailyBudget: (used, limit) =>
      `Presupuesto diario ${used} / ${limit} tokens`,
    account: "Cuenta",
    signOutEverywhere: "Cerrar sesión en todos los dispositivos",
    deleteAccount: "Eliminar cuenta",
    deleteHint: (link) => (
      <>
        Borra para siempre tus documentos, conversaciones y calificaciones.
        Revisa {link}.
      </>
    ),
    deleteHintLink: "qué guarda DocChat",
    deleteTitle: "¿Eliminar tu cuenta?",
    deleteDescription:
      "Se borran todos sus documentos, conversaciones y calificaciones, y se cierra tu sesión en todos los dispositivos. No se puede deshacer.",
    shortcutsHint: "Presiona ? en cualquier parte para verlos.",
  },
  library: {
    documents: (n) =>
      `${n} ${plural("es", n, { one: "documento", other: "documentos" })}`,
    view: "Vista",
    gridView: "Vista de cuadrícula",
    tableView: "Vista de tabla",
    upload: "Subir PDF",
    loadFailed: "No se pudieron cargar tus documentos.",
    emptyTitle: "Todavía no hay documentos",
    emptyDescription: "Sube un PDF para empezar a hacerle preguntas.",
    isReady: (name) => `${name} está listo`,
    columns: {
      name: "Nombre",
      status: "Estado",
      pages: "Páginas",
      size: "Tamaño",
      created: "Creado",
      actions: "Acciones",
    },
    status: {
      pending: "pendiente",
      processing: "procesando",
      ready: "listo",
      failed: "falló",
    },
    pages: (n) =>
      `${n} ${plural("es", n, { one: "página", other: "páginas" })}`,
    conversations: (n) =>
      `${n} ${plural("es", n, { one: "conversación", other: "conversaciones" })}`,
    created: (when) => `creado ${when}`,
    failedGeneric: "Este PDF no se pudo indexar.",
    retryIngestion: "Reintentar la indexación",
    deleteTitle: "¿Eliminar el documento?",
    deleteDescription: (name, conversations) =>
      `¿Eliminar “${name}” y ${
        conversations === undefined
          ? "sus conversaciones"
          : plural("es", conversations, {
              one: "su conversación",
              other: `sus ${conversations} conversaciones`,
            })
      }? No se puede deshacer.`,
    deleted: "Documento eliminado",
    uploadDialog: {
      title: "Subir PDF",
      retry: (name) =>
        `Vuelve a subir “${name}” para reintentar la indexación.`,
      description: "Agrega un documento para hacerle preguntas.",
      drop: "Suelta un PDF aquí o",
      choose: "Elige un archivo",
      limits: "Solo PDF · hasta 20 MB · hasta 200 páginas",
      file: "Archivo PDF",
      removeFile: "Quitar el archivo",
      uploading: "Subiendo",
      ready: (pages) => `Listo: ${pages} páginas indexadas.`,
      failed: (reason) =>
        reason ? `La indexación falló: ${reason}` : "La indexación falló.",
      processing:
        "Procesando… puedes cerrar esta ventana, la indexación sigue.",
      done: "Listo",
      open: "Abrir el documento",
      submit: "Subir",
    },
  },
  workspace: {
    defaultTitle: (n) => `Conversación ${n}`,
    newConversation: "Nueva conversación",
    emptyTitle: "Todavía no hay conversaciones",
    emptyDescription: "Empieza una para preguntar sobre este PDF.",
    start: "Empezar una conversación",
    conversations: "Conversaciones",
    messages: (n) =>
      `${n} ${plural("es", n, { one: "mensaje", other: "mensajes" })}`,
    titleLabel: "Título de la conversación",
    rename: "Cambiar el nombre",
    pin: "Fijar a una combinación…",
    renamed: "Nombre cambiado",
    deleted: "Conversación eliminada",
    deleteTitle: "¿Eliminar la conversación?",
    deleteDescription: (title) =>
      `Se eliminarán “${title}” y sus mensajes. No se puede deshacer.`,
    pinTitle: "Nueva conversación fijada",
    pinDescription:
      "Las conversaciones fijadas usan exactamente esta combinación y, por defecto, quedan fuera del resumen de los experimentos.",
    axes: { llm: "LLM", retriever: "Recuperador", memory: "Memoria" },
    choose: {
      llm: "Elige un LLM",
      retriever: "Elige un recuperador",
      memory: "Elige una memoria",
    },
    create: "Crear",
    pinned: "Combinación fijada",
    showConversations: "Ver las conversaciones",
    showDocument: "Ver el documento",
    notFound: "No se encontró el documento",
    notFoundDescription: "Puede que se haya eliminado.",
    backToLibrary: "Volver a la biblioteca",
    skipToComposer: "Saltar al cuadro de mensaje",
    chat: "Chat",
    document: "Documento",
    history: "Historial",
    panel: (title) => `Panel: ${title}`,
    viewer: {
      pageNavigation: "Navegación entre páginas",
      previousPage: "Página anterior",
      nextPage: "Página siguiente",
      page: "Página",
      openInNewTab: "Abrir en una pestaña nueva",
      hide: "Ocultar el documento",
      loadFailed: "No se pudo cargar el documento",
      expired: "Puede que el enlace de descarga haya expirado.",
      frameTitle: (name) => `PDF: ${name}`,
    },
  },
  chat: {
    notice: {
      failed: "La indexación falló: vuelve a subir el archivo",
      processing: "Este documento todavía se está procesando",
      rateLimited: (seconds) =>
        `Demasiadas preguntas: vuelve a intentarlo en ${seconds} s`,
    },
    answerStarted: "Respuesta iniciada",
    answerComplete: "Respuesta completa",
    thisDocument: "este documento",
    renameConversation: "Cambiar el nombre de la conversación",
    conversationActions: "Acciones de la conversación",
    exportMarkdown: "Exportar como Markdown",
    streamAnswers: "Mostrar la respuesta mientras se escribe",
    stream: "En vivo",
    askAbout: (name) => <>Pregunta lo que quieras sobre {name}</>,
    suggestions: [
      "Resume este documento",
      "¿Cuáles son los hallazgos principales?",
      "Enumera las secciones principales",
    ],
    composer: {
      label: "Pregunta sobre este documento",
      placeholder: "Pregunta sobre este documento…",
      stop: "Detener la respuesta",
      send: "Enviar el mensaje",
      keys: "Enter para enviar · Shift+Enter para una nueva línea · ",
      disclaimer:
        "Las respuestas vienen de un modelo de IA y pueden equivocarse: revisa las páginas citadas.",
    },
    tryAgainIn: (seconds) => `Puedes volver a intentarlo en ${seconds} s.`,
    partial: {
      client_disconnect: "Detenida",
      error: "Interrumpida",
      max_tokens: "Cortada en el límite de salida",
    },
    answer: "Respuesta de DocChat",
    answerGenerating: "Respuesta de DocChat (generándose)",
    generating: "Generando",
    generatingAnswer: "Generando la respuesta",
    noAnswer: "No se generó ninguna respuesta.",
    copy: "Copiar la respuesta",
    copied: "Copiado",
    tokensInOut: (input, output) => `${input} de entrada / ${output} de salida`,
    openPage: (page) => `Abrir la página ${page}`,
    page: (page) => `Página ${page}`,
    similarity: (score) => `similitud ${score}`,
    sources: "Fuentes",
    messages: "Mensajes",
    today: "Hoy",
    yesterday: "Ayer",
    jumpToLatest: "Ir a lo último",
    score: {
      group: "Califica esta respuesta",
      good: "Útil",
      bad: "No útil",
      whatWasGood: "¿Qué estuvo bien?",
      whatWentWrong: "¿Qué salió mal?",
      optional: "(opcional)",
      placeholder: "Agrega un comentario…",
      skip: "Omitir",
      save: "Guardar",
    },
    export: {
      you: "Tú",
      sources: "Fuentes",
      fileName: "conversacion",
    },
  },
  experiments: {
    description:
      "Cada conversación nueva recibe un LLM, un recuperador y una estrategia de memoria. Las calificaciones de las respuestas influyen en esa elección (ε-greedy, ε = 0,2).",
    includePinned: "Incluir las conversaciones fijadas",
    updated: (when) => `Actualizado ${when}`,
    refresh: "Actualizar",
    loadFailed: "No se pudo cargar el resumen de los experimentos.",
    emptyTitle: "Todavía no hay calificaciones",
    emptyDescription:
      "Califica algunas respuestas en una conversación para comparar configuraciones.",
    goToLibrary: "Ir a la biblioteca",
    meanPerComponent: "Calificación media por componente",
    combinations: "Combinaciones",
    dimmed: "Las filas con menos de 5 calificaciones se ven atenuadas.",
    components: "Componentes",
    enabled: "activo",
    disabled: "inactivo",
    noRatings: "Todavía no hay calificaciones para este eje.",
    barLabel: (arm, mean, ratings) =>
      `${arm}, media ${mean} con ${ratings} calificaciones`,
    mean: (mean) => `media ${mean}`,
    needsMoreRatings: "faltan calificaciones",
    columns: {
      conversations: "Conversaciones",
      scores: "Calificaciones",
      mean: "Media",
    },
    startPinned: "Empezar una conversación fijada",
    startPinnedWith: (llm, retriever, memory) =>
      `Empezar una conversación fijada con ${llm}, ${retriever}, ${memory}`,
    uploadFirst: "Primero sube un PDF y espera a que esté listo.",
    chooseDocument: "Elige un documento",
    start: "Empezar",
    arms: {
      "haiku-5-5":
        "Claude Haiku 5.5, esfuerzo bajo, sin pensamiento extendido (predeterminado)",
      "haiku-4-5": "Claude Haiku 4.5, la generación anterior; 10× más caro",
      "sonnet-5-5": "Claude Sonnet 5.5; desactivado salvo que esté en LLM_ARMS",
      sim_k4: "Búsqueda por similitud, k = 4",
      mmr_k4: "MMR, k = 4, fetch_k = 16, λ = 0,5",
      mmr_k8: "MMR, k = 8, fetch_k = 24, λ = 0,7",
      buffer:
        "Todos los mensajes, recortados al presupuesto de tokens del historial",
      window_6: "Los últimos 6 mensajes (3 turnos)",
      summary:
        "Resumen continuo que se renueva cada 4 turnos, más los últimos 2 mensajes",
    },
  },
  common: {
    retry: "Reintentar",
    cancel: "Cancelar",
    delete: "Eliminar",
    actionsFor: (name) => `Acciones de ${name}`,
  },
  shell: {
    primaryNav: "Principal",
    unreachable: "No se puede conectar con DocChat — reconectando…",
    offline: "Estás sin conexión — reconectando",
    requestId: "ID de la solicitud",
  },
  shortcuts: {
    title: "Atajos de teclado",
    description: "Recorre tus documentos sin usar el mouse.",
    actions: {
      send: "Enviar el mensaje",
      newLine: "Nueva línea en el cuadro de mensaje",
      focus: "Ir al cuadro de mensaje",
      stop: "Detener una respuesta en curso",
      previous: "Conversación anterior",
      next: "Conversación siguiente",
      sidebar: "Mostrar u ocultar la barra lateral",
      help: "Ver los atajos de teclado",
    },
  },
  ui: {
    close: "Cerrar",
    loading: "Cargando",
    more: "Más",
    breadcrumb: "Ruta de navegación",
    toggleSidebar: "Mostrar u ocultar la barra lateral",
    sidebar: "Barra lateral",
    sidebarDescription: "Muestra la barra lateral en pantallas pequeñas.",
  },
  time: {
    justNow: "hace un momento",
    minutesAgo: (n: number) => `hace ${n} min`,
    hoursAgo: (n: number) => `hace ${n} h`,
    daysAgo: (n: number) => `hace ${n} d`,
  },
}
