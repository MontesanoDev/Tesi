import { expect, test } from '@playwright/test'
import { cardsSession, cardsState, QUESTIONS } from '../src/test/cards'
import type { CardAnswer, CardGivenAnswer, CardQuestion, CompilationSession, ConversationTurnData } from '../src/types'

// Browser integration only: isolated, simulated API; the real provider is checked separately.
test('schede: più risposte in un invio, errore, modifica, bozza e chat libera', async ({ page }, testInfo) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  const base = '/api/projects/alpha'
  const form = { id: 42, name: 'modulo.docx', kind: 'form', metadata: 'Word', status: 'Caricato' }
  const reference = { form_id: 42, name: form.name }
  const turns: ConversationTurnData[] = []
  const submissions: CardAnswer[][] = []
  let drafts = 0
  let state: CompilationSession | null = null
  const extra: CardQuestion = { ...QUESTIONS[1], id: 'field:p10', argomento: 'altri', etichetta: 'Numero di iscrizione',
    clausola: 'Iscrizione al n. ____', spazi: [0], campi: [], proposto: null, tipo: 'scelta_singola', opzioni: [
      { id: 'valore_1', etichetta: 'BA-654321', fonte: { nome: 'visura.txt', citazione: 'REA: BA-654321' } },
      { id: 'valore_2', etichetta: '01234560981', fonte: { nome: 'visura.txt', citazione: 'P. IVA' } }] }

  const label = (question: CardQuestion, answer: CardAnswer) => answer.id_opzione === 'lascia_vuoto' ? 'Lasciato vuoto'
    : answer.valore ?? question.opzioni.filter((option) => (answer.id_opzioni ?? [answer.id_opzione]).includes(option.id))
      .map((option) => option.etichetta).join('; ')

  await page.route('**/api/**', async (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    const body = request.postData() ? request.postDataJSON() : null
    if (path === '/api/settings/ai') return route.fulfill({ json: { profiles: [], default_profile_id: null } })
    if (path.endsWith('/ai-model')) return route.fulfill({ json: { profile_id: null, effective_profile: null } })
    if (path === base) return route.fulfill({ json: { id: 'alpha', title: 'Iscrizione elenco', description: 'Prova isolata',
      status: 'Bozza', status_tone: 'info', updated_label: '', source_count: 0, model_count: 1, instructions: '',
      call_fact_count: 0, missing_fact_count: 0, knowledge_sources: [], conversations: [], files: [form] } })
    if (path === `${base}/answer`) {
      const start = !state
      if (start) state = cardsSession()
      else {
        // A free message answers the last question, as the ordinary chat does.
        const card = state!.global_compilation!.schede!
        card.risposte.push({ id: extra.id, etichetta: extra.etichetta, clausola: extra.clausola, argomento: 'altri',
          risposta: 'BA-654321', origine: 'chat', domanda: extra })
        card.domande = []
        state!.version++
        state!.global_compilation!.dialogue!.message = 'Risposte registrate. Non ho altre domande: puoi scaricare la bozza.'
      }
      const turn: ConversationTurnData = { id: turns.length + 1, question: body.question,
        answer: start ? 'Analizzo il modulo.' : state!.global_compilation!.dialogue!.message!,
        compilation: { session_id: 'session-1', action: start ? 'start' : 'updated' }, generation_status: 'direct',
        citations: [], evidence: [], missing_information: [], notice: null, model: 'simulato', total_tokens: 1,
        form_reference: reference }
      turns.push(turn)
      return route.fulfill({ json: { ...turn, turn_id: turn.id, conversation_id: 'chat-1' } })
    }
    if (path === `${base}/conversations/chat-1`) return route.fulfill({ json: { id: 'chat-1', project_id: 'alpha',
      title: 'Compilazione', metadata: '', target: 'chat', form_reference: reference, turns } })
    if (path === `${base}/compilation-sessions`) return route.fulfill({ json: state ? [state] : [] })
    if (path.endsWith('/session-1/risposte')) {
      const answers = body.risposte as CardAnswer[]
      expect(body.version).toBe(state!.version)
      submissions.push(answers)
      const wrong = answers.find((answer) => answer.id_domanda === 'field:p3' && answer.campi?.p5 === 'ieri')
      if (wrong) return route.fulfill({ status: 422, json: { detail: { message: 'Alcune risposte vanno corrette. Nulla è stato salvato.',
        risposte: [{ id_domanda: 'field:p3', errore: 'Data di nascita: scrivi giorno/mese/anno' }] } } })
      const card = state!.global_compilation!.schede!
      const known = [...card.domande, ...card.risposte.map((answer) => answer.domanda!)]
      const given: CardGivenAnswer[] = answers.map((answer) => {
        const question = known.find((item) => item.id === answer.id_domanda)!
        return { id: question.id, etichetta: question.etichetta, clausola: question.clausola, argomento: question.argomento,
          risposta: label(question, answer), origine: 'scheda', domanda: question,
          scelta: question.tipo === 'persona' ? answer : null }
      })
      const sent = new Set(answers.map((answer) => answer.id_domanda))
      const first = submissions.length === 2
      state = cardsSession(cardsState({ altre: 0,
        domande: [...card.domande.filter((question) => !sent.has(question.id)), ...(first ? [extra] : [])],
        risposte: [...card.risposte.filter((answer) => !sent.has(answer.id)), ...given],
        nuovi: first ? [{ id: 'p1', etichetta: 'Denominazione', valore: 'Aurora S.r.l.', fonte: { nome: 'visura.txt', citazione: '' } }] : [],
        avanzamento: { compilati: 14, da_decidere: 1, a_mano: 0, lasciati_vuoti: 1, senza_dato: 4, non_chiesti: 0, totale: 20 } }), {
        version: state!.version + 1, last_generation: state!.last_generation && { ...state!.last_generation, changes_since_export: true } })
      state.global_compilation!.dialogue!.message = 'Risposte registrate. Rispondi nella scheda, oppure scrivimi qui.'
      return route.fulfill({ json: state })
    }
    if (path.endsWith('/session-1/bozza')) {
      drafts++
      state = { ...state!, status: 'GENERATED', version: state!.version + 1, last_generation: { id: `run-${drafts}`,
        project_id: 'alpha', template_name: form.name, created_at: '', status: 'needs_review', session_version: state!.version,
        changes_since_export: false, downloads: { docx: '/d', report: '/r', template: '/t' } } }
      return route.fulfill({ json: state })
    }
    if (path.endsWith('/session-1')) return route.fulfill({ json: state })
    if (path.endsWith('/download/docx')) return route.fulfill({ body: 'simulated-docx-bytes',
      contentType: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' })
    if (/resolve|global-draft|finalize/.test(path)) throw new Error(`Chiamata non prevista: ${path}`)
    return route.fulfill({ json: [] })
  })

  await page.goto('/projects/alpha')
  const composer = page.getByRole('textbox', { name: 'Messaggio per l’assistente' })
  await composer.fill('me lo compili?')
  await page.getByRole('button', { name: 'Invia', exact: true }).click()
  const card = page.getByRole('form', { name: 'Domande per completare il modulo' })
  await expect(card.locator('fieldset')).toHaveCount(5)
  await expect(card.getByRole('status')).toContainText('3 compilati')

  // Nothing is chosen for the user, not even who signs; the declaration is whole; today is a proposal.
  for (const option of await card.getByRole('radio').all()) await expect(option).not.toBeChecked()
  const declaration = card.getByRole('group', { name: 'Autorizzi questa dichiarazione?' })
  await expect(declaration.getByText(QUESTIONS[2].clausola)).toBeVisible()
  const signer = card.getByRole('group', { name: 'Chi firma la domanda?' })
  await expect(signer.locator('mark')).toHaveCount(1)
  await expect(signer.getByRole('radio', { name: /Ada Neri/ })).toHaveAccessibleName(/amministratore unico.*visura\.txt/)
  await expect(card.getByText('Proposta: oggi')).toBeVisible()
  await expect(card.getByRole('button', { name: /tutt/i })).toHaveCount(0)
  await page.screenshot({ path: testInfo.outputPath('scheda.png') })

  // The whole card with the keyboard only.
  const branch = card.getByRole('group', { name: 'Questa parte del modulo vale nel vostro caso?' })
  await branch.getByRole('radio', { name: 'Sì' }).focus()
  await page.keyboard.press('Space')
  await expect(branch.getByRole('radio', { name: 'Sì' })).toBeChecked()
  await page.keyboard.press('Tab')
  await expect(signer.getByRole('radio').first()).toBeFocused()
  await page.keyboard.press('Space')
  const born = signer.getByRole('textbox', { name: /Data di nascita/ })
  await expect(signer.getByRole('textbox', { name: /Luogo di nascita/ })).toHaveValue('Bari')
  await page.keyboard.press('Tab')
  await page.keyboard.press('Tab')
  await expect(born).toBeFocused()
  await born.fill('ieri')
  await page.screenshot({ path: testInfo.outputPath('scheda-persona.png') })
  await page.keyboard.press('Tab')
  await expect(declaration.getByRole('radio').first()).toBeFocused()
  await page.keyboard.press('ArrowRight')
  await expect(declaration.getByRole('radio', { name: 'No' })).toBeChecked()
  await card.getByRole('checkbox', { name: 'Impianti' }).focus()
  await page.keyboard.press('Space')
  await card.getByRole('textbox', { name: 'Con quale data firmi?' }).fill('16/10/2026')
  await card.getByRole('button', { name: 'Conferma risposte' }).focus()
  await page.keyboard.press('Enter')

  // Refused: the reason is beside its question and nothing typed is lost.
  await expect(signer.getByRole('alert').first()).toHaveText('Data di nascita: scrivi giorno/mese/anno')
  await expect(declaration.getByRole('radio', { name: 'No' })).toBeChecked()
  await born.fill('01/01/1980')
  await card.getByRole('button', { name: 'Conferma risposte' }).click()
  await expect(card.getByRole('status')).toContainText('14 compilati')
  expect(submissions[1]).toEqual([{ id_domanda: 'condition:c1', id_opzione: 'si' }, { id_domanda: 'field:p3', id_opzione: 'persona_ada_neri',
    campi: { p5: '01/01/1980' } },
    { id_domanda: 'authorization:a1', id_opzione: 'no' }, { id_domanda: 'choice:g1', id_opzioni: ['g1.b'] },
    { id_domanda: 'field:p9', valore: '16/10/2026' }])
  expect(turns).toHaveLength(1)

  // Only the new question is left; what was answered is in the summary and can be changed.
  await expect(card.locator('fieldset')).toHaveCount(1)
  await expect(card.getByRole('group', { name: 'Numero di iscrizione' })).toContainText('visura.txt')
  await card.getByText('Risposte date (5)').click()
  await page.screenshot({ path: testInfo.outputPath('scheda-riepilogo.png') })
  await card.getByRole('button', { name: 'Modifica: Chi firma la domanda?' }).click()
  await expect(signer.getByRole('radio', { name: /Ada Neri/ })).toBeChecked()
  await signer.getByRole('radio', { name: 'Altra persona' }).check()
  await signer.getByRole('textbox', { name: 'Nome e cognome' }).fill('Ugo Bianchi')
  await card.getByRole('button', { name: 'Conferma risposte' }).click()
  await expect(card.getByRole('listitem').filter({ hasText: 'Ugo Bianchi' })).toBeVisible()
  expect(submissions[2]).toEqual([{ id_domanda: 'field:p3', valore: 'Ugo Bianchi' }])

  // The draft is there with a question still open; without changes it is not prepared again.
  for (const times of [1, 1]) {
    const [download] = await Promise.all([page.waitForEvent('download'), card.getByRole('button', { name: 'Scarica bozza' }).click()])
    expect(download.suggestedFilename()).toBe('modulo.compilato.docx')
    expect(drafts).toBe(times)
  }
  await expect(card.getByRole('group', { name: 'Numero di iscrizione' })).toBeVisible()

  // The free chat keeps working beside the card, and everything survives a reload.
  await composer.fill('Il numero è BA-654321')
  await page.getByRole('button', { name: 'Invia', exact: true }).click()
  await expect(card.getByRole('heading', { name: 'Nessuna domanda aperta' })).toBeVisible()
  await expect(page.getByText('Non ho altre domande: puoi scaricare la bozza.')).toBeVisible()
  await page.reload()
  await expect(card.getByText('Risposte date (6)')).toBeVisible()
  await expect(card.getByRole('button', { name: 'Scarica bozza' })).toBeEnabled()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
})
