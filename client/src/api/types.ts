export type Uuid = string
/** ISO-8601 UTC timestamp. */
export type Timestamp = string

export interface User {
  id: Uuid
  email: string
  /** From the identity provider last signed in with; null for a password account. */
  name: string | null
  avatar_url: string | null
  created_at: Timestamp
}

export type IdentityProvider = "google" | "github"

/** How this deployment lets people sign in. */
export interface SignInMethods {
  password: boolean
  oauth: IdentityProvider[]
}

export interface Credentials {
  email: string
  password: string
}

export interface AccessToken {
  access_token: string
  token_type: "Bearer"
  /** Seconds. */
  expires_in: number
}

export interface AuthResponse extends AccessToken {
  user: User
}

export type PdfStatus = "pending" | "processing" | "ready" | "failed"

/** The exact reason of a problem written for the user (`Problem.code`). */
export type ErrorCode =
  | "invalid-credentials"
  | "email-taken"
  | "too-many-attempts"
  | "too-many-messages"
  | "too-many-uploads"
  | "too-many-requests"
  | "conversation-full"
  | "daily-tokens-spent"
  | "monthly-budget-spent"
  | "file-too-large"
  | "not-a-pdf"
  | "too-many-pages"
  | "pdf-unreadable"
  | "pdf-without-text"
  | "pdf-encrypted"
  | "storage-full"
  | "daily-pages-spent"
  | "deployment-pages-spent"
  | "uploads-paused"
  | "model-unavailable"
  | "answer-in-progress"
  | "pdf-not-ready"
  | "link-invalid"
  | "link-expired"
  | "ingestion-failed"

/** The numbers and names a problem's `detail` mentions, by name. */
export type ErrorParams = Record<string, number | string>

export interface Pdf {
  id: Uuid
  name: string
  size_bytes: number
  page_count: number | null
  chunk_count: number | null
  status: PdfStatus
  error: string | null
  /** `error` as a code; null for a reason stored before codes existed. */
  error_code: ErrorCode | null
  error_params: ErrorParams | null
  created_at: Timestamp
  ingested_at: Timestamp | null
  conversation_count?: number
}

export interface PdfDetail extends Pdf {
  download_url: string
  download_url_expires_at: Timestamp
}

export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export type Axis = "llm" | "retriever" | "memory"

export interface Components {
  llm: string
  retriever: string
  memory: string
}

export interface ConversationSummary {
  id: Uuid
  pdf_id: Uuid
  title: string
  components: Components
  pinned: boolean
  message_count: number
  last_message_at: Timestamp | null
  created_at: Timestamp
}

export type Conversation = ConversationSummary

export interface ConversationDetail extends Conversation {
  messages: Message[]
}

export interface CreateConversation {
  title?: string
  components?: Partial<Components>
}

export type MessageRole = "human" | "assistant" | "system"

export type FinishReason =
  "stop" | "end_turn" | "max_tokens" | "client_disconnect" | "error"

export interface Source {
  chunk_id: string
  page: number
  /** Cosine similarity in [0, 1]. */
  score: number
  snippet: string
}

export interface Usage {
  model: string
  input_tokens: number
  output_tokens: number
  cache_read_tokens: number
  cache_write_tokens: number
  cost_usd: number
}

export interface Score {
  value: 1 | -1
  comment: string | null
}

export interface Message {
  id: Uuid
  conversation_id: Uuid
  seq: number
  role: MessageRole
  content: string
  sources?: Source[] | null
  usage?: Usage | null
  latency_ms?: number | null
  finish_reason?: FinishReason | null
  created_at: Timestamp
  score?: Score | null
}

export interface SendMessageResponse {
  user_message: Message
  assistant_message: Message
}

export interface StreamMessageStart {
  user_message_id: Uuid
  assistant_message_id: Uuid
  seq: number
}

export type StreamUsage = Omit<Usage, "model"> & { model?: string }

export interface StreamMessageEnd {
  assistant_message: Message
}

export interface ScoreRequest {
  value: 1 | -1
  comment?: string
}

export interface ScoreResponse {
  message_id: Uuid
  value: 1 | -1
  comment: string | null
}

export interface Arm {
  id: string
  description: string
  enabled: boolean
}

export type ComponentCatalog = Record<Axis, Arm[]>

export interface CombinationStats {
  llm: string
  retriever: string
  memory: string
  conversations: number
  scores: number
  /** Mean of thumbs in [-1, 1]; null when there are no scores. */
  mean: number | null
  up: number
  down: number
}

export interface MarginalStats {
  arm: string
  scores: number
  mean: number | null
  up: number
  down: number
}

export interface ExperimentSummary {
  combinations: CombinationStats[]
  marginals: Record<Axis, MarginalStats[]>
  generated_at: Timestamp
}

export interface UsagePeriod {
  tokens: number
  cost_usd: number
  messages: number
}

export interface UsageMe {
  today: UsagePeriod
  month: UsagePeriod
  limits: { daily_tokens: number }
}
