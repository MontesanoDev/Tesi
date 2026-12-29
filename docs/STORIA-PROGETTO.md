# Storia e scelte progettuali di Mapi RAG

Base per i capitoli di architettura e metodologia della tesi. Ricostruito il 14 dicembre 2026 da:

- `git log` (435 commit dal 27 luglio al 9 dicembre 2026) e dai tag;
- dalla documentazione del repository: `README.md`, `STATUS.md`, `relazioni.md`, `docs/`, e i
  documenti di architettura rimossi dal working tree ma presenti in Git (`ARCHITETTURA.md`,
  `ARCHITETUTTURA_PROPOSTA.md`, `docs/strategia-bottom-up-compilazione.md`);
- da commenti, test e struttura del codice.

Dove una data, una motivazione o un'alternativa non si può ricostruire, il testo dice **non
documentato**.

**Nota per chi scrive i gold.** Il documento descrive che cosa fa ogni componente e perché. Non
riporta i prompt del motore, le euristiche di compilazione, le stringhe usate come regole né
esempi tratti dai moduli del benchmark o dai dati aziendali fittizi.

---

## 1. Obiettivo del sistema

Chi partecipa a una gara pubblica compila moduli Word dati dall'ente (domande di partecipazione,
dichiarazioni, elenchi) con dati già presenti in altri documenti: visure, schede aziendali,
bandi. Il lavoro è ripetitivo e un errore può costare l'esclusione dalla gara. Anche un valore
vero scritto nel posto sbagliato, o attribuito al soggetto sbagliato, è un errore.

Mapi RAG è un prototipo di ricerca con due funzioni:

1. **Chat RAG.** Risponde a domande su bando, moduli e fonti aziendali, citando i frammenti usati
   e distinguendo ciò che è verificato da ciò che manca.
2. **Compilazione assistita.** Produce una **bozza** del modulo Word in cui ogni valore viene da
   una fonte verificata o da una risposta esplicita dell'utente. La provenienza resta tracciata.
   I dati mancanti diventano domande nella chat. Il risultato è sempre una bozza da rivedere.

Il principio che regge tutto il progetto è che **il modulo, le fonti e l'utente hanno autorità
diverse**:

- il modulo (FORM) dice che cosa viene chiesto, ma non prova nessun dato;
- le fonti (SOURCE) documentano i fatti, ma non scelgono un'opzione né firmano una
  dichiarazione;
- l'utente (USER) prende le decisioni della pratica, ma la sua parola non è una prova
  documentale.

La tesi misura la qualità delle bozze rispetto a un riferimento atteso (gold) con metriche
standard (sezione 6).

---

## 2. Architettura a componenti

| Componente | Tecnologia | Responsabilità |
|---|---|---|
| Frontend | React 19, TypeScript, Vite, React Router; test con Vitest e Playwright | Progetti, conoscenza aziendale, impostazioni, chat con selezione dei documenti tramite `@`, stato della compilazione, download della bozza |
| Backend | Python 3.14, FastAPI, Pydantic, SQLite (con FTS5), python-docx e lxml, pypdf | API, persistenza, ingestione, ricerca, chat, motore di compilazione, scrittura DOCX |
| Conoscenza | SQLite e file su disco (`backend/data/`, fuori da Git) | Fonti di progetto e due basi di conoscenza globali: aziendale e generale |
| Ricerca | FTS5 (predefinita) oppure Qdrant con embedding, tramite i retriever di LangChain | Recupero dei frammenti per la chat |
| Modelli | Adattatore multi-fornitore; DeepSeek nelle prove reali | Pianificazione della chat, risposte, analisi del modulo, dialogo, verifiche semantiche |
| Laboratorio di valutazione | `valutazione sperimentale/` (istanza separata, dati isolati) | Esecuzione delle run, valutazione, storico |

### 2.1 Basi di conoscenza

- **Fonti di progetto:** documenti caricati in un progetto (bando, disciplinare, avvisi). Servono
  solo a quel progetto.
- **KB aziendale** (globale, categoria `company`): visure, schede, dati societari condivisi da
  tutti i progetti.
- **KB generale** (globale, categoria `general`): conoscenza tecnica e normativa. Da sola non
  basta a verificare un fatto personale o aziendale.
- **Moduli:** caricati a parte, con ruolo `form` (dal 3 ottobre). Si possono consultare in chat,
  ma non entrano mai come prove fattuali.
- **Bozze generate:** non vengono indicizzate come fonti. Altrimenti una proposta del sistema
  diventerebbe la prova di se stessa.

Le fonti accettano PDF, TXT e Markdown, fino a 20 MB per file. Il testo viene diviso in frammenti
di circa 1.200 caratteri, sovrapposti di 200. Ogni frammento conserva progetto, ambito (`scope`) e
categoria.

### 2.2 Chat RAG

1. A ogni turno il modello produce un piano strutturato (`TurnPlan`): risposta diretta, ricerca,
   avvio o ripresa di una compilazione, risposta a un chiarimento, pausa, export.
2. La ricerca ha tre bersagli. `form` cerca nei moduli. `source` cerca nelle fonti fattuali.
   `mixed` ricava prima i requisiti dal modulo, poi cerca i valori nelle fonti, tenendo separati
   i due contesti fino alla risposta.
3. Il recupero usa FTS5, che funziona subito, oppure Qdrant con un modello di embedding
   (BGE-M3 su Ollama di default dal 1° ottobre). Qdrant può girare locale o remoto. Entrambi
   passano dall'interfaccia comune dei retriever LangChain. Dal 29 dicembre (branch
   `valutazione-rag`) c'è anche la ricerca ibrida: unisce le due classifiche con la Reciprocal Rank
   Fusion (k = 60, senza pesi) e si sceglie con `MAPI_RICERCA=bm25|denso|ibrido`; senza la variabile
   vale l'impostazione dell'app, come prima. I risultati di più query vengono
   fusi e ampliati con i frammenti vicini, filtrati per progetto, ruolo e ambito, e riletti dalla
   fonte corrente.
4. La risposta deve citare le evidenze. Il backend controlla gli identificativi delle citazioni e
   il ruolo dei documenti citati.

```mermaid
flowchart TD
    M[Messaggio dell'utente, con eventuale @documento] --> P[Piano del turno, LLM]
    P -->|risposta diretta| R0[Risposta senza ricerca]
    P -->|ricerca| T{Bersaglio}
    T -->|form| QF[Query sui moduli]
    T -->|source| QS[Query sulle fonti di progetto e sulle KB]
    T -->|mixed| QM[Requisiti dal modulo, poi query sulle fonti]
    QF --> RET[Retriever LangChain: FTS5 oppure Qdrant con BGE-M3]
    QS --> RET
    QM --> RET
    RET --> F[Fusione dei risultati, frammenti vicini, filtro per progetto, ruolo e ambito]
    F --> G[Generazione con citazioni, LLM]
    G --> V[Controllo backend di citazioni e ruoli]
    V --> A[Risposta con evidenze; il mancante è dichiarato]
    P -->|compila @modulo.docx| C[Sessione di compilazione, sezione 2.3]
```

### 2.3 Pipeline di compilazione

La compilazione **non usa il RAG per trovare i valori** (ADR-04). Il percorso è questo:

1. **Originale e catalogo.** Il DOCX resta immutabile, con il suo hash. Un parser strutturale ne
   ricava un catalogo JSON: blocchi, paragrafi e tabelle in ordine, e le **posizioni
   compilabili** (candidati), ognuna con un ID stabile e il contesto in cui compare (ADR-03).
2. **Corpus delle fonti.** Le fonti autorizzate (progetto e KB) vengono caricate intere, entro un
   budget. Se lo superano, la sessione fallisce dichiarando il motivo: nessun troncamento
   silenzioso.
3. **Analisi.** Il modello riceve catalogo e fonti e propone fatti, legami fra soggetti e ruoli,
   condizioni di applicabilità, gruppi di scelta e valori, tutti con citazioni letterali. Dal 24
   ottobre l'analisi è divisa in sezioni, e ogni sezione vede comunque il modulo intero (ADR-05).
4. **Verifica.** Il backend accetta una proposta solo se le citazioni corrispondono alle fonti
   rilette dall'archivio e se soggetto, ruolo e condizioni sono coerenti. Le scelte e le
   dichiarazioni richiedono un'autorizzazione dell'utente. Il resto resta in attesa, sospeso o
   respinto, con un motivo (ADR-02).
5. **Dialogo.** Un «narratore» riassume lo stato e pone le domande ammesse. Le risposte
   dell'utente passano da una «guardia» che controlla che rispondano davvero a quella domanda.
   Le decisioni già contenute nella richiesta iniziale vengono registrate come ricevute dopo una
   verifica (ADR-06).
6. **Export.** Su richiesta esplicita il backend rilegge le fonti, rivalida lo stato finale e
   scrive i valori ammessi in una **nuova copia** dell'originale. Produce anche un report con
   l'esito di ogni destinazione (ADR-07, ADR-08).

```mermaid
flowchart TD
    U[Utente: richiesta di compilazione di @modulo.docx] --> S[Sessione di compilazione: originale e hash]
    S --> PAR[Parser strutturale]
    PAR --> CAT[Catalogo JSON: blocchi, candidati, ID stabili]
    KB[Fonti autorizzate: progetto e KB] --> COR[Corpus SOURCE intero entro budget]
    CAT --> SEG[Analisi per sezioni; ogni sezione con il modulo intero]
    COR --> SEG
    SEG --> LLM[LLM propone fatti, legami, condizioni, valori con citazioni]
    LLM --> VAL[Backend verifica citazioni, soggetto, ruolo, condizioni, autorizzazioni]
    VAL --> ST[Stato persistito: accettati, in attesa, sospesi, respinti]
    ST --> NAR[Narratore: sintesi e domande]
    NAR --> CH[Chat]
    CH --> GU[Guardia: la risposta riguarda la domanda?]
    GU --> REC[Ricevute USER e nuovo stato derivato]
    REC --> ST
    CH -->|consenso esplicito all'export| FIN[Rilettura fonti e validazione finale]
    ST --> FIN
    FIN --> REN[Renderer deterministico sulla copia dell'originale]
    REN --> OUT[Bozza DOCX e report per destinazione]
```

### 2.4 Interazione con l'utente

- **Ripresa.** La sessione è persistente: si può riprendere dopo una pausa o un errore. Un lease
  impedisce modifiche concorrenti; dopo un crash scade in 25–34 minuti.
- **Senza checklist.** L'utente risponde in linguaggio naturale nella chat. Il 12 ottobre la
  revisione con checklist è stata sostituita dalla conversazione.
- **Ambito delle risposte.** Una risposta vale solo per la domanda attiva. Un dato dato
  dall'utente resta USER e non diventa SOURCE.
- **Modifiche mirate.** Dal 3 novembre l'utente può modificare valori già proposti, sempre
  attraverso la guardia.
- **Stato visibile.** L'interfaccia mostra stati reali (analisi, verifica, preparazione del DOCX,
  attesa di chiarimenti, bozza completa o incompleta), senza percentuali.

### 2.5 Export

- **Scrittura.** Il renderer parte sempre dall'originale e scrive solo nelle posizioni del
  catalogo. Prestampato, stili, tabelle e altre parti del pacchetto restano intatti.
- **Avviso.** In testa alla bozza aggiunge una riga che la dichiara non verificata.
- **Firme.** Le firme non vengono mai scritte (ADR-09).
- **Caselle.** Si scrivono solo le forme supportate (ADR-11).
- **Report.** Accompagna ogni bozza e riporta per ogni destinazione valore, provenienza,
  citazioni ed esito.

---

## 3. Modelli e fornitori

### 3.1 Fornitori supportati

- **Generazione:** OpenAI, Anthropic, Google, DeepSeek, Mistral, xAI, Groq, OpenRouter, Ollama e
  servizi compatibili con le API OpenAI (dal 26 settembre).
- **Configurazione:** le chiavi si inseriscono nell'interfaccia e vengono salvate cifrate; il
  file `.env` non serve.
- **Modello per progetto:** ogni progetto può scegliere il proprio modello.

### 3.2 Modelli usati davvero

| Uso | Modello | Fonte |
|---|---|---|
| Prime risposte RAG (agosto) | DeepSeek | commit del 3 agosto |
| Prove locali | Gemma (`gemma4:e2b`) e Qwen3 1.7B su Ollama | `STATUS.md`: Gemma ometteva parti dello schema e le proposte venivano scartate; Qwen3 resta un profilo di riserva non valutato |
| Compilazione e valutazione da ottobre | DeepSeek `deepseek-flash` (profilo «DeepSeek v4») | `relazioni.md`, `docs/diagnosi-deepseek-universita-2026-12-09.md`, storico |
| Server DeepSeek dell'università (9 dicembre) | `deepseek-v4.1` | sulle richieste grandi è scaduto il timeout; funziona su un caso sintetico |
| Embedding | BGE-M3 su Ollama (1024 dimensioni), predefinito dal 1° ottobre; alternative OpenAI, Mistral o compatibili | `README.md`, `STATUS.md` |

### 3.3 Parametri per fase (profilo attuale)

| Fase | Ragionamento (solo DeepSeek) | Temperatura |
|---|---|---|
| Analisi del modulo (per sezioni) | acceso, sforzo basso; uscita fino a 49.152 token. Un interruttore di misura, aggiunto l'11/12, lo spegne | 0,1 |
| Narratore (sintesi e domande) | spento | 0,1 |
| Guardia delle risposte utente | spento | 0 |
| Registro delle decisioni iniziali: proponente | acceso dall'11/12, sforzo basso; prima spento | 0 |
| Pianificazione della chat, requisiti, pianificazione delle ricerche | spento | 0,1 |
| Risposta RAG, estrazione dei fatti del bando, bozze Markdown | spento | 0,1 |

Con fornitori diversi da DeepSeek il parametro di ragionamento non viene inviato. Su Google, xAI
e OpenRouter non viene inviata la temperatura. Su Ollama si usa l'API nativa, con schema JSON e
finestra di contesto configurabile.

### 3.4 Perché DeepSeek

**Non documentato.** Né i commit né i documenti spiegano la scelta iniziale del 3 agosto. Restano
solo tre fatti:

- i modelli locali provati non reggevano la compilazione;
- il server dell'università è andato in timeout sulle richieste grandi (9 dicembre);
- l'11 dicembre, nella sessione di lavoro (non in Git), è stata presa la decisione di usare per
  la valutazione l'API ufficiale `api.deepseek.com` e non un servizio compatibile.

Anche la motivazione del ragionamento acceso nell'analisi è solo indiretta. Nella serie dell'11
dicembre, con una run per caso, spegnerlo riduceva il costo ma anche la F1 media (ADR-13).

### 3.5 Costi indicativi

Le stime usano tariffe costanti scritte nel codice del laboratorio come «stima prudente» di
dicembre 2026: $0,30 per milione di token in ingresso senza cache, $0,006 con cache, $1,20 in
uscita. Le tariffe non vengono registrate nelle run e qui non sono verificate sul listino
ufficiale: i costi sono stime, non fatture.

- **Casi piccoli** (51–115 destinazioni), 28 run dell'11 dicembre: costo medio per serie e caso
  da $0,03 a $0,09, token medi da circa 140.000 a 375.000 per run.
- **Moduli grandi:** una prova esplorativa del 9 dicembre ha registrato circa 531.000 token per
  sessione.
- **Totale delle 28 run dell'11 dicembre:** circa $1,46.

---

## 4. Cronologia

Le date sono quelle dei commit e dei tag. Molto codice è stato sviluppato in branch e worktree
separati e poi recuperato in commit di «salvataggio»: la data del commit può quindi essere
successiva a quella del lavoro.

### 4.1 Fasi del progetto

| Periodo | Fase |
|---|---|
| 27 lug – 6 ago | Fetta verticale RAG: ingestione, recupero con evidenze, risposte con DeepSeek, conversazioni, fatti del bando con revisione umana, bozze Markdown, KB aziendale condivisa |
| 17 ago – 1 set | Semplificazione della conoscenza aziendale e dell'area di lavoro; tag `v0.1.0` (27 ago) |
| 19 – 26 set | Prima compilazione DOCX assistita con validatori e campi protetti (tag `v0.2.0`, 19 set); fornitori configurabili; compilazione in una sola richiesta e prova di Gemma locale (26 set) |
| 30 set – 2 ott | Qdrant, embedding Ollama e retriever LangChain; BGE-M3 predefinito; pianificazione della chat con il modello; tag `vector` (2 ott) |
| 3 – 9 ott | Moduli separati dalle fonti; rimozione della compilazione a gruppi; sessione di compilazione persistente V1 con chiarimenti; esperimenti di compilazione globale; prima potatura (tag `demo-baseline-20261009`) |
| 10 – 13 ott | Catalogo strutturale condiviso; proposta globale in una chiamata (contratti da V2 a V12); compilazione globale predefinita in chat (12 ott); revisione in conversazione; caselle Word native (V11, 13 ott) |
| 14 – 16 ott | Documentazione per i relatori; congelamento del benchmark Minervino V1 (tag `baseline-minervino-v1-20261016`); proposta di architettura |
| 17 – 22 ott | Residui V12; indagine architetturale preregistrata (20 ott); V13 e V14 provate e non adottate subito (21 ott); criteri di conclusione congelati su decisione dell'utente (21 ott); dialogo P3 e generazione per sezioni (22 ott) |
| 23 – 27 ott | Sprint e salvataggio del working tree (23 ott); compilazione per sezioni predefinita (24 ott); protezione dei rami del modulo (25 ott); caselle testuali (26–27 ott). Molti candidati provati e poi annullati con revert |
| 28 – 31 ott | Audit del narratore, test manuali, campagna E2E con DeepSeek reale (30 ott); stabilizzazione strutturale (recuperi mirati, clausole, sospensioni, omissioni); promozione R2 dell'app (31 ott) |
| 3 – 5 nov | Conversazione incrementale con modifiche controllate (3 nov); verifica del soggetto (4 nov); profilo `sezioni-2026-11-05` |
| 8 – 11 nov | Branch di salvataggio; promozione R3 e R3.1 (11 nov) |
| 9 – 14 dic | Visualizzatore dello storico (9 dic); prove con il server dell'università; benchmark gold a sei casi, laboratorio via API, 28 run, errata V1.1 delle equivalenze, analisi e piano (11–14 dic) |
| 14 dic | Congelamento del motore misurato (tag `v4-misurato`); decisioni ADR-17…ADR-21 e branch `v5-generico` (tag `rilascio/v5-generico`) |
| 15 dic | Branch `v6` (tag `rilascio/v6`): schede persona, ruoli alla data, copertura del dialogo, designazioni scritte, narratore compatto (ADR-22…ADR-27); Fase 5 in pausa |
| 16 dic | Run di sviluppo v4/v6 (60 run); v6.1 (tag `rilascio/v6.1`): una decisione della richiesta iniziale non si chiede di nuovo (ADR-28) |
| 17 dic | Gold CRAA V1.2; diagnosi sui dati salvati delle run v6.1; v6.2 (tag `rilascio/v6.2`): ricevute implicate conservate e calcolate dall'apertura, prova della citazione verificata, intestazione del modulo (ADR-29); regola di scelta di v6-finale |
| 18 dic | Tag `v6-finale` su `rilascio/v6.1` (a2cfb39); misura finale sul set di test di enti terzi: 40 run di v6-finale e v4, destinazioni `not_scored` escluse dal valutatore (sezione 6.6) |
| 22 dic | Branch `v7-dialogo` da v6.0.1, dopo la misura finale: domande in una scheda strutturata dietro un flag (ADR-30) |
| 28 dic | `v7-dialogo` unito in `v6` (tag `v7`), schede accese di default |
| 29 dic | Branch `valutazione-rag`: ricerca ibrida (RRF) e prima valutazione della chat RAG (sezione 6.7); poi l'esperimento aggiuntivo con domande naturali (sezione 6.8) |

### 4.2 Versioni del motore di compilazione

| Versione | Data | In sintesi |
|---|---|---|
| Compilazione DOCX in una chiamata | 19 set – 9 ott | Selezione delle fonti per budget, proposte validate; poi rimossa |
| CompilationSession V1 | 6 – 7 ott | Sessione persistente, risoluzione per candidato con ricerca mirata nelle fonti, chiarimenti raggruppati |
| Proposta globale V2–V12 | 10 – 13 ott | Catalogo condiviso, corpus intero, fatti e condizioni condivisi, legami persona-ruolo, caselle (V11), omissioni dichiarate (V12) |
| Backend V13 | 21 ott | Recupero di omissioni fattuali; `backend_revision` 13 |
| V14 | 21 ott | L'assenso a un ramo non autorizza le dichiarazioni del ramo |
| P3 | 22 ott | Dialogo con stato delle decisioni, guardia semantica, decisioni dal primo messaggio |
| Profilo `sezioni-2026-10-24` | 24 ott | Analisi per sezioni con modulo intero; predefinito |
| `sezioni-2026-10-25` | 25 ott | Protezione dei rami del modulo; dal 26 ott caselle testuali |
| `sezioni-2026-10-30` | 30 ott | Recupero mirato, clausole identificabili, sospensioni con causa |
| `sezioni-2026-11-05` | 5 nov | Profilo della serie v4 |
| Modifiche dell'11 dic | 11 dic | Puntini come segnaposto, registro iniziale con ragionamento, seconda lettura della richiesta; committate il 14 dic con il tag `v4-misurato` |
| `sezioni-2026-12-14` | 14 dic | Profilo del branch `v5-generico`: scelte e nome del firmatario dal registro, luogo e data, soggetto dalla clausola, regole specifiche rimosse (ADR-17…ADR-21) |
| `sezioni-2026-12-15` | 15 dic | Profilo del tag `rilascio/v6` (flag `dialogue_coverage_revision`): ADR-22…ADR-27 |
| `sezioni-2026-12-16` | 16 dic | Profilo del tag `rilascio/v6.1` (flag `initial_request_revision`): ADR-28 |
| `sezioni-2026-12-17` | 17 dic | Profilo attuale (branch `v6`, tag `rilascio/v6.2`, flag `receipt_followup_revision`): ADR-29 |
| v7-dialogo | 22 – 28 dic | Stesso motore di v6.0.1; con `MAPI_DIALOGO_A_SCHEDE=1` dialogo a schede, domande riviste il 26 dicembre, voci con casella e dati della società il 28 (ADR-30) |
| Tag `v7` | 28 dic | `v7-dialogo` unito in `v6`: profilo `sezioni-2026-12-17` e dialogo a schede acceso di default (ADR-30) |

**Tag di rilascio** (rinominati il 15 dicembre, stessi commit): `rilascio/v5-generico` (prima `v5-generico`) e `rilascio/v6` (prima `v6`). I branch `v5-generico` e `v6` restano con il loro nome.

**Versioni dell'app:** R2 (31 ottobre), R3 e R3.1 (11 novembre). Non è verificato che R3.1
coincida con il codice del working tree valutato l'11 dicembre.

---

## 5. Registro delle decisioni (ADR)

### ADR-01. Tre autorità distinte: modulo, fonti, utente

- **Periodo:** principio presente dalla fetta verticale («risposte fondate su evidenze», agosto);
  formalizzato in `ARCHITETTURA.md` (13 ottobre) e nel `README`.
- **Contesto:** un modello generativo tende a usare un'etichetta del modulo come se fosse un dato,
  o un dato vero nel ramo sbagliato.
- **Decisione:**
  - il modulo descrive cosa viene chiesto;
  - le fonti documentano i fatti;
  - l'utente prende le decisioni.

  La provenienza di ogni valore resta registrata. Una conferma dell'utente può autorizzare un
  valore documentato in un ramo; il valore resta SOURCE, la conferma resta USER.
- **Alternative:** non documentato.
- **Conseguenze:**
  - vantaggio: tracciabilità e meno dati inventati;
  - limite: più domande all'utente e minore copertura automatica.
- **Stato:** in vigore.

### ADR-02. «Il modello propone, il backend verifica»

- **Data:** 19 settembre 2026 (prima compilazione DOCX con validazione); ribadita in ogni
  versione successiva.
- **Contesto:** un modello può inventare valori, destinazioni o citazioni.
- **Decisione:**
  - il modello non scrive mai il Word: propone associazioni fra posizioni, significati e fatti;
  - il backend valida schema JSON, citazioni letterali, provenienza, soggetto, ruolo e
    condizioni, e materializza solo ciò che ha ammesso.
- **Alternative:**
  - un revisore LLM al posto dei controlli: considerato, `strategia-bottom-up-compilazione.md`
    lo esclude senza un'alternativa verificata;
  - riparazioni automatiche delle proposte: rimosse il 4 ottobre.
- **Conseguenze:**
  - vantaggio: nessun valore errato o indebito nelle 28 run dell'11 dicembre (precision 1 dove
    definita), contando con le equivalenze V1.1 definite dopo le run;
  - limite: controlli in gran parte letterali, quindi un dato vero può comunque finire sul soggetto
    sbagliato (`docs/mappa-progetto.md`);
  - rischio: regole di verifica nate su casi specifici, che riducono la copertura su moduli
    diversi (sezione 7).
- **Stato:** in vigore.

### ADR-03. Catalogo strutturale dei candidati con ID stabili

- **Data:** 10 ottobre 2026 (catalogo condiviso). Le due rappresentazioni del DOCX sono descritte
  dal 13 ottobre.
- **Contesto:**
  - il primo percorso scopriva le posizioni scrivibili a ogni chiamata;
  - gli embedding non dicono *dove* scrivere: sapere che un frammento parla di un certo dato non
    individua la cella del suo valore.
- **Decisione:**
  - una rappresentazione **documentale** (testo e frammenti per la chat);
  - una **strutturale**: catalogo di blocchi, contesti e candidati, con ID derivati dalla
    posizione nel documento, stabili per lo stesso originale (hash).

  Il modello può citare solo ID esistenti. Il catalogo ha limiti espliciti (400 candidati, 200.000
  caratteri) e non omette testo.
- **Alternative:**
  - posizioni scoperte da ogni chiamata (percorso precedente);
  - ricerca vettoriale per campo.

  I motivi del confronto sono in `docs/strategia-bottom-up-compilazione.md`.
- **Conseguenze:**
  - vantaggio: scritture solo in posizioni note; allineamento esatto con il gold, che usa gli
    stessi ID;
  - limite: ciò che il parser non vede (immagini, intestazioni e piè di pagina, caselle disegnate)
    non è compilabile né valutabile;
  - rischio: il gold, generato con lo stesso parser, ne eredita gli errori.
- **Stato:** in vigore.

### ADR-04. Nella compilazione le fonti vanno intere al modello, non tramite RAG

- **Data:** 8–12 ottobre 2026 (proposta globale, poi predefinita); dal 29 ottobre una sessione
  oltre budget fallisce con il motivo.
- **Contesto:**
  - la sessione V1 cercava le fonti per ogni candidato, al massimo 12 per richiesta;
  - era lenta: circa 150 s per la mappa e i primi 12 candidati nella misura del 10 ottobre;
  - faceva domande ripetute e moltiplicava le rappresentazioni.

  Un percorso precedente selezionava le fonti per budget, a quote fisse per tipo.
- **Decisione:**
  - tutto il corpus autorizzato (progetto, KB aziendale e generale) va nell'analisi, entro
    100.000 caratteri di testo delle fonti;
  - le fonti vengono rilette dall'archivio, mai dalla risposta del modello;
  - nessun troncamento implicito: oltre budget la sessione si ferma.

  L'utente ha confermato la direzione a chiamata unica il 10 ottobre.
- **Alternative:**
  - ricerca mirata per campo (V1, superata);
  - selezione per budget delle fonti (percorso DOCX iniziale, rimosso).
- **Conseguenze:**
  - vantaggi: nessun errore di recupero; il modello vede tutte le prove; la cache del fornitore
    riduce il costo del prefisso ripetuto;
  - limiti:
    - una KB più grande del budget non è supportata;
    - il RAG resta solo nella chat e non viene valutato nella compilazione;
    - costo in token proporzionale alle fonti, ripetuto in ogni sezione.
- **Stato:** in vigore.

### ADR-05. Analisi per sezioni, ognuna con il modulo intero

- **Data:** 22 ottobre (P3), predefinita il 24 ottobre su decisione dell'utente.
- **Contesto:** nell'analisi in una sola chiamata, sui moduli grandi, il ragionamento consumava
  gran parte dell'uscita: troncamenti e JSON non validi (diagnosi del 22 ottobre).
- **Decisione:**
  - il catalogo viene diviso in sezioni secondo questa regola di partizione
    (`compilation_segments.py`, `resilient_partition`):
    - **unità indivisibili:** i candidati dello stesso blocco (una tabella è un blocco unico),
      quelli che condividono un paragrafo d'ancoraggio e quelli della stessa regione d'opzione
      riconosciuta dal backend restano insieme, in ordine di documento;
    - **obiettivo:** max(60, ⌈totale/8⌉) candidati per sezione; un'unità più grande
      dell'obiettivo non viene spezzata;
    - **taglio ai titoli:** si chiude la sezione quando l'unità successiva farebbe superare
      l'obiettivo, oppure prima di un titolo in grassetto se la sezione ha già almeno metà
      dell'obiettivo;
    - **coda unita:** una sezione più piccola di un quarto dell'obiettivo si unisce alla
      precedente, se l'unione resta entro l'obiettivo;
    - al massimo 3 sezioni in parallelo. Il limite di 6 sezioni da 60 candidati valeva per la
      partizione della prima revisione, non per il profilo attuale;
  - ogni sezione riceve il modulo intero e tutte le fonti, ma propone solo per le proprie
    destinazioni;
  - le parti valide vengono unite e rivalidate;
  - una sola ripetizione per sezione e un recupero mirato delle proposte respinte (dal 30
    ottobre).
- **Alternative:**
  - restare monolitica;
  - usare le sezioni solo per i moduli a rischio, con un criterio a priori sul numero di
    posizioni: respinto il 22 ottobre perché sbagliava proprio sui moduli grandi;
  - usarle solo dopo un troncamento effettivo.

  Per il rifiuto dell'ultima alternativa: non documentato.
- **Conseguenze:**
  - vantaggio: niente troncamenti globali;
  - limiti: da 3,9 a 5 volte i token, senza un guadagno di copertura dimostrato alla data della
    decisione; i tempi crescono con il numero di sezioni.
- **Stato:** in vigore. Il profilo canonico vive in `compilation_profile.py`. Le sessioni
  esistenti conservano i propri flag e un interruttore di emergenza lato server ripristina il
  percorso storico.

### ADR-06. Compilazione iterativa con domande nella chat

- **Data:**
  - sessione persistente V1: 6–7 ottobre;
  - revisione in conversazione: 12 ottobre;
  - dialogo P3 e guardia: 22 ottobre;
  - registro delle decisioni iniziali: tra il 16 e il 23 ottobre (primo commit nel salvataggio
    del 23);
  - conversazione incrementale: 3 novembre.
- **Contesto:**
  - il relatore ha chiesto una compilazione iterativa perché il percorso a un colpo non era
    soddisfacente (`STATUS.md`);
  - la checklist risultava poco naturale;
  - le decisioni già scritte nel primo messaggio venivano richieste di nuovo.
- **Decisione:**
  - lo stato della pratica vive in una sessione persistente, con revisioni;
  - un narratore riassume e pone solo le domande ammesse dal backend;
  - una guardia semantica verifica che ogni risposta riguardi la domanda attiva;
  - le decisioni del primo messaggio diventano ricevute solo dopo la stessa verifica;
  - nessun ciclo autonomo: passi limitati e input dell'utente espliciti.
- **Alternative:**
  - checklist o editor (sostituiti il 12 ottobre);
  - un solo classificatore del turno senza guardia: superato dal contratto `TurnPlan` più la
    guardia.
- **Conseguenze:**
  - vantaggio: le scelte restano dell'utente;
  - limiti: più chiamate e più latenza; il dialogo ha una propria classe di errori (domande
    ripetute, risposte rifiutate).
- **Stato:** in vigore.

### ADR-07. Si modifica lo stato, il Word si rigenera dall'originale

- **Data:** ottobre 2026, guida della sessione V1 (6 ottobre).
- **Contesto:** reinterpretare a ogni turno una bozza già scritta come se fosse il modello
  accumula errori e perde la provenienza.
- **Decisione:**
  - ogni versione della bozza è generata da originale più stato, con un renderer deterministico;
  - una bozza non diventa mai template né fonte.
- **Alternative:** non documentato.
- **Conseguenze:**
  - vantaggio: bozze riproducibili;
  - limite: le modifiche fatte a mano su una bozza non tornano nello stato.
- **Stato:** in vigore.

### ADR-08. Export solo su consenso esplicito; mai proposte sospese

- **Data:** consenso alla bozza dal 12–13 ottobre; veto API generale il 23 ottobre.
- **Contesto:** una bozza esportata durante un chiarimento o con proposte non revisionate sarebbe
  stata letta come definitiva.
- **Decisione:**
  - l'export richiede un consenso esplicito e può essere parziale;
  - proposte sospese o non revisionate non vengono mai esportate;
  - prima dell'export, rilettura delle fonti e rivalidazione.
- **Alternative:** non documentato.
- **Conseguenze:**
  - vantaggio: nessun dato non verificato nel DOCX;
  - limite: bozze parziali più vuote.
- **Stato:** in vigore.

### ADR-09. Firme protette

- **Data:** 19 settembre 2026.
- **Contesto:** una firma è un atto della persona, non un dato.
- **Decisione:**
  - le destinazioni riconosciute come firma (dalla struttura o dall'etichetta) non vengono mai
    scritte;
  - il blocco firma del modulo resta intatto.
- **Alternative:** non documentato.
- **Conseguenze:**
  - vantaggio: nessuna sottoscrizione automatica;
  - limite: il riconoscimento dipende dalle etichette, quindi una firma non riconosciuta resta
    una posizione come le altre (protetta dalle altre verifiche).
- **Stato:** in vigore.

### ADR-10. Nessun segno di scelta scritto come testo senza conferma

Riguarda, per esempio, una X in una cella di tabella.

- **Data:** 19 settembre 2026 (stesso validatore delle firme).
- **Contesto:**
  - in molti moduli la scelta si esprime scrivendo un segno o un «sì/no» in una cella;
  - è una scelta o una dichiarazione, non un dato documentabile.
- **Decisione:** un valore che equivale a un segno di scelta o a una risposta sì/no viene
  trattato come scelta, dichiarazione o firma, e non si scrive automaticamente senza conferma
  esplicita dell'utente.
- **Alternative:** non documentato.
- **Conseguenze:**
  - vantaggio: nessuna dichiarazione implicita;
  - limite: le tabelle a crocette restano vuote anche quando l'utente ha deciso, se la decisione
    non arriva per la destinazione specifica.
- **Stato:** in vigore.

### ADR-11. Caselle di spunta: prima catalogate e non scritte, poi solo forme supportate

- **Date:**
  - 10 ottobre: catalogate ma non scritte, `checkbox_write_supported=false`;
  - 13 ottobre: caselle native di Word nella compilazione globale (V11);
  - 26–27 ottobre: caselle testuali con marcatore ASCII iniziale.
- **Contesto:**
  - una casella è una scelta e cambiarne lo stato in modo sbagliato è un errore grave;
  - le forme in uso sono molte: controlli di contenuto, campi legacy, simboli, testo.
- **Decisione:**
  - si scrivono solo le forme riconosciute con certezza, cioè i controlli nativi e un marcatore
    testuale semplice;
  - la selezione richiede gruppo del modulo, applicabilità e scelta verificata dell'utente: le
    fonti da sole non spuntano una casella;
  - simboli, glifi e caselle disegnate seguono il percorso testuale o restano invariati.
- **Alternative:** supporto universale (escluso esplicitamente).
- **Conseguenze:**
  - vantaggio: nessuno stato di casella inventato;
  - limiti:
    - i moduli con caselle disegnate come testo non si compilano;
    - incoerenza documentale: il catalogo di base dichiara ancora `checkbox_write_supported=false`,
      mentre il motore globale lo imposta a vero. Il generatore dei gold legge il primo valore e
      lo annota.

  Su richiesta dei relatori le caselle restano comunque nel punteggio.
- **Stato:** parzialmente superata: la scrittura c'è, ma solo per le forme supportate.

### ADR-12. Una conferma di ramo non autorizza le dichiarazioni del ramo (V14)

- **Data:** 21 ottobre 2026 (candidata), poi nel profilo predefinito.
- **Contesto:** una sola ricevuta che confermava il ramo (per esempio la forma giuridica del
  concorrente) faceva esportare i dati contenuti nelle clausole d'opzione di quel ramo, comprese
  le dichiarazioni.
- **Decisione:** un valore dentro una regione d'opzione (casella o glifo, paragrafo e tabella
  adiacente) richiede l'assenso esplicito alla domanda del backend che riporta la clausola
  integrale (consenso procedurale).
- **Alternative:** sblocco dalla sola condizione ancorata, respinto perché ereditava il difetto.
- **Conseguenze:**
  - vantaggio: nessuna dichiarazione implicita;
  - limite: costo di dialogo non misurato (dichiarato nel rapporto); copertura minore.
- **Stato:** in vigore. È la radice della regola D (ADR-16).

### ADR-13. Scelta di DeepSeek e del ragionamento

- **Data:**
  - DeepSeek: dal 3 agosto;
  - `deepseek-flash` con ragionamento basso nell'analisi: già nelle misure del 22 ottobre;
  - API ufficiale per la valutazione: 11 dicembre.
- **Contesto:**
  - modelli locali insufficienti;
  - il server dell'università è andato in timeout sulle richieste grandi;
  - serviva un fornitore unico e misurabile per la serie di valutazione.
- **Decisione:**
  - DeepSeek come fornitore delle prove reali;
  - ragionamento acceso, sforzo basso, solo nell'analisi del modulo e, dall'11 dicembre, nel
    proponente del registro iniziale;
  - spento nelle chiamate brevi di dialogo, guardia e chat.
- **Alternative:**
  - Gemma e Qwen locali;
  - server DeepSeek dell'università;
  - ragionamento spento nell'analisi: provato l'11 dicembre (una run per caso). Costo medio circa
    −38%, F1 media da 0,42 a 0,34; i tempi non sono confrontabili perché quelle run erano
    parallele. Non adottato.

  La motivazione della scelta iniziale di DeepSeek: non documentato.
- **Conseguenze:**
  - vantaggio: costo basso per modulo;
  - limiti: i risultati valgono per un solo modello; dipendenza da un fornitore esterno; prezzi
    stimati da fonti di terzi.
- **Stato:** in vigore.

### ADR-14. Regola A: la richiesta iniziale non spunta caselle

Riguarda le caselle di qualità o di forma di partecipazione.

- **Data:** non documentato. Il registro delle decisioni iniziali è comparso tra il 16 e il 23
  ottobre; il modulo che deriva le domande si dichiara «agenda, mai autorizzazione».
- **Contesto:** la richiesta iniziale dell'utente può già dire come partecipa l'azienda.
- **Decisione:**
  - la richiesta iniziale può confermare condizioni e liberare i dati che ne dipendono;
  - non seleziona caselle né concede le autorizzazioni procedurali delle opzioni;
  - per spuntare serve una scelta verificata destinazione per destinazione.
- **Alternative:** far spuntare la casella di qualità dalla richiesta iniziale e autorizzarne
  l'opzione. È stata proposta l'11 dicembre ed è in attesa di decisione.
- **Conseguenze:**
  - vantaggio: nessuna scelta dedotta;
  - limite: le caselle e i dati sotto l'opzione restano vuoti anche quando la richiesta è chiara.
    È la causa principale di recall persa sui casi di sviluppo, secondo la diagnosi dell'11
    dicembre.
- **Stato:** superata dall'ADR-17 (14 dicembre 2026). Resta valida nel motore misurato
  `v4-misurato`.

### ADR-15. Regola B: la data della domanda si chiede ma non si scrive

- **Data:** non documentato. Probabilmente con il dialogo P3 del 22 ottobre, che introduce la data
  corrente nel dialogo.
- **Contesto:** luogo e data sono decisioni della pratica, non dati delle fonti.
- **Decisione:**
  - la domanda su luogo e data viene posta e la risposta registrata come decisione, ma non scritta
    nel DOCX;
  - la domanda nasce solo da alcune formulazioni dell'etichetta del modulo, quindi in altri
    moduli non viene posta.
- **Alternative:** scrivere la risposta e riconoscere più formulazioni (proposta dell'11
  dicembre). Motivazione della regola: non documentato.
- **Conseguenze:** campi data sempre vuoti nelle bozze.
- **Stato:** superata dall'ADR-18 (14 dicembre 2026). Resta valida nel motore misurato
  `v4-misurato`.

### ADR-16. Regole C e D: dati della società nella clausola del sottoscrittore; dichiarazione CCIAA

- **Data:**
  - C deriva dalla sicurezza d'attribuzione K3 (tra il 16 e il 23 ottobre) e dalla verifica del
    soggetto (4 novembre);
  - D deriva da V14 (21 ottobre).
- **Contesto:**
  - un dato vero attribuito al soggetto sbagliato è un errore critico;
  - un'iscrizione dentro una dichiarazione è un'attestazione.
- **Decisione:**
  - **C:** nella clausola che identifica la persona che sottoscrive, i dati della società (sede,
    partita IVA, PEC) vengono respinti, perché la riga è attribuita alla persona;
  - **D:** i dati di iscrizione camerale contenuti in una dichiarazione si scrivono solo dopo il
    consenso esplicito alla dichiarazione.
- **Alternative:** non documentato. L'11 dicembre è stata chiesta all'utente la scelta fra
  cambiarle o mantenerle.
- **Conseguenze:**
  - vantaggio: nessuna attribuzione errata;
  - limite: campi lasciati vuoti che il gold si aspetta compilati.
- **Stato:** la regola C è superata dall'ADR-19; la regola D è mantenuta dall'ADR-20
  (14 dicembre 2026).

### Decisioni del 14 dicembre 2026 (ADR-17…ADR-21)

Decisioni dell'utente del 14 dicembre 2026, implementate nel branch `v5-generico` (tag
`rilascio/v5-generico`). Il motore misurato l'11 dicembre resta riproducibile dal tag `v4-misurato`
(commit `5956e4c`, impronta `codice_app` uguale a quella delle run v4).

Criterio generale, valido per ogni modifica al motore:
- ogni regola deve potersi descrivere senza citare il testo di un modulo del benchmark, di una
  richiesta iniziale o del formato delle fonti MAPI;
- i test nuovi usano moduli e fonti sintetici inventati per il test
  (`backend/tests/test_generic_v5.py`).

Le regole degli ADR-17…ADR-19 sono attive con il profilo `sezioni-2026-12-14` (flag
`generic_revision`, letto da `compilation_profile.generic`). Il profilo `sezioni-2026-11-05`
conserva i flag della serie v4, ma non il codice: le rimozioni dell'ADR-21 valgono per tutti i
profili.

### ADR-17. Regola A cambiata: la richiesta iniziale può scegliere un'opzione

- **Data:** 14 dicembre 2026. Sostituisce l'ADR-14.
- **Contesto:**
  - la richiesta iniziale dice spesso come partecipa l'azienda;
  - con l'ADR-14 la casella restava vuota anche quando la richiesta era chiara;
  - la casella si spuntava solo con una regola che riconosceva poche frasi di due moduli
    (`_representation_receipt`, rimossa dall'ADR-21).
- **Decisione:**
  - una decisione esplicita della richiesta iniziale su una scelta seleziona la casella
    corrispondente, ma solo a tre condizioni:
    - il gruppo è a scelta singola;
    - la proposta cita un estratto letterale della richiesta;
    - la guardia conferma la corrispondenza;
  - non autorizza dichiarazioni né consensi procedurali del ramo: l'ADR-12 resta valido;
  - il registro (`compilation_decision_registry`) produce ricevute di scelta:
    - `RegisteredAnswer` con azione `VALUE` e `selected_option`;
    - guardia semantica a lotti;
    - `user_choice` mantiene al backend la cardinalità e l'applicabilità;
  - `open_slots` offre al registro tre tipi di domanda in più:
    - le scelte dei gruppi verificati, cioè quelli di qualità del modulo o a scelta singola, con
      2–32 opzioni;
    - le condizioni aperte che il dialogo non chiederebbe;
    - il nome del firmatario (ADR-21);
  - `reconcile_branches`: un gruppo del modello a cardinalità sconosciuta che occupa le opzioni
    di qualità lascia il posto al gruppo di scelta del modulo (`_model_owners`,
    `replaced_choice_groups`); un gruppo del modello a scelta singola tiene la sua regione;
  - `question_pool` pone la scelta anche per un gruppo a scelta singola senza minimo di
    selezioni.
- **Correzioni collegate:**
  - il registro parte anche quando non ci sono domande di applicabilità aperte, se la richiesta
    contiene decisioni;
  - in `apply_replies` un rinvio generico («non so», «rimanda»…) non sostituisce né archivia
    una decisione esplicita già registrata (`kept_decision`). La ricevuta di continuazione lo
    dice all'utente.
- **Alternative:** mantenere l'ADR-14, cioè nessuna casella dalla richiesta. Respinta
  dall'utente perché era la causa principale della recall persa.
- **Conseguenze:**
  - vantaggio: caselle di qualità e forma di partecipazione compilabili quando la richiesta è
    esplicita;
  - limite: dipende dalla proposta del modello e dalla guardia; una richiesta ambigua lascia la
    domanda aperta.
- **Stato:** in vigore dal 14 dicembre 2026 (profilo `sezioni-2026-12-14`).

### ADR-18. Regola B cambiata: luogo e data dell'utente si scrivono

- **Data:** 14 dicembre 2026. Sostituisce l'ADR-15.
- **Decisione:**
  - la risposta dell'utente su luogo e data viene scritta nel DOCX con provenienza USER;
  - il campo si riconosce dall'etichetta accanto allo slot, non da formulazioni specifiche
    (`compilation_place_date.destinations`):
    - luogo e data, in qualunque ordine e con i separatori comuni;
    - data, data di firma, di sottoscrizione o di compilazione;
    - «lì», «addì»;
    - un luogo solo se lo stesso paragrafo ha uno slot data;
    - nelle tabelle, l'etichetta della riga;
  - sono esclusi le proposte già fondate su fonti, le firme, le caselle e le dichiarazioni;
  - la vecchia domanda `location_date` di `compilation_user_decisions` resta solo nei profili
    precedenti.
- **Conseguenze:** i campi data e luogo diventano compilabili su qualunque modulo con
  un'etichetta riconoscibile. Un'etichetta insolita resta senza domanda.
- **Stato:** in vigore dal 14 dicembre 2026.

### ADR-19. Regola C cambiata: il soggetto di un campo viene dalla sua clausola

- **Data:** 14 dicembre 2026. Sostituisce la regola C dell'ADR-16.
- **Decisione:**
  - il soggetto si ricava dall'etichetta accanto allo slot e dall'entità nominata nella stessa
    clausola:
    - «con sede in», «P.IVA», «PEC» dopo il nome di una società → la società;
    - «nato a», «residente», «cognome» → la persona;
  - non si ricava più dalla riga in cui compare il sottoscrittore;
  - implementazione:
    - `compilation_attribution.clause_owner`, `_label_owner` e `_property_owner`;
    - parametro `clause_subjects` di `check_source_target`, di `_table_target` e dei validatori
      globali;
    - se il soggetto non si determina, nessun veto di tipo;
  - la verifica del soggetto resta: cambia solo come il soggetto si determina.
- **Conseguenze:** i dati della società nella clausola del sottoscrittore non vengono più
  respinti in blocco. Un dato di tipo opposto al soggetto della sua clausola resta respinto.
- **Stato:** in vigore dal 14 dicembre 2026.

### ADR-20. Regola D mantenuta: dati di una dichiarazione solo dopo il consenso

- **Data:** 14 dicembre 2026. Conferma la regola D dell'ADR-16.
- **Decisione:** i dati dentro una dichiarazione si scrivono solo dopo il consenso a quella
  dichiarazione, come per l'ADR-12.
- **Conseguenze:**
  - alcuni ID del gold attesi come valore cadono dentro dichiarazioni:
    - Cesano, `p19.ft0`;
    - CRAA, `t6.r0.c1` e `t6.r0.c3`;
  - restano vuoti senza consenso;
  - l'errata V1.2 del gold la scrive l'utente; questo progetto non modifica gold né
    equivalenze.
- **Stato:** in vigore.

### ADR-21. Rimozione delle regole specifiche del benchmark

- **Data:** 14 dicembre 2026.
- **Contesto:**
  - la Parte 2 del `RECAP-2026-12-14` ha giudicato SPECIFICHE alcune regole: citano frasi di
    un solo modulo, delle richieste iniziali o del formato delle fonti MAPI;
  - la ricerca ripetuta sul nuovo codice prima del tag ne ha trovate altre dello stesso tipo.
- **Decisione:** rimuoverle o generalizzarle. La designazione del firmatario e la scelta della
  qualità passano dai meccanismi generici del registro (ADR-17), sempre con la guardia.

Regole rimosse (giudizio SPECIFICA del RECAP):

| File | Funzione o simbolo | Regola rimossa | Al suo posto |
|---|---|---|---|
| `compilation_branch_evidence.py` | `_representation_receipt`, `_receipt_control`, `linked_receipt_valid`, `receipt_choice_value`, `_participation`, `_role_proof` | casella di qualità spuntata da una ricevuta di condizione con le frasi «legale rappresentante di società di …» e gli attacchi «avente la seguente…» | scelta esplicita (domanda o registro, ADR-17) |
| `compilation_branch_evidence.py` | `_branch` e il suo ciclo in `reconcile_branches` | ramo dimostrato da «la quale/il quale/che ha come …:» combinando ricevuta, modulo e fonte | nessuna prova combinata; la condizione si chiede |
| `compilation_source_reuse.py` | `_SIGNATORY`, `_form_groups` (e usi in `signatory_fields`, `source_reuse_requested`, `reuse_selected_person`, `compilation_segments.signatory_destinations`, `compilation_conversation.person_groups`/`before_change`, `compilation_user_extraction.groups`) | grammatica in linea di un solo modulo («Il sottoscritto … nato a … C.F. … in qualità di … dell'operatore economico …») | rilevatore generico `compilation_signatory_form.signatory_groups` |
| `compilation_source_reuse.py` | `_SELECTION`, `_SELECTION_V13` in `_selection` | firmatario scelto dalla frase della richiesta «il firmatario scelto/designato … è …» | ricevuta USER della domanda sul nome, nel dialogo o dal registro (`open_slots`, slot `value`, `_valid_name`) |
| `compilation_source_reuse.py` | `_role` e il riuso della carica in `_reuse_labelled`/`reuse_selected_person` | carica letta dalla riga «- **Nome**: **carica della società dal …**» delle fonti MAPI | la carica resta una domanda del modulo |
| `compilation_temporal_hold.py` (file rimosso, con `comparison_proof` e `validate_releases`) | rilascio di un dubbio temporale sulla carica | dipendeva da `_role`, da `_form_groups` e da un'espressione regolare sulla riga datata delle fonti MAPI | il dubbio resta sospeso |
| `compilation_source_reuse.py` | voce di `_PROPERTIES` | etichetta «codice fiscale personale dimostrativo» | nessuna |
| `compilation_role_records.py` | `_record_certain` | «Il ruolo … non equivale a» riscritto in «è distinto da» | la negazione resta una negazione |
| `compilation_global_dialogue.py` | `short_form_text` | frase di 11 parole di un solo modulo | restano gli attacchi brevi generici |
| `compilation_conditions.py` | `owner` | intestazione «dati identificativi da compilare in caso di» come prova di una condizione sull'operatore valida per tutto il modulo | la condizione vale nella sua sezione e per il suo soggetto |
| `generation.py` | `MIXED_SYSTEM_PROMPT` | esempio con la ragione sociale MAPI | società fittizia neutra |
| `seed.py` | dati demo | ragione sociale, partita IVA e sede MAPI | dati neutri |

Rimossi perché dipendevano dalle regole sopra:
- `_redundant_role_confirmation` (`compilation_global_dialogue`);
- il contesto `branch_evidence` del narratore e la sua voce nell'impronta di revisione;
- i gruppi `FORM_receipt_link` e `receipt_choice_values`;
- `pending_signatory_conditions` come chiamata separata: è tornata in forma generale (vedi
  sotto).

Trovate dalla ricerca ripetuta sul nuovo codice (stesso tipo, formato delle fonti MAPI):

| File | Funzione | Regola | Esito |
|---|---|---|---|
| `compilation_role_records.py` | `record_identity`, `_COLUMNS` | qualificativi «dimostrativo», «simulato» nelle etichette e colonna «codice fiscale dimostrativo» | rimossi |
| `requirement_checks.py` | `_registration_value` | «iscrizione professionale simulata» | rimosso il qualificativo |
| `compilation_source_reuse.py` | `_profiles` | titolo «Nome — anagrafica (sintetica)» | generalizzato: una sezione intitolata con il nome della persona, con o senza qualificativo |
| `intents.py` | prompt del router | esempio «Mario, non Leonardo» | nome neutro |

Regole generalizzate:
- `compilation_source_reuse.pending_signatory_conditions`:
  - prima: le condizioni del blocco firmatario aspettavano il nome solo per la grammatica di un
    modulo;
  - ora: valgono per i blocchi del rilevatore generico;
  - la condizione dell'operatore non aspetta più, perché nessun dato derivato la eredita.
- `compilation_segments.signatory_destinations`: tutte le posizioni del blocco del rilevatore
  generico, non solo nome e operatore.
- `compilation_signatory_form.signatory_groups` (correzione): un'etichetta spezzata su due
  paragrafi («residente» / «in …») mantiene lo spazio fra le parole. Prima si leggeva
  «residentein» e la residenza non veniva riconosciuta.

- **Conseguenze:**
  - vantaggio: nessuna regola del motore cita più moduli, richieste o formato delle fonti del
    benchmark (esito della ricerca nel rapporto del 14 dicembre);
  - limiti attesi sul benchmark (da misurare in Fase 5):
    - le fonti MAPI etichettano il codice fiscale personale con un qualificativo che il motore
      non riconosce più, quindi `_identity` non conferma la persona;
    - i dati personali del firmatario non vengono più ripresi dalle fonti (nascita, residenza,
      codice fiscale): il nome arriva solo dalla ricevuta USER;
    - la carica non viene più ricavata dalle fonti;
    - nel vecchio percorso per campi, una condizione sull'operatore non si estende più alle
      altre sezioni.
- **Stato:** in vigore dal 14 dicembre 2026.

### ADR-22. Schede persona dalle fonti

- **Data:** 15 dicembre 2026 (serie v6, profilo `sezioni-2026-12-15`).
- **Contesto:** dopo l'ADR-21 i dati personali del firmatario e del direttore tecnico non
  venivano più ripresi dalle fonti: le regole tolte leggevano un solo formato.
- **Decisione:**
  - un blocco delle fonti che nomina una persona e ne elenca gli attributi produce fatti
    attribuiti a quella persona (`compilation_person_cards.cards`, `person`, `people`);
  - formati riconosciuti: sezione con titolo o con «Etichetta: Nome Cognome», righe
    etichettate, elenchi puntati, tabelle con riga d'intestazione, prosa
    («Nome, nato a … il …, C.F. …»), con o senza qualificativi nelle etichette;
  - attributi: luogo e data di nascita, codice fiscale, residenza (comune, provincia,
    indirizzo), qualifica, albo/ordine, sezione, provincia, data e numero d'iscrizione;
  - il valore resta una citazione letterale della fonte; un fatto del modello rifiutato si
    recupera solo se la scheda della stessa persona contiene lo stesso valore
    (`compilation_source_reuse._card_fact`), e la nuova citazione passa il validatore comune;
  - omonimi: due schede con lo stesso nome e attributi discordi non producono fatti.
- **Conseguenze:** i dati di nascita, residenza e codice fiscale tornano su qualunque formato
  di fonte con una persona nominata. Una scheda senza nome resta inutilizzata.
- **Stato:** in vigore dal profilo `sezioni-2026-12-15`.

### ADR-23. Copertura del dialogo prima dell'export

- **Data:** 15 dicembre 2026.
- **Contesto:** nella prova manuale v5 luogo e data, dichiarazioni ed esecutori non venivano
  mai chiesti: `selective_pool` teneva solo le domande «utili» e, con la selezione vuota,
  il narratore offriva l'export.
- **Decisione:**
  - prima dell'offerta di export si pongono tutti gli argomenti USER ancora aperti del modulo
    (`compilation_conversation.user_topic`, `coverage_questions`): luogo e data,
    dichiarazioni, designazioni, scelte, autorizzazioni;
  - ordine del modulo (`_form_position`, celle di tabella comprese); le domande dello stesso
    argomento vanno nello stesso turno, al massimo tre;
  - una risposta o un rinvio chiudono l'argomento; una domanda senza risposta torna;
  - una condizione del modello ancorata alla stessa clausola di una decisione è quella
    clausola: non nasconde la domanda e la risposta la conferma (`clause_conditions`,
    `imply_clause`, ricevuta con `implied_by`).
- **Conseguenze:** l'utente può sempre rinviare, ma ogni argomento viene chiesto.
- **Stato:** in vigore dal profilo `sezioni-2026-12-15`.

### ADR-24. Una conferma per entità e clausola

- **Data:** 15 dicembre 2026.
- **Decisione:** la conferma di una condizione vale per tutti i campi della stessa entità
  nella stessa clausola (`imply_entity_receipts`), non campo per campo. Ogni ricevuta
  derivata cita la ricevuta che l'ha prodotta e passa la verifica d'ambito. Una conferma
  della clausola data per un solo campo (il nome del firmatario detto insieme alla
  conferma) si estende agli altri campi della stessa persona nella clausola; la ricevuta
  originale resta nella nuova (`extends`). Conta la clausola dei campi, non il paragrafo a
  cui il modello ha ancorato la condizione: se tutti i campi con un valore sono della persona
  designata, la conferma li copre; i campi senza nulla da scrivere restano fuori. Ogni
  conferma implicita si annuncia una sola volta.
- **Conseguenze:** meno domande ripetute sulla stessa società o persona. Una clausola diversa
  resta una domanda separata.
- **Stato:** in vigore dal profilo `sezioni-2026-12-15`.

### ADR-25. Conferma di ramo come scelta; identità dell'opzione scelta

- **Data:** 15 dicembre 2026.
- **Decisione:**
  - se un ramo confermato corrisponde a una sola opzione di un gruppo a scelta singola, la
    conferma vale anche come scelta (`imply_branch_choices`); si annuncia una sola volta;
  - le dichiarazioni del ramo restano soggette all'ADR-12;
  - la scelta autorizza i campi identificativi attaccati all'opzione (per esempio la
    denominazione): una condizione ancorata fra l'opzione scelta e la successiva, su un
    paragrafo senza caselle né verbi dichiarativi, che governa solo campi di testo di quella
    regione, riceve una ricevuta `implied_by "choice:…"` (`imply_option_identity`);
  - l'opzione è dimostrata dalla struttura del modulo (regione letterale «in qualità di» con
    una casella per opzione), qualunque sia l'aspetto che il modello ha dato alla condizione.
- **Conseguenze:** niente doppia domanda ramo/opzione; una dichiarazione nella regione non
  passa mai da qui.
- **Stato:** in vigore dal profilo `sezioni-2026-12-15`.

### ADR-26. Designazioni e dichiarazioni confermate si scrivono

- **Data:** 15 dicembre 2026.
- **Decisione:**
  - la risposta dell'utente a una designazione si scrive sulle righe vuote della clausola,
    con porzioni letterali della risposta (`compilation_user_decisions.designation_values`):
    più persone per riga se le righe sono meno delle persone, nessun verbo designante, solo
    le frasi che nominano persone nuove;
  - la casella di una dichiarazione si barra solo con un assenso esplicito a quella
    dichiarazione (`box_assent`), mai da nomi, fonti o rami;
  - ogni valore ha la sua ricevuta (`origin: decision`) e passa gli stessi controlli di
    export dei valori USER; una casella isolata barrata così arriva all'export
    (`materialize_choices`, `blocked_fields`);
  - un valore uguale ridetto nello stesso messaggio non sostituisce la ricevuta della
    decisione; una citazione cucita da frasi intere del messaggio vale come il tratto
    letterale che le contiene (`covering_span`), dopo la verifica della guardia sulla
    citazione originale; una designazione riassunta dal router con parole sue si rilegge
    dalla citazione letterale dell'utente.
- **Conseguenze:** esecutori e dichiarazioni tornano nella bozza. Il testo è quello dettato
  dall'utente, non riformattato.
- **Stato:** in vigore dal profilo `sezioni-2026-12-15`.

### ADR-27. Ruoli alla data di riferimento; narratore compatto e guardia

- **Data:** 15 dicembre 2026.
- **Decisione:**
  - ruoli: un'etichetta del modulo che contiene un ruolo del settore (vocabolario di dominio,
    D.Lgs. 36/2023: legale rappresentante, amministratore, direttore tecnico, responsabile
    della progettazione, socio, procuratore…) si collega alla persona che nelle fonti ha quel
    ruolo valido alla data di riferimento (`holders`, `role_valid`, `role_holder_pass`);
  - validità temporale generica: date di inizio e fine (anche solo l'anno); un ruolo cessato
    non vale; un campo con il ruolo non valido alla data è respinto; sostituisce in forma
    generica `compilation_temporal_hold`;
  - carica: «in qualità di» e campi simili si riempiono con il ruolo del firmatario valido
    alla data; se l'utente nomina la carica e il valore delle fonti la contiene, vale la
    carica nominata;
  - narratore (`compact_message`): una riga su cosa ho trovato con i nomi chiave, domande
    chiuse con le opzioni concrete e la conseguenza, una riga su cosa resta, l'uscita «bozza
    parziale»; al massimo sei righe; le note interne vanno nel report;
  - una riga del modulo con spazi da riempire è un'etichetta, non una clausola: la domanda
    nomina i campi che scriverebbe;
  - guardia: a una domanda chiusa, «sì», «confermo» o un sì con una precisazione coerente
    con i campi della domanda si accettano (`closed_assent`); il confronto si fa con i campi
    della domanda, non con l'etichetta del paragrafo; il solo valore come intero messaggio
    risponde all'unica domanda di valore; chi firma è il sottoscrittore.
- **Conseguenze:** messaggi più brevi e una domanda per argomento. Il modello può ancora
  strutturare le condizioni in modi diversi fra un'esecuzione e l'altra.
- **Stato:** in vigore dal profilo `sezioni-2026-12-15`.

### ADR-28. Una decisione della richiesta iniziale non si chiede di nuovo

- **Data:** 16 dicembre 2026.
- **Contesto:** nelle run di sviluppo del 15–16 dicembre le quattro run v6 peggiori si
  aprivano chiedendo di nuovo una scelta già dichiarata nella richiesta iniziale. In tre il
  registro l'aveva registrata, ma le sue stesse ricevute ri-derivavano l'audit (il firmatario
  diventava dell'utente, l'opzione scelta guadagnava la sua destinazione): la prova di ambito
  non coincideva più e la ricevuta risultava superata. Nella quarta la lettura del registro
  si era troncata.
- **Decisione:**
  - una ricevuta con `origin: initial_request` afferma una clausola o un'opzione del modulo,
    non destinazioni mostrate all'utente: quando l'audit cambia, la prova di ambito si
    ricalcola sul bersaglio corrente, come il registro la calcolerebbe ora
    (`anchor_initial_receipts`), e la decisione non si chiede di nuovo. Alla creazione la
    derivazione si ripete finché è stabile (al massimo tre volte); dopo una risposta, una volta;
  - una scelta o un valore della richiesta non si ri-ancorano se una condizione che avevano
    visto è stata poi esclusa, rinviata o cambiata: si chiedono di nuovo, dicendo perché;
  - una lettura del registro troncata, scaduta o fuori schema si ripete una volta (troncata:
    con il doppio dei token); una chiamata rifiutata no;
  - se il registro non ha colto la decisione, la domanda la propone come già data, con un
    estratto letterale della richiesta: «Hai indicato «…» nella richiesta iniziale: confermi
    che vale «clausola»?» o «…: confermi l'opzione n)?». L'estratto si trova senza modello:
    due parole di contenuto consecutive della richiesta, consecutive nella clausola e in
    nessun'altra clausola o opzione, senza negazione nella stessa frase e fuori dai nomi propri.
    È solo una proposta: nulla si registra senza la risposta.
- **Conseguenze:** meno domande ripetute in apertura; una ricevuta della richiesta segue
  l'audit anche quando il modello cambia le destinazioni. Il rilevatore lessicale può non
  trovare una scelta scritta con parole diverse dal modulo: la domanda resta allora aperta.
- **Stato:** in vigore dal profilo `sezioni-2026-12-16`.

### ADR-29. Le ricevute implicate restano e valgono dalla prima domanda

- **Data:** 17 dicembre 2026.
- **Contesto:** rilette sui dati salvati delle run v6.1 del 16 dicembre, senza chiamate:
  - Minervino run 3 e 5: una designazione confermava la condizione ancorata alla propria
    clausola con una ricevuta implicata (`imply_clause`); il passaggio di fine turno ritira
    tutte le ricevute implicate (`imply_label_receipts`) e quella non veniva più implicata. La
    clausola tornava aperta e i valori, registrati, non erano mai scritti;
  - Minervino run 4: il controllo di pertinenza accettava una designazione ricucita da frasi
    intere; il motore sostituiva la citazione con il tratto letterale che le contiene e calcolava
    la prova su quello, diversa da quella del controllo («Istruzione libera senza verifica
    indipendente»);
  - Trapani run 1: le ricevute implicate si calcolavano solo dopo una risposta. La condizione
    dei dati del firmatario sopra le opzioni, coperta dal firmatario indicato nella richiesta,
    apriva il dialogo come domanda aperta;
  - Trapani run 3: il rilevatore dell'ADR-28 leggeva come decisione le parole che nominano il
    modulo stesso, presenti nella richiesta («compila la manifestazione di interesse»).
- **Decisione:**
  - a ogni turno le decisioni ancora scritte implicano di nuovo la ricevuta della propria clausola
    (`reimply_clauses`), come nel turno in cui sono state scritte; una decisione ritirata,
    rifiutata o non scritta non implica nulla, e una clausola esclusa dall'utente non si riapre;
  - un'istruzione libera si prova sulla risposta verificata dal controllo
    (`instruction_verified`): il tratto letterale che contiene le stesse frasi è la stessa
    istruzione;
  - lo stesso passaggio delle ricevute implicate di ogni turno (`imply_all`) gira anche prima
    della prima domanda, dopo le ricevute della richiesta (`imply_before_first_question`); ciò che
    copre si annuncia alla prima risposta, come in ogni turno;
  - per il rilevatore, le coppie di parole dei paragrafi che precedono la prima destinazione del
    modulo (titolo, destinatario, oggetto) non indicano una decisione (`form_heading`), salvo il
    paragrafo che contiene la clausola stessa.
- **Conseguenze:** le designazioni registrate si scrivono anche quando la derivazione ancora una
  condizione alla loro clausola; meno domande in apertura su ciò che la richiesta già copre. Una
  scelta scritta con le stesse parole del titolo del modulo non viene più proposta come già data:
  la domanda resta aperta, come in v6.
- **Limite noto (non corretto):** per una decisione, la condizione ancorata alla sua stessa
  clausola arriva al controllo di pertinenza come condizione «non confermata», e il controllo può
  respingere la risposta per ambito ambiguo (Minervino v6.1 run 2). La correzione proposta
  (presentarla come risolta dalla risposta) non è applicata: nasce da una sola run e l'effetto
  dipende dal giudizio del modello.
- **Stato:** in vigore dal profilo `sezioni-2026-12-17`.

### ADR-30. Dialogo a schede

- **Data:** 22 dicembre 2026. Versione successiva alla misura: i risultati della tesi restano
  riferiti a `v6-finale`.
- **Contesto:** nelle 30 run di sviluppo salvate un turno costa in media 3,0 chiamate al modello e
  5,9 s, e 0,7 risposte valide per compilazione vengono rifiutate. Quasi tutte (16 su 22) sono
  autorizzazioni impossibili da dare: la domanda viene accorciata per l'utente e poi confrontata
  con quella intera. Tabella e cause in `docs/DIAGNOSI-DIALOGO-V7.md`.
- **Decisione:**
  - una sessione nuova riceve `dialogo_a_schede`; con `MAPI_DIALOGO_A_SCHEDE=0` il dialogo è
    quello di v6, e le sessioni esistenti non cambiano. Fino al 28 dicembre era il contrario:
    acceso solo con `MAPI_DIALOGO_A_SCHEDE=1`;
  - le domande aperte sono dati (`global_compilation.schede`): tipo, etichetta, opzioni con id,
    clausola intera, campi sbloccati, valore proposto con la fonte; al massimo cinque per volta,
    prima quelle che sbloccano più campi;
  - `POST …/risposte` accetta più risposte in un invio e le controlla senza modello (id, opzione,
    formato); se una non va, nulla si salva e l'errore torna accanto alla sua domanda. Le ricevute
    sono le stesse della chat, con prova `STRUCTURED_ANSWER`;
  - le domande rimaste si ricalcolano una volta sola; una domanda decisa torna solo se l'utente
    la riapre, e «Lascia vuoto» è una decisione;
  - una dichiarazione mostra la clausola intera, non è mai preselezionata e non c'è un «accetta
    tutto»; il testo libero passa ancora dal router e dalla guardia;
  - `POST …/bozza` esporta in ogni momento, sempre come bozza.
- **Difetti della v6 trovati, corretti solo a flag acceso.** Restano in `v6-finale`, in v6.0.1 e a
  flag spento, dove il comportamento non doveva cambiare:
  - le autorizzazioni non si possono dare (sopra);
  - i professionisti designati e la loro casella possono risultare registrati e non finire nella
    bozza. Succede quando l'analisi mette quelle righe sotto una condizione della loro stessa
    clausola («in caso di conferimento dell'incarico…»): la conferma implicita data dalla risposta
    si perde al ricalcolo (`imply_label_receipts`). Condizione presente in 3 delle 5 run v6.1 di
    Minervino (2, 3 e 5), tutte e tre senza esecutori. È emerso nella prima run reale con la
    scheda; ora `imply_decided` ricrea la conferma a ogni ricalcolo.
- **Misura (22 dicembre 2026, DeepSeek ufficiale, stesso copione):** una run per caso a flag
  spento; a flag acceso la run dopo la correzione delle designazioni.

  | | Minervino spento | Minervino acceso | Cesano spento | Cesano acceso |
  |---|---|---|---|---|
  | Turni dell'utente (bozza compresa) | 3 | 3 | 3 | 2 |
  | Risposte valide rifiutate | 1 | 0 | 2 | 0 |
  | Chiamate LLM nel dialogo | 11 | 0 | 9 | 0 |
  | Attesa nel dialogo (s) | 35,5 | 6,4 | 12,8 | 1,1 |
  | Campi compilati | 66 | 67 | 4 | 5 |
  | Errati / indebiti | 3 / 0 | 3 / 0 | 0 / 0 | 0 / 0 |
  | F1 | 0,947 | 0,955 | 0,471 | 0,556 |

  L'attesa è quella delle risposte e della bozza; a flag spento si aggiunge il narratore, circa 5 s
  a Minervino e 2 s a Cesano. Con una sola run per caso le differenze di campi e F1 rientrano
  nella variabilità dell'analisi: il campo in più di Minervino e la casella in più di Cesano non
  vengono dalla scheda. I 3 errati di Minervino sono i nomi designati, che il gold vuole con titolo
  e prestazioni. La prima run di Minervino a flag acceso, prima della correzione, aveva perso
  esecutori e casella (60 campi). Costo totale delle sei run: 0,74 $.
- **Correzioni del 26 dicembre, dopo la prova dell'utente su Cesano.** Grafica confermata, domande
  no. Un giro solo, senza regole legate a un modulo e senza toccare analisi, verifica e gold:
  - *domande e clausola* (`compilation_card_text.py`): ogni domanda dice che cosa serve, a partire
    dal tipo di dato e non dall'etichetta; la clausola mostra ogni spazio come `____` ed evidenzia
    quello in questione. Prima due etichette divise solo da spazi finivano attaccate;
  - *firmatario* (`compilation_card_signer.py`): persone delle fonti con un ruolo valido oggi, o
    alla data indicata dall'utente, con ruolo e fonte, più «Altra persona»; nessuna preselezionata.
    Dopo la scelta un solo riquadro mostra i dati che si scrivono, modificabili, e i campi senza
    dato. Un valore lasciato com'è conserva la fonte; uno cambiato o aggiunto è USER;
  - *alternative* (`compilation_card_options.py`): le opzioni di un gruppo sono una domanda sola. La
    scelta decide anche le condizioni che dicono «questa opzione» e il dato documentato stampato
    accanto. **Deroga a V14 e ADR-12, solo a flag acceso:** la scelta esplicita di quell'opzione,
    che mostra il dato, vale come assenso. Se il testo dichiara o attesta qualcosa, l'assenso
    separato resta;
  - *«Autorizzi questa dichiarazione?»* compare solo per dichiarazioni e attestazioni, con la
    clausola intera; le altre conferme chiedono se la voce vale;
  - *data*: oggi è una proposta, scritta solo dopo la conferma;
  - *contatore*: compilati, da decidere, lasciati vuoti dall'utente, senza dato nelle fonti, non
    ancora chiesti; ogni campo sta in una voce sola. Le categorie di servizi mai chieste si offrono
    in gruppi facoltativi a scelta multipla.
- **Limite dell'analisi, al 26 dicembre.** Nella riga del firmatario di Cesano 7 dati su 15 (studio,
  partita IVA, recapiti) esistono nelle fonti ma sono dell'azienda: l'analisi non li propone, o la
  verifica del soggetto li respinge. La scheda li mostrava senza dato; ora li propone (regola 2).
- **Misura del 26 dicembre (una run per caso, stesso copione, 0,26 $ in tutto):** a confronto con
  la run a flag spento del 22 dicembre.

  | | Minervino spento | Minervino acceso | Cesano spento | Cesano acceso |
  |---|---|---|---|---|
  | Precision | 0,955 | 0,940 | 1,000 | 1,000 |
  | Recall | 0,940 | 0,940 | 0,308 | 0,385 |
  | F1 | 0,947 | 0,940 | 0,471 | 0,556 |
  | Errati / indebiti | 3 / 0 | 4 / 0 | 0 / 0 | 0 / 0 |
  | Turni (bozza compresa) | 3 | 3 | 3 | 3 |
  | Attesa nel dialogo (s) | 35,5 | 5,5 | 12,8 | 1,2 |

  Con una run per caso le differenze di F1 rientrano nella variabilità dell'analisi. Il quarto
  errato di Minervino è «ingegnere» con la minuscola, scritto dall'analisi; gli altri tre sono i nomi
  designati, come prima. A Cesano un turno è un invio respinto per un errore dell'operatore
  automatico (dati aggiuntivi su un sì/no), poi corretto nel laboratorio.
- **Limite emerso nella misura.** Le sei forme di partecipazione di Cesano diventano una domanda
  sola quando l'analisi le riconosce come gruppo: succede in 8 delle 19 run da v6 in poi. Quando
  manca, la scheda chiede «Questa voce del modulo vale per voi?» per la sola opzione con un dato;
  il sì scriveva la denominazione e non spuntava la casella. La causa resta nell'analisi; dal 28
  dicembre il sì spunta anche la casella (regola 1).
- **Due regole del 28 dicembre, decise dall'utente.** Solo a flag acceso, senza toccare analisi,
  verifica delle fonti e gold, e senza riferimenti a un modulo:
  1. *Voce con casella fuori da un gruppo riconosciuto* (`compilation_card_voices.py`). Una riga con
     una sola casella, che non dichiara e non impegna, è una domanda sola. La scheda dice prima del
     clic che cosa succede: «Sì: spunto «…» e scrivo …», «No: non spunto la casella e non scrivo
     niente». Il Sì spunta la casella (USER, decisione ADR-26) e scrive il dato collegato, che resta
     SOURCE. Ogni voce aspetta il proprio Sì: quello dato a un'altra voce della stessa società non
     vale per lei. Con più Sì nello stesso elenco nulla si salva finché l'utente non conferma che
     valgono insieme. Le dichiarazioni vere restano con la loro autorizzazione. Vale per la scheda:
     un «sì» scritto in chat scrive il dato e non spunta la casella.
  2. *Dati della società nella clausola del firmatario* (`compilation_card_company.py`). Se chi firma
     agisce per la società, un solo riquadro propone i valori della società letti nelle fonti (sede o
     studio, recapiti, partita IVA), modificabili e con la fonte. Si scrivono solo dopo il Sì: il
     valore resta SOURCE, la conferma è USER, un valore corretto è USER. Mai nascita, residenza,
     codice fiscale, albo o posizioni previdenziali; mai se chi firma agisce in proprio, se le fonti
     nominano più società o se due fonti danno valori diversi. Se cambia il firmatario o la forma di
     partecipazione, la conferma decade. Il rifiuto della verifica del soggetto resta nell'audit. La
     conferma si dà solo dalla scheda, non dalla chat.
- **Misura del 28 dicembre (una run per caso, commit `5e145d6`, 0,27 $ in tutto):**

  | | Minervino acceso | Cesano acceso |
  |---|---|---|
  | Precision | 0,955 | 1,000 |
  | Recall | 0,940 | 1,000 |
  | F1 | 0,947 | 1,000 |
  | Errati / indebiti | 3 / 0 | 0 / 0 |
  | Turni (bozza compresa) | 3 | 2 |

  Cesano ha tutti i 13 valori attesi: nessuno mancante. I 7 in più rispetto al 26 dicembre sono i
  dati della società (regola 2); l'operatore automatico risponde Sì perché la richiesta dice di
  usare i dati documentati. A Minervino gli errati sono i tre nomi designati, come prima, e manca la
  provincia della sede. Una run per caso non misura la variabilità dell'analisi. In queste due run
  l'analisi ha riconosciuto il gruppo, quindi la regola 1 non è scattata: l'ha verificata una
  ripetizione senza modello su 13 analisi di Cesano già salvate. È scattata in 9; la bozza ha tutti
  e 13 i valori in 11 casi, negli altri due mancano luogo e data di nascita del firmatario. Nessun
  valore fuori da quelli attesi.
- **Otto test browser fallivano già prima di v7** (al commit `9b775e4`, su desktop e mobile). Non
  riguardano le schede e non sono stati corretti. Causa di ciascuno:

  | Test | Causa |
  |---|---|
  | `ai-providers` (scelta del servizio) | Il finto server risponde `[]` anche alle impostazioni di ricerca: il pannello aggiunto dopo legge un campo che manca e la pagina cade |
  | `ai-settings` (modelli e scelta del progetto) | Crea un progetto sul backend vero: senza backend acceso si ferma; con uno isolato passa |
  | `compilation-clarifications` (chiarimenti raggruppati) | Cerca il riquadro `.compilation-question`, tolto il 10 ottobre quando le domande sono passate nella chat |
  | `visual`: flusso del progetto | Vuole i progetti dimostrativi del backend e poi il vecchio testo d'aiuto della chat, cambiato il 7 ottobre |
  | `visual`: fonti Markdown nel contesto | Si aspetta il limite di 4000 caratteri nel campo della chat, tolto il 14 dicembre |
  | `visual`: eliminazione del progetto | Apre un progetto dimostrativo del backend vero: con un backend isolato passa |
  | `visual`: revisione del documento | Come sopra: passa con i dati dimostrativi |
  | `visual`: conversazione senza fonti | Cerca la chat con il vecchio testo d'aiuto, cambiato il 7 ottobre |
- **Unione in `v6` (28 dicembre 2026, tag `v7`).** Questa decisione era l'ADR-29 del branch
  `v7-dialogo`; quel numero in `v6` è delle ricevute implicate, quindi è diventata ADR-30.
  `v7-dialogo` partiva da v6.0.1 (motore v6.1), `v6` ha il profilo `sezioni-2026-12-17` (v6.2):
  il tag `v7` unisce i due e il percorso delle schede usa ora lo stesso passaggio delle ricevute
  implicate dell'ADR-29 (`imply_all`). Le run del 22, 26 e 28 dicembre sono state fatte **prima**
  dell'unione, sul motore v6.1: non misurano il tag `v7`, che è verificato solo dai test.
- **Stato:** in vigore dal tag `v7`, acceso di default. Le valutazioni della tesi restano riferite
  al tag `v6-finale`.

### Decisioni minori

| Decisione | Data | Note |
|---|---|---|
| SQLite e FTS5 come archivio e ricerca predefinita | ago 2026 | Funziona senza servizi esterni |
| Qdrant e LangChain per la ricerca semantica | 30 set | Motivazione della scelta: non documentato |
| BGE-M3 come embedding predefinito | 1 ott | Motivazione: non documentato. Cambiare modello richiede un nuovo indice |
| Moduli archiviati con ruolo `form`, separati dalle fonti | 3 ott | Un modulo non è mai una prova |
| Bersagli `form`/`source`/`mixed` nella chat | ott (giorno non verificato) | Contesti separati fino alla risposta |
| Rimozione della compilazione a gruppi e delle riparazioni automatiche | 4 ott | Un solo percorso |
| Rimozione della API DOCX a chiamata unica | 9 ott | Restano storico e download |
| Instradamento semantico unico per chat e compilazione (`TurnPlan`) | 10 ott | Niente secondo classificatore |
| Selezione dei documenti con `@` | ott (giorno non verificato) | Un riferimento alla volta; un originale per sessione |
| Chiavi AI configurate dall'interfaccia e salvate cifrate | 26 set (cifratura: data non verificata) | `.env` non necessario |
| Profilo di compilazione con flag di revisione per sessione | 24 ott | Le vecchie sessioni non migrano; interruttore di emergenza |
| Un solo nuovo tentativo del narratore, poi sintesi ridotta | ott (candidata del 23 ott non adottata subito; adozione: data non verificata) | Limita i costi dei guasti |
| Report con un esito strutturato per destinazione | 30 ott | Base della valutazione per campo |
| Ogni sospensione ha una causa verificabile e una via di risoluzione | 30 ott | |
| Rimozione dall'interfaccia dell'interruttore del ragionamento | 11 nov | Il profilo decide |
| Riga d'avviso di bozza non verificata in testa a ogni export | non documentato | La valutazione la esclude dal testo |
| Niente OCR; intestazioni e piè di pagina non letti | non documentato | Limite dichiarato nel README |
| Mappa graphify limitata a `backend/app` e `frontend/src` | 28 ott | Strumento di sviluppo |
| Promozioni con tag e ripristino in un comando | 31 ott, 11 nov | R2, R3, R3.1 |
| BLEU sulle sezioni compilate | 11 nov | Metrica proposta dal relatore (`relazioni.md`) |
| Caselle nel punteggio del gold | dic | Su richiesta dei relatori |
| Gold mai modificati; varianti in file di equivalenze separati; errata V1.1 | 11 dic | Decisione dell'utente; l'errata è documentata in `ERRATA-V1.1.md` |
| Valutazione solo con l'API ufficiale DeepSeek | 11 dic | Decisione dell'utente |

---

## 6. Protocollo di valutazione

### 6.1 Casi e gold

- **Minervino V1** (congelato il 16 ottobre, `demo-documents/benchmark-minervino/v1/`):
  - modulo reale, azienda fittizia, fonti, copione delle risposte e gold in Word e JSON;
  - il gold è fissato prima delle esecuzioni e non entra mai nei prompt né nell'indice;
  - le misure sono separate per tipo: copertura SOURCE e USER, preferenze, controlli nativi, vuoti
    corretti, dialogo, provenienza, layout, risorse.
- **Gold benchmark V1** (sei casi, ricevuto l'11 dicembre come archivio):
  - gold autoriali scritti a mano: valori, provenienza, citazioni e motivo di ogni vuoto;
  - un generatore produce `gold.json`, `gold.docx` e l'inventario usando il parser
    dell'applicazione, così ogni gold copre esattamente i candidati del catalogo;
  - ogni citazione è verificata alla lettera durante la generazione.
- **Equivalenze dichiarate** in file separati per caso. L'errata V1.1 dell'11 dicembre armonizza
  due varianti incoerenti fra i casi. Il gold resta invariato.
- **Esperimenti precedenti:** «Labirinto V1» (regressione congelata) e un set dedicato alle
  caselle (13 ottobre). Quest'ultimo è dichiarato nei documenti come esperimenti successivi sullo
  stesso set, **non** come valutazione su dati mai visti.

### 6.2 Copione, operatore e checkpoint

**Copione** (`risposte-user.json`). Contiene la richiesta iniziale e le voci di risposta, ognuna
con un «quando» e un testo. Il file intero non va mai al modello.

**Operatore:**

- in origine era una persona che, nell'interfaccia, rispondeva solo con la voce pertinente copiata
  senza modifiche, senza suggerire dati saltati;
- dall'11 dicembre è un operatore automatico (`laboratorio/esegui_api.py`): un LLM che vede solo
  id e «quando» delle voci e il messaggio del sistema, e sceglie le voci;
- al motore arriva solo il testo delle voci scelte;
- se nessuna voce corrisponde si chiede l'export.

**Checkpoint:**

- **T0:** analisi iniziale conclusa, prima di qualunque risposta;
- **T1:** ultimo stato stabile prima dell'export;
- **T2:** export.

Un export fallito non si ritenta.

**Isolamento:** ogni run usa un progetto, un database, un archivio e una knowledge propri. Il
driver carica solo i file autorizzati dal manifest del caso, con verifica dello sha256, e registra
l'impronta del codice dell'app.

### 6.3 Metriche

- **Per campo:** confronto fra i valori scritti (dal report della bozza) e il gold, tramite
  l'allineamento gold → catalogo. Esiti:
  - corretto: TP;
  - errato: FP + FN;
  - mancante: FN;
  - indebito, cioè scritto dove il gold vuole vuoto: FP;
  - vuoto corretto: non entra nel calcolo.
- **P, R, F1:**
  - **rigorosa:** uguaglianza dopo la compressione degli spazi;
  - **con equivalenze:** regole dichiarate dal gold. Le maiuscole contano; nessuna tolleranza su
    soggetto, ruolo o identificativi;
  - anche per tipo (testi, preferenze, caselle);
  - la precision non definita (il sistema non scrive nulla) vale «–».
- **BLEU e chrF sulle sezioni compilate:**
  - procedura concordata con il relatore, con sacreBLEU;
  - pavimento del modulo vuoto (`bleu_vuoto`) e guadagno rispetto a esso;
  - variante estesa ai paragrafi modificati fuori dal gold;
  - la riga d'avviso dell'app esclusa.
- **BLEU e chrF sui soli valori** (`bleu_campi`, `chrf_campi`).
- **Vuoti rispettati e indebiti**, per provenienza del gold.
- **Dialogo e risorse:**
  - dialogo: argomenti chiesti, ripetizioni, risposte rifiutate;
  - token, tempi per fase e costo stimato.
- **Aggregati** (`analisi.py`): media, deviazione standard, mediana e intervallo di F1, P e R per
  serie e caso; F1 macro e micro; intervallo di confidenza bootstrap al 95% con almeno 3 run per
  caso; segnalazione delle run parallele.

### 6.4 Serie di run

L'11 dicembre sono state fatte 28 run su quattro casi piccoli, divise in cinque serie:

- baseline;
- ragionamento spento;
- v2, v3 e v4, con correzioni introdotte fra una serie e l'altra.

Ogni run registra l'impronta del codice. Solo la baseline è sequenziale: le altre sono state
eseguite in parallelo, quindi i loro tempi non sono confrontabili. Risultati in `storico.csv`
(equivalenze V1) e `storico-v1.1.csv` (V1 e V1.1).

### 6.5 Sviluppo e test

**Una separazione effettiva non esiste.**

- `PIANO.md` (14 dicembre) propone quattro casi di sviluppo e due di test, Minervino e Catanzaro.
- La verifica del 14 dicembre (`valutazione sperimentale/RECAP-2026-12-14.md`) mostra che entrambi
  sono stati usati nello sviluppo del motore fra ottobre e novembre.
- Le correzioni dell'11 dicembre sono nate e sono state misurate sugli stessi casi di sviluppo.

I numeri disponibili sono quindi misure di sviluppo, non stime di generalizzazione.

Il 18 dicembre è stata fatta una misura su un set di test separato (sezione 6.6).

### 6.6 Misura finale sul set di test (18 dicembre 2026)

- **Motore:** tag `v6-finale`, annotato su `rilascio/v6.1`, commit
  a2cfb39d7d887bccb134e5ba8f6223a243e70305 (impronta f8cb5dfb0e6b), confrontato con
  `v4-misurato`. È una misura unica: il motore non cambia in base ai risultati.
- **Set:** quattro moduli di due enti mai usati nello sviluppo (Marina Militare, Allegati 1–3;
  Politecnico di Milano), con gold scritti prima delle run da un'altra persona. Il set resta
  fuori dal repository.
- **Protocollo:** stesso operatore automatico, stesso valutatore e stesse schede aziendali dei
  casi di sviluppo; nessun avviso; copioni del set senza l'errata del 16 dicembre. Le destinazioni
  ambigue (`not_scored`) sono escluse da TP, FP e FN. Si usano solo le equivalenze generali.

Sintesi:

1. 40 run (5 per caso e versione) con v6-finale e v4, a 2,48 $ con le tariffe di punta del
   laboratorio. Le run si sono svolte in fascia off-peak.
2. F1 macro sui tre casi con valori attesi: v6-finale 0,506, v4 0,404. La differenza è +0,102, con
   IC 95% bootstrap da −0,001 a +0,230: non è significativa. Nello sviluppo i valori erano 0,836 e
   0,775.
3. v6-finale è migliore sui due moduli Marina con valori attesi (+0,281 e +0,125, IC lontani dallo
   zero). Sul Politecnico entrambe le versioni sono bimodali: una sola domanda di conferma blocca
   tutti i dati.
4. Nessun valore indebito in 39 run esportate su 40; sul modulo da lasciare vuoto tutte le
   destinazioni sono rispettate. Il limite è la recall, non la precisione: la verifica del soggetto
   scarta dati veri.
5. Un'eccezione del motore (KeyError nel recupero fattuale) ha interrotto 1 run su 20 di
   v6-finale. Report fuori Git in `valutazione sperimentale/test-terzi/REPORT.md`.
6. **v6.0.1 (21/12/2026).** Il KeyError, emerso nella misura finale, è stato corretto dopo, nel tag
   `v6.0.1` (commit 2e829e6 sopra `v6-finale`, con un test che riproduce il caso). Le run del set
   non sono state ripetute con questa versione: i risultati del test restano riferiti a v6-finale.
7. **Sensibilità post-hoc (22/12/2026), separata dalla misura.** Su Politecnico, con il copione del set
   più la voce «decisione già comunicata» (deviazione del simulatore, non del motore), 5+5 run danno
   F1 0,823 per v6-finale e 0,159 per v4. La F1 macro ricalcolata è 0,724 contro 0,368, con
   differenza +0,356 (IC +0,293 … +0,415). La voce è servita in 2 run su 5 di v6-finale; nelle
   altre il sistema non ha chiesto conferme. La misura principale non cambia.

### 6.7 Valutazione della chat RAG (29 dicembre 2026)

- **Domanda:** quale ricerca trova meglio i passaggi giusti, tra parole chiave (BM25 su FTS5), densa
  (BGE-M3 su Qdrant) e ibrida (RRF).
- **Set:** `rag-v1`, congelato il 18 dicembre: 39 domande (26 esatte, 6 descrittive, 3 multi-fonte, 4
  senza risposta) su 8 documenti. Set, regole, motore e misure erano fissati prima delle run
  (branch `valutazione-rag`, commit `b6f0ed1`); un solo giro, 0,64 $.
- **Risposte:** endpoint di produzione, con gli stessi piani del router per le tre configurazioni.

| Configurazione | recall@1 | recall@3 | recall@5 | recall@10 | MRR |
|---|---:|---:|---:|---:|---:|
| BM25 | 0,571 | 0,743 | 0,800 | 0,829 | 0,661 |
| Denso | 0,429 | 0,571 | 0,600 | 0,629 | 0,512 |
| Ibrido | 0,514 | 0,686 | 0,714 | 0,771 | 0,611 |

1. L'ibrido non migliora il BM25: differenza di MRR −0,051, IC 95% da −0,162 a +0,052. Nessuna misura
   esclude lo zero.
2. Il BM25 va meglio sulle domande esatte (MRR 0,766), il denso sulle descrittive (0,667), che però
   sono 6. Il set favorisce il BM25, come dichiarato nel suo LEGGIMI.
3. Alle 4 domande senza risposta il sistema dichiara sempre che il dato manca, 12 risposte su 12.
4. RAGAS (giudice DeepSeek, misura secondaria) dà valori vicini: faithfulness 0,932, 0,926 e 0,951.
5. **Analisi post-hoc, separata.** Il rinvio dei frammenti adiacenti, passo dell'app comune alle tre
   configurazioni, toglie dai primi dieci 6 domande al denso, 5 all'ibrido e 1 al BM25. Senza quel
   passo l'ibrido ha recall@10 0,914 contro 0,857, con IC che tocca lo zero: la conclusione non cambia.

La ricerca predefinita resta quella di prima. Rapporto e tabelle, anche in LaTeX, in
`valutazione sperimentale/rag/`; domande, top-10 e risposte nell'archivio privato.

### 6.8 Esperimento aggiuntivo: domande naturali (29 dicembre 2026)

- **Successivo alla misura 6.7, di cui conosceva i risultati.** La 6.7 resta la principale e non è
  stata modificata.
- **Domanda:** il vantaggio del BM25 dipende dalle parole delle domande v1, scritte leggendo i
  documenti?
- **Set:** `rag-v2-naturali`, le stesse 35 domande con risposta riscritte come le farebbe un utente.
  Stessi passaggi, indice, motori ed etichette. Solo ricerca, un giro, 0,006 $. Protocollo e codice a
  commit prima delle run (`ac3cbd9`).
- **Due percorsi:** la domanda al motore com'è, che è ciò che misurava la 6.7, e il percorso dell'app,
  con le ricerche scritte dal router.

| MRR | v1 senza riscrittura | v2 senza riscrittura | v1 con riscrittura | v2 con riscrittura |
|---|---:|---:|---:|---:|
| BM25 | 0,661 | 0,213 | 0,592 | 0,385 |
| Denso | 0,512 | 0,375 | 0,547 | 0,420 |
| Ibrido | 0,611 | 0,319 | 0,590 | 0,425 |

1. Con le domande naturali, senza riscrittura, il BM25 perde 0,448 di MRR (IC 95% da −0,588 a −0,301)
   e l'ordine si rovescia: denso meno BM25 +0,162 (IC da +0,033 a +0,294).
2. Nel percorso dell'app nessuna differenza tra motori sulle v2 esclude lo zero.
3. In quel percorso recall@10 sta tra 0,600 e 0,657. Tre domande naturali su 35 ricevono una risposta
   diretta dal router, senza ricerca nelle fonti: difetto annotato, non corretto.
4. Limiti: le domande sono state scritte da un assistente AI e riviste dal candidato, sono 35, e gli
   intervalli non sono corretti per i confronti multipli.

App, motori e domande non sono stati cambiati in base ai risultati. Dettagli nella sezione separata di
`valutazione sperimentale/rag/REPORT.md`.

---

## 7. Limiti noti e lavori futuri

1. **KB più grande del contesto.** Oltre 100.000 caratteri di fonti la compilazione si ferma. Per
   KB reali servirebbe una selezione delle fonti, da valutare con lo stesso protocollo.
2. **RAG non valutato nella compilazione.**
   - Il RAG c'è nella chat, ma la compilazione non lo usa.
   - Il recupero della chat è stato valutato una volta sola, su 39 domande e 8 documenti (sezione
     6.7). Restano da provare corpus più grandi e più domande descrittive e multi-fonte.
   - Con domande scritte in modo naturale il recupero è debole con ogni motore (sezione 6.8): servono
     domande raccolte da utenti veri prima di scegliere un motore.
3. **Moduli con caselle disegnate come testo, simboli o immagini:** non compilabili (ADR-11).
   Niente OCR; intestazioni e piè di pagina non letti.
4. **Generalizzazione a moduli nuovi.**
   - Alcune regole di verifica e di dialogo sono nate su moduli, fonti e formulazioni della
     richiesta usati in sviluppo.
   - Servono moduli di enti diversi mai visti, con gold congelato prima delle run e motore
     congelato prima di sceglierli.
   - Servono anche prove con un'altra azienda fittizia e con richieste iniziali parafrasate.
5. **Regole di progetto che limitano la copertura** (ADR-14, ADR-15, ADR-16): decisioni aperte.
6. **Solidità statistica.** Le serie dell'11 dicembre hanno 1–2 run per caso; servono almeno 5
   run per caso, sequenziali, su codice congelato.
7. **Riproducibilità.**
   - Il motore valutato l'11 dicembre è nel working tree, non in un commit.
   - Il laboratorio di valutazione è quasi tutto fuori da Git.
   - Le tariffe usate per i costi non vengono registrate nelle run.
8. **Dipendenza da un solo modello:** tutte le misure reali recenti usano DeepSeek.
9. **Gold e parser.** Il gold è generato con il parser dell'app, quindi un errore del parser non
   compare nelle metriche.
10. **Operatività.** Mancano autenticazione e CI versionata. Dopo un crash il lease blocca la
    sessione per 25–34 minuti. Un solo originale per sessione.

---

## 8. Glossario

| Termine | Significato |
|---|---|
| **FORM / SOURCE / USER** | Le tre autorità: il modulo (cosa si chiede), le fonti (fatti documentati), l'utente (decisioni della pratica) |
| **KB aziendale / generale** | Basi di conoscenza globali, condivise da tutti i progetti; categorie `company` e `general` |
| **Scope** | Corpus di provenienza di una fonte: `project:<id>` oppure `global` |
| **Catalogo** | Rappresentazione strutturale JSON del DOCX: blocchi, paragrafi, tabelle, candidati e contesti |
| **Candidato / destinazione** | Posizione compilabile del modulo (testo o casella), con un ID stabile per lo stesso originale |
| **Slot** | Segnaposto all'interno di un paragrafo o di una cella; in dialogo, anche la domanda attiva a cui una risposta può riferirsi |
| **Contesto** | Testo del modulo che circonda un candidato e ne indica il significato |
| **Sessione di compilazione** | Stato persistente di una compilazione: originale, hash, proposte, ricevute, revisioni |
| **Profilo di compilazione** | Insieme di flag di revisione che fissa le regole di una sessione (attuale: `sezioni-2026-11-05`) |
| **Segmento / sezione** | Parte del catalogo analizzata in una chiamata, con il modulo intero come contesto |
| **Proposta** | Ciò che il modello suggerisce: fatti, legami, condizioni, gruppi, valori con citazioni |
| **Fatto** | Dato attribuito a un soggetto, con citazione letterale di una fonte |
| **Legame (binding)** | Associazione fra un soggetto o ruolo delle fonti e una destinazione del modulo |
| **Condizione / applicabilità** | Requisito di un ramo condizionato del modulo che deve risultare vero perché un ramo si compili |
| **Gruppo di scelta** | Insieme di opzioni del modulo (caselle) con cardinalità: una o più scelte |
| **Ricevuta** | Registrazione verificata di una risposta o decisione dell'utente, con l'estratto letterale |
| **Registro delle decisioni iniziali** | Passo che cerca nella richiesta iniziale le decisioni già prese e le registra come ricevute dopo la guardia |
| **Guardia** | Verifica semantica indipendente che una risposta dell'utente riguardi davvero la domanda attiva |
| **Narratore** | Chiamata che riassume lo stato all'utente e pone le domande ammesse |
| **Sospensione (hold)** | Proposta trattenuta per un dubbio con causa verificabile, risolvibile dall'utente |
| **Consenso procedurale / autorizzazione** | Assenso esplicito dell'utente a una dichiarazione o clausola d'opzione prima di scriverne i dati |
| **Bozza parziale / export** | DOCX generato su richiesta esplicita con i soli valori ammessi; sempre da rivedere |
| **Report** | File che accompagna la bozza con l'esito di ogni destinazione |
| **Lease** | Blocco temporaneo che impedisce modifiche concorrenti a una sessione |
| **Gold** | Risultato atteso di un caso, in Word e JSON, scritto prima delle esecuzioni |
| **Allineamento** | Corrispondenza fra gli ID del gold e quelli del catalogo |
| **Equivalenze** | Varianti accettate per un campo, dichiarate dal gold in un file separato; **errata V1.1**: correzione delle loro incoerenze |
| **Copione** | Voci di risposta dell'utente simulato, ognuna con il «quando» usarla |
| **Operatore** | Chi sceglie le voci del copione durante una run: una persona o, dall'11 dicembre, un LLM che vede solo i «quando» |
| **Checkpoint T0/T1/T2** | Analisi iniziale conclusa / ultimo stato prima dell'export / export |
| **SOURCE** (provenienza del gold) | Valore atteso documentato nelle fonti |
| **SOURCE_GAP** | Dato richiesto dal ramo scelto ma assente dalle fonti: atteso vuoto, un valore scritto è un falso positivo |
| **FORM** | Campo a compilazione manuale secondo il modulo (per esempio la firma): atteso vuoto |
| **FORM+USER** | Campo di un ramo non applicabile per la scelta dell'utente: atteso vuoto |
| **USER** | Valore che arriva da una risposta dell'utente: atteso dopo la risposta |
| **USER_GROUP_EFFECT** | Stato di una casella che discende dalla scelta dell'utente in un gruppo (alternative escluse o incluse) |
| **NO_DECISION** | Scelta o attestazione non fornita nel perimetro del caso: atteso vuoto o non selezionato |
| **Corretto / errato / mancante / indebito / vuoto corretto** | Esiti per campo della valutazione (sezione 6.3) |
| **Vuoto rispettato** | Campo che il gold vuole vuoto e il sistema ha lasciato vuoto |
| **Serie / run** | Gruppo di esecuzioni con lo stesso codice / singola esecuzione completa, dalla richiesta all'export |
| **Impronta del codice (`codice_app`)** | sha256 dei file `backend/app/**/*.py` usati in una run, comprese le modifiche non committate |
| **R2, R3, R3.1** | Versioni promosse dell'app ordinaria (31 ottobre, 11 novembre) |
