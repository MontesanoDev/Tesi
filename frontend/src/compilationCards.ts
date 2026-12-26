import type { CardAnswer, CardGivenAnswer, CardQuestion } from './types'

export const EMPTY = 'lascia_vuoto'
export const OTHER = 'altra_persona'
export const BLANK = '____'

// What the USER has put in a question so far; nothing here is an answer until it is confirmed.
// `fields` holds only what was changed or added in the box of the signer.
export interface CardDraft { options: string[]; text: string; fields?: Record<string, string> }

export function initialDraft(question: CardQuestion): CardDraft {
  // Only a text or a date is prefilled: never a person, a choice or a declaration.
  const prefilled = !question.dichiarazione && (question.tipo === 'testo' || question.tipo === 'data')
  return { options: [], text: prefilled ? question.proposto?.valore ?? '' : '' }
}

// Changing an answer starts from what was typed or chosen, except for choices and declarations.
export function draftOfAnswer({ domanda, risposta, scelta }: CardGivenAnswer): CardDraft | null {
  if (domanda?.tipo === 'persona' && scelta) return {
    options: [scelta.id_opzione ?? OTHER], text: scelta.valore ?? '', fields: scelta.campi ?? {} }
  const typed = domanda?.tipo === 'testo' || domanda?.tipo === 'data'
  return typed && risposta !== 'Lasciato vuoto' ? { options: [], text: risposta } : null
}

export function cardAnswer(question: CardQuestion, draft: CardDraft): CardAnswer | null {
  if (draft.options.includes(EMPTY)) return { id_domanda: question.id, id_opzione: EMPTY }
  if (question.tipo === 'testo' || question.tipo === 'data') {
    const value = draft.text.trim()
    return value ? { id_domanda: question.id, valore: value } : null
  }
  if (!draft.options.length) return null
  if (question.tipo === 'persona') {
    const fields = draft.fields && Object.keys(draft.fields).length ? { campi: draft.fields } : {}
    const name = draft.text.trim()
    return draft.options[0] === OTHER && name ? { id_domanda: question.id, valore: name, ...fields }
      : { id_domanda: question.id, id_opzione: draft.options[0], ...fields }
  }
  return question.tipo === 'scelta_multipla' ? { id_domanda: question.id, id_opzioni: draft.options }
    : { id_domanda: question.id, id_opzione: draft.options[0] }
}

// The clause in pieces: text and blanks, with the blanks of the question marked.
export function clauseParts(question: Pick<CardQuestion, 'clausola' | 'spazi'>) {
  const texts = question.clausola.trim().split(BLANK)
  return texts.flatMap((text, index) => [
    ...(text ? [{ text, blank: false, asked: false }] : []),
    ...(index < texts.length - 1 ? [{ text: BLANK, blank: true, asked: question.spazi.includes(index) }] : [])])
}

// The questions keep the order of the backend; each topic is a heading, shown once.
export function byTopic(questions: CardQuestion[]) {
  const groups = new Map<string, CardQuestion[]>()
  for (const question of questions) {
    groups.set(question.argomento, [...groups.get(question.argomento) ?? [], question])
  }
  return [...groups]
}
