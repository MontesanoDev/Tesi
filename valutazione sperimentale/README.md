# Valutazione sperimentale

Qui si misura la qualità della compilazione dei moduli. Per ogni modulo esistono tre versioni:

- **ORIGINALE**: il modulo vuoto allegato al bando;
- **MANUALE**: lo stesso modulo compilato a mano, limitato ai campi alla portata del sistema (il gold);
- **GENERATO**: la bozza esportata dall'app.

Le metriche sono due, perché rispondono a domande diverse:

| Metrica | Su cosa | Domanda |
|---|---|---|
| BLEU e chrF | testo dei paragrafi compilati nel DOCX | quanto la bozza assomiglia al MANUALE? |
| Precision, recall, F1 | valori verificati, campo per campo, prima della scrittura nel DOCX | quali campi sono giusti, sbagliati o mancanti? |

Il gold non entra mai nell'app: non va caricato nei progetti né nella conoscenza. L'app produce le
bozze; il valutatore le confronta col gold da fuori, in sola lettura.

## Il laboratorio

Un'istanza separata dell'app, con codice e dati propri, che convive con l'app ordinaria.
Perché e come è stata preparata: [LABORATORIO.md](LABORATORIO.md).

- Codice: worktree `/home/montesano/tesi-valutazione-20261111`, branch `valutazione/2026-11-11`,
  partito dalla R3.1 (`fb46a62`, stesso runtime del tag `demo-default-r3-1-20261111`).
- Dati: `backend/data/` del worktree, separati da quelli dell'app ordinaria.
- Porte: frontend http://localhost:5273, backend 8100.

### Una esecuzione

```bash
cd "valutazione sperimentale"
laboratorio/avvia.sh                                   # in un terminale a parte
uv run python laboratorio/esegui.py --caso casi/minervino-v1.json --serie baseline-r31 --run 1
```

`esegui.py` fa tutto il run:
- controlla caso, istanza e modello;
- salva la fotografia della configurazione;
- crea un progetto nuovo con le sole fonti autorizzate;
- stampa la richiesta iniziale;
- registra lo stato della sessione (checkpoint T0/T1/T2) finché la bozza non viene esportata;
- valuta il run, lo aggiunge a `storico.csv` e rifà il riepilogo della serie.

`storico.csv` tiene tutte le esecuzioni, dalla R3.1 in poi, anche quelle fallite: una riga per
sessione, con architettura, modello, metriche, token e tempi. Una prova fatta a mano nella UI
si aggiunge con `uv run python laboratorio/storico.py aggiungi --caso casi/minervino-v1.json
--sessione <id> --serie prova-a-mano`; `storico.py mostra` lo stampa in breve.

Le varianti si etichettano con `--etichetta chiave=valore`, per esempio
`campi_per_chiamata=100`, su `esegui.py` o su `storico.py aggiungi`; anche dopo, con
`storico.py etichetta`. `storico.py confronta campi_per_chiamata` mette a confronto le medie
delle varianti. Accanto alle etichette lo storico registra i parametri usati davvero
dall'analisi (segmenti, campi per segmento, temperatura, `max_tokens`, thinking), così
un'etichetta sbagliata si vede. Procedura in [LABORATORIO.md](LABORATORIO.md#etichette-e-varianti).

Nella UI si risponde con le sole voci del copione, stampate da
`uv run python laboratorio/copione.py <voce>`. Procedura completa in
[LABORATORIO.md](LABORATORIO.md); regole nel
[protocollo del caso](../demo-documents/benchmark-minervino/v1/PROTOCOLLO.md).

### Valutazione

```bash
uv run python -m valutatore valuta --caso casi/minervino-v1.json \
    --dati /home/montesano/tesi-valutazione-20261111/backend/data --sessione <id>
```

`valuta` calcola entrambe le metriche; `bleu` e `campi` una sola.

Senza `--sessione` vengono valutate tutte le bozze esportate sullo stesso modulo del caso; con
`--generato file.docx` si valuta un DOCX qualsiasi (per le metriche per campo serve il suo
`report.json`, con `--report` o nella stessa cartella). I risultati vanno in
`esecuzioni/<data>-<etichetta>/`:

- `riepilogo.md` e `riepilogo.csv`: una riga per esecuzione, con modello, token e tempi;
- `<esecuzione>/consumi.json`: token di ogni chiamata (analisi, dialogo, chat) e tempi (totale,
  AI, operatore);
- `<esecuzione>/bleu.json`: tutti i numeri, la firma sacreBLEU e le anomalie di struttura;
- `<esecuzione>/sezioni.csv`: ogni paragrafo confrontato, con i tre testi affiancati;
- `<esecuzione>/campi.json` e `campi.csv`: le 267 destinazioni con valore atteso, valore scritto,
  esito e regola di equivalenza applicata;
- `<esecuzione>/protocollo.json` e `revisione.csv`: misure separate del protocollo, errori critici
  automatici, errati e indebiti da classificare a mano;
- `<esecuzione>/dialogo.json` e `dialogo.md`: il dialogo confrontato con il copione, con la
  trascrizione annotata (solo con `--dati`);
- `serie.csv`, con più esecuzioni: media, deviazione standard, minimo e massimo.

`--sessione` si può ripetere per valutare una serie insieme.

## BLEU: metodo

Procedura concordata col relatore, con tre aggiunte.

1. Diff fra MANUALE e ORIGINALE: le **sezioni** sono i paragrafi (celle di tabella comprese) in
   cui il MANUALE ha inserito contenuto. Per Minervino V1 sono 32.
2. Gli stessi paragrafi vengono estratti per intero da MANUALE e GENERATO, dopo averli allineati
   all'ORIGINALE. Le marcature che non sono contenuto compilato vengono tolte: il banner
   «BOZZA NON VERIFICATA» dell'app e la scritta del gold.
3. BLEU di corpus fra le due serie, con sacreBLEU e impostazioni standard
   (`nrefs:1|case:mixed|eff:no|tok:13a|smooth:exp`).

Aggiunte:

- **Baseline del modulo vuoto.** Le sezioni contengono anche il prestampato, identico nelle tre
  versioni: l'ORIGINALE non compilato prende già **BLEU 41,1** (chrF 52,0). Ogni punteggio va
  letto rispetto a questa base. Il **guadagno** `(G − B) / (100 − B)` è la quota della distanza
  fra modulo vuoto e MANUALE coperta dalla bozza: 0 se non aggiunge nulla, 1 se coincide.
- **chrF** accanto al BLEU: lavora sui caratteri e regge meglio i valori brevi (nomi, date, codici).
- **Variante estesa**: aggiunge i paragrafi modificati dal sistema dove il MANUALE non ha scritto
  nulla. La procedura base non li vede, quindi non penalizza un inserimento in un campo da
  lasciare vuoto. La colonna «Fuori gold» li conta.

Normalizzazione: spazi compressi e ogni segnaposto (`__`, `...`, `…`) ridotto a un simbolo.
Altrimenti un segnaposto di 30 trattini varrebbe 30 parole uguali. I checkbox Word valgono ☒ o
☐ secondo lo stato salvato nel file.

Perché le sezioni: sul documento intero il modulo vuoto prende già BLEU 88,7 e le 14 bozze
storiche stanno tutte fra 90,4 e 96,4. Sulle sezioni lo stesso insieme va da 51,0 a 82,0. Il
guadagno rispetto alla baseline è quasi identico nei due modi: il documento intero schiaccia la
scala, non l'ordine, ma lascia solo 11 punti di margine, dove ogni piccola differenza pesa molto.

Limite noto: il BLEU non riconosce equivalenze. «14/11/1982» e «14 novembre 1982» contano come
errore. Per questo serve anche la metrica per campo.

## Precision, recall, F1

Confronto campo per campo fra i valori verificati della sessione (il `report.json` accanto a ogni
bozza: ID del catalogo e valore scritto, stato dei checkbox) e il `gold.json` del caso, tramite
l'allineamento congelato `casi/minervino-v1-allineamento.json` (267 destinazioni su 267).

| Caso | Conta come |
|---|---|
| valore corretto | TP |
| valore sbagliato | FP + FN |
| vuoto, ma il gold vuole un valore | FN |
| scritto dove il gold vuole vuoto | FP (inserimento indebito) |
| vuoto dove il gold vuole vuoto | non entra nel calcolo |

Equivalenze, maiuscole, allineamento e uscite sono descritti in [LABORATORIO.md](LABORATORIO.md).
Approccio standard dello slot filling e della Key Information Extraction (MUC; SROIE, Kleister,
DocILE).

**Precision non definita.** Se il sistema non scrive nessun valore (TP + FP = 0), la precision
è 0/0: nel CSV resta «–», non 0 né 1. Recall e F1 restano definite: la F1 vale 0 quando il gold
aveva valori da scrivere. `analisi.py` esclude quelle run dalle statistiche della precision e
riporta quante sono; nella F1 entrano con 0.

## Misure aggiunte l'11 dicembre 2026

Il valutatore aggiunge colonne e non ne toglie nessuna.

- **`bleu_vuoto`, `chrf_vuoto`**: il modulo originale non compilato contro il gold, sulle stesse
  sezioni. È il pavimento: Trapani prende BLEU 27,1 senza un solo valore scritto. Sono gli
  stessi numeri di `bleu_baseline`/`chrf_baseline`, con il nome della richiesta.
- **`bleu_campi`, `chrf_campi`** (`valutatore/bleu.py`, `campi()`): solo i valori. Si
  concatenano, nell'ordine naturale degli ID del gold (`p2.s9` prima di `p2.s10`), i valori di
  testo non vuoti del gold e quelli scritti dal sistema sugli stessi campi, indebiti compresi.
  Un valore per riga, spazi compressi, nessuna equivalenza applicata. BLEU con
  `effective_order`, perché il segmento è uno solo. Il prestampato non entra, quindi il pavimento
  è 0. Senza valori di testo nel gold il punteggio è vuoto. Dettaglio in
  `<esecuzione>/bleu_campi.json`.
- **Riga DRAFT_NOTICE.** «BOZZA NON VERIFICATA - NON FIRMARE O INVIARE SENZA REVISIONE» viene
  tolta dal testo esportato prima dell'allineamento (`valutatore/sezioni.py`, `DRAFT_NOTICE` e
  `MARCATORI_APP`): nessun BLEU o chrF la vede.
- **Vuoti e indebiti** (`valutatore/protocollo.py`, `vuoti()`):
  - `vuoti_rispettati` / `vuoti_totale`: campi che il gold vuole vuoti e che sono rimasti vuoti.
  - Per provenienza del gold: `vuoti_rispettati_<p>`, `vuoti_totale_<p>` e `indebiti_<p>`, con
    `<p>` uguale a `source_gap`, `no_decision`, `form`, `form_user`, `user_group_effect` o `altre`.
- **`corretti`, `mancanti`, `tp`, `fp`, `fn`**: i conteggi dietro P/R/F1. Servono alla F1 micro.
- **`gold_equivalenze`**: la versione del file di equivalenze, V1 o V1.1. È registrata anche in
  `campi.json`. `--equivalenze FILE` usa un altro file dello stesso gold (il controllo sha256
  del gold resta).

### Errata V1.1 e rivalutazione

L'errata V1.1 armonizza le varianti di sede («, Italia») e di qualità del firmatario: è
descritta in [gold-benchmark/ERRATA-V1.1.md](gold-benchmark/ERRATA-V1.1.md). Gold V1 invariato.

```bash
uv run python laboratorio/errata_v11.py   # casi/<caso>-equivalenze.json (V1.1) dai file -v1
uv run python laboratorio/rivaluta.py     # storico-v1.1.csv: ogni run di storico.csv con V1 e V1.1
uv run python analisi.py                  # analisi/riepilogo.csv e riepilogo.md (righe V1.1)
```

`rivaluta.py` non chiama il modello: rilegge la sessione salvata di ogni run e scrive in
`<run>/valutazione-V1/` e `<run>/valutazione-V1.1/`. Token, costi e tempi restano quelli di
`storico.csv`, che non cambia. Le righe V1 devono riprodurre `storico.csv`: lo script segnala
ogni differenza. `in_parallelo` e `run_sovrapposte` dicono se la run si è sovrapposta nel tempo
ad altre (inizio in `esecuzione.json` più `secondi_totali`): quei tempi non sono confrontabili.

## Collaudo sulle bozze storiche

L'11 novembre il valutatore è stato provato sulle 14 bozze già esportate sul modulo Minervino nei
database dell'app ordinaria e del worktree sperimentale (`esecuzioni/20261111-174502-*`).
Servono a verificare lo strumento, **non sono risultati della tesi**: quelle sessioni non
seguivano il protocollo. BLEU da 51,0 a 82,0 (baseline 41,1), F1 da 0,20 a 0,89, precision
sempre almeno 0,86, nessun inserimento indebito. Tabella in [LABORATORIO.md](LABORATORIO.md).

## Struttura

| Percorso | Contenuto |
|---|---|
| `valutatore/` | testo DOCX, allineamento dei paragrafi, BLEU/chrF, P/R/F1, misure del protocollo, dialogo, token e tempi, lettura delle sessioni, comando |
| `casi/` | un file per caso (percorsi, marcature, progetto) e il suo allineamento gold → catalogo |
| `laboratorio/` | avvio dell'istanza, run completo (`esegui.py`), storico (`storico.py`), preparazione del caso, registrazione dei checkpoint, fotografia della configurazione, voci del copione, allineamento del gold |
| `storico.csv` | tutte le esecuzioni, una riga per sessione, dalla R3.1 in poi (equivalenze V1) |
| `storico-v1.1.csv` | le stesse esecuzioni rivalutate, una riga per sessione e versione delle equivalenze |
| `analisi.py`, `analisi/` | statistiche per serie × caso e per serie (F1 macro/micro, IC 95% bootstrap) |
| `PIANO.md` | piano dei prossimi esperimenti (casi di sviluppo e di test, configurazione congelata) |
| `esecuzioni/` | report generati; `serie-<nome>/` per i run da protocollo (registrazioni solo in locale) |
| `tests/` | test del valutatore e del laboratorio |

Verifiche, da questa cartella: `uv run pytest -q` e `uv run ruff check .`.
