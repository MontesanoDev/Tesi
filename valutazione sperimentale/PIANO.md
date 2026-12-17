# Piano dei prossimi esperimenti

Proposta del 14 dicembre 2026. **Nessuna run è stata lanciata**: si parte solo con la tua
conferma esplicita, una fase alla volta.

## 1. Casi di sviluppo e casi di test

**Divisione aggiornata il 15 dicembre 2026** (decisione dell'utente). Sostituisce la tabella
del 14 dicembre più sotto, che resta solo come storia.

| Ruolo | Casi | Uso |
|---|---|---|
| Sviluppo | i sei casi attuali: CRAA, Bella, Cesano, Trapani, Minervino, Catanzaro | diagnosi e correzioni del motore, a partire dai risultati di run ripetute |
| Validazione | un modulo sintetico e una seconda azienda (arriveranno più avanti) | vedere se le regole generalizzano; **non** si correggono le regole caso per caso |
| Test | moduli di enti terzi | misura unica sul rilascio finale della v6 (`v6-finale`), il 18 gennaio 2027 |

- Dal tag `rilascio/v6` in avanti non si fanno più prove dal vivo su Minervino. Nessuna regola
  nuova può nascere da una singola prova: ogni modifica parte dai risultati di run ripetute.
- Prossimo passo, solo dopo la conferma dell'utente: run di sviluppo `v4-misurato` contro
  `rilascio/v6`, 5 per caso, una alla volta.
- Le regole per i casi di test elencate sotto valgono ora per i moduli di enti terzi. Il set
  alla cieca lo prepara un'altra persona e non passa da Claude.

Tabella del 14 dicembre (superata):

| Ruolo | Casi | Campi nel gold | Uso |
|---|---|---|---|
| Sviluppo | CRAA, Bella, Cesano, Trapani | 51, 67, 88, 115 | diagnosi, correzioni del motore, scelta della configurazione |
| Test | Minervino, Catanzaro | 200 (v2), 307 | solo misura finale della configurazione congelata |

Regole per i casi di test:

- Non si guardano le loro uscite per correggere motore, prompt, validatori o profilo. Non si
  usano nemmeno per scegliere fra due configurazioni.
- Il loro gold, l'allineamento e le equivalenze si congelano **prima** della prima run. Ognuno
  viene registrato con lo sha256.
- Se dopo le run di test si cambia il motore, quelle run non valgono più come test. Il cambio
  va dichiarato nella tesi e i nuovi numeri sono di sviluppo.
- Un errore che emerge solo nel test si documenta come risultato. Non si corregge per poi
  rimisurare sullo stesso caso.

## 1-bis. Run di sviluppo del 15–16 dicembre 2026 (concluse)

**Concluse il 16 dicembre alle 19:07**, dopo la ricarica: 60 run valide, spesa stimata 4,62 $.
Rapporto: `analisi/sviluppo-2026-12-15/RAPPORTO.md`.

**Stato alle 19:07 del 15 dicembre (interruzione).** 22 run valide (11 per versione): Minervino 1, Trapani,
CRAA, Cesano e Bella 2, Catanzaro 2 senza export per il limite delle fonti (192 frammenti e
226.790 caratteri contro 96 e 100.000; il disciplinare da solo vale circa 149.000 caratteri).
Dalla run 23 l'API ha risposto 402 (credito esaurito): quelle 29 run non sono esiti del motore
e sono in `esecuzioni/archivio/sviluppo-credito-esaurito-2026-12-15/` (dati in
`backend/data/valutazione/archivio-credito-esaurito-2026-12-15/`). Spesa stimata delle run
valide: circa 1,5 $. Dopo la ricarica la serie riprende dalla run 23 con lo stesso comando
(`laboratorio/serie_sviluppo.py` salta le run già fatte e ora si ferma da solo su un 402).
Riepilogo provvisorio: `analisi/sviluppo-2026-12-15/`.


Confermate dall'utente il 15 dicembre: `v4-misurato` contro `rilascio/v6`, sei casi, 5 run per
caso, una alla volta (60 run). Impostazione:

- **motori:** worktree `/home/montesano/tesi-rilascio-v4` (tag `v4-misurato`, impronta
  `96bc27a1b858`, la stessa della serie v4 dell'11 dicembre) e `/home/montesano/tesi-rilascio-v6`
  (tag `rilascio/v6`, impronta `5f5087a34b76`). `esegui_api.py` sceglie il motore con
  `LAB_BACKEND` e rifiuta la run se l'impronta non è quella attesa (`--impronta`);
- **casi e gold:**
  - Minervino con il gold V2 (`casi/minervino-v2.json`, 200 destinazioni, senza le celle delle
    preferenze; stesse cinque fonti della V1);
  - Catanzaro preparato prima della prima run (fonti con bando e disciplinare, allineamento
    307/307, regole V1 dalle 5 note che dichiarano un'alternativa, poi l'errata V1.1; il file
    V1.1 precedente, con i soli campi dell'errata, è conservato in
    `casi/catanzaro-v1-equivalenze-solo-errata-2026-12-11.json`);
  - gli altri quattro casi invariati, equivalenze V1.1;
- **ordine:** a ogni giro i casi ruotano di una posizione e il motore che parte per primo si
  alterna (`laboratorio/serie_sviluppo.py`); al massimo 12 turni dell'operatore per run;
- **tetto:** la serie si ferma se la spesa reale arriva a 15 $ o se, dopo un giro, la proiezione
  lo supera. Stima iniziale: 6–11 $, 3,5–5 ore;
- **storico:** `storico-sviluppo.csv`; rivalutazione con `laboratorio/rivaluta.py --storico
  storico-sviluppo.csv --uscita storico-sviluppo-v1.1.csv --versioni V1.1 V1.2`; tabelle con
  `analisi.py --storico storico-sviluppo-v1.1.csv` e `laboratorio/rapporto_sviluppo.py`;
- **gruppi di campi:** `casi/gruppi-campi.json`, regole in `laboratorio/gruppi_campi.py`, fissate
  prima di vedere i risultati;
- **CRAA V1.2:** l'errata V1.2 non è nel repository. La colonna V1.2 si aggiunge rivalutando le
  stesse run quando il file `casi/craa-v1-equivalenze-v1.2.json` (o il gold V1.2) sarà
  disponibile: non servono run nuove.

Nessuna modifica al motore durante le run né dopo averne visto i risultati senza la conferma
dell'utente.

## 1-ter. v6.1 e run del 16 dicembre 2026

Decisioni dell'utente del 16 dicembre, prese dopo aver visto le 60 run:

- **v6.1 (ADR-28, tag `rilascio/v6.1`, profilo `sezioni-2026-12-16`):** una decisione già
  dichiarata nella richiesta iniziale e registrata non si chiede di nuovo; se il registro non
  l'ha colta, la domanda la propone come già indicata («Hai indicato «…» nella richiesta
  iniziale: confermi …?»). Test sintetici in `backend/tests/test_initial_request_v61.py`;
- **copione:** voce `decisione_gia_comunicata` per tutti i casi, aggiunta dopo aver visto gli
  output e valida per v4 e v6 (`gold-benchmark/ERRATA-COPIONE-2026-12-16.md`, copioni in
  `casi/copioni/`); l'operatore riceve il testo della richiesta iniziale solo con questi copioni;
- **equivalenze V1.3:** designazioni di Minervino V2 (persona attesa con tutte e sole le sue
  attività; titoli, ordine e connettivi liberi), `gold-benchmark/ERRATA-V1.3.md`; le 60 run
  rivalutate in `storico-sviluppo-v1.3.csv`, con la F1 rigorosa accanto;
- **CRAA V1.2:** il gold allegato non è arrivato; la colonna si aggiunge quando c'è il file;
- **Catanzaro solo bando:** `casi/catanzaro-v1-solo-bando.json` (fonti MAPI e bando, senza
  disciplinare, entro il limite di 96 frammenti e 100.000 caratteri), stesso gold e allineamento;
- **run:** `laboratorio/serie_sviluppo.py --giro 2026-12-16`: 5 run per caso di v6.1 su
  Minervino V2, Trapani, CRAA, Cesano, Bella e Catanzaro solo bando, più 5 run di v4 su
  Catanzaro solo bando (35 run, in sequenza); storico `storico-sviluppo-2026-12-16.csv`;
  tetto 6 $ (stima 4,3–5,2 $): la serie si ferma se la spesa più la run più cara vista finora lo
  supererebbe, o se la proiezione dopo 12 run lo supera;
- **rapporto:** `laboratorio/rapporto_sviluppo.py --equivalenze V1.3 --storico
  storico-sviluppo-v1.3.csv storico-sviluppo-2026-12-16-v1.3.csv --uscita
  analisi/sviluppo-2026-12-16`, con v4, v6 e v6.1 affiancate e le run che si aprono richiedendo
  una decisione già data (`apertura.md`).
- **esito (16/12, sera):** 35 run su 35 esportate, 4,31 $. Con V1.3, macro sui cinque casi
  comuni: v6.1 − v6 +0,114 [IC +0,040 … +0,197]; v6.1 − v4 +0,061 [+0,033 … +0,088] (sei casi).
  Run che si aprono con una decisione già data: v4 0/35, v6 10/30, v6.1 5/30 (4 aperte,
  1 proposta). Designazioni di Minervino vuote in 4 run v6.1 su 5 e condizione derivata «sopra le opzioni»
  senza ricevuta (Trapani run 1): diagnosi del 17/12 nel rapporto (la causa scritta il 16 era
  sbagliata, letta sul riassunto pubblico dello stato). Il confronto con v6 mescola motore e copione dell'errata.

## 1-quater. v6.2 e congelamento (deciso il 17 dicembre 2026)

- **v6.2:** correzioni generiche, con test sintetici, proposte dalla diagnosi sui dati salvati
  delle run del 16/12; si applicano solo dopo l'ok. Poi tag `rilascio/v6.2` e 5 run per caso sui
  sei casi (Catanzaro solo bando), in sequenza, tetto 6 $.
- **rapporto:** v4, v6.1 e v6.2 affiancate, con le stesse tabelle del 16/12 e la nota che la voce
  aggiunta al copione («decisione già comunicata») non tocca la v4, che non richiede le decisioni
  già date.
- **CRAA V1.2:** gold ricevuto il 17/12 (`gold-benchmark/craa-v1.2`); colonna V1.2 accanto a V1.1
  in ogni rapporto da qui in avanti.
- **congelamento:** dopo la v6.2 nessuna correzione sui casi di sviluppo. La versione migliore tra
  v6.1 e v6.2 diventa **v6-finale il 18 gennaio 2027**.
- **regola di scelta di v6-finale (fissata il 17/12/2026, prima delle run v6.2):**
  1. misura: F1 macro sui sei casi (Catanzaro solo bando), equivalenze V1.3 e, per CRAA, gold
     V1.2; differenza v6.2 − v6.1 con IC 95% bootstrap (10.000 ricampionamenti, seme 20261211);
  2. se l'IC della differenza non contiene lo zero, vince la versione con la F1 macro più alta;
  3. se lo contiene (differenza non significativa), vince la versione con meno valori indebiti
     (media per run sui sei casi);
  4. a parità di indebiti, quella con la deviazione standard media più bassa (media sui sei casi
     della deviazione standard della F1 per caso).
- **limite noto (correzione C, non applicata):** per una decisione, la condizione ancorata alla sua
  stessa clausola arriva al controllo di pertinenza come «non confermata» e il controllo può
  respingere la risposta (Minervino v6.1 run 2, designazioni). Proposta il 17/12, non applicata:
  nasce da una sola run e l'effetto dipende dal giudizio del modello.
- **esito (17/12/2026, dopo le 30 run v6.2):** regola applicata da
  `laboratorio/rapporto_sviluppo.py --scelta v6.1 v6.2`. F1 macro v6.1 0,836, v6.2 0,831;
  differenza −0,005, IC 95% −0,062 … +0,038 (contiene lo zero); indebiti 0 per entrambe; ds media
  v6.1 0,051, v6.2 0,071. **v6-finale = v6.1** (punto 4), da fissare il 18 gennaio 2027 sul commit
  di `rilascio/v6.1`. Rapporto: `analisi/sviluppo-2026-12-17/RAPPORTO.md` (fuori da Git).

## 2. Preparazione (senza run del motore)

1. **Regole di progetto A–D** (domande già aperte), da decidere guardando solo i casi di sviluppo:
   - A: checkbox della qualità del firmatario dalla richiesta iniziale;
   - B: decisioni sulle date mai scritte;
   - C: dati aziendali di Cesano sotto «Il sottoscritto»;
   - D: consenso CCIAA di CRAA.

   Ogni modifica al motore passa dalla suite del backend e da `graphify update .`.
2. **Minervino: v1 o v2.**
   - `casi/minervino-v1.json` usa il benchmark storico (267 destinazioni, protocollo diverso).
   - `gold-benchmark/minervino-v2` (200 campi, con l'avviso) segue le stesse convenzioni degli
     altri cinque casi.

   Consiglio la v2. Le servono il file del caso, le fonti (con l'avviso come P01),
   l'allineamento gold → catalogo e le equivalenze V1.1.
3. **Catanzaro.** Servono:
   - il file del caso;
   - le fonti, compresi bando e disciplinare;
   - l'allineamento;
   - le regole dalle 8 note del gold ancora da tradurre.

   `casi/catanzaro-v1-equivalenze.json` oggi contiene solo i 4 campi dell'errata V1.1.
   L'allineamento si verifica sul gold e sul catalogo del modulo, mai sulle uscite del motore.
4. **Storico.** Le run nuove vanno in `storico-v1.1.csv`, valutate con le equivalenze V1.1 e
   con le colonne nuove. `laboratorio/storico.py` oggi scrive in `storico.csv`, che resta
   chiuso alle 28 run del 9–11 dicembre: va adattato prima di partire.
5. **Controllo dell'impronta.** `esegui_api.py` deve rifiutare una run se l'impronta del codice
   non è quella congelata. Il controllo va aggiunto a `esegui_api.py`.

## 3. Configurazione finale congelata

Si congela dopo il punto 2 e prima di qualunque run finale. In un file `CONFIGURAZIONE.md` da creare, accanto alle
run, si registrano:

- **codice:**
  - `codice_app.sha256_backend_app`, l'impronta di tutti i `backend/app/**/*.py` già calcolata
    da `esegui_api.py`;
  - commit e branch;
  - un commit del motore prima del congelamento (lo faccio solo su tua richiesta);
- **profilo e modello:**
  - profilo di compilazione `sezioni-2026-11-05`;
  - modello `deepseek-flash` su api.deepseek.com;
  - `MAPI_ANALYSIS_THINKING` attivo;
  - ragionamento del registro: 45 s e 4096 token;
- **valutatore:**
  - commit del valutatore;
  - sha256 dei gold e dei file di equivalenze V1.1 dei sei casi;
- **tariffe:** quelle usate per il costo (stesse fonti della serie v4).

Ogni run riporta `codice_app` in `esecuzione.json`. Una run con impronta diversa è esclusa.

## 4. Run

- **5 run per caso**, quindi 20 di sviluppo e 10 di test. Con n = 5 `analisi.py` calcola l'IC 95%
  bootstrap della F1 per caso e per serie: oggi non si può calcolare, perché nessun caso ha 3 run.
- **Una alla volta.** Nessuna run parte prima che la precedente sia finita, così i tempi sono
  confrontabili. Si controlla con `in_parallelo = no` su tutte le righe della serie. Le serie
  pensiero-off, v2, v3 e v4 avevano 4–8 run sovrapposte, quindi i loro tempi non valgono come
  misura.
- **Ordine a rotazione**: CRAA, Bella, Cesano, Trapani, poi di nuovo da capo. Così lo stato
  dell'API e l'ora del giorno non pesano su un caso solo.
- **Prima le 20 di sviluppo, poi le 10 di test**, con il codice invariato fra le due fasi
  (stessa impronta).

## 5. Stima di costo e tempo

Basi della stima:

- costo e token: serie v4, $0,037–0,085 a run, media $0,060, circa 211k token;
- tempi: serie baseline, l'unica sequenziale, 106–182 s a run, media 134 s.

I casi di test sono 2–6 volte più grandi. Il costo dipende soprattutto dalle fonti (Trapani ha
115 campi e quasi gli stessi token di CRAA, che ne ha 51), ma Catanzaro ha anche bando e
disciplinare: la stima è una forbice da verificare con la prima run.

| Fase | Run | $ a run | Totale $ | Tempo a run | Totale tempo |
|---|---|---|---|---|---|
| Sviluppo | 20 | 0,04–0,09 (media 0,06) | ≈ 1,2 (0,8–1,7) | 2–3 min | ≈ 50 min |
| Test | 10 | 0,10–0,25 | ≈ 1–2,5 | 4–8 min | ≈ 40–80 min |
| **Totale** | **30** | | **≈ 2,2–4,2** | | **≈ 1,5–2,2 h** + valutazione (secondi) |

Tetto proposto: interrompere e chiederti se il costo cumulato supera $6, o se una run di test
supera $0,50.

## 6. Analisi

```bash
uv run python analisi.py --storico storico-v1.1.csv   # analisi/riepilogo.csv e riepilogo.md
```

Cosa si riporta:

- sviluppo e test separati;
- per caso: media ± ds, mediana, min–max di F1, P, R, `bleu_campi` e `chrf_campi`;
- F1 macro e micro;
- IC 95% bootstrap (10.000 ricampionamenti, seme fisso);
- errati e indebiti per provenienza;
- costo e token medi;
- tempi, solo sulle run sequenziali.

L'obiettivo resta **0 errati e 0 indebiti** con la massima recall. Un errato nel test si riporta
così com'è.
