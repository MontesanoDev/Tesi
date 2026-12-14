# Il laboratorio di valutazione

Come stiamo preparando l'ambiente in cui compilare i moduli e misurare i risultati.
Stato all'11 novembre 2026: tutto pronto tranne il modello.

## Perché serve un laboratorio

La valutazione non si può fare sull'app di tutti i giorni:

- **isolamento**: la conoscenza aziendale dell'app ordinaria contiene altri documenti, che
  cambierebbero le risposte. Il laboratorio contiene solo le fonti del caso;
- **codice fermo**: ogni misura deve corrispondere a un commit preciso, mentre l'app ordinaria
  cambia;
- **gold fuori dall'app**: il modulo compilato a mano non deve mai finire nei prompt o
  nell'indice, quindi il confronto avviene all'esterno.

## Come è fatto

| Parte | Dove | Cosa fa |
|---|---|---|
| Istanza dell'app | worktree `/home/montesano/tesi-valutazione-20261111`, branch `valutazione/2026-11-11` | compila, come l'app normale (codice R3.1) |
| Dati | `backend/data/` del worktree | database, file e indice del solo laboratorio |
| Porte | frontend 5273, backend 8100 | convive con l'app ordinaria (5173/8000) |
| Caso | `casi/minervino-v1.json` → `demo-documents/benchmark-minervino/v1/` | modulo, fonti, gold, copione delle risposte |
| Valutatore | `valutatore/` | legge le bozze in sola lettura e le confronta col gold |
| Esecuzione | `laboratorio/esegui.py` | un run da protocollo: controlli, fotografia, progetto, registrazione, valutazione |

## Come si fa un'esecuzione

Un comando per run, dalla cartella `valutazione sperimentale`:

```
uv run python laboratorio/esegui.py --caso casi/minervino-v1.json --serie baseline-r31 --run 1 \
    --nota "R3.1 di partenza"
```

`--nota` finisce nello storico: serve a ricordare cosa cambia in quella serie.

1. **Controlli.** Hash dei materiali del caso, istanza raggiungibile, modello configurato,
   worktree senza modifiche, allineamento gold → catalogo valido sul commit corrente. Se qualcosa
   non torna il run non parte e non lascia cartelle.
2. **Fotografia** (`ambiente.json`). Commit e tag del laboratorio, hash dei lockfile, versioni dei
   parser, profilo AI attivo (provider, indirizzo, modello, finestra di contesto; mai la chiave),
   hash del caso e del valutatore. Dal secondo run la confronta con il primo. Se commit,
   dipendenze, modello o caso sono cambiati, si ferma: la serie vuole configurazione identica.
3. **Progetto nuovo** con le sole fonti autorizzate e il modulo (`laboratorio/prepara_caso.py`),
   quindi sessione e conversazione nuove.
4. **Dialogo nella UI** (http://localhost:5273). Il comando stampa la richiesta iniziale. Alle
   domande si risponde solo con la voce pertinente del copione, copiata senza modifiche:
   `uv run python laboratorio/copione.py` elenca le voci e quando usarle,
   `uv run python laboratorio/copione.py <voce>` ne stampa il testo. Alla fine si chiede l'export
   con la voce T2. Se l'export fallisce non si ritenta: Ctrl-C chiude il run, che resta nella
   serie come fallimento.
5. **Registrazione dei checkpoint.** L'app tiene nel database solo lo stato corrente della
   sessione: quello a metà dialogo si perde alla versione successiva. Per questo
   `laboratorio/registra.py` legge il database in sola lettura ogni secondo e salva ogni nuova
   versione dello stato, compressa, con evento e turni della chat. Dagli eventi ricava i tre
   checkpoint del protocollo:
   - T0, analisi iniziale conclusa;
   - T1, ultimo stato stabile prima dell'export;
   - T2, export.

   Registra anche i tempi d'orologio fra un checkpoint e l'altro. Si ferma da solo dopo l'export.
6. **Valutazione e storico.** Valuta la bozza del run, aggiunge la riga a `storico.csv` (anche
   per un run fallito, con i token spesi) e rifà il riepilogo di tutta la serie.

Struttura dei risultati:

```
esecuzioni/serie-<nome>/
  serie.json                 run, progetti, sessioni, checkpoint, run falliti
  run-1/ambiente.json        fotografia della configurazione
  run-1/registrazione/       stati compressi v001…, turni.json, checkpoint.json (solo in locale)
  run-1/valutazione/         riepilogo del run e file per campo, sezione, dialogo
  riepilogo/                 riepilogo della serie, con media, dev. std, min e max (serie.csv)
```

Le cartelle di un run non vengono mai sovrascritte. Le registrazioni contengono gli stati
completi della sessione: sono dati grezzi, esclusi da Git in `.gitignore`.

La valutazione si può rifare a mano in ogni momento, anche su più sessioni insieme:
`uv run python -m valutatore valuta --caso casi/minervino-v1.json --dati <dati del laboratorio>
--sessione <id> [--sessione <id> …]`. Legge e basta, non scrive nulla nell'app.

## Quando c'è il modello

Dopo una ricarica del credito o con l'endpoint del dipartimento, dalla cartella
`valutazione sperimentale`:

1. `laboratorio/avvia.sh` in un terminale a parte: backend su 8100, frontend su 5273.
2. Nella UI del laboratorio (http://localhost:5273), Impostazioni AI: il provider del servizio
   (per esempio DeepSeek) con chiave e modello, oppure «Altro servizio compatibile» per un
   endpoint con API Chat Completions (indirizzo, eventuale chiave, modello, finestra di
   contesto). Poi «Usa come predefinito». La chiave si inserisce solo lì.
3. `uv run python laboratorio/fotografia.py --caso casi/minervino-v1.json` deve mostrare
   `"configurato": true` con il modello giusto.
4. Un run esplorativo: `uv run python laboratorio/esegui.py --caso casi/minervino-v1.json
   --serie esplorativa-r31 --run 1`. Non stima la variabilità, serve a vedere che tutto il
   percorso funzioni e quanto costa. Poi la serie vera, tre run con `--serie baseline-r31`.

Una prova libera, fatta direttamente nell'interfaccia senza `esegui.py`, non è un run da
protocollo ma può entrare nello storico:

```
uv run python laboratorio/storico.py aggiungi --caso casi/minervino-v1.json \
    --sessione <ID o prefisso> --serie prova-a-mano --nota "cosa ho provato"
```

La valuta, scatta la fotografia in quel momento (segnata come successiva al run) e aggiunge la
riga. Mancano i checkpoint T0/T1, che solo il registratore di `esegui.py` cattura.

## Le metriche

- **BLEU e chrF** sulle sezioni compilate del DOCX, con il metodo proposto dal relatore: i
  paragrafi in cui il gold differisce dal modulo vuoto (32 per Minervino), confrontati con gli
  stessi paragrafi della bozza. Ogni punteggio si legge rispetto alla baseline del modulo vuoto,
  che vale già BLEU 41,1. Dettagli nel [README](README.md).
- **Precision, recall e F1** campo per campo sui valori verificati, descritti sotto.
- **Misure separate del protocollo**, dagli stessi esiti per campo:
  - testi da fonte (60) e testi dettati dall'utente (4);
  - preferenze da selezionare (6) e da lasciare vuote (61);
  - checkbox da selezionare (3) e da lasciare vuoti (10);
  - testi da lasciare vuoti (123), divisi per motivo.
- **Errori critici.** Quelli che si vedono dagli esiti sono contati in automatico: valori in
  rami esclusi, preferenze o checkbox non richiesti, firma compilata. Quelli che richiedono un
  giudizio vanno classificati a mano su `revisione.csv`, che elenca ogni errato e indebito con un
  indizio quando il valore sembra una spiegazione: persona sbagliata, carica storica, REA
  scambiato per Registro Imprese, spiegazioni nei campi.
- **Dialogo rispetto al copione.** I messaggi dell'utente si riconoscono per testo:
  - argomenti coperti sui quattro;
  - chiarimenti usati;
  - export chiesto;
  - più voci nello stesso messaggio;
  - ripetizioni;
  - messaggi fuori copione, che per protocollo devono essere zero.

  La trascrizione annotata è in `dialogo.md`.
- **Token, chiamate e tempi** di tutta la sessione (`valutatore/consumi.py`, `consumi.json` per
  run). Lo stato della sessione conserva i token della sola analisi iniziale, quindi si
  sommano tutte le chiamate, ciascuna una volta:
  - analisi e dialogo dalle risposte grezze del provider salvate dall'app, con input, cache,
    output e ragionamento;
  - decisioni iniziali dal loro `result.json`;
  - chat dai token registrati su ogni turno (instradamento, verifica delle risposte,
    estrazioni), di cui l'app conserva solo il totale.

  File con token che non rientrano in queste regole, per esempio un tipo di chiamata nuovo in
  un'architettura futura, non vengono sommati: sono elencati e la riga risulta
  `token_completi = no`. I tempi vengono dalle revisioni della sessione:
  - totale, dalla creazione all'export;
  - AI, cioè analisi, dialogo e instradamento dei messaggi;
  - operatore, il resto.
- **Serie**: media, deviazione standard, minimo e massimo di ogni misura sui run esportati.

## Precision, recall e F1: come sono impostati

**Cosa si confronta.** Accanto a ogni bozza l'app salva un `report.json` con i valori
effettivamente scritti, uno per ID del catalogo, e lo stato dei checkbox. Sono i dati che hanno
superato i controlli del backend, un passo prima della generazione del DOCX. Il confronto è
fatto su questi, non sul Word.

**Allineamento gold → catalogo.** Il gold descrive ogni destinazione con la sua posizione fisica
nel modulo (paragrafo, segnaposto, cella, controllo Word). L'app usa invece ID di catalogo
(`p12.s0`, `t0.r1.c1`, `p20.cb0`). `laboratorio/allinea_gold.py` costruisce il catalogo del modulo
originale con il codice del laboratorio, abbina le due numerazioni e verifica il contesto:
stessa lunghezza del segnaposto, stesso testo prima e dopo.
- Risultato per Minervino V1: **267 destinazioni su 267**, una per ID. Per 169 campi di testo il
  contesto coincide alla lettera, per 18 a meno di due differenze di forma: il catalogo conta un
  carattere per gli oggetti incorporati (gli offset slittano di 1) e tronca il contesto a 120
  caratteri.
- L'abbinamento è congelato in `casi/minervino-v1-allineamento.json`, con il commit del codice
  che ha prodotto il catalogo. Va rigenerato solo se cambia il parser. Il valutatore lo rifiuta se
  modulo o gold non corrispondono agli hash.

**Esiti.** «Positivo» vuol dire che c'è un valore, una X o un checkbox selezionato.

| Gold | Sistema | Esito | Conta come |
|---|---|---|---|
| valore | stesso valore | corretto | TP |
| valore | valore diverso | errato | FP + FN |
| valore | vuoto | mancante | FN |
| vuoto | valore | indebito | FP |
| vuoto | vuoto | vuoto corretto | non conta |

Precision = TP / (TP + FP), recall = TP / (TP + FN), F1 = 2TP / (2TP + FP + FN). Per Minervino i
positivi attesi sono 73 (64 testi, 6 X nelle preferenze, 3 checkbox); le destinazioni da lasciare
vuote sono 194, e gli inserimenti indebiti si riportano anche su questo totale. Un segnaposto
lasciato com'è vale vuoto.

**Quando due valori sono uguali.** Solo con le equivalenze dichiarate dal gold prima delle prove:
titoli personali facoltativi («Luca Ferri» = «Ing. Luca Ferri»), date in formati diversi
(«14 novembre 1982» = «14/11/1982»), nome o sigla nel campo provincia («Bari» = «BA» =
«Bari (BA)»), punteggiatura libera nei testi dettati dall'utente. Nessuna tolleranza su persone,
ruoli, numeri e identificativi. Le maiuscole contano: il gold non le dichiara equivalenti, e
aggiungere regole dopo aver visto gli output vorrebbe dire adattare la misura al sistema. Gli
errati dovuti solo alle maiuscole vengono contati a parte. Il report dà anche l'F1 rigoroso,
senza equivalenze.

**Uscite.** Nel riepilogo una riga per esecuzione: corretti, errati, mancanti, indebiti,
precision, recall, F1, F1 rigoroso e F1 per tipo (testo, preferenze, checkbox). Per ogni
esecuzione `campi.csv` elenca le 267 destinazioni con valore atteso, valore scritto, esito e
regola applicata.

## Lo storico

`storico.csv` raccoglie tutte le esecuzioni, dalla R3.1 fino all'ultima architettura provata:
una riga per sessione, nell'ordine in cui sono state fatte. Si aggiungono righe e non se ne
riscrivono. Ci entrano anche i run falliti, perché i token spesi e il fallimento sono parte del
risultato. Per ogni sessione registra:

- quando: data, serie, run, nota;
- etichette (colonne `et_*`): la variabile della prova, per esempio `et_campi_per_chiamata`;
- con cosa: commit e versione del laboratorio, profilo di compilazione, provider, modello;
- come ha chiamato davvero il modello nell'analisi: segmenti, campi per segmento (massimo ed
  elenco), temperatura, `max_tokens`, thinking, reasoning effort. Sono letti dai file della
  sessione e servono a verificare le etichette;
- come è andata: BLEU sulle sezioni, precision, recall, F1, misure del protocollo (riusciti e
  totali), indebiti, errori critici automatici, argomenti del copione coperti;
- quanto è costata: token totali, divisi per analisi, dialogo e chat; input, cache, output e
  ragionamento; secondi totali, AI e dell'operatore;
- dove sono i dettagli: fotografia e cartella del run.

Le righe di `esegui.py` si aggiungono da sole, quelle delle prove a mano con
`laboratorio/storico.py aggiungi`. Lo storico si guarda in breve con
`uv run python laboratorio/storico.py mostra`, oppure si apre il CSV in un foglio di calcolo.

### Etichette e varianti

Un'etichetta è una coppia `chiave=valore` che dice cosa si sta cambiando. Esempio: passare da
60 a 100 campi per chiamata nell'analisi iniziale.

1. Nel worktree del laboratorio si cambia il codice. In R3.1 è `TARGET_CANDIDATES = 60` in
   `backend/app/compilation_segments.py`. Si fa commit su un branch del laboratorio:
   `esegui.py` rifiuta un worktree con modifiche non committate, così ogni variante ha il suo
   commit e resta riproducibile. Poi si riavvia `laboratorio/avvia.sh`.
2. Si lancia la serie della variante:
   ```
   uv run python laboratorio/esegui.py --caso casi/minervino-v1.json --serie r31-100campi \
       --run 1 --etichetta campi_per_chiamata=100 --nota "segmenti da 100 campi"
   ```
   Dal secondo run le etichette si ereditano dalla serie; se se ne passano di diverse, il run
   non parte.
3. Le righe registrate prima si etichettano dopo, senza toccare le misure:
   `uv run python laboratorio/storico.py etichetta --serie baseline-r31 campi_per_chiamata=60`.
4. Si confrontano le varianti: `uv run python laboratorio/storico.py confronta
   campi_per_chiamata`. Il risultato è una riga per valore dell'etichetta:
   - run e falliti;
   - media ± deviazione standard di F1, precision, recall, BLEU, testi da fonte e dall'utente,
     preferenze, checkbox, token e secondi.

   `confronta` accetta anche una colonna normale, come `versione_app`, `modello` o
   `campi_per_segmento_max`. `--filtro COLONNA=VALORE` restringe le righe.

La colonna misurata `campi_per_segmento_max` conferma che l'app ha davvero usato 100 campi. Se
dice ancora 60, la modifica non è stata applicata: il backend non era stato riavviato, o il
profilo usa un'altra costante.

Le etichette si possono aggiungere o correggere in ogni momento (`chiave=` le toglie). Misure,
token e tempi, invece, restano come sono stati registrati.

### Quando l'architettura cambia

1. Il worktree del laboratorio passa al nuovo commit.
2. Se cambia il codice del catalogo, si riesegue l'allineamento.
3. Si apre una serie con un nome nuovo, con un'etichetta e una nota su cosa cambia.

Lo storico tiene commit e versione di ogni riga, quindi le architetture restano confrontabili
nel tempo. Le colonne nuove, per un'etichetta nuova o una versione futura dello storico,
entrano nell'intestazione senza toccare le righe vecchie.

## Collaudo sulle bozze storiche

Entrambe le metriche sono state provate sulle 14 bozze già esportate sul modulo Minervino
(`esecuzioni/20261111-174502-*`). Quelle sessioni non seguivano il protocollo, quindi i numeri
verificano lo strumento e non sono risultati della tesi.

| | 13–17 ottobre (6 bozze) | profili per sezioni, 27 ott.–5 nov. (8 bozze) |
|---|---|---|
| BLEU sezioni (baseline 41,1) | 51,0 – 63,2 | 69,9 – 82,0 |
| Precision | 0,86 – 1,00 | 0,96 – 1,00 |
| Recall | 0,11 – 0,33 | 0,59 – 0,81 |
| F1 | 0,20 – 0,49 | 0,74 – 0,89 |
| Inserimenti indebiti | 0 su 194 | 0 su 194 |

Con il conteggio completo dei token:
- una sessione di ottobre ha consumato da 112 a 192 mila token;
- una sessione con i profili per sezioni, da 549 a 743 mila.

L'analisi iniziale vale fra il 56% e il 76% del totale. Prima il valutatore contava solo
l'analisi, cioè circa un terzo dei token in meno.

Il sistema scrive poco di sbagliato e nulla dove non deve. Il limite è quello che lascia vuoto:
le preferenze non vengono mai compilate (F1 0) e dei 3 checkbox attesi ne arriva al massimo uno.
Nessuna bozza contiene i quattro testi dettati dall'utente (0 su 4): quelle sessioni non hanno
mai ricevuto le risposte del copione, e infatti l'analisi del dialogo le segna tutte fuori
copione.

## A che punto siamo

- [x] Worktree e istanza separata, avviabile con `laboratorio/avvia.sh`
- [x] Caso Minervino V1 caricato (progetto «Minervino V1 - prova laboratorio»), hash verificati
- [x] Valutatore BLEU/chrF, provato sulle 14 bozze storiche
- [x] Allineamento gold → catalogo, 267 su 267, congelato
- [x] Precision, recall e F1, provati sulle stesse 14 bozze
- [x] Misure separate del protocollo, errori critici automatici e scheda di revisione manuale
- [x] Analisi del dialogo rispetto al copione e statistica di serie
- [x] Registrazione dei checkpoint T0/T1/T2, fotografia della configurazione, comando unico
      per un run (`laboratorio/esegui.py`)
- [x] Token e tempi di tutta la sessione; storico delle esecuzioni in `storico.csv`, per ora
      vuoto, con etichette per le varianti e confronto fra varianti
- [ ] Modello AI configurato nel laboratorio (serve credito o un endpoint del dipartimento)
- [ ] Run esplorativo, poi tre esecuzioni da protocollo
- [ ] Misure a T0: proposte prima delle risposte e assenza di anticipazioni dei dati USER. Lo
      stato a T0 viene già registrato; il calcolo va scritto dopo aver visto una sessione vera
- [ ] Secondo caso con gold, per verificare che il sistema generalizzi
