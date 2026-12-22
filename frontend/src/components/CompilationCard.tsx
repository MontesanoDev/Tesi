import { useEffect, useRef, useState, type ChangeEvent, type KeyboardEvent, type ReactNode } from 'react'
import { api } from '../api'
import { byTopic, cardAnswer, EMPTY, initialDraft, type CardDraft } from '../compilationCards'
import type { CardAnswer, CardAnswerError, CardField, CardGivenAnswer, CardQuestion, CardSource,
  CompilationSession } from '../types'
import './CompilationCard.css'

const ORIGIN = { richiesta: 'dalla tua richiesta', scheda: '', chat: 'dalla chat' }

// A longer clause is folded, unless it is a declaration: what is declared is always in sight.
const LONG_CLAUSE = 600
const plain = (text: string) => text.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim()

function Source({ source }: { source: CardSource | null }) {
  if (!source?.nome) return null
  return <cite title={source.citazione || undefined}>{source.nome}</cite>
}

function Fields({ fields }: { fields: CardField[] }) {
  return <ul className="compilation-card__fields">
    {fields.map((field) => <li key={field.id}>
      <span>{field.etichetta || 'Campo del modulo'}</span>
      {field.valore !== null && <strong>{field.valore}</strong>}
      {Boolean(field.alternative?.length) && <em>più valori trovati: scegli dopo</em>}
      <Source source={field.fonte} />
    </li>)}
  </ul>
}

// What a yes writes in the FORM, with the source of each value.
function Unlocked({ question }: { question: CardQuestion }) {
  const known = question.campi.filter((field) => field.valore !== null || field.alternative?.length)
  if (question.tipo !== 'si_no' || !known.length) return null
  if (known.length <= 3) return <Fields fields={known} />
  return <details className="compilation-card__more">
    <summary>Con un sì compilo {known.length} campi: vedi i valori</summary>
    <Fields fields={known} />
  </details>
}

function QuestionField({ question, draft, error, disabled, onChange }: {
  question: CardQuestion
  draft: CardDraft
  error?: string
  disabled: boolean
  onChange: (draft: CardDraft) => void
}) {
  const id = `card-${question.id.replace(/[^\w-]/g, '-')}`
  const empty = draft.options.includes(EMPTY)
  const typed = question.tipo === 'testo' || question.tipo === 'data'
  const many = question.tipo === 'scelta_multipla'
  const clause = question.clausola.trim()
  // A clause that only repeats the label says nothing more; a declaration is always shown whole.
  const showClause = clause && (question.dichiarazione || plain(clause) !== plain(question.etichetta))
  const describedBy = [showClause && `${id}-clause`, question.nota && `${id}-note`, error && `${id}-error`]
    .filter(Boolean).join(' ') || undefined

  function toggle(option: string) {
    const selected = draft.options.includes(option)
    // Pressing the chosen option again takes it back: nothing is decided until the confirmation.
    if (!many || option === EMPTY) return onChange({ ...draft, options: selected ? [] : [option] })
    onChange({ ...draft, options: selected ? draft.options.filter((item) => item !== option)
      : [...draft.options.filter((item) => item !== EMPTY), option] })
  }

  const entry = { 'aria-label': question.etichetta, 'aria-describedby': describedBy, maxLength: 1500,
    value: empty ? '' : draft.text, disabled: disabled || empty,
    onChange: (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      onChange({ options: [], text: event.target.value }) }
  const choice = (option: { id: string; etichetta: string; fonte?: CardSource | null; disponibile?: boolean }) => (
    <label key={option.id} className={`compilation-card__option${option.id === EMPTY ? ' is-empty' : ''}`}>
      <input type={many || typed ? 'checkbox' : 'radio'} name={id} value={option.id}
        checked={draft.options.includes(option.id)} disabled={disabled || option.disponibile === false}
        onChange={() => toggle(option.id)}
        onClick={() => { if (!many && !typed && draft.options.includes(option.id)) toggle(option.id) }} />
      <span>{option.etichetta}{option.fonte && <> <Source source={option.fonte} /></>}</span>
    </label>)

  return <fieldset className="compilation-card__question" disabled={disabled} aria-describedby={describedBy}
    aria-invalid={Boolean(error) || undefined}>
    <legend>{question.etichetta}</legend>
    {showClause && (question.dichiarazione || clause.length <= LONG_CLAUSE
      ? <blockquote id={`${id}-clause`}>{clause}</blockquote>
      : <details className="compilation-card__more">
        <summary>Leggi questa parte del modulo</summary>
        <blockquote id={`${id}-clause`}>{clause}</blockquote>
      </details>)}
    <Unlocked question={question} />
    {question.nota && <p id={`${id}-note`} className="compilation-card__note">{question.nota}</p>}
    <div className="compilation-card__answers">
      {question.tipo === 'testo' && <textarea className="compilation-card__input" rows={1} {...entry} />}
      {question.tipo === 'data' && <input className="compilation-card__input"
        type={/^\d{1,2}\//.test(draft.text) ? 'text' : 'date'} {...entry} />}
      {question.opzioni.map(choice)}
      {choice({ id: EMPTY, etichetta: 'Lascia vuoto' })}
    </div>
    {typed && question.proposto && !empty && draft.text === question.proposto.valore
      && <p className="compilation-card__note">Valore proposto da <Source source={question.proposto.fonte} />:
        controllalo prima di confermare.{question.proposto.fonte?.citazione && <> «{question.proposto.fonte.citazione}»</>}</p>}
    {error && <p id={`${id}-error`} className="compilation-card__error" role="alert">{error}</p>}
  </fieldset>
}

function Given({ answer, editing, disabled, onEdit, children }: {
  answer: CardGivenAnswer
  editing: boolean
  disabled: boolean
  onEdit: () => void
  children: ReactNode
}) {
  // A yes/no is recognized by its clause, any other answer by its question.
  const title = answer.domanda?.tipo === 'si_no' && answer.clausola ? answer.clausola : answer.etichetta
  return <li>
    <div className="compilation-card__given">
      <p title={title}>{title}</p>
      <strong>{answer.risposta}</strong>
      {ORIGIN[answer.origine] && <small>{ORIGIN[answer.origine]}</small>}
      {answer.domanda ? <button type="button" className="button button--compact" disabled={disabled}
        aria-expanded={editing} aria-label={`${editing ? 'Annulla modifica' : 'Modifica'}: ${title}`}
        onClick={onEdit}>{editing ? 'Annulla' : 'Modifica'}</button>
        : <small>Per cambiarla, scrivimelo in chat.</small>}
    </div>
    {editing && children}
  </li>
}

export function CompilationCard({ session, locked, onAnswer, onDraft }: {
  session: CompilationSession
  locked: boolean
  onAnswer: (answers: CardAnswer[]) => Promise<{ saved: boolean; refused: CardAnswerError[] }>
  onDraft: () => Promise<CompilationSession | null>
}) {
  const card = session.global_compilation?.schede
  const [drafts, setDrafts] = useState<Record<string, CardDraft>>({})
  const [editing, setEditing] = useState<string[]>([])
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [downloading, setDownloading] = useState(false)
  const [failure, setFailure] = useState<string | null>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const download = useRef<AbortController | null>(null)
  const refocus = useRef(false)
  useEffect(() => () => download.current?.abort(), [])
  useEffect(() => {
    if (!refocus.current) return
    refocus.current = false
    heading.current?.focus({ preventScroll: true })
  }, [session.version])
  if (!card) return null

  const { compilati, da_decidere: open, vuoti, totale } = card.avanzamento
  const reopened = card.risposte.filter((answer) => answer.domanda && editing.includes(answer.id))
  const shown = [...card.domande, ...reopened.map((answer) => answer.domanda!)]
  const draftOf = (question: CardQuestion) => drafts[question.id] ?? initialDraft(question)
  const answers = shown.map((question) => cardAnswer(question, draftOf(question)))
    .filter((answer): answer is CardAnswer => answer !== null)
  const busy = locked || downloading

  const field = (question: CardQuestion) => <QuestionField key={question.id} question={question}
    draft={draftOf(question)} error={errors[question.id]} disabled={busy}
    onChange={(draft) => {
      setDrafts((all) => ({ ...all, [question.id]: draft }))
      setErrors(({ [question.id]: _fixed, ...rest }) => rest)
    }} />

  function edit(answer: CardGivenAnswer) {
    setEditing((all) => all.includes(answer.id) ? all.filter((id) => id !== answer.id) : [...all, answer.id])
    const typed = answer.domanda?.tipo === 'testo' && answer.risposta !== 'Lasciato vuoto'
    setDrafts(({ [answer.id]: _discarded, ...rest }) => typed && !editing.includes(answer.id)
      ? { ...rest, [answer.id]: { options: [], text: answer.risposta } } : rest)
    setErrors(({ [answer.id]: _discarded, ...rest }) => rest)
  }

  async function confirm() {
    if (busy || !answers.length) return
    setFailure(null)
    const { saved, refused } = await onAnswer(answers)
    if (refused.length) {
      setErrors(Object.fromEntries(refused.map((item) => [item.id_domanda, item.errore])))
      setFailure('Alcune risposte vanno corrette: non ho salvato nulla.')
    } else if (saved) {
      const sent = new Set(answers.map((answer) => answer.id_domanda))
      setDrafts((all) => Object.fromEntries(Object.entries(all).filter(([id]) => !sent.has(id))))
      setErrors({})
      setEditing((all) => all.filter((id) => !sent.has(id)))
      refocus.current = true
    } else {
      setFailure('Non ho salvato le risposte. Sono ancora qui: riprova tra poco.')
    }
  }

  async function draft() {
    if (busy) return
    const controller = new AbortController()
    download.current = controller
    setDownloading(true)
    setFailure(null)
    try {
      const last = session.last_generation
      const current = last && last.changes_since_export === false ? last : (await onDraft())?.last_generation
      if (!current) throw new Error('Bozza non disponibile')
      const blob = await api.downloadCompilation(session.project_id, current.id, 'docx', controller.signal)
      if (controller.signal.aborted) return
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = session.template_name.replace(/\.docx$/i, '.compilato.docx')
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch {
      if (!controller.signal.aborted) setFailure('Non riesco a scaricare la bozza. Riprova tra poco.')
    } finally {
      if (!controller.signal.aborted) setDownloading(false)
    }
  }

  function keepTyping(event: KeyboardEvent<HTMLFormElement>) {
    // Enter in a field goes to the next one: only the button confirms.
    const target = event.target as HTMLElement
    if (event.key !== 'Enter' || !target.matches('input, textarea')) return
    event.preventDefault()
    const controls = [...event.currentTarget.querySelectorAll<HTMLElement>('input:enabled, textarea:enabled, button:enabled')]
    controls[controls.indexOf(target) + 1]?.focus()
  }

  return <form className="compilation-card" aria-label="Domande per completare il modulo" noValidate
    onKeyDown={keepTyping} onSubmit={(event) => { event.preventDefault(); void confirm() }}>
    <header>
      <h3 ref={heading} tabIndex={-1}>{card.domande.length ? 'Domande aperte' : 'Nessuna domanda aperta'}</h3>
      <p role="status"><span><strong>{compilati}</strong> {compilati === 1 ? 'campo compilato' : 'campi compilati'}</span>
        <span><strong>{open}</strong> da decidere</span>
        <span><strong>{vuoti}</strong> {vuoti === 1 ? 'lasciato vuoto' : 'lasciati vuoti'}</span></p>
      <progress aria-label="Campi compilati" value={compilati} max={Math.max(1, totale)} />
    </header>

    {byTopic(card.domande).map(([topic, questions]) => <section key={topic} aria-labelledby={`card-topic-${topic}`}>
      <h4 className="section-label" id={`card-topic-${topic}`}>{card.argomenti[topic] ?? topic}</h4>
      {questions.map(field)}
    </section>)}
    {card.altre > 0 && <p className="compilation-card__note">
      {card.altre === 1 ? 'Dopo queste resta una domanda.' : `Dopo queste restano ${card.altre} domande.`}</p>}

    {card.nuovi.length > 0 && <details className="compilation-card__more">
      <summary>Compilati dalle fonti con le ultime risposte ({card.nuovi.length})</summary>
      <Fields fields={card.nuovi} />
    </details>}
    {card.risposte.length > 0 && <details className="compilation-card__more">
      <summary>Risposte date ({card.risposte.length})</summary>
      <ul className="compilation-card__summary">
        {card.risposte.map((answer) => <Given key={answer.id} answer={answer} disabled={busy}
          editing={editing.includes(answer.id)} onEdit={() => edit(answer)}>
          {answer.domanda && field(answer.domanda)}
        </Given>)}
      </ul>
    </details>}

    <footer>
      {failure && <p className="compilation-card__error" role="alert">{failure}</p>}
      {shown.length > 0 && <button type="submit" className="button button--primary" disabled={busy || !answers.length}>
        Conferma risposte</button>}
      <button type="button" className="button" disabled={busy} onClick={() => void draft()}>
        {downloading ? 'Preparo la bozza…' : 'Scarica bozza'}</button>
    </footer>
  </form>
}
