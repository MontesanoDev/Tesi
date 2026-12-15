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
| Test | moduli di enti terzi | misura unica su `v6-finale`, il 18 gennaio 2027 |

- Da `v6` in avanti non si fanno più prove dal vivo su Minervino. Nessuna regola nuova può
  nascere da una singola prova: ogni modifica parte dai risultati di run ripetute.
- Prossimo passo, solo dopo la conferma dell'utente: run di sviluppo v4 contro v6, 5 per caso,
  una alla volta.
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
