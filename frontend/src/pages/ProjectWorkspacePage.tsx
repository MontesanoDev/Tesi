import {
  ArrowUp,
  Check,
  Copy,
  Plus,
  ChevronDown,
  EllipsisVertical,
  FileText,
  LoaderCircle,
  RotateCcw,
  Trash2,
  X,
} from 'lucide-react'
import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
  type ReactNode,
} from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api'
import { compilationReplyParagraphs } from '../compilationReply'
import { readChatDraft, saveChatDraft, sameMessage,
  type ChatSubmission, type RecoverableMessage } from '../chatMessageRecovery'
import { AppShell } from '../components/AppShell'
import { AssistantMessage } from '../components/AssistantMessage'
import { CompilationCard } from '../components/CompilationCard'
import { CompilationDraftCard } from '../components/CompilationDraftCard'
import { draftsOfConversation, type CompilationDraft } from '../compilationDrafts'
import { CompilationReply } from '../components/CompilationReply'
import { compilationActivity as compilationActivityLabel } from '../compilationStatus'
import '../components/ChatComposer.css'
import { ErrorState, LoadingState } from '../components/LoadingState'
import { ProjectKnowledgePanel } from '../components/ProjectKnowledgePanel'
import { ProjectModelSelector } from '../components/ProjectModelSelector'
import { useDismissibleMenu } from '../hooks/useDismissibleMenu'
import { useProject } from '../hooks/useProject'
import { useCompilationSession } from '../hooks/useCompilationSession'
import type { DocumentReference, FormReference, GroundedAnswer, ProjectFile } from '../types'

interface ChatTurn {
  id: string
  request_id?: string | null
  question: string
  result: GroundedAnswer | null
  error: string | null
  document_reference?: DocumentReference | null
}

const MAX_PROMPT_LENGTH = 4_000

function documentReferenceOf(value: {
  document_reference?: DocumentReference | null; form_reference?: FormReference | null
}): DocumentReference | null {
  if (value.document_reference) return value.document_reference
  const form = value.form_reference
  return form ? { document_id: form.form_id, name: form.name, role: 'form' } : null
}

// The Clipboard API needs a secure context; over plain HTTP on the LAN fall back to a selection.
async function copyText(text: string) {
  try {
    if (window.isSecureContext && navigator.clipboard) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch { /* fall back below */ }
  const area = document.createElement('textarea')
  area.value = text
  area.setAttribute('readonly', '')
  area.style.position = 'fixed'
  area.style.opacity = '0'
  document.body.append(area)
  area.select()
  try {
    return document.execCommand('copy')
  } catch {
    return false
  } finally {
    area.remove()
  }
}

function ConversationTurn({ turn, assistantContent, processing = false, activity }: {
  turn: ChatTurn; assistantContent?: ReactNode; processing?: boolean; activity?: string
}) {
  const [copy, setCopy] = useState<'idle' | 'done' | 'failed'>('idle')
  useEffect(() => {
    if (copy === 'idle') return
    const timer = window.setTimeout(() => setCopy('idle'), 1600)
    return () => window.clearTimeout(timer)
  }, [copy])
  const copyLabel = { idle: 'Copia messaggio', done: 'Messaggio copiato', failed: 'Copia non riuscita' }[copy]
  const result = turn.result
  const evidence = result?.evidence ?? []
  const answerTitleId = `answer-title-${turn.id}`
  const evidenceTitleId = `evidence-title-${turn.id}`

  return (
    <article className="chat-turn">
      <div className="user-turn">
        <div className="user-message">
          <span>Tu</span>
          <p>{turn.question}</p>
          {turn.document_reference && <small className="chat-form-reference">@{turn.document_reference.name}</small>}
        </div>
        <div className="user-message-actions">
          <button type="button" className={`message-action${copy === 'idle' ? '' : ' is-active'}`}
            aria-label={copyLabel} title={copyLabel}
            onClick={() => { void copyText(turn.question).then((copied) => setCopy(copied ? 'done' : 'failed')) }}>
            {copy === 'done' ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
          </button>
        </div>
      </div>

      <AssistantMessage id={answerTitleId} model={result?.model}
        busy={(!result && !turn.error) || processing} error={turn.error} activity={activity}>
          {assistantContent ?? (result?.answer && <p>{result.answer}</p>)}
          {!result?.answer && result?.notice && <p>{result.notice}</p>}
      </AssistantMessage>

      {evidence.length > 0 && (
        <details className="evidence-results" aria-labelledby={evidenceTitleId}>
          <summary className="evidence-heading">
            <span>
              <ChevronDown size={15} />
              <span className="section-label" id={evidenceTitleId}>Evidenze recuperate</span>
            </span>
            <span>{evidence.length} risultati</span>
          </summary>
          <ol className="evidence-list">
            {evidence.map((item, index) => (
              <li
                className={`evidence-item${result?.citations.includes(index + 1) ? ' is-cited' : ''}`}
                key={item.chunk_id}
              >
                <div className="evidence-source">
                  <span className="evidence-reference">[{index + 1}]</span>
                  <FileText size={15} />
                  <strong>{item.source_name}</strong>
                  <span className="evidence-fragment">{item.role === 'form' ? 'Modulo' : 'Fonte'}</span>
                  <span className="evidence-fragment">Frammento {item.chunk_index + 1}</span>
                </div>
                <p>{item.excerpt}</p>
              </li>
            ))}
          </ol>
        </details>
      )}
    </article>
  )
}

export function ProjectWorkspacePage() {
  const { projectId, conversationId } = useParams()
  const navigate = useNavigate()
  const { project, loading, error, refresh } = useProject(projectId)
  const [menuOpen, setMenuOpen] = useState(false)
  const [contextOpen, setContextOpen] = useState(false)
  const [renameDialogOpen, setRenameDialogOpen] = useState(false)
  const [renameTitle, setRenameTitle] = useState('')
  const [renamingProject, setRenamingProject] = useState(false)
  const [renameError, setRenameError] = useState<string | null>(null)
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false)
  const [deletingProject, setDeletingProject] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const [prompt, setPrompt] = useState('')
  const [recoverableMessage, setRecoverableMessage] = useState<RecoverableMessage | null>(null)
  const [draftUnavailable, setDraftUnavailable] = useState(false)
  const [turns, setTurns] = useState<ChatTurn[]>([])
  const [searching, setSearching] = useState(false)
  const [changingModel, setChangingModel] = useState(false)
  const [conversationLoading, setConversationLoading] = useState(false)
  const [conversationError, setConversationError] = useState<string | null>(null)
  const [documentReference, setDocumentReference] = useState<DocumentReference | null>(null)
  const [mention, setMention] = useState<{ start: number; end: number; query: string } | null>(null)
  const [mentionIndex, setMentionIndex] = useState(0)
  const documents = (project?.files.filter((file) => ['form', 'source'].includes(file.kind)) ?? [])
    .sort((a, b) => Number(b.kind === 'form') - Number(a.kind === 'form'))
  const selectedDocument = documents.find((file) => file.id === documentReference?.document_id)
  const mentionOptions = documents.filter((file) => file.name.toLocaleLowerCase().includes(mention?.query.toLocaleLowerCase() ?? ''))
  const answerRequest = useRef<AbortController | null>(null)
  const compilation = useCompilationSession(projectId, conversationId, undefined,
    searching || conversationLoading || changingModel, answerRequest)
  // A freshly created chat must finish navigation before it can accept another mutation.
  const activeSession = compilation.session?.conversation_id === conversationId ? compilation.session : null
  const hasCards = Boolean(activeSession?.global_compilation?.schede)
  const hasConversation = turns.length > 0 || Boolean(activeSession)
  const sessionStateUnavailable = Boolean(conversationId && compilation.error && !compilation.session)
  const composerRef = useDismissibleMenu<HTMLFormElement>(Boolean(mention), () => setMention(null))
  const turnSequence = useRef(0)
  const chatThread = useRef<HTMLDivElement>(null)
  const stickToBottom = useRef(true)
  const composerInput = useRef<HTMLTextAreaElement>(null)
  const activeConversation = useRef<string | null>(conversationId ?? null)
  const loadedConversation = useRef<string | null>(null)
  const projectMenuRef = useDismissibleMenu<HTMLDivElement>(
    menuOpen,
    () => setMenuOpen(false),
  )

  useEffect(() => {
    if (!projectId) return
    const draft = readChatDraft(projectId, conversationId)
    setRecoverableMessage(draft.message)
    setDraftUnavailable(draft.unavailable)
  }, [projectId, conversationId])

  function retainMessage(text: string, reference = documentReference, submitted = false,
    submission?: ChatSubmission) {
    const previous = sameMessage(recoverableMessage, text, reference) ? recoverableMessage?.submission : undefined
    const message = text ? { text, document_reference: reference, submitted, submission: submission ?? previous } : null
    setRecoverableMessage(message)
    if (projectId) setDraftUnavailable(!saveChatDraft(projectId, conversationId, message))
  }

  // A draft only typed goes back into the composer (e.g. after the AI settings page); only a
  // copy of a sent message is offered with the explicit «Recupera messaggio».
  function typedDraft(conversation = conversationId) {
    const draft = projectId ? readChatDraft(projectId, conversation).message : null
    return draft && draft.submitted === false ? draft : null
  }

  useEffect(() => {
    setSearching(false)
    return () => {
      answerRequest.current?.abort()
      answerRequest.current = null
    }
  }, [projectId, conversationId])

  useEffect(() => {
    const typed = typedDraft()
    setPrompt(typed?.text ?? '')
    setTurns([])
    setSearching(false)
    setConversationError(null)
    setDocumentReference(typed?.document_reference ?? null)
    setMention(null)
    turnSequence.current = 0
    activeConversation.current = null
    loadedConversation.current = null
  }, [projectId])

  useEffect(() => {
    if (!projectId) return
    if (!conversationId) {
      activeConversation.current = null
      loadedConversation.current = null
      setTurns([])
      setConversationLoading(false)
      setConversationError(null)
      const typed = typedDraft()
      if (typed) setPrompt(typed.text)
      setDocumentReference(typed?.document_reference ?? null)
      setMention(null)
      return
    }
    if (loadedConversation.current === conversationId) return

    const controller = new AbortController()
    activeConversation.current = conversationId
    setTurns([])
    setPrompt('')
    setDocumentReference(null)
    setMention(null)
    setConversationLoading(true)
    setConversationError(null)
    api.conversation(projectId, conversationId, controller.signal)
      .then((conversation) => {
        if (controller.signal.aborted) return
        activeConversation.current = conversation.id
        loadedConversation.current = conversation.id
        setDocumentReference(documentReferenceOf(conversation))
        // A copy kept while leaving the page is not unsent once the server registered and
        // answered that same message: offering it again would only duplicate it.
        const kept = readChatDraft(projectId, conversation.id).message
        const last = kept?.submission ? conversation.turns.find(
          (turn) => turn.request_id === kept.submission?.request_id) : conversation.turns.at(-1)
        const reference = last ? documentReferenceOf(last) : null
        const typed = typedDraft(conversation.id)
        if (typed) {
          setPrompt(typed.text)
          setDocumentReference(typed.document_reference)
        }
        if (kept && !typed && last && kept.text === last.question
          && !['failed', 'not_configured'].includes(last.generation_status)
          && kept.document_reference?.document_id === reference?.document_id
          && kept.document_reference?.role === reference?.role) {
          setDraftUnavailable(!saveChatDraft(projectId, conversation.id, null))
          setRecoverableMessage(null)
        }
        setTurns(conversation.turns.map((turn) => ({
          id: `turn-${turn.id}`,
          request_id: turn.request_id,
          question: turn.question,
          document_reference: documentReferenceOf(turn),
          result: {
            ...turn,
            conversation_id: conversation.id,
            turn_id: turn.id,
          },
          error: null,
        })))
      })
      .catch((reason) => {
        if (controller.signal.aborted) return
        if (reason instanceof DOMException && reason.name === 'AbortError') return
        setConversationError(
          reason instanceof Error ? reason.message : 'Conversazione non disponibile',
        )
      })
      .finally(() => {
        if (!controller.signal.aborted) setConversationLoading(false)
      })

    return () => controller.abort()
  }, [projectId, conversationId])

  useEffect(() => {
    const thread = chatThread.current
    if (!thread || !stickToBottom.current) return
    const frame = requestAnimationFrame(() => {
      // A card taller than the page is read from its first question, not from its last button.
      const card = thread.querySelector('.compilation-card')
      const start = card ? thread.scrollTop + card.getBoundingClientRect().top
        - thread.getBoundingClientRect().top - 120 : thread.scrollHeight
      thread.scrollTo({ top: Math.min(start, thread.scrollHeight),
        behavior: window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
    })
    return () => cancelAnimationFrame(frame)
  }, [turns, activeSession?.chat?.question?.message, activeSession?.status,
      activeSession?.last_generation?.id, hasCards])

  useLayoutEffect(() => {
    const input = composerInput.current
    if (!input) return
    input.style.height = 'auto'
    input.style.height = `${input.scrollHeight}px`
  }, [prompt, turns.length])

  if (loading) return <AppShell active="projects"><LoadingState /></AppShell>
  if (error || !project) {
    return <AppShell active="projects"><ErrorState message={error ?? 'Progetto non trovato'} /></AppShell>
  }
  const activeProjectId = project.id
  const activeProjectTitle = project.title

  async function submitPrompt(event: FormEvent) {
    event.preventDefault()
    const query = prompt
    if (!query.trim() || [...query].length > MAX_PROMPT_LENGTH
      || answerRequest.current || searching || conversationLoading || changingModel
      || compilation.loading || sessionStateUnavailable || compilation.isProcessing()) return
    const controller = new AbortController()
    answerRequest.current = controller
    const turnId = `local-${++turnSequence.current}`
    const prior = recoverableMessage ?? readChatDraft(activeProjectId, conversationId).message
    const submission: ChatSubmission = (sameMessage(prior, query, documentReference) && prior?.submission) || {
      request_id: crypto.randomUUID(), conversation_id: activeConversation.current,
      document_id: selectedDocument?.id,
      compilation: activeSession ? { session_id: activeSession.id, version: activeSession.version } : undefined,
    }
    retainMessage(query, documentReference, true, submission)
    stickToBottom.current = true
    setTurns((current) => [
      ...current.filter((turn) => turn.request_id !== submission.request_id).map((turn, index) => {
        if (index !== current.length - 1 || !turn.result || !activeSession) return turn
        const answer = compilationReplyParagraphs(activeSession, turn.result, false, compilation.error).join('\n\n')
        return answer ? { ...turn, result: { ...turn.result, answer } } : turn
      }),
      { id: turnId, request_id: submission.request_id, question: query, result: null, error: null,
        document_reference: selectedDocument ? documentReference : null },
    ])
    setPrompt('')
    setMention(null)
    setSearching(true)
    try {
      let result: GroundedAnswer
      try {
        result = await api.projectAnswer(activeProjectId, query, submission.conversation_id,
          controller.signal, submission.document_id, submission.compilation, submission.request_id)
      } catch (reason) {
        if (controller.signal.aborted) return
        // A lost HTTP response is not evidence that the USER decision failed.
        // Read the durable receipt; never submit another decision to discover it.
        const saved = await api.answerSubmission(activeProjectId, submission.request_id,
          controller.signal).catch(() => null)
        if (!saved?.response) throw saved ? new Error(
          'Messaggio ricevuto; esito ancora da verificare. Aggiorna la conversazione: lo stesso invio non sarà applicato di nuovo.',
        ) : reason
        result = saved.response
      }
      if (controller.signal.aborted) return
      // Clear only the submitted copy. A later draft belongs to the user.
      const failed = ['failed', 'not_configured'].includes(result.generation_status)
      const saved = readChatDraft(activeProjectId, conversationId)
      if (saved.message) {
        const submitted = saved.message.text === query
          && JSON.stringify(saved.message.document_reference) === JSON.stringify(documentReference)
        if (failed || !submitted) {
          const kept = submitted && result.request_retry_safe
            ? { ...saved.message, submission: undefined } : saved.message
          const stored = saveChatDraft(activeProjectId, result.conversation_id, kept)
          setDraftUnavailable(!stored)
          if (stored && conversationId !== result.conversation_id) {
            saveChatDraft(activeProjectId, conversationId, null)
          }
          setRecoverableMessage(kept)
        } else {
          setDraftUnavailable(!saveChatDraft(activeProjectId, conversationId, null))
          setRecoverableMessage(null)
        }
      }
      activeConversation.current = result.conversation_id
      loadedConversation.current = result.conversation_id
      setTurns((current) => current.map((turn) => (
        turn.id === turnId
          ? { ...turn, id: `turn-${result.turn_id}`, result }
          : turn
      )))
      if (result.compilation) compilation.refresh()
      if (conversationId !== result.conversation_id) {
        navigate(
          `/projects/${activeProjectId}/conversations/${result.conversation_id}`,
          { replace: true },
        )
      }
    } catch (reason) {
      if (controller.signal.aborted) return
      if (activeSession) compilation.refresh()
      const message = reason instanceof Error ? reason.message : 'Ricerca non riuscita'
      setTurns((current) => current.map((turn) => (
        turn.id === turnId ? { ...turn, error: message } : turn
      )))
    } finally {
      if (answerRequest.current === controller) {
        answerRequest.current = null
        setSearching(false)
      }
    }
  }

  async function reuseTurn(turn: ChatTurn) {
    let submission: ChatSubmission | undefined
    const requestId = turn.request_id ?? turn.result?.request_id
    if (requestId && !turn.result?.request_retry_safe) {
      try {
        const { request } = await api.answerSubmission(activeProjectId, requestId)
        submission = { request_id: requestId, conversation_id: request.conversation_id,
          document_id: request.document_id ?? request.form_id,
          compilation: request.compilation_session_id && request.compilation_version
            ? { session_id: request.compilation_session_id, version: request.compilation_version } : undefined }
      } catch {
        setTurns((current) => current.map((item) => item.id === turn.id
          ? { ...item, error: 'Non riesco a verificare questo invio. Riprova il recupero prima di reinviarlo.' } : item))
        return
      }
    }
    setPrompt(turn.question)
    setDocumentReference(turn.document_reference ?? null)
    retainMessage(turn.question, turn.document_reference ?? null, true, submission)
    composerInput.current?.focus()
  }

  function handleComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.nativeEvent.isComposing) return
    if (mention) {
      if (event.key === 'Escape') { event.preventDefault(); setMention(null); return }
      if (['ArrowDown', 'ArrowUp'].includes(event.key)) {
        event.preventDefault()
        setMentionIndex((index) => (index + (event.key === 'ArrowDown' ? 1 : -1) + Math.max(1, mentionOptions.length)) % Math.max(1, mentionOptions.length))
        return
      }
      if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault()
        const option = mentionOptions[mentionIndex] ?? mentionOptions[0]
        if (option) selectMention(option)
        return
      }
    }
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    event.currentTarget.form?.requestSubmit()
  }

  function selectMention(document: ProjectFile) {
    if (!mention || compilation.isProcessing() || compilation.loading || searching) return
    const reference = { document_id: document.id, name: document.name,
      role: document.kind === 'form' ? 'form' as const : 'source' as const }
    const text = prompt.slice(0, mention.start) + prompt.slice(mention.end)
    setDocumentReference(reference)
    setPrompt(text)
    retainMessage(text, reference)
    setMention(null)
    composerInput.current?.focus()
  }

  async function deleteCurrentProject() {
    if (deletingProject) return
    setDeletingProject(true)
    setDeleteError(null)
    try {
      await api.deleteProject(activeProjectId)
      navigate('/projects', { replace: true })
    } catch (reason) {
      setDeleteError(reason instanceof Error ? reason.message : 'Eliminazione non riuscita')
      setDeletingProject(false)
    }
  }

  function openRenameDialog() {
    setMenuOpen(false)
    setRenameTitle(activeProjectTitle)
    setRenameError(null)
    setRenameDialogOpen(true)
  }

  function closeRenameDialog() {
    if (renamingProject) return
    setRenameDialogOpen(false)
    setRenameError(null)
  }

  async function renameCurrentProject(event: FormEvent) {
    event.preventDefault()
    const title = renameTitle.trim()
    if (renamingProject) return
    if (title.length < 3) {
      setRenameError('Inserisci un nome di almeno 3 caratteri')
      return
    }
    if (title === activeProjectTitle) {
      closeRenameDialog()
      return
    }

    setRenamingProject(true)
    setRenameError(null)
    try {
      await api.updateProject(activeProjectId, { title })
      await refresh()
      setRenameDialogOpen(false)
    } catch (reason) {
      setRenameError(reason instanceof Error ? reason.message : 'Rinomina non riuscita')
    } finally {
      setRenamingProject(false)
    }
  }

  const latestTurn = turns.at(-1)
  const sessionProcessing = compilation.processing || compilation.loading
  // Without a copy in this tab, the latest failed turn is recovered from the server, which keeps
  // its original request identifier: resending it never records the same decision twice.
  const failedTurn = !searching && !sessionProcessing && !prompt && !recoverableMessage && latestTurn
    && (latestTurn.error || ['failed', 'not_configured'].includes(latestTurn.result?.generation_status ?? ''))
    ? latestTurn : null
  const awaitingSession = Boolean(latestTurn?.result?.compilation && !activeSession
    && compilation.loading && !compilation.error)
  const compilationActivity = compilationActivityLabel(activeSession)
  const sessionMessage = activeSession ? (
    <CompilationReply key={activeSession.id} session={activeSession} response={latestTurn?.result}
      pending={Boolean(latestTurn && !latestTurn.result && !latestTurn.error)}
      processing={sessionProcessing} locked={sessionProcessing || searching || changingModel}
      error={compilation.error} onRetry={compilation.refresh}
      />
  ) : awaitingSession ? <></> : null
  const conversationDrafts = draftsOfConversation(activeSession, turns)
  const cards = activeSession && hasCards && !activeSession.chat?.paused ? activeSession : null
  const draftCard = (draft?: CompilationDraft) => (draft && activeSession
    ? <CompilationDraftCard session={activeSession} draft={draft}
      locked={sessionProcessing || searching || changingModel}
      onRequestDraft={() => {
        if (cards) {
          void compilation.draftCards()
          return
        }
        setPrompt('Genera una nuova bozza parziale con i dati verificati.')
        composerInput.current?.focus()
      }} /> : null)

  const composer = (
    <form
      ref={composerRef}
      className={`composer${turns.length > 0 || activeSession ? ' composer--docked' : ''}`}
      onSubmit={submitPrompt}
    >
      {selectedDocument && <div className="composer-mention">
        <span className="composer-mention-chip"><FileText size={14} /><span>@{selectedDocument.name}</span>
          <button type="button" className="icon-button" aria-label="Rimuovi riferimento al documento" title="Rimuovi riferimento al documento"
            disabled={compilation.processing || compilation.loading || searching} onClick={() => setDocumentReference(null)}><X size={14} /></button>
        </span>
      </div>}
      <textarea
        ref={composerInput}
        aria-label="Messaggio per l’assistente"
        placeholder="Come posso aiutarti? Usa @ per scegliere un documento"
        value={prompt}
        aria-invalid={[...prompt].length > MAX_PROMPT_LENGTH || undefined}
        aria-controls={mention ? 'composer-document-options' : undefined}
        aria-activedescendant={mention && mentionOptions[mentionIndex] ? `document-option-${mentionOptions[mentionIndex].id}` : undefined}
        onChange={(event) => {
          const text = event.target.value
          const end = event.target.selectionStart
          const match = /(?:^|\s)@([^@\s]*)$/.exec(text.slice(0, end))
          setPrompt(text)
          retainMessage(text)
          setMentionIndex(0)
          setMention(match && !compilation.processing && !compilation.loading && !searching ? { start: end - match[1].length - 1, end, query: match[1] } : null)
        }}
        onKeyDown={handleComposerKeyDown}
      />
      {mention && <div className="composer-mention-menu" id="composer-document-options" role="listbox" aria-label="Documenti del progetto">
        {mentionOptions.length === 0 && <p>Nessun documento corrispondente nel progetto</p>}
        {(['form', 'source'] as const).map((role) => {
          const options = mentionOptions.filter((file) => file.kind === role)
          const label = role === 'form' ? 'Moduli da compilare' : 'Bandi e fonti'
          return options.length > 0 && <div role="group" aria-label={label} key={role}>
            <p className="composer-mention-heading" aria-hidden="true">{label}</p>
            {options.map((document) => <button type="button" role="option" id={`document-option-${document.id}`}
              aria-selected={mentionOptions[mentionIndex]?.id === document.id} key={document.id}
              onClick={() => selectMention(document)}>{document.name}</button>)}
          </div>
        })}
      </div>}
      {!compilation.session && compilation.error && <div>
        <p role="alert">{compilation.error}</p>
        <button type="button" className="button" disabled={compilation.busy} onClick={compilation.refresh}>Riprova caricamento sessione</button>
      </div>}
      {[...prompt].length > MAX_PROMPT_LENGTH && <p role="alert">
        Il messaggio supera i 4.000 caratteri accettati dalla chat. Il testo resta integrale:
        dividilo in risposte più brevi prima di inviarlo.
      </p>}
      {draftUnavailable && <p role="alert">
        Non riesco a salvare la copia di recupero in questa scheda. Copia il messaggio prima di uscire.
      </p>}
      {!searching && (recoverableMessage ? prompt !== recoverableMessage.text : failedTurn) && <div className="composer-recovery">
        <p>Messaggio non completato: recuperalo per rivederlo e inviarlo di nuovo.</p>
        <button type="button" className="button button--compact" disabled={Boolean(prompt)} onClick={() => {
          if (!recoverableMessage) {
            if (failedTurn) void reuseTurn(failedTurn)
            return
          }
          setPrompt(recoverableMessage.text)
          setDocumentReference(recoverableMessage.document_reference)
          composerInput.current?.focus()
        }}><RotateCcw size={13} aria-hidden="true" />Recupera messaggio</button>
      </div>}
      {compilation.busy && !activeSession && <p role="status">{compilationActivityLabel(null)}</p>}
      <div className="composer-tools">
        <button
          className={`composer-mention-trigger${mention ? ' is-active' : ''}`}
          type="button"
          aria-label="Aggiungi un documento"
          title="Aggiungi un documento"
          disabled={searching || conversationLoading || compilation.loading
            || compilation.processing || documents.length === 0}
          onClick={() => {
            const position = composerInput.current?.selectionStart ?? prompt.length
            setMention({ start: position, end: position, query: '' })
            setMentionIndex(0)
            composerInput.current?.focus()
          }}
        >
          <Plus size={19} />
        </button>
        <ProjectModelSelector key={project.id} projectId={project.id}
          disabled={searching || conversationLoading || compilation.processing || compilation.loading} onChanging={setChangingModel} />
        <button
          className="send-button"
          type="submit"
          aria-label="Invia"
          disabled={!prompt.trim() || [...prompt].length > MAX_PROMPT_LENGTH || searching || conversationLoading || changingModel || compilation.processing || compilation.loading || sessionStateUnavailable}
        >
          <ArrowUp size={20} />
        </button>
      </div>
    </form>
  )

  return (
    <AppShell active="projects" project={project} contentClassName="workspace-content"
      shellClassName={hasConversation ? 'app-shell--conversation' : ''}>
      <Link className="back-link" to="/projects">← Tutti i progetti</Link>
      <div className="workspace-layout">
        <section className={`workspace-main${hasConversation ? ' workspace-main--conversation' : ''}`}>
          <header className="project-heading">
            <div>
              <h1>{project.title}</h1>
              <p>{project.description}</p>
            </div>
            <div className="project-menu-wrap" ref={projectMenuRef}>
              {hasConversation && <button type="button" className="button button--compact workspace-context-toggle"
                aria-expanded={contextOpen} aria-controls="workspace-context"
                onClick={() => setContextOpen((value) => !value)}>
                <FileText size={15} aria-hidden="true" /> Documenti
              </button>}
              <button
                className={`icon-button project-menu-trigger${menuOpen ? ' is-active' : ''}`}
                type="button"
                aria-label="Menu progetto"
                aria-expanded={menuOpen}
                onClick={() => setMenuOpen((value) => !value)}
              >
                <EllipsisVertical size={21} />
              </button>
              {menuOpen && (
                <div className="project-menu">
                  <button type="button" onClick={openRenameDialog}>Rinomina progetto</button>
                  <button
                    className="danger-command"
                    type="button"
                    onClick={() => {
                      setMenuOpen(false)
                      setDeleteError(null)
                      setDeleteDialogOpen(true)
                    }}
                  >
                    Elimina progetto <Trash2 size={16} />
                  </button>
                </div>
              )}
            </div>
          </header>

          {conversationLoading ? (
            <LoadingState label="Caricamento conversazione" />
          ) : conversationError ? (
            <ErrorState message={conversationError} />
          ) : turns.length === 0 && !activeSession ? (
            <>
              {composer}

              {!conversationId && (
                <section className="recent-conversations">
                  <span className="section-label">Conversazioni recenti</span>
                  <div className="conversation-grid">
                    {project.conversations.map((conversation) => (
                      <button
                        className="conversation-item"
                        type="button"
                        key={conversation.id}
                        onClick={() => {
                          if (conversation.target === 'review') {
                            navigate(`/projects/${project.id}/review`)
                            return
                          }
                          navigate(
                            `/projects/${project.id}/conversations/${conversation.id}`,
                          )
                        }}
                      >
                        <strong>{conversation.title}</strong>
                        <span>{conversation.metadata}</span>
                      </button>
                    ))}
                  </div>
                </section>
              )}
            </>
          ) : (
            <>
              <div className="chat-thread" ref={chatThread}
                onScroll={(event) => {
                  const element = event.currentTarget
                  stickToBottom.current =
                    element.scrollHeight - element.scrollTop - element.clientHeight < 140
                }}>
                {turns.map((turn, index) => (
                  <div key={turn.id}>
                    <ConversationTurn
                      turn={turn}
                      assistantContent={index === turns.length - 1 ? sessionMessage ?? undefined : undefined}
                      processing={index === turns.length - 1 && (
                        Boolean(activeSession) && sessionProcessing || awaitingSession)}
                      activity={index === turns.length - 1 && latestTurn?.result?.compilation
                        ? compilationActivity : undefined}
                    />
                    {draftCard(conversationDrafts.byTurn.get(turn.id))}
                  </div>
                ))}
                {/* «Scarica bozza» exports without a message: only its latest file is listed. */}
                {conversationDrafts.unclaimed.slice(cards ? -1 : 0).map((draft) => <div key={draft.id}>{draftCard(draft)}</div>)}
                {!turns.length && sessionMessage && <AssistantMessage id="recovered-answer"
                  busy={sessionProcessing} activity={compilationActivity}>
                  {sessionMessage}
                </AssistantMessage>}
                {cards && <CompilationCard key={cards.id} session={cards}
                  locked={sessionProcessing || searching || changingModel}
                  onAnswer={compilation.answerCards} onDraft={compilation.draftCards} />}
              </div>
              {composer}
            </>
          )}
        </section>

        <div id="workspace-context" className={`workspace-context${contextOpen ? ' is-open' : ''}`}>
          <ProjectKnowledgePanel project={project} onProjectChange={refresh} />
        </div>
      </div>

      {renameDialogOpen && (
        <div className="modal-layer" role="presentation">
          <button
            className="modal-scrim"
            type="button"
            aria-label="Chiudi rinomina progetto"
            disabled={renamingProject}
            onClick={closeRenameDialog}
          />
          <form
            className="project-modal rename-project-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="rename-project-title"
            noValidate
            onSubmit={renameCurrentProject}
          >
            <div className="modal-heading">
              <h2 id="rename-project-title">Rinomina progetto</h2>
              <button
                className="icon-button"
                type="button"
                aria-label="Chiudi"
                disabled={renamingProject}
                onClick={closeRenameDialog}
              >
                <X size={18} />
              </button>
            </div>
            <label>
              Nome del progetto
              <input
                required
                minLength={3}
                maxLength={120}
                autoFocus
                value={renameTitle}
                onChange={(event) => {
                  setRenameTitle(event.target.value)
                  setRenameError(null)
                }}
              />
            </label>
            {renameError && (
              <p className="upload-feedback upload-feedback--error" role="alert">
                {renameError}
              </p>
            )}
            <div className="modal-actions">
              <button
                className="button"
                type="button"
                disabled={renamingProject}
                onClick={closeRenameDialog}
              >
                Annulla
              </button>
              <button
                className="button button--primary"
                type="submit"
                disabled={!renameTitle.trim() || renamingProject}
              >
                {renamingProject && <LoaderCircle className="spin" size={15} />}
                Salva nome
              </button>
            </div>
          </form>
        </div>
      )}

      {deleteDialogOpen && (
        <div className="modal-layer" role="presentation">
          <button
            className="modal-scrim"
            type="button"
            aria-label="Chiudi conferma eliminazione"
            disabled={deletingProject}
            onClick={() => setDeleteDialogOpen(false)}
          />
          <section
            className="project-modal delete-project-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="delete-project-title"
          >
            <div className="modal-heading">
              <h2 id="delete-project-title">Elimina progetto</h2>
              <button
                className="icon-button"
                type="button"
                aria-label="Chiudi"
                disabled={deletingProject}
                onClick={() => setDeleteDialogOpen(false)}
              >
                <X size={18} />
              </button>
            </div>
            <p>
              Stai per eliminare <strong>{project.title}</strong> insieme a conversazioni,
              documenti e artefatti locali.
            </p>
            <p className="delete-project-note">
              La conoscenza globale dell'azienda non verrà eliminata. Questa operazione non è annullabile.
            </p>
            {deleteError && <p className="upload-feedback upload-feedback--error" role="alert">{deleteError}</p>}
            <div className="modal-actions">
              <button
                className="button"
                type="button"
                disabled={deletingProject}
                onClick={() => setDeleteDialogOpen(false)}
              >
                Annulla
              </button>
              <button
                className="button button--danger"
                type="button"
                autoFocus
                disabled={deletingProject}
                onClick={deleteCurrentProject}
              >
                {deletingProject ? <LoaderCircle className="spin" size={16} /> : <Trash2 size={16} />}
                {deletingProject ? 'Eliminazione' : 'Elimina definitivamente'}
              </button>
            </div>
          </section>
        </div>
      )}
    </AppShell>
  )
}
