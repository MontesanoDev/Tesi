import { useEffect, useRef, useState, type ChangeEvent, type KeyboardEvent, type ReactNode } from 'react'
import { api } from '../api'
import { byTopic, cardAnswer, clauseParts, currentCard, draftOfAnswer, EMPTY, initialDraft, OTHER,
  type CardDraft } from '../compilationCards'
import type { CardAnswer, CardAnswerError, CardBox, CardField, CardGivenAnswer, CardOption, CardQuestion, CardSource,
  CompilationCardsState, CompilationSession } from '../types'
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

// What an answer writes in the FORM, with the source of each value.
function Unlocked({ fields, when }: { fields: CardField[]; when: string }) {
  const known = fields.filter((field) => field.valore !== null || field.alternative?.length)
  if (!known.length) return null
  if (known.length <= 3) return <div className="compilation-card__written">
    <p className="compilation-card__note">{when} scrivo:</p>
    <Fields fields={known} />
  </div>
  return <details className="compilation-card__more">
    <summary>{when} compilo {known.length} campi: vedi i valori</summary>
    <Fields fields={known} />
  </details>
}

function Clause({ id, question }: { id: string; question: CardQuestion }) {
  return <blockquote id={id}>{clauseParts(question).map((part, index) => part.asked
    ? <mark key={index} title="Lo spazio di cui parla la domanda">{part.text}</mark>
    : <span key={index} className={part.blank ? 'is-blank' : undefined}>{part.text}</span>)}</blockquote>
}

// What each answer to a voice of the FORM does, said before the click.
function Voice({ box, fields }: { box: CardBox; fields: CardField[] }) {
  const known = fields.filter((field) => field.valore !== null || field.alternative?.length)
  return <div className="compilation-card__written">
    <p className="compilation-card__note"><strong>Sì:</strong> spunto «{box.etichetta}»{known.length ? ' e scrivo:' : '.'}</p>
    {known.length > 0 && <Fields fields={known} />}
    <p className="compilation-card__note"><strong>No:</strong> non spunto la casella e non scrivo niente.</p>
  </div>
}

// One value that can be corrected, with its source while it is the one of the source.
function Datum({ field, value, known, disabled, hint, onChange }: {
  field: CardField
  value: string
  known?: { valore: string; fonte: CardSource | null }
  disabled: boolean
  hint?: string
  onChange: (value: string) => void
}) {
  return <label className="compilation-card__datum">
    <span>{field.etichetta}</span>
    <input className="compilation-card__input" value={value} maxLength={1500} disabled={disabled}
      onChange={(event) => onChange(event.target.value)} />
    {known ? value === known.valore ? <Source source={known.fonte} /> : <small>modificato da te</small>
      : hint && !value && <small>{hint}</small>}
  </label>
}

// Only what differs from the value of the source is sent, and is the USER's.
function changed(draft: CardDraft, id: string, typed: string, before: string): CardDraft {
  const { [id]: _previous, ...others } = draft.fields ?? {}
  return { ...draft, fields: typed === before ? others : { ...others, [id]: typed } }
}

// The data of the company, all in sight and editable: nothing is written without the yes.
function CompanyBox({ question, draft, disabled, onChange }: {
  question: CardQuestion
  draft: CardDraft
  disabled: boolean
  onChange: (draft: CardDraft) => void
}) {
  return <div className="compilation-card__person" role="group" aria-label="Dati della società da confermare">
    {question.campi.map((field) => <Datum key={field.id} field={field} disabled={disabled}
      value={draft.fields?.[field.id] ?? field.valore ?? ''} known={{ valore: field.valore ?? '', fonte: field.fonte }}
      onChange={(typed) => onChange(changed(draft, field.id, typed, field.valore ?? ''))} />)}
  </div>
}

const HINTS: Record<string, string> = {
  scartato: 'nelle fonti c’è un valore, ma non risulta di questa persona',
  societa: 'nelle fonti c’è il dato della società: te lo propongo dopo, se firmi per lei' }

// The data written for the chosen person: every value can be changed, every gap can be filled.
function PersonBox({ question, person, draft, disabled, onChange }: {
  question: CardQuestion
  person: CardOption
  draft: CardDraft
  disabled: boolean
  onChange: (draft: CardDraft) => void
}) {
  const found = question.campi.filter((field) => person.valori?.[field.id])
  const missing = question.campi.filter((field) => !person.valori?.[field.id])
  const input = (field: CardField) => {
    const known = person.valori?.[field.id]
    return <Datum key={field.id} field={field} known={known} disabled={disabled} hint={HINTS[field.motivo ?? '']}
      value={draft.fields?.[field.id] ?? known?.valore ?? ''}
      onChange={(typed) => onChange(changed(draft, field.id, typed, known?.valore ?? ''))} />
  }
  const name = person.id === OTHER
  return <div className="compilation-card__person" role="group" aria-label="Dati da scrivere nel modulo">
    {name && <label className="compilation-card__datum">
      <span>Nome e cognome</span>
      <input className="compilation-card__input" value={draft.text} maxLength={200} disabled={disabled}
        onChange={(event) => onChange({ ...draft, text: event.target.value })} />
    </label>}
    {found.length > 0 && <>
      <p className="compilation-card__note">Scrivo questi dati. Puoi correggerli.</p>
      {found.map(input)}
    </>}
    {missing.length > 0 && <>
      <p className="compilation-card__note">Nessun dato certo per questa persona: scrivili tu, o restano vuoti.</p>
      {missing.map(input)}
    </>}
  </div>
}

function QuestionField({ question, draft, error, disabled, repeated = false, onChange }: {
  question: CardQuestion
  draft: CardDraft
  error?: string
  disabled: boolean
  repeated?: boolean
  onChange: (draft: CardDraft) => void
}) {
  const id = `card-${question.id.replace(/[^\w-]/g, '-')}`
  const empty = draft.options.includes(EMPTY)
  const typed = question.tipo === 'testo' || question.tipo === 'data'
  const many = question.tipo === 'scelta_multipla'
  const clause = question.clausola.trim()
  // A clause that only repeats the label says nothing more; a declaration is always shown whole.
  const showClause = clause && !repeated && (question.dichiarazione || plain(clause) !== plain(question.etichetta))
  const listed = question.tipo === 'persona' || question.opzioni.some((option) => option.livello)
  const selected = question.opzioni.find((option) => !many && draft.options[0] === option.id)
  const describedBy = [showClause && `${id}-clause`, question.nota && `${id}-note`, error && `${id}-error`]
    .filter(Boolean).join(' ') || undefined

  function toggle(option: string) {
    const selected = draft.options.includes(option)
    // What was typed for one person says nothing about another.
    if (question.tipo === 'persona') return onChange({ options: selected ? [] : [option], text: '' })
    // Pressing the chosen option again takes it back: nothing is decided until the confirmation.
    if (!many || option === EMPTY) return onChange({ ...draft, options: selected ? [] : [option] })
    onChange({ ...draft, options: selected ? draft.options.filter((item) => item !== option)
      : [...draft.options.filter((item) => item !== EMPTY), option] })
  }

  const entry = { 'aria-label': question.etichetta, 'aria-describedby': describedBy, maxLength: 1500,
    value: empty ? '' : draft.text, disabled: disabled || empty,
    onChange: (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      onChange({ options: [], text: event.target.value }) }
  const choice = (option: CardOption) => (
    <label key={option.id} className={`compilation-card__option${option.id === EMPTY ? ' is-empty' : ''}${
      option.livello ? ' is-under' : ''}`}>
      <input type={many || typed ? 'checkbox' : 'radio'} name={id} value={option.id}
        checked={draft.options.includes(option.id)} disabled={disabled || option.disponibile === false}
        onChange={() => toggle(option.id)}
        onClick={() => { if (!many && !typed && draft.options.includes(option.id)) toggle(option.id) }} />
      <span>{option.etichetta}{option.dettaglio && <small> {option.dettaglio}</small>}
        {option.fonte && <> <Source source={option.fonte} /></>}</span>
    </label>)

  return <fieldset className="compilation-card__question" disabled={disabled} aria-describedby={describedBy}
    aria-invalid={Boolean(error) || undefined}>
    <legend>{question.etichetta}</legend>
    {showClause && (question.dichiarazione || clause.length <= LONG_CLAUSE
      ? <Clause id={`${id}-clause`} question={question} />
      : <details className="compilation-card__more">
        <summary>Leggi questa parte del modulo</summary>
        <Clause id={`${id}-clause`} question={question} />
      </details>)}
    {question.casella ? <Voice box={question.casella} fields={question.campi} />
      : question.tipo === 'si_no' && <Unlocked fields={question.campi} when="Con un sì" />}
    {question.nota && <p id={`${id}-note`} className="compilation-card__note">{question.nota}</p>}
    {question.tipo === 'dati' && <CompanyBox question={question} draft={draft} disabled={disabled || empty}
      onChange={onChange} />}
    <div className={`compilation-card__answers${listed ? ' is-list' : ''}`}>
      {question.tipo === 'testo' && <textarea className="compilation-card__input" rows={1} {...entry} />}
      {question.tipo === 'data' && <input className="compilation-card__input"
        type={/^\d{1,2}\//.test(draft.text) ? 'text' : 'date'} {...entry} />}
      {question.opzioni.map(choice)}
      {choice({ id: EMPTY, etichetta: 'Lascia vuoto' })}
    </div>
    {question.tipo === 'persona' && selected && <PersonBox question={question} person={selected} draft={draft}
      disabled={disabled} onChange={onChange} />}
    {selected?.dati && <Unlocked fields={selected.dati} when="Con questa scelta" />}
    {typed && question.proposto?.etichetta && !empty && draft.text === question.proposto.valore
      && <p className="compilation-card__proposal">{question.proposto.etichetta}</p>}
    {typed && question.proposto && !question.proposto.etichetta && !empty && draft.text === question.proposto.valore
      && <p className="compilation-card__note">Valore proposto da <Source source={question.proposto.fonte} />:
        controllalo prima di confermare.{question.proposto.fonte?.citazione && <> «{question.proposto.fonte.citazione}»</>}</p>}
    {error && <p id={`${id}-error`} className="compilation-card__error" role="alert">{error}</p>}
    {draft.together && <label className="compilation-card__option">
      <input type="checkbox" checked={Boolean(draft.confirmed)} disabled={disabled}
        onChange={(event) => onChange({ ...draft, confirmed: event.target.checked })} />
      <span>Confermo: vale insieme a {draft.together.map(({ etichetta }) => `«${etichetta}»`).join(', ')}</span>
    </label>}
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

// Every slot of the FORM is in one voice only; a voice with nothing in it is not shown.
function Progress({ counts }: { counts: CompilationCardsState['avanzamento'] }) {
  const voices: [number, string, string, boolean?][] = [
    [counts.compilati, 'compilato', 'compilati', true],
    [counts.da_decidere, 'da decidere', 'da decidere', true],
    [counts.a_mano, 'da riportare a mano', 'da riportare a mano'],
    [counts.lasciati_vuoti, 'lasciato vuoto da te', 'lasciati vuoti da te'],
    [counts.senza_dato, 'senza dato nelle fonti', 'senza dato nelle fonti'],
    [counts.non_chiesti, 'non ancora chiesto', 'non ancora chiesti']]
  return <>
    <p role="status">{voices.filter(([count, , , always]) => always || count > 0).map(([count, one, many]) =>
      <span key={many}><strong>{count}</strong> {count === 1 ? one : many}</span>)}</p>
    <progress aria-label="Campi compilati" value={counts.compilati} max={Math.max(1, counts.totale)} />
  </>
}

export function CompilationCard({ session, locked, onAnswer, onDraft }: {
  session: CompilationSession
  locked: boolean
  onAnswer: (answers: CardAnswer[]) => Promise<{ saved: boolean; refused: CardAnswerError[] }>
  onDraft: () => Promise<CompilationSession | null>
}) {
  const saved = session.global_compilation?.schede
  const card = saved && currentCard(saved)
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

  const reopened = card.risposte.filter((answer) => answer.domanda && editing.includes(answer.id))
  const shown = [...card.domande, ...card.facoltative, ...reopened.map((answer) => answer.domanda!)]
  const draftOf = (question: CardQuestion) => drafts[question.id] ?? initialDraft(question)
  const answers = shown.map((question) => cardAnswer(question, draftOf(question)))
    .filter((answer): answer is CardAnswer => answer !== null)
  const busy = locked || downloading
  const optional = card.facoltative.reduce((sum, question) => sum + question.opzioni.length, 0)
  const untouched = card.facoltative.filter((question) => !draftOf(question).options.length)
  const emptied = card.facoltative.filter((question) => draftOf(question).options.includes(EMPTY))

  const field = (question: CardQuestion, repeated = false) => <QuestionField key={question.id} question={question}
    draft={draftOf(question)} error={errors[question.id]} disabled={busy} repeated={repeated}
    onChange={(draft) => {
      // Another choice may leave nothing to confirm: the backend says it again if there is.
      const again = draft.options.join() !== draftOf(question).options.join()
      setDrafts((all) => {
        const next = { ...all, [question.id]: draft }
        return again ? Object.fromEntries(Object.entries(next).map(([id, { together: _asked, confirmed: _said, ...rest }]) =>
          [id, rest])) : next
      })
      setErrors(({ [question.id]: _fixed, ...rest }) => rest)
    }} />

  function edit(answer: CardGivenAnswer) {
    setEditing((all) => all.includes(answer.id) ? all.filter((id) => id !== answer.id) : [...all, answer.id])
    const before = editing.includes(answer.id) ? null : draftOfAnswer(answer)
    setDrafts(({ [answer.id]: _discarded, ...rest }) => before ? { ...rest, [answer.id]: before } : rest)
    setErrors(({ [answer.id]: _discarded, ...rest }) => rest)
  }

  async function confirm() {
    if (busy || !answers.length) return
    setFailure(null)
    const { saved, refused } = await onAnswer(answers)
    if (refused.length) {
      setErrors(Object.fromEntries(refused.map((item) => [item.id_domanda, item.errore])))
      const doubled = new Map(refused.filter((item) => item.da_confermare).map((item) => [item.id_domanda, item.da_confermare]))
      setDrafts((all) => ({ ...all, ...Object.fromEntries(shown.filter(({ id }) => doubled.has(id)).map((question) =>
        [question.id, { ...draftOf(question), together: doubled.get(question.id), confirmed: false }])) }))
      setFailure(refused.every((item) => item.da_confermare)
        ? 'Hai detto Sì a più voci dello stesso elenco: conferma che valgono insieme. Non ho salvato nulla.'
        : 'Alcune risposte vanno corrette: non ho salvato nulla.')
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
      <Progress counts={card.avanzamento} />
    </header>

    {byTopic(card.domande).map(([topic, questions]) => <section key={topic} aria-labelledby={`card-topic-${topic}`}>
      <h4 className="section-label" id={`card-topic-${topic}`}>{card.argomenti[topic] ?? topic}</h4>
      {questions.map((question) => field(question))}
    </section>)}
    {card.altre > 0 && <p className="compilation-card__note">
      {card.altre === 1 ? 'Dopo queste resta una domanda.' : `Dopo queste restano ${card.altre} domande.`}</p>}

    {card.facoltative.length > 0 && <details className="compilation-card__more compilation-card__optional">
      <summary>Voci facoltative del modulo, non ancora chieste ({optional})</summary>
      <p className="compilation-card__note">Scegli quelle che ti interessano, oppure lasciale così. Ogni voce si spunta
        da sola: scegliere un titolo non sceglie le voci sotto.</p>
      {card.facoltative.map((question, index) => field(question,
        index > 0 && card.facoltative[index - 1].clausola === question.clausola))}
      <label className="compilation-card__option is-empty">
        <input type="checkbox" disabled={busy || !untouched.length && !emptied.length} checked={!untouched.length && emptied.length > 0}
          onChange={(event) => setDrafts((all) => ({ ...all, ...Object.fromEntries((event.target.checked ? untouched : emptied)
            .map(({ id }) => [id, { options: event.target.checked ? [EMPTY] : [], text: '' }])) }))} />
        <span>Lascia vuote tutte le altre voci</span>
      </label>
    </details>}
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
