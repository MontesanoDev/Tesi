# Ricerca di hardcoding sul motore v5-generico (14 dicembre 2026)

Ripete la Parte 2 del `RECAP-2026-12-14.md` sul codice del branch `v5-generico`, prima del tag.
Script: `~/.cache/tesi-v5/scratch/hardcoding.py`. È fuori dal repository e legge in sola lettura i
sei `modulo.docx`, le sei richieste iniziali e le fonti MAPI.

## Metodo

- **Perimetro:** i 94 file `.py` di `backend/app`.
- **Classificazione AST:** stringhe eseguibili, docstring e commenti.
- **(a) Nomi e identificativi dei casi:**
  - nomi dei sei casi;
  - ID dei candidati (`p12.s0`, `t0.r1.c1`, …);
  - sha256 dei sei moduli.
- **(b) Dati e formato MAPI:**
  - cercati come parola: Mapi, Montemurro, Romano, Ferri, Amendola, Amedeo, Leonardo, Bari,
    01234560981, BA-654321, 8421, 7294, 5267, pec.demo, 15/10/2026, IT01234567890;
  - cercati come sottostringa, anche dentro parole unite: «dimostrativ», «simulat»,
    «anagrafica».

  Rispetto al RECAP la ricerca dei qualificativi è più ampia: una prima passata a parola intera
  non vedeva `codicefiscaledimostrativo`.
- **(c) Frasi dei moduli:**
  - sequenze di 5 parole in comune fra le stringhe eseguibili e i sei moduli o le sei
    richieste;
  - regex letterali di almeno 3 parole passate a `re.*`, provate su moduli, richieste e fonti.
    Ho guardato quelle con riscontro in 1–2 moduli, in una richiesta, o solo nelle fonti.
- **Limiti (gli stessi del RECAP):**
  - le regex costruite a pezzi non letterali e le regole in prosa nei prompt non si trovano
    cercando stringhe;
  - il giudizio finale è manuale.

## Esito

**(a)**
- Nessun nome di caso, ID di candidato o sha256 in una stringa eseguibile.
- 33 menzioni in docstring (16) e commenti (17), contro le 35 del RECAP. Documentano l'origine
  delle regole e non cambiano il comportamento.

**(b) Stringhe eseguibili**

| File:riga | Frammento | Giudizio |
|---|---|---|
| `compilation_global.py:384, 565`, `intents.py:398, 926`, `document_compilation.py:292`, `compilation_session_resolution.py:532` | «anagrafica» nella prosa dei prompt e nelle query («anagrafica aziendale») | GENERICA: parola comune, non il titolo delle fonti |
| `generation.py:255`, `compilation_session_resolution.py:623` | «Dati simulati possono essere riportati come demo», «I dati dichiarati simulati restano tali» | DUBBIA: istruzione generica sui dati dimostrativi, nata dalle fonti MAPI che dichiarano i dati simulati; non riconosce etichette |

Docstring e commenti contengono Romano, Ferri, Montemurro, Leonardo, Bari e «dimostrativ».
Nessuno è in codice eseguibile.

Rimosse in questa ricerca (vedi ADR-21 nella STORIA), con i test aggiornati a dati neutri:
- qualificativi «dimostrativo» e «simulato» in `compilation_role_records.record_identity`;
- colonna `codicefiscaledimostrativo` in `_COLUMNS`;
- «simulat[oa]» in `requirement_checks._registration_value`;
- titolo «— anagrafica (sintetica)» in `compilation_source_reuse._profiles`, generalizzato;
- esempio «Mario, non Leonardo» nel prompt del router (`intents.py`);
- partita IVA e sede MAPI in `seed.py`.

**(c) Sequenze di 5 parole:** due sole, entrambe «da compilare in caso di» (solo Catanzaro):
- `compilation_form_option_scope.py:19`;
- `compilation_table_scope.py:37`.

Restano GENERICHE come nel RECAP: è un'istruzione comune dei moduli. La versione specifica
(«dati identificativi da compilare in caso di», `compilation_conditions.owner`) è stata
rimossa.

**(c) Regex con riscontro limitato:** 58 regex esaminate, nessuna nuova SPECIFICA.

| File:riga | Riscontro | Giudizio |
|---|---|---|
| `compilation_form_conditions.py:48` | «da compilare in caso di …», Catanzaro | GENERICA (come sopra) |
| `compilation_global_dialogue.py:362` (`short_form_text`) | «avente la seguente (denominazione)»/«denominato», Minervino | DUBBIA, solo estetica. La frase di 11 parole è stata rimossa |
| `compilation_user_decisions.py:175, 184` | «integrazione delle prestazioni», Minervino | DUBBIA (invariata dal RECAP) |
| `compilation_value_completeness.py:60, 280` | «cellulare e telefono», «numero … data», Catanzaro | DUBBIA (invariata) |
| `compilation_form_clauses.py:31` | «eliminare/cancellare … non pertinenti», Trapani | DUBBIA (invariata) |
| `compilation_role_records.py:334` | righe «- etichetta: non disponibile/documentato», solo fonti MAPI | DUBBIA (invariata) |
| `compilation_signatory_form.py:55, 58, 76, 78` | etichette di nascita, codice fiscale, «in qualità di (carica sociale: …)», Catanzaro e Minervino | GENERICHE le prime tre; DUBBIA la 78 (invariata) |
| `compilation_conditions.py:22`, `compilation_form_conditions.py:83`, `compilation_form_applicability.py:16–18`, `compilation_identifiers.py:33`, `compilation_subject_check.py:48–52`, `document_compilation.py:185`, `requirement_checks.py:272` | connettivi e lessico comuni («nel caso di», «diverso da», «n.», «sede legale», «non indicato») | GENERICHE |
| `compilation_place_date.py:21`, `compilation_attribution.py:27–37` (nuove, ADR-18 e ADR-19) | riscontro in tutti e sei i moduli | GENERICHE: lessico di luogo e data, del soggetto e delle proprietà |

`_capacity_region` e `_capacity_heading` («in qualità di») restano DUBBIE come nel RECAP.
Non compaiono nella tabella perché la locuzione ha meno di 3 parole di almeno 3 lettere.

## Conclusione

- Tutte le voci SPECIFICHE del RECAP sono state rimosse o generalizzate.
- La nuova ricerca ha trovato 6 residui dello stesso tipo, tutti legati al formato delle fonti
  MAPI e ai dati demo, e li ho tolti.
- Restano soltanto voci DUBBIE, già elencate nel RECAP, e istruzioni generiche sui dati
  simulati.

Effetto atteso sul benchmark, da misurare in Fase 5:
- le fonti MAPI scrivono il codice fiscale personale con un'etichetta che il motore non
  riconosce più, quindi i dati personali del firmatario non vengono ripresi dalle fonti;
- il nome arriva solo dalla risposta dell'utente o dal registro.
