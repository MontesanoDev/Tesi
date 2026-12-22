import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api'
import { cardsSession, cardsState, DECLARATION, QUESTIONS } from '../test/cards'
import type { CardAnswer, CardAnswerError, CardGivenAnswer, CompilationSession } from '../types'
import { CompilationCard } from './CompilationCard'

vi.mock('../api', () => ({ api: { downloadCompilation: vi.fn() } }))
afterEach(cleanup)
beforeEach(() => {
  vi.mocked(api.downloadCompilation).mockReset().mockResolvedValue(new Blob(['docx']))
  URL.createObjectURL = vi.fn(() => 'blob:x')
  URL.revokeObjectURL = vi.fn()
})

type Outcome = { saved: boolean; refused: CardAnswerError[] }

function show(session = cardsSession(), outcome: Outcome = { saved: true, refused: [] }) {
  const onAnswer = vi.fn<(answers: CardAnswer[]) => Promise<Outcome>>().mockResolvedValue(outcome)
  const onDraft = vi.fn<() => Promise<CompilationSession | null>>().mockResolvedValue({ ...session,
    last_generation: { id: 'run-1' } } as CompilationSession)
  return { onAnswer, onDraft, ...render(<CompilationCard session={session} locked={false} onAnswer={onAnswer} onDraft={onDraft} />) }
}

const group = (name: string) => screen.getByRole('group', { name })
const confirm = () => screen.getByRole('button', { name: 'Conferma risposte' })

describe('CompilationCard', () => {
  it('raggruppa le domande per argomento e mostra avanzamento e domande rimaste', () => {
    show()
    expect(screen.getAllByRole('heading', { level: 4 }).map((title) => title.textContent)).toEqual([
      'Forma di partecipazione', 'Firmatario', 'Dichiarazioni', 'Incarichi e preferenze', 'Luogo e data'])
    expect(screen.getByRole('status')).toHaveTextContent('3 campi compilati12 da decidere5 lasciati vuoti')
    expect(screen.getByText('Dopo queste resta una domanda.')).toBeInTheDocument()
    expect(screen.getAllByLabelText('Lascia vuoto')).toHaveLength(QUESTIONS.length)
  })

  it('precompila solo i valori con una fonte: scelte e dichiarazioni non sono mai preselezionate', () => {
    show()
    expect(screen.getByRole('textbox', { name: 'Il sottoscritto' })).toHaveValue('Ada Neri')
    expect(group('Il sottoscritto')).toHaveTextContent('Valore proposto da visura.txt')
    for (const box of [...screen.getAllByRole('radio'), ...screen.getAllByRole('checkbox')]) expect(box).not.toBeChecked()
    expect(group('Questa parte del modulo vale nel vostro caso?')).toHaveTextContent('DenominazioneAurora S.r.l.visura.txt')
  })

  it('non preseleziona una dichiarazione nemmeno se arriva con un valore, e mostra la clausola intera', () => {
    const declaration = { ...QUESTIONS[2], tipo: 'testo' as const, proposto: { valore: 'sì', fonte: null } }
    show(cardsSession(cardsState({ domande: [declaration] })))
    expect(screen.getByRole('textbox')).toHaveValue('')
    expect(screen.getByText(DECLARATION)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /tutt/i })).toBeNull()
    expect(confirm()).toBeDisabled()
  })

  it('richiude una parte lunga del modulo, ma mai una dichiarazione, e non ripete l’etichetta', () => {
    const long = 'categoria di opere; '.repeat(40).trim()
    show(cardsSession(cardsState({ domande: [{ ...QUESTIONS[4], clausola: 'data ______' },
      { ...QUESTIONS[3], clausola: long }, { ...QUESTIONS[2], clausola: long + ' fine' }] })))
    expect(group('Data').querySelector('blockquote')).toBeNull()
    expect(screen.getByText(long).closest('details')).not.toBeNull()
    expect(screen.getByText(long + ' fine').closest('details')).toBeNull()
  })

  it('invia insieme solo le risposte date, una per domanda', async () => {
    const { onAnswer } = show()
    fireEvent.click(within(group('Questa parte del modulo vale nel vostro caso?')).getByLabelText('Sì'))
    fireEvent.click(within(group('Quali settori scegli?')).getByLabelText('Strutture'))
    fireEvent.click(within(group('Quali settori scegli?')).getByLabelText('Impianti'))
    fireEvent.click(within(group('Data')).getByRole('checkbox', { name: 'Lascia vuoto' }))
    fireEvent.click(confirm())
    await waitFor(() => expect(onAnswer).toHaveBeenCalledWith([
      { id_domanda: 'condition:c1', id_opzione: 'si' }, { id_domanda: 'field:p3', valore: 'Ada Neri' },
      { id_domanda: 'choice:g1', id_opzioni: ['g1.a', 'g1.b'] }, { id_domanda: 'field:p9', id_opzione: 'lascia_vuoto' }]))
  })

  it('permette di togliere una scelta prima di confermare; lascia vuoto esclude le altre', () => {
    show()
    const yes = within(group('Questa parte del modulo vale nel vostro caso?')).getByLabelText('Sì')
    fireEvent.click(yes)
    expect(yes).toBeChecked()
    fireEvent.click(yes)
    expect(yes).not.toBeChecked()
    const many = within(group('Quali settori scegli?'))
    fireEvent.click(many.getByLabelText('Strutture'))
    fireEvent.click(many.getByLabelText('Lascia vuoto'))
    expect(many.getByLabelText('Strutture')).not.toBeChecked()
    fireEvent.click(many.getByLabelText('Impianti'))
    expect(many.getByLabelText('Lascia vuoto')).not.toBeChecked()
  })

  it('mostra l’errore accanto alla domanda e conserva quello che è stato scritto', async () => {
    show(undefined, { saved: false, refused: [{ id_domanda: 'field:p3', errore: 'Scrivi soltanto nome e cognome' }] })
    fireEvent.change(screen.getByRole('textbox', { name: 'Il sottoscritto' }), { target: { value: 'forse Ada' } })
    fireEvent.click(confirm())
    expect(await within(group('Il sottoscritto')).findByRole('alert')).toHaveTextContent('Scrivi soltanto nome e cognome')
    expect(screen.getByRole('textbox', { name: 'Il sottoscritto' })).toHaveValue('forse Ada')
    expect(screen.getByText('Alcune risposte vanno corrette: non ho salvato nulla.')).toBeInTheDocument()
  })

  it('invio nel campo passa al controllo successivo, senza confermare', () => {
    const { onAnswer } = show()
    const name = screen.getByRole('textbox', { name: 'Il sottoscritto' })
    name.focus()
    fireEvent.keyDown(name, { key: 'Enter' })
    expect(onAnswer).not.toHaveBeenCalled()
    expect(within(group('Il sottoscritto')).getByRole('checkbox', { name: 'Lascia vuoto' })).toHaveFocus()
  })

  it('riepiloga le risposte date e ne modifica una con lo stesso pulsante', async () => {
    const given: CardGivenAnswer[] = [
      { id: 'field:p3', etichetta: 'Il sottoscritto', clausola: 'Il sottoscritto ______', argomento: 'firmatario',
        risposta: 'Ada Neri', origine: 'richiesta', domanda: QUESTIONS[1] },
      { id: 'altro', etichetta: 'Dato libero', clausola: '', argomento: 'altri', risposta: 'x', origine: 'chat', domanda: null }]
    const { onAnswer } = show(cardsSession(cardsState({ domande: [], altre: 0, risposte: given })))
    expect(screen.queryByRole('button', { name: 'Conferma risposte' })).toBeNull()
    expect(screen.getByText('dalla tua richiesta')).toBeInTheDocument()
    expect(screen.getByText('Per cambiarla, scrivimelo in chat.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Modifica: Il sottoscritto', hidden: true }))
    const input = screen.getByRole('textbox', { name: 'Il sottoscritto', hidden: true })
    expect(input).toHaveValue('Ada Neri')
    fireEvent.change(input, { target: { value: 'Ugo Bianchi' } })
    fireEvent.click(confirm())
    await waitFor(() => expect(onAnswer).toHaveBeenCalledWith([{ id_domanda: 'field:p3', valore: 'Ugo Bianchi' }]))
  })

  it('scarica sempre la bozza: ne prepara una nuova solo se qualcosa è cambiato', async () => {
    const { onDraft, unmount } = show(cardsSession(cardsState({ domande: [], altre: 0 })))
    fireEvent.click(screen.getByRole('button', { name: 'Scarica bozza' }))
    await waitFor(() => expect(api.downloadCompilation).toHaveBeenCalledWith('alpha', 'run-1', 'docx', expect.anything()))
    expect(onDraft).toHaveBeenCalledTimes(1)
    unmount()
    const again = show(cardsSession(cardsState(), { last_generation: { id: 'run-7', changes_since_export: false } as never }))
    fireEvent.click(screen.getByRole('button', { name: 'Scarica bozza' }))
    await waitFor(() => expect(api.downloadCompilation).toHaveBeenCalledWith('alpha', 'run-7', 'docx', expect.anything()))
    expect(again.onDraft).not.toHaveBeenCalled()
  })
})
