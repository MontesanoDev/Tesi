import type { CardAnswer, CardQuestion } from './types'

export const EMPTY = 'lascia_vuoto'

// What the USER has put in a question so far; nothing here is an answer until it is confirmed.
export interface CardDraft { options: string[]; text: string }

export function initialDraft(question: CardQuestion): CardDraft {
  // Only a text or a date found in the sources is prefilled: never a choice or a declaration.
  const prefilled = !question.dichiarazione && (question.tipo === 'testo' || question.tipo === 'data')
  return { options: [], text: prefilled ? question.proposto?.valore ?? '' : '' }
}

export function cardAnswer(question: CardQuestion, draft: CardDraft): CardAnswer | null {
  if (draft.options.includes(EMPTY)) return { id_domanda: question.id, id_opzione: EMPTY }
  if (question.tipo === 'testo' || question.tipo === 'data') {
    const value = draft.text.trim()
    return value ? { id_domanda: question.id, valore: value } : null
  }
  if (!draft.options.length) return null
  return question.tipo === 'scelta_multipla' ? { id_domanda: question.id, id_opzioni: draft.options }
    : { id_domanda: question.id, id_opzione: draft.options[0] }
}

// The questions keep the order of the backend; each topic is a heading, shown once.
export function byTopic(questions: CardQuestion[]) {
  const groups = new Map<string, CardQuestion[]>()
  for (const question of questions) {
    groups.set(question.argomento, [...groups.get(question.argomento) ?? [], question])
  }
  return [...groups]
}
