import type { CardQuestion, CompilationCardsState, CompilationSession } from '../types'

// Invented questions, shaped as the backend describes them.
export function question(overrides: Partial<CardQuestion>): CardQuestion {
  return { id: 'q', tipo: 'testo', argomento: 'altri', etichetta: 'Domanda', clausola: '', opzioni: [], campi: [],
    proposto: null, dichiarazione: false, nota: '', sblocca: 1, ...overrides }
}

export const YES_NO = [{ id: 'si', etichetta: 'Sì' }, { id: 'no', etichetta: 'No' }]
export const DECLARATION = 'di non trovarsi in alcuna situazione di esclusione; '.repeat(12).trim()

export const QUESTIONS: CardQuestion[] = [
  question({ id: 'condition:c1', tipo: 'si_no', argomento: 'partecipazione',
    etichetta: 'Questa parte del modulo vale nel vostro caso?', clausola: 'partecipa come società di ingegneria',
    opzioni: YES_NO, sblocca: 9, campi: [{ id: 'p1', etichetta: 'Denominazione', valore: 'Aurora S.r.l.',
      fonte: { nome: 'visura.txt', citazione: 'Denominazione: Aurora S.r.l.' } }] }),
  question({ id: 'field:p3', argomento: 'firmatario', etichetta: 'Il sottoscritto', clausola: 'Il sottoscritto ______',
    proposto: { valore: 'Ada Neri', fonte: { nome: 'visura.txt', citazione: 'Amministratore: Ada Neri' } } }),
  question({ id: 'authorization:a1', tipo: 'si_no', argomento: 'dichiarazioni', dichiarazione: true,
    etichetta: 'Autorizzi questa dichiarazione del modulo?', clausola: DECLARATION, opzioni: YES_NO }),
  question({ id: 'choice:g1', tipo: 'scelta_multipla', argomento: 'incarichi', etichetta: 'Quali settori scegli?',
    opzioni: [{ id: 'g1.a', etichetta: 'Strutture' }, { id: 'g1.b', etichetta: 'Impianti' }] }),
  question({ id: 'field:p9', tipo: 'data', argomento: 'luogo_data', etichetta: 'Data' }),
]

export function cardsState(overrides: Partial<CompilationCardsState> = {}): CompilationCardsState {
  return { domande: QUESTIONS, altre: 1, argomenti: { firmatario: 'Firmatario', societa: 'Società',
    partecipazione: 'Forma di partecipazione', dichiarazioni: 'Dichiarazioni', incarichi: 'Incarichi e preferenze',
    luogo_data: 'Luogo e data', altri: 'Altri dati' }, risposte: [], nuovi: [],
    avanzamento: { compilati: 3, da_decidere: 12, vuoti: 5, totale: 20 }, ...overrides }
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
