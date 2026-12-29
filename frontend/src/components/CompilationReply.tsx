import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { compilationReplyParagraphs } from '../compilationReply'
import { compilationState } from '../compilationStatus'
import type { CompilationSession, GroundedAnswer } from '../types'

export function CompilationReply({ session, response, pending, processing, locked, error, onRetry }: {
  session: CompilationSession
  response?: GroundedAnswer | null
  pending: boolean
  processing: boolean
  locked: boolean
  error: string | null
  onRetry: () => void
}) {
  const [downloading, setDownloading] = useState(false)
  const [downloadError, setDownloadError] = useState<string | null>(null)
  const downloadController = useRef<AbortController | null>(null)
  useEffect(() => () => downloadController.current?.abort(), [])

  const paragraphs = compilationReplyParagraphs(session, response, processing, error)

  async function download() {
    if (!session.last_generation || downloadController.current) return
    const controller = new AbortController()
    downloadController.current = controller
    setDownloading(true)
    setDownloadError(null)
    try {
      const blob = await api.downloadCompilation(session.project_id, session.last_generation.id, 'docx', controller.signal)
      if (controller.signal.aborted) return
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = session.template_name.replace(/\.docx$/i, '.compilato.docx')
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch {
      if (!controller.signal.aborted) setDownloadError('Non riesco a scaricare il file. Puoi riprovare: il documento è conservato.')
    } finally {
      if (!controller.signal.aborted) setDownloading(false)
      if (downloadController.current === controller) downloadController.current = null
    }
  }

  if (pending) return null
  // A global draft lives in the one bar above the composer, not in every reply.
  const draftInBar = session.engine === 'global' && Boolean(session.last_generation)
  const withCards = Boolean(session.global_compilation?.schede)
  const status = processing || draftInBar ? null : compilationState(session)
  // The card already says what is open: only an incomplete analysis is still worth a note.
  const state = withCards && !status?.notes.length ? null : status
  const dialogue = session.global_compilation?.dialogue
  // Only beside the dialogue message these questions belong to, never a stale or other reply.
  const details = session.engine === 'global' && !processing && !error && !session.chat?.paused
    && session.global_compilation?.phase === 'REVIEW' && dialogue?.phase === 'READY' && !withCards
    && response?.compilation?.action !== 'clarify'
    && (!response?.compilation || response.compilation.session_id === session.id)
    ? (dialogue.question?.slots ?? []).filter((slot) => slot.details?.length) : []
  return <>
    {paragraphs.map((paragraph, index) => <p key={index}>{paragraph}</p>)}
    {details.map((slot) => <details key={slot.slot} className="compilation-details">
      <summary>Testo completo del modulo: {slot.label ?? `domanda ${slot.slot}`}</summary>
      {slot.details!.map((line, index) => <p key={index}>{line}</p>)}
    </details>)}
    {state && <div className="compilation-state">
      <p><strong>{state.label}</strong></p>
      {state.notes.map((note) => <p key={note}>{note}</p>)}
    </div>}
    {(error || session.last_error) && <p role="alert">{error
      || (session.engine === 'global' ? 'Analisi interrotta: nessun valore applicato. Chiedimi di riprendere per ritentare.'
        : 'Ho conservato il lavoro fatto finora, ma non sono riuscito a completare il modulo. Possiamo riprendere o preparare una bozza parziale.')}</p>}
    {error && <button type="button" className="button" disabled={locked} onClick={onRetry}>Riprova</button>}
    {session.last_generation && !draftInBar && <>
      {session.engine !== 'global' && (session.open_issues.length > 0
        ? <p>Ho preparato una bozza parziale: restano informazioni da chiarire per completare il modulo.</p>
        : !paragraphs.length && <p>Ho preparato la bozza. Puoi scaricarla e verificarla.</p>)}
      {session.version > session.last_generation.session_version + 1
        && <p>La copia scaricabile precede le ultime modifiche. Chiedimi di generare una nuova copia per includerle.</p>}
      <div className="assistant-attachment">
        <button type="button" className="button" disabled={locked || downloading} onClick={() => void download()}>
          {downloading ? 'Scarico il documento…' : 'Scarica DOCX'}
        </button>
      </div>
    </>}
    {downloadError && <p role="alert">{downloadError}</p>}
  </>
}
