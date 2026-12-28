import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api'
import { cardsSession, cardsState, COMPANY, DECLARATION, OPTIONAL, question, QUESTIONS, VOICES, YES_NO } from '../test/cards'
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
    expect(screen.getByRole('status')).toHaveTextContent(
      '3 compilati6 da decidere1 lasciato vuoto da te2 senza dato nelle fonti8 non ancora chiesti')
    expect(screen.getByText('Dopo queste resta una domanda.')).toBeInTheDocument()
    expect(screen.getAllByLabelText('Lascia vuoto')).toHaveLength(QUESTIONS.length)
  })

  it('precompila solo testi e date: scelte, persone e dichiarazioni non sono mai preselezionate', () => {
    show(cardsSession(cardsState({ facoltative: OPTIONAL, domande: [...QUESTIONS, question({ id: 'field:p7', etichetta: 'Con quale ruolo?',
      proposto: { valore: 'socia', fonte: { nome: 'visura.txt', citazione: 'socia' } } })] })))
    expect(screen.getByRole('textbox', { name: 'Con quale ruolo?' })).toHaveValue('socia')
    expect(group('Con quale ruolo?')).toHaveTextContent('Valore proposto da visura.txt')
    for (const box of [...screen.getAllByRole('radio'), ...screen.getAllByRole('checkbox')]) expect(box).not.toBeChecked()
    expect(group('Questa parte del modulo vale nel vostro caso?')).toHaveTextContent('DenominazioneAurora S.r.l.visura.txt')
  })

  it('né Sì né No sono mai preselezionati, nemmeno se il backend proponesse un valore o riaprendo la risposta', () => {
    const tempting = QUESTIONS.filter((item) => item.tipo === 'si_no').map((item) => ({ ...item,
      proposto: { valore: 'si', fonte: null } }))
    const given: CardGivenAnswer[] = ['Sì', 'No'].map((risposta, index) => ({ id: `authorization:g${index}`,
      etichetta: 'Autorizzi questa dichiarazione?', clausola: `di essere in regola ${index}`, argomento: 'dichiarazioni', risposta,
      origine: 'scheda', domanda: question({ id: `authorization:g${index}`, tipo: 'si_no', etichetta: `Riaperta ${index}`,
        opzioni: YES_NO, dichiarazione: true }) }))
    const { onAnswer } = show(cardsSession(cardsState({ domande: tempting, risposte: given })))
    for (const button of screen.getAllByRole('button', { name: /^Modifica/, hidden: true })) fireEvent.click(button)
    const answers = screen.getAllByRole('radio', { hidden: true })
    expect(answers.map((radio) => (radio as HTMLInputElement).value)).toEqual(expect.arrayContaining(['si', 'no']))
    expect(answers).toHaveLength(4 * 3)
    for (const radio of answers) expect(radio).not.toBeChecked()
    expect(confirm()).toBeDisabled()
    fireEvent.click(confirm())
    expect(onAnswer).not.toHaveBeenCalled()
  })

  it('mostra gli spazi vuoti ed evidenzia solo quello della domanda', () => {
    show()
    const clause = group('Chi firma la domanda?').querySelector('blockquote')!
    expect(clause).toHaveTextContent('Il sottoscritto ____ nato a ____ il ____')
    expect([...clause.querySelectorAll('mark')].map((mark) => mark.previousSibling?.textContent)).toEqual(['Il sottoscritto '])
    expect(clause.querySelectorAll('.is-blank')).toHaveLength(2)
  })

  it('propone le persone con ruolo e fonte; dopo la scelta i dati si correggono in un solo riquadro', async () => {
    const { onAnswer } = show(cardsSession(cardsState({ domande: [QUESTIONS[1]] })))
    const signer = within(group('Chi firma la domanda?'))
    expect(screen.queryByRole('group', { name: 'Dati da scrivere nel modulo' })).toBeNull()
    expect(confirm()).toBeDisabled()
    fireEvent.click(signer.getByRole('radio', { name: /Ada Neri.*amministratore unico.*visura\.txt/ }))
    const box = within(screen.getByRole('group', { name: 'Dati da scrivere nel modulo' }))
    expect(box.getByRole('textbox', { name: /Luogo di nascita/ })).toHaveValue('Bari')
    expect(box.getByText(/Nessun dato certo per questa persona/)).toBeInTheDocument()
    fireEvent.change(box.getByRole('textbox', { name: /Data di nascita/ }), { target: { value: '01/01/1980' } })
    fireEvent.click(confirm())
    await waitFor(() => expect(onAnswer).toHaveBeenLastCalledWith([
      { id_domanda: 'field:p3', id_opzione: 'persona_ada_neri', campi: { p5: '01/01/1980' } }]))
  })

  it('un’altra persona non eredita i dati di quella scelta prima', async () => {
    const { onAnswer } = show(cardsSession(cardsState({ domande: [QUESTIONS[1]] })))
    fireEvent.click(screen.getByRole('radio', { name: /Ada Neri/ }))
    fireEvent.change(screen.getByRole('textbox', { name: /Luogo di nascita/ }), { target: { value: 'Lecce' } })
    expect(screen.getByText('modificato da te')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('radio', { name: 'Altra persona' }))
    expect(screen.getByRole('textbox', { name: /Luogo di nascita/ })).toHaveValue('')
    expect(screen.getByText(/non risulta di questa persona/)).toBeInTheDocument()
    fireEvent.change(screen.getByRole('textbox', { name: 'Nome e cognome' }), { target: { value: 'Lia Verdi' } })
    fireEvent.click(confirm())
    await waitFor(() => expect(onAnswer).toHaveBeenCalledWith([{ id_domanda: 'field:p3', valore: 'Lia Verdi' }]))
  })

  it('dopo la scelta di un’opzione mostra i dati che scrive, senza un’altra domanda', () => {
    const forms = question({ id: 'choice:g2', tipo: 'scelta_singola', etichetta: 'In quale forma partecipate?',
      opzioni: [{ id: 'a', etichetta: 'Proprio' }, { id: 'b', etichetta: 'Della società', dati: [{ id: 'p8', etichetta: 'Denominazione',
        valore: 'Aurora S.r.l.', fonte: { nome: 'visura.txt', citazione: '' } }] }] })
    show(cardsSession(cardsState({ domande: [forms] })))
    expect(screen.queryByText('Aurora S.r.l.')).toBeNull()
    fireEvent.click(screen.getByLabelText('Della società'))
    expect(group('In quale forma partecipate?')).toHaveTextContent('Con questa scelta scrivo:DenominazioneAurora S.r.l.visura.txt')
  })

  it('una voce con casella dice prima del clic che cosa fanno Sì e No, senza preselezionarli', async () => {
    const { onAnswer } = show(cardsSession(cardsState({ domande: [VOICES[0]] })))
    const voice = group('Questa voce del modulo vale per voi?')
    expect(voice).toHaveTextContent('Sì: spunto «Della società» e scrivo:NomeAurora S.r.l.visura.txt')
    expect(voice).toHaveTextContent('No: non spunto la casella e non scrivo niente.')
    for (const radio of within(voice).getAllByRole('radio')) expect(radio).not.toBeChecked()
    fireEvent.click(within(voice).getByLabelText('No'))
    fireEvent.click(confirm())
    await waitFor(() => expect(onAnswer).toHaveBeenCalledWith([{ id_domanda: 'authorization:v0', id_opzione: 'no' }]))
  })

  it('più Sì nello stesso elenco: avvisa, chiede conferma e non la dà da solo', async () => {
    const asked = VOICES.map((item, index) => ({ id_domanda: item.id, errore: `C’è un Sì anche per la voce ${1 - index}`,
      da_confermare: [VOICES[1 - index].casella!] }))
    const { onAnswer } = show(cardsSession(cardsState({ domande: VOICES })), { saved: false, refused: asked })
    const [first, second] = screen.getAllByRole('group', { name: 'Questa voce del modulo vale per voi?' }).map((item) => within(item))
    fireEvent.click(first.getByLabelText('Sì'))
    fireEvent.click(second.getByLabelText('Sì'))
    fireEvent.click(confirm())
    const together = await first.findByRole('checkbox', { name: 'Confermo: vale insieme a «Del marchio»' })
    expect(together).not.toBeChecked()
    expect(screen.getByText(/conferma che valgono insieme. Non ho salvato nulla/)).toBeInTheDocument()
    fireEvent.click(together)
    fireEvent.click(second.getByRole('checkbox', { name: /«Della società»/ }))
    fireEvent.click(confirm())
    await waitFor(() => expect(onAnswer).toHaveBeenLastCalledWith([
      { id_domanda: 'authorization:v0', id_opzione: 'si', conferma: ['v1.cb'] },
      { id_domanda: 'authorization:v1', id_opzione: 'si', conferma: ['v0.cb'] }]))
    // Changing one of the answers takes the confirmation back.
    await first.findByRole('checkbox', { name: /«Del marchio»/ })
    fireEvent.click(second.getByLabelText('No'))
    expect(screen.queryByRole('checkbox', { name: /Confermo/ })).toBeNull()
  })

  it('i dati della società sono in un riquadro modificabile con la fonte, scritti solo con un Sì', async () => {
    const { onAnswer } = show(cardsSession(cardsState({ domande: [COMPANY] })))
    const box = within(group('Dati della società da confermare'))
    expect(box.getByRole('textbox', { name: /Comune/ })).toHaveValue('Bari')
    expect(box.getAllByText('visura.txt')).toHaveLength(2)
    for (const radio of screen.getAllByRole('radio')) expect(radio).not.toBeChecked()
    fireEvent.change(box.getByRole('textbox', { name: /Telefono/ }), { target: { value: '080 7654321' } })
    expect(box.getByText('modificato da te')).toBeInTheDocument()
    expect(confirm()).toBeDisabled()  // A correction is not a yes.
    fireEvent.click(screen.getByLabelText('No'))
    fireEvent.click(confirm())
    await waitFor(() => expect(onAnswer).toHaveBeenLastCalledWith([{ id_domanda: 'societa:p3', id_opzione: 'no' }]))
  })

  it('con il Sì invia solo i valori corretti; riaprendo la risposta il Sì non è già scelto', async () => {
    const { onAnswer } = show(cardsSession(cardsState({ domande: [], altre: 0, risposte: [{ id: COMPANY.id,
      etichetta: COMPANY.etichetta, clausola: COMPANY.clausola, argomento: 'societa', risposta: 'Sì', origine: 'scheda',
      domanda: COMPANY, scelta: { campi: { s2: '080 7654321' } } }] })))
    fireEvent.click(screen.getByRole('button', { name: /^Modifica/, hidden: true }))
    const box = within(screen.getByRole('group', { name: 'Dati della società da confermare', hidden: true }))
    expect(box.getByRole('textbox', { name: /Telefono/, hidden: true })).toHaveValue('080 7654321')
    for (const radio of screen.getAllByRole('radio', { hidden: true })) expect(radio).not.toBeChecked()
    fireEvent.click(screen.getByLabelText('Sì'))
    fireEvent.click(confirm())
    await waitFor(() => expect(onAnswer).toHaveBeenCalledWith([
      { id_domanda: 'societa:p3', id_opzione: 'si', campi: { s2: '080 7654321' } }]))
  })

  it('la data è una proposta con la sua etichetta finché non viene cambiata', () => {
    show()
    const date = within(group('Con quale data firmi?'))
    expect(date.getByRole('textbox')).toHaveValue('15/10/2026')
    expect(date.getByText('Proposta: oggi')).toBeInTheDocument()
    fireEvent.change(date.getByRole('textbox'), { target: { value: '16/10/2026' } })
    expect(date.queryByText('Proposta: oggi')).toBeNull()
  })

  it('offre le voci mai chieste come gruppo facoltativo, e le lascia vuote solo su richiesta', async () => {
    const { onAnswer } = show(cardsSession(cardsState({ domande: [], altre: 0, facoltative: OPTIONAL })))
    expect(screen.getByText('Voci facoltative del modulo, non ancora chieste (4)')).toBeInTheDocument()
    expect(document.querySelectorAll('blockquote')).toHaveLength(1)
    expect(screen.getByRole('button', { name: 'Conferma risposte' })).toBeDisabled()
    const design = within(screen.getByRole('group', { name: 'Quali voci scegli per «Progettazione»?', hidden: true }))
    fireEvent.click(design.getByLabelText('Strade'))
    fireEvent.click(screen.getByLabelText('Lascia vuote tutte le altre voci'))
    expect(design.getByLabelText('Strade')).toBeChecked()
    expect(design.getByLabelText('Progettazione')).not.toBeChecked()
    fireEvent.click(confirm())
    await waitFor(() => expect(onAnswer).toHaveBeenCalledWith([{ id_domanda: 'choice:facoltativo_0', id_opzioni: ['f0.b'] },
      { id_domanda: 'choice:facoltativo_1', id_opzione: 'lascia_vuoto' }]))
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
    show(cardsSession(cardsState({ domande: [{ ...QUESTIONS[4], etichetta: 'Data', clausola: 'data ____' },
      { ...QUESTIONS[3], clausola: long }, { ...QUESTIONS[2], clausola: long + ' fine' }] })))
    expect(group('Data').querySelector('blockquote')).toBeNull()
    expect(screen.getByText(long).closest('details')).not.toBeNull()
    expect(screen.getByText(long + ' fine').closest('details')).toBeNull()
  })

  it('apre ancora una sessione salvata con il formato precedente delle schede', () => {
    const { facoltative: _none, ...before } = cardsState({ domande: [question({ id: 'field:p1', clausola: 'Il sottoscritto' })] })
    const { spazi: _blanks, ...old } = before.domande[0]
    show(cardsSession({ ...before, domande: [old], avanzamento: { compilati: 2, da_decidere: 7, vuoti: 79, totale: 88 } } as never))
    expect(screen.getByRole('status')).toHaveTextContent('2 compilati7 da decidere')
    expect(group('Domanda')).toHaveTextContent('Il sottoscritto')
  })

  it('invia insieme solo le risposte date, una per domanda', async () => {
    const { onAnswer } = show()
    fireEvent.click(within(group('Questa parte del modulo vale nel vostro caso?')).getByLabelText('Sì'))
    fireEvent.click(screen.getByRole('radio', { name: /Eva Rosa/ }))
    fireEvent.click(within(group('Quali settori scegli?')).getByLabelText('Strutture'))
    fireEvent.click(within(group('Quali settori scegli?')).getByLabelText('Impianti'))
    fireEvent.click(within(group('Con quale data firmi?')).getByRole('checkbox', { name: 'Lascia vuoto' }))
    fireEvent.click(confirm())
    await waitFor(() => expect(onAnswer).toHaveBeenCalledWith([
      { id_domanda: 'condition:c1', id_opzione: 'si' }, { id_domanda: 'field:p3', id_opzione: 'persona_eva_rosa' },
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
    fireEvent.click(screen.getByRole('radio', { name: 'Altra persona' }))
    fireEvent.change(screen.getByRole('textbox', { name: 'Nome e cognome' }), { target: { value: 'forse Ada' } })
    fireEvent.click(confirm())
    expect(await within(group('Chi firma la domanda?')).findByRole('alert')).toHaveTextContent('Scrivi soltanto nome e cognome')
    expect(screen.getByRole('textbox', { name: 'Nome e cognome' })).toHaveValue('forse Ada')
    expect(screen.getByText('Alcune risposte vanno corrette: non ho salvato nulla.')).toBeInTheDocument()
  })

  it('invio nel campo passa al controllo successivo, senza confermare', () => {
    const { onAnswer } = show()
    const date = within(group('Con quale data firmi?')).getByRole('textbox')
    date.focus()
    fireEvent.keyDown(date, { key: 'Enter' })
    expect(onAnswer).not.toHaveBeenCalled()
    expect(within(group('Con quale data firmi?')).getByRole('checkbox', { name: 'Lascia vuoto' })).toHaveFocus()
  })

  it('riepiloga le risposte date e ne modifica una con lo stesso pulsante', async () => {
    const given: CardGivenAnswer[] = [
      { id: 'field:p3', etichetta: 'Chi firma la domanda?', clausola: 'Il sottoscritto ____', argomento: 'firmatario',
        risposta: 'Ada Neri', origine: 'richiesta', domanda: QUESTIONS[1],
        scelta: { id_opzione: 'persona_ada_neri', campi: { p5: '01/01/1980' } } },
      { id: 'altro', etichetta: 'Dato libero', clausola: '', argomento: 'altri', risposta: 'x', origine: 'chat', domanda: null }]
    const { onAnswer } = show(cardsSession(cardsState({ domande: [], altre: 0, risposte: given })))
    expect(screen.queryByRole('button', { name: 'Conferma risposte' })).toBeNull()
    expect(screen.getByText('dalla tua richiesta')).toBeInTheDocument()
    expect(screen.getByText('Per cambiarla, scrivimelo in chat.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Modifica: Chi firma la domanda?', hidden: true }))
    expect(screen.getByRole('radio', { name: /Ada Neri/, hidden: true })).toBeChecked()
    const born = screen.getByRole('textbox', { name: /Data di nascita/, hidden: true })
    expect(born).toHaveValue('01/01/1980')
    fireEvent.change(born, { target: { value: '02/01/1980' } })
    fireEvent.click(confirm())
    await waitFor(() => expect(onAnswer).toHaveBeenCalledWith([
      { id_domanda: 'field:p3', id_opzione: 'persona_ada_neri', campi: { p5: '02/01/1980' } }]))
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
