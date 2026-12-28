export type StatusTone = 'success' | 'warning' | 'info' | 'purple'

export interface ProjectSummary {
  id: string
  title: string
  description: string
  status: string
  status_tone: StatusTone
  updated_label: string
  source_count: number
  model_count: number
}

export interface ProjectFile {
  id: number
  name: string
  metadata: string
  kind: 'source' | 'template' | 'form'
  status: string
  mime_type?: string | null
  byte_size?: number
  page_count: number
  chunk_count: number
}

export interface ProjectFileContent extends ProjectFile {
  content: string
}

export interface GlobalKnowledgeDocument {
  id: number
  name: string
  category: 'general' | 'company'
  metadata: string
  status: string
  mime_type: string
  byte_size: number
  page_count: number
  chunk_count: number
}

export interface GlobalKnowledgeDocumentContent extends GlobalKnowledgeDocument {
  content: string
}

export interface GlobalKnowledgeOverview {
  documents: GlobalKnowledgeDocument[]
  document_count: number
  chunk_count: number
}

export interface KnowledgeSource {
  id: number
  name: string
  detail: string
  scope: 'project' | 'global'
  tone: StatusTone
  item_count: number
}

export type CompilationDownload = 'docx' | 'report' | 'template'

export interface DocumentCompilationSummary {
  id: string
  project_id: string
  template_name: string
  created_at: string
  status: 'needs_review'
  downloads: Record<CompilationDownload, string>
}

export interface Conversation {
  id: string
  title: string
  metadata: string
  target: string | null
}

export interface FormReference {
  form_id: number
  name: string
}

export interface DocumentReference {
  document_id: number
  name: string
  role: 'form' | 'source'
}

export type CompilationFieldStatus = 'PENDING' | 'RESOLVED' | 'MISSING' | 'AMBIGUOUS'
  | 'CONFLICTING' | 'NOT_APPLICABLE' | 'USER_PROVIDED'

export interface CompilationChatAction {
  session_id: string
  action: 'start' | 'updated' | 'clarify' | 'generated' | 'deferred' | 'paused' | 'resumed'
  generation_id?: string
}

export interface CompilationChatState {
  enabled: boolean
  auto_continue: boolean
  paused: boolean
  paused_by_user?: boolean
  finish_requested?: boolean
  notice?: string | null
  deferred?: number
  question: { kind: 'value' | 'applicability' | 'clarifications' | 'generate' | 'deferred_summary'; field_ids: string[]; message: string } | null
  analyzed: number
  verified: number
  user_provided: number
  remaining_questions: number
  steps_used: number
  max_steps: number
  metrics?: { automatic_resolved: number; user_required_fields: number; user_turns: number }
}

export interface CompilationSessionSummary {
  engine?: 'legacy' | 'global'
  id: string
  project_id: string
  conversation_id: string | null
  form_id: number | null
  original_file_id: number
  template_name: string
  status: 'CREATED' | 'ANALYZING' | 'WAITING_FOR_USER' | 'READY' | 'GENERATED' | 'FAILED'
  version: number
  created_at: string
  updated_at: string
  lease_until: string | null
  last_error: string | null
  summary: {
    total: number
    pending: number
    resolved: number
    missing: number
    ambiguous: number
    conflicting: number
    not_applicable: number
    user_provided: number
  }
  chat?: CompilationChatState
  last_generation: (DocumentCompilationSummary & {
    session_version: number
    changes_since_export?: boolean
  }) | null
  draft_history?: { id: string, created_at: string, session_version: number }[]
}

export interface CompilationSourceEvidence extends Evidence {
  role: 'source'
  quote: string
}

export interface CompilationSessionField {
  id: string
  candidate_id: string
  label: string
  value: string | null
  status: CompilationFieldStatus
  provenance: 'SOURCE' | 'USER' | 'FORM' | null
  reason: string
  validation_errors: string[]
  form_evidence: { role: 'form'; source_name: string; quote?: string; candidate_id: string }
  source_evidence: CompilationSourceEvidence[]
  alternatives: { value: string; evidence: CompilationSourceEvidence }[]
  requirement: { name: string; person_role: string; form_quote: string } | null
}

export interface CardSource { nome: string; citazione: string }

export interface CardField {
  id: string
  etichetta: string
  valore: string | null
  fonte: CardSource | null
  alternative?: string[]
  // Only in the box of the signer: the sources have no value, or one that is not this person's.
  motivo?: 'assente' | 'scartato' | 'societa'
}

export interface CardOption {
  id: string
  etichetta: string
  fonte?: CardSource | null
  disponibile?: boolean
  // A person: the role, and what is written for them.
  dettaglio?: string
  valori?: Record<string, { valore: string; fonte: CardSource | null }>
  // An option of the FORM: the documented data printed beside it, and its indentation.
  dati?: CardField[]
  livello?: number
}

export interface CardBox { id: string; etichetta: string }

export interface CardQuestion {
  id: string
  tipo: 'si_no' | 'scelta_singola' | 'scelta_multipla' | 'testo' | 'data' | 'persona' | 'dati'
  argomento: string
  etichetta: string
  clausola: string
  // Which of the ____ of the clause the question is about.
  spazi: number[]
  opzioni: CardOption[]
  // The box that a yes ticks, when the question is about one voice of the FORM.
  casella?: CardBox
  campi: CardField[]
  proposto: { valore: string; fonte: CardSource | null; etichetta?: string } | null
  dichiarazione: boolean
  nota: string
  sblocca: number
}

export interface CardGivenAnswer {
  id: string
  etichetta: string
  clausola: string
  argomento: string
  risposta: string
  origine: 'richiesta' | 'scheda' | 'chat'
  domanda: CardQuestion | null
  scelta?: { id_opzione?: string | null; valore?: string | null; campi?: Record<string, string> | null } | null
}

export interface CompilationCardsState {
  domande: CardQuestion[]
  altre: number
  facoltative: CardQuestion[]
  argomenti: Record<string, string>
  risposte: CardGivenAnswer[]
  avanzamento: { compilati: number; da_decidere: number; a_mano: number; lasciati_vuoti: number
    senza_dato: number; non_chiesti: number; totale: number }
  nuovi: CardField[]
}

export interface CardAnswer {
  id_domanda: string
  id_opzione?: string
  id_opzioni?: string[]
  valore?: string
  campi?: Record<string, string>
  // The other boxes of the same list that the USER confirmed to be true as well.
  conferma?: string[]
}

export interface CardAnswerError { id_domanda: string; errore: string; da_confermare?: CardBox[] }

export interface CompilationSession extends CompilationSessionSummary {
  global_compilation?: {
    // v7: open questions as structured data, only for sessions created with cards.
    schede?: CompilationCardsState | null
    dialogue?: {
      phase: 'PENDING' | 'READY'; message?: string; user_turns?: number
      // Full FORM text of a question, kept out of the message and shown on request.
      question?: { slots?: { slot: number; label?: string; details?: string[] }[] } | null
    }
    phase: 'PENDING' | 'ANALYZING' | 'REVIEW'
    compilation_profile?: string
    generation_revision?: number
    segments?: { index: number; status: string; source?: string; attempts?: number; error?: string | null }[]
    attempts: number
    candidate_count: number
    proposal_count: number
    omitted: number
    rejected: number
    report_url: string | null
    fields: {
      candidate_id: string
      label: string
      value: string | boolean | null
      validation: string
      conditional: boolean
      conditions: string[]
      selectable: boolean
      issues: string[]
      form_quote: string
      form_context: string
      source_evidence: { chunk_id: number; file_id: number; source_name: string;
        role: 'source'; scope: string; category: string | null; quote: string }[]
    }[]
    conditions: { id: string; quote: string; result: string; reason: string }[]
    last_review?: { candidate_ids: string[]; confirmed_condition_ids: string[]; provenance: 'USER' }
  }
  fields: CompilationSessionField[]
  open_issues: { field_id: string; status: CompilationFieldStatus; label: string;
    reason: string; validation_errors: string[] }[]
}

export interface CompilationFieldInput {
  field_id: string
  action: 'set' | 'not_applicable' | 'reset'
  value?: string
  reason?: string
}

export interface ProjectDetail extends ProjectSummary {
  instructions: string
  call_fact_count: number
  missing_fact_count: number
  files: ProjectFile[]
  knowledge_sources: KnowledgeSource[]
  conversations: Conversation[]
}

export interface DocumentField {
  id: number
  section: string
  label: string
  value: string | null
  provenance: string | null
  source_kind: 'company' | 'call' | 'project' | 'user'
  status: 'verified' | 'missing'
}

export interface DocumentReview {
  title: string
  subtitle: string
  completed_fields: number
  total_fields: number
  fields: DocumentField[]
}

export interface Evidence {
  chunk_id: number
  file_id: number
  source_name: string
  chunk_index: number
  excerpt: string
  relevance: number
  role?: 'form' | 'source'
  project_id?: string | null
  document_metadata?: string
  scope?: string | null
  category?: 'company' | 'general' | null
}

export type GenerationStatus =
  | 'completed'
  | 'direct'
  | 'not_configured'
  | 'no_evidence'
  | 'failed'

export interface GroundedAnswer {
  request_id?: string | null
  request_retry_safe?: boolean
  conversation_id: string
  turn_id: number
  question: string
  answer: string | null
  citations: number[]
  missing_information: string[]
  evidence: Evidence[]
  generation_status: GenerationStatus
  model: string | null
  total_tokens: number | null
  notice: string | null
  compilation?: CompilationChatAction | null
  form_reference?: FormReference | null
  document_reference?: DocumentReference | null
}

export interface ConversationTurnData {
  request_id?: string | null
  request_retry_safe?: boolean
  id: number
  question: string
  answer: string | null
  citations: number[]
  missing_information: string[]
  evidence: Evidence[]
  generation_status: GenerationStatus
  model: string | null
  total_tokens: number | null
  notice: string | null
  compilation?: CompilationChatAction | null
  form_reference?: FormReference | null
  document_reference?: DocumentReference | null
}

export interface ConversationDetail extends Conversation {
  project_id: string
  turns: ConversationTurnData[]
  compilation?: CompilationChatAction | null
  form_reference?: FormReference | null
  document_reference?: DocumentReference | null
}
export type AiProvider = 'openai' | 'anthropic' | 'google' | 'deepseek' | 'mistral'
  | 'xai' | 'groq' | 'openrouter' | 'ollama' | 'compatible'

export interface AiProviderDefinition {
  id: AiProvider
  name: string
  base_url: string
  credentials_url: string
  description: string
  requires_key: boolean
  browser_login: boolean
}

export interface AiLoginFlow {
  connection_token: string
  authorization_url: string
  expires_in: number
}

export interface AiProfile {
  id: string
  name: string
  provider: AiProvider
  base_url: string
  model: string
  context_window: number
  has_api_key: boolean
}

export interface AiProfileInput {
  name: string
  provider: AiProvider
  base_url: string
  model: string
  context_window: number
  api_key?: string
  connection_token?: string
  clear_api_key?: boolean
}

export interface AiSettings {
  profiles: AiProfile[]
  default_profile_id: string | null
  providers?: AiProviderDefinition[]
}

export interface ProjectAiSelection {
  profile_id: string | null
  effective_profile: AiProfile | null
}

export type EmbeddingProvider = 'ollama' | 'openai' | 'mistral' | 'compatible'

export interface EmbeddingProviderDefinition {
  id: EmbeddingProvider
  name: string
  base_url: string
  default_model: string
  requires_key: boolean
}

export interface RetrievalConfig {
  backend: 'fts5' | 'qdrant'
  qdrant_mode: 'local' | 'remote'
  qdrant_url: string
  embedding_url: string
  embedding_provider?: EmbeddingProvider
  embedding_model: string
  query_prefix: string
  document_prefix: string
}

export interface RetrievalSettings extends RetrievalConfig {
  has_qdrant_api_key: boolean
  has_embedding_api_key: boolean
}

export interface RetrievalInput extends RetrievalConfig {
  qdrant_api_key?: string
  embedding_api_key?: string
  clear_qdrant_api_key?: boolean
  clear_embedding_api_key?: boolean
}

export interface EmbeddingServiceInput {
  embedding_provider?: EmbeddingProvider
  embedding_url: string
  embedding_api_key?: string
  clear_embedding_api_key?: boolean
}

export interface VectorIndexResult {
  collection: string
  indexed_chunks: number
  updated_chunks: number
  deleted_chunks: number
  dimensions: number
  embedding_digest: string
}
