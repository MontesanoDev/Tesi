import type { CardQuestion, CompilationCardsState, CompilationSession } from '../types'

// Invented questions, shaped as the backend describes them.
export function question(overrides: Partial<CardQuestion>): CardQuestion {
  return { id: 'q', tipo: 'testo', argomento: 'altri', etichetta: 'Domanda', clausola: '', spazi: [], opzioni: [], campi: [],
    proposto: null, dichiarazione: false, nota: '', sblocca: 1, ...overrides }
}

export const YES_NO = [{ id: 'si', etichetta: 'Sì' }, { id: 'no', etichetta: 'No' }]
export const DECLARATION = 'di non trovarsi in alcuna situazione di esclusione; '.repeat(12).trim()

export const QUESTIONS: CardQuestion[] = [
  question({ id: 'condition:c1', tipo: 'si_no', argomento: 'partecipazione',
    etichetta: 'Questa parte del modulo vale nel vostro caso?', clausola: 'partecipa come società di ingegneria',
    opzioni: YES_NO, sblocca: 9, campi: [{ id: 'p1', etichetta: 'Denominazione', valore: 'Aurora S.r.l.',
      fonte: { nome: 'visura.txt', citazione: 'Denominazione: Aurora S.r.l.' } }] }),
  question({ id: 'field:p3', tipo: 'persona', argomento: 'firmatario', etichetta: 'Chi firma la domanda?',
    clausola: 'Il sottoscritto ____ nato a ____ il ____', spazi: [0],
    opzioni: [{ id: 'persona_ada_neri', etichetta: 'Ada Neri', dettaglio: 'amministratore unico',
      fonte: { nome: 'visura.txt', citazione: 'Amministratore unico: Ada Neri' },
      valori: { p4: { valore: 'Bari', fonte: { nome: 'visura.txt', citazione: 'nata a Bari' } } } },
    { id: 'persona_eva_rosa', etichetta: 'Eva Rosa', dettaglio: 'direttore tecnico',
      fonte: { nome: 'visura.txt', citazione: 'Direttore tecnico: Eva Rosa' }, valori: {} },
    { id: 'altra_persona', etichetta: 'Altra persona' }],
    campi: [{ id: 'p4', etichetta: 'Luogo di nascita', valore: null, fonte: null, motivo: 'scartato' },
      { id: 'p5', etichetta: 'Data di nascita', valore: null, fonte: null, motivo: 'assente' }] }),
  question({ id: 'authorization:a1', tipo: 'si_no', argomento: 'dichiarazioni', dichiarazione: true,
    etichetta: 'Autorizzi questa dichiarazione?', clausola: DECLARATION, opzioni: YES_NO }),
  question({ id: 'choice:g1', tipo: 'scelta_multipla', argomento: 'incarichi', etichetta: 'Quali settori scegli?',
    opzioni: [{ id: 'g1.a', etichetta: 'Strutture' }, { id: 'g1.b', etichetta: 'Impianti' }] }),
  question({ id: 'field:p9', tipo: 'data', argomento: 'luogo_data', etichetta: 'Con quale data firmi?',
    clausola: 'data ____', spazi: [0], proposto: { valore: '15/10/2026', fonte: null, etichetta: 'Proposta: oggi' } }),
]

// Two voices of one printed list, each with its own box, and the data of the company of the signer.
export const VOICES: CardQuestion[] = [['Della società', 'Aurora S.r.l.'], ['Del marchio', 'Aurora Servizi']].map(
  ([label, value], index) => question({ id: `authorization:v${index}`, tipo: 'si_no', argomento: 'partecipazione',
    etichetta: 'Questa voce del modulo vale per voi?', clausola: `${label} ${value}`, opzioni: YES_NO,
    casella: { id: `v${index}.cb`, etichetta: label }, campi: [{ id: `v${index}.ft`, etichetta: 'Nome', valore: value,
      fonte: { nome: 'visura.txt', citazione: value } }] }))

export const COMPANY: CardQuestion = question({ id: 'societa:p3', tipo: 'dati', argomento: 'societa',
  etichetta: 'Uso i dati di Aurora S.r.l. per questi campi?', clausola: 'con studio in ____ telefono ____', spazi: [0, 1],
  opzioni: YES_NO, nota: 'Sono dati della società, non di chi firma. Li scrivo solo dopo il tuo Sì; puoi correggerli prima.',
  campi: [{ id: 's1', etichetta: 'Comune', valore: 'Bari', fonte: { nome: 'visura.txt', citazione: 'Sede legale: Bari' } },
    { id: 's2', etichetta: 'Telefono', valore: '080 1234567', fonte: { nome: 'visura.txt', citazione: 'Telefono: 080 1234567' } }] })

export const OPTIONAL: CardQuestion[] = ['Progettazione', 'Direzione lavori'].map((title, index) => question({
  id: `choice:facoltativo_${index}`, tipo: 'scelta_multipla', etichetta: `Quali voci scegli per «${title}»?`,
  clausola: 'di essere inserito nell’elenco per le seguenti categorie:', opzioni: [
    { id: `f${index}.a`, etichetta: title }, { id: `f${index}.b`, etichetta: 'Strade', livello: 1 }] }))

export function cardsState(overrides: Partial<CompilationCardsState> = {}): CompilationCardsState {
  return { domande: QUESTIONS, altre: 1, facoltative: [], argomenti: { firmatario: 'Firmatario', societa: 'Società',
    partecipazione: 'Forma di partecipazione', dichiarazioni: 'Dichiarazioni', incarichi: 'Incarichi e preferenze',
    luogo_data: 'Luogo e data', altri: 'Altri dati' }, risposte: [], nuovi: [],
    avanzamento: { compilati: 3, da_decidere: 6, a_mano: 0, lasciati_vuoti: 1, senza_dato: 2,
      non_chiesti: 8, totale: 20 }, ...overrides }
}

export function cardsSession(schede = cardsState(), overrides: Partial<CompilationSession> = {}) {
  return { id: 'session-1', project_id: 'alpha', engine: 'global', status: 'WAITING_FOR_USER', version: 4,
    template_name: 'modulo.docx', conversation_id: 'chat-1', form_id: 42, original_file_id: 42, created_at: '',
    updated_at: '', lease_until: null, last_error: null, fields: [], open_issues: [], last_generation: null,
    summary: { total: 20, pending: 0, resolved: 0, missing: 0, ambiguous: 0, conflicting: 0, not_applicable: 0,
      user_provided: 0 },
    chat: { enabled: true, auto_continue: false, paused: false, question: null, analyzed: 20, verified: 0,
      user_provided: 0, remaining_questions: 0, steps_used: 1, max_steps: 1 },
    global_compilation: { phase: 'REVIEW', attempts: 1, candidate_count: 20, proposal_count: 1, omitted: 0, rejected: 0,
      report_url: null, fields: [], conditions: [], schede,
      dialogue: { phase: 'READY', message: 'Ho letto il modulo e le fonti. Rispondi nella scheda, oppure scrivimi qui.' } },
    ...overrides } as CompilationSession
}
