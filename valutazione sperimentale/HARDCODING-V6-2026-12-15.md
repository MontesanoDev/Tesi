# Ricerca di hardcoding sul motore v6 (15 dicembre 2026)

Ripete sul branch `v6`, prima del tag, la ricerca del `HARDCODING-V5-2026-12-14.md`. Lo script
e il metodo sono gli stessi (`~/.cache/tesi-v5/scratch/hardcoding.py`, sola lettura di moduli,
richieste e fonti MAPI). Il perimetro sono i 95 file `.py` di `backend/app`, uno in più della v5:
`compilation_person_cards.py`.

## Esito

**(a) Nomi e identificativi dei casi**
- In una stringa eseguibile non c'è nessun nome di caso, ID di candidato o sha256.
- Ci sono 33 menzioni in docstring (16) e commenti (17), come nella v5.

**(b) Dati e formato MAPI nelle stringhe eseguibili.** Rispetto alla v5 c'è una voce nuova.

| File:riga | Frammento | Giudizio |
|---|---|---|
| `compilation_person_cards.py:293` | «anagrafica», «anagrafiche» in `_NOT_NAME`, un elenco di parole da titolo di sezione che non sono mai un nome di persona | GENERICA: parola comune dei titoli. L'elenco contiene altre 40 parole dello stesso tipo e non riconosce un'etichetta delle fonti |

Le altre 8 voci sono quelle della v5, con lo stesso giudizio: «anagrafica» nella prosa dei
prompt e le istruzioni sui dati simulati.

**(c) Sequenze di 5 parole.** Rispetto alla v5 c'è una voce nuova.

| File:riga | Sequenza | Riscontro | Giudizio |
|---|---|---|---|
| `compilation_person_cards.py:47` | «data e luogo di nascita» | Catanzaro | GENERICA: etichetta comune dell'attributo di nascita |

**(c) Regex con riscontro limitato.** Le regex esaminate sono 70, 12 più della v5.

| File:riga | Regola | Riscontro | Giudizio |
|---|---|---|---|
| `compilation_conversation.py:1007` | verbi dichiarativi (dichiara, attesta, impegna, acconsente…) | 6 moduli | GENERICA |
| `compilation_person_cards.py:67, 303` | lessico dell'impresa e forme societarie | 6 moduli | GENERICA |
| `compilation_person_cards.py:71` | valori mancanti («non disponibile», «non indicato»…) | 6 moduli | GENERICA |
| `compilation_person_cards.py:75` | formato del codice fiscale | fonti | GENERICA: formato di legge |
| `compilation_person_cards.py:118` (`_NON_EQUIVALENCE`) | una frase che nega un'equivalenza o un'implicazione («non equivale», «non comporta», «non implica»…) limita un'inferenza e non nega il ruolo | solo fonti MAPI | DUBBIA, **da verificare in validazione** (seconda azienda e modulo sintetico): nata da una frase delle fonti MAPI. È però descritta come classe di verbi. Generalizza la riscrittura «non equivale a» che l'ADR-21 aveva tolto; la negazione diretta del ruolo resta un veto |
| `compilation_person_cards.py:523` | verbi che attribuiscono un ruolo in prosa (è, ricopre, riveste, in qualità di…) | 5 moduli | GENERICA |
| `compilation_person_cards.py:707` | preposizioni che chiudono il nome di un ruolo | 6 moduli | GENERICA |
| `compilation_reply_guard.py:257, 259` | assenso («sì», «confermo»…) e riserve («ma», «tranne», «solo»…) | 1–6 moduli | GENERICA: lessico della conversazione |
| `compilation_user_decisions.py:219` | verbi che designano (indico, designo, nomino, incarico…) | 6 moduli | GENERICA |
| `compilation_user_decisions.py:281` | parole di una dichiarazione (dichiarazione, casella, attestazione, veridicità) | 5 moduli | GENERICA |

Il vocabolario dei ruoli (`compilation_person_cards.ROLES`) è di dominio: legale
rappresentante, amministratore, direttore tecnico, responsabile della progettazione, socio,
procuratore e simili, cioè le cariche del D.Lgs. 36/2023 e del diritto societario. Non è preso
dai moduli. I test usano soltanto moduli e fonti sintetici in formati diversi da MAPI: prosa,
tabella a barre, schede «Scheda: Nome».

**Voci DUBBIE già note (invariate dalla v5):**
- «integrazione delle prestazioni» in `compilation_user_decisions.decision_questions`;
- `_capacity_region` e `_capacity_heading` («in qualità di»);
- `compilation_value_completeness`, `compilation_form_clauses` e `compilation_role_records`
  (righe «non disponibile»);
- la riga 78 di `compilation_signatory_form`.

La v6 usa ancora `_capacity_region` per dimostrare un'opzione dalla struttura del modulo
(ADR-25).

## Conclusione

- Nessuna voce SPECIFICA nuova.
- Una sola voce DUBBIA nuova, `_NON_EQUIVALENCE`. È descritta in modo generico, ma ha
  riscontro solo nelle fonti MAPI: **da verificare in validazione**, sulla seconda azienda e
  sul modulo sintetico.
- Tutte le regole nuove della v6 (ADR-22…27) si possono descrivere senza citare il testo dei
  sei moduli, delle richieste o del formato delle fonti MAPI.
