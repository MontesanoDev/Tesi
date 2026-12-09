# Prove di compilazione con DeepSeek dell’università

Il 9 dicembre 2026 il backend di Mapi RAG ha usato il modello `deepseek-v4.1`
tramite Tailscale, con il provider «Altro servizio compatibile». Le prove
riguardano due documenti e non sono una serie da protocollo.

| Prova | Sessione | Esito | Tempo |
|---|---|---|---:|
| Minervino V1, avviata dalla chat dell’app ordinaria | `19d6b4b3` | Timeout sui 5 segmenti, 7 tentativi complessivi, nessuna bozza | 1.200,2 s di analisi |
| DOCX sintetico, 2 campi e 1 fonte, backend via API in-process con FTS5 e dati isolati | `3de5c143` | Analisi, sintesi ed export riusciti, entrambi i valori e le citazioni SOURCE verificati nel DOCX e nel report | 142,1 s fino all’export |

Il limite è di 300 s per richiesta. Nel report di Minervino la durata di 600 s
del quinto segmento include l’attesa del semaforo locale, perché il timer della
singola voce parte prima dell’acquisizione. Nessuna risposta dei cinque segmenti
è stata acquisita. Gli 8.322 token nello storico derivano dalla chat, con
`token_completi=no`. Il tempo operatore negativo di questa riga è un difetto
contabile del riepilogo. La durata della sessione parte dalla creazione, mentre
il tempo AI include anche l’instradamento precedente.

Le richieste di Minervino pesavano circa 223–232 kB ciascuna e includevano 56
frammenti; il profilo presenta il FORM completo a ogni segmento. La richiesta
sintetica pesava 44 kB e includeva un frammento. Ha restituito il JSON
dell’analisi in 99,8 s con 11.046 token di input e 740 di output. La sintesi
ha aggiunto 4.250 token, per un totale registrato di 16.036. La prova sintetica
conferma il funzionamento del percorso con il server. Le cause della latenza
di Minervino tra elaborazione dell’input, generazione e coda server restano da
misurare: per i segmenti scaduti non ci sono tempi del provider.

Lo [storico](../valutazione%20sperimentale/storico.csv) contiene entrambe le
righe con `et_tipo_prova` ed `et_esito_tecnico`. Le metriche del protocollo
restano vuote. Il DOCX sintetico serve a verificare il flusso e il caso
Minervino si è fermato prima dell’export.

Acquisizioni locali escluse da Git:

- Minervino: `backend/data/uploads/minervino-di-lecce-elenco-sia/_global_compilations/19d6b4b37b024ea7a80f6c031b4f2fc8/aa72603203ae42369ca7b2bacdfe47c5/`.
  Contiene modulo, input, richieste, report dei segmenti e metriche.
- Prova sintetica: `backend/data/compilation-audit/2026-12-09-deepseek/`.
  Contiene il DOCX esportato, il modulo e la fonte sintetici, le risposte delle
  API, la fotografia successiva alla prova e il database isolato con richieste,
  risposte del modello, audit e report.

## Prova Minervino V1 con l’API DeepSeek a pagamento

Sessione `695ac8cf`, modello `deepseek-flash`, profilo
`sezioni-2026-11-05`. Usato il profilo già configurato nell’app ordinaria
con un database isolato, FTS5 e i soli documenti del manifest della fixture.
Il codice in uso proveniva dal worktree ordinario con modifiche locali.
La verifica preliminare dell’API ha risposto in 0,54 s.

Tutti i cinque segmenti sono stati analizzati senza timeout in circa 232 s,
inclusi due recuperi di proposte. Da avvio diretto via API, il primo stato
di revisione aveva zero campi esportabili. Il backend ha chiesto conferma
della forma di partecipazione. È stata fornita una risposta sintetica
basata sulla richiesta iniziale congelata, indicando società di ingegneria
e firmatario. Sono poi stati esportati con la selezione del backend 14
valori SOURCE e un valore USER.

Il DOCX si apre e l’hash coincide con quello del report. Ogni valore SOURCE
esportato conserva la propria citazione. Il valutatore ha trovato 15 valori
corretti, 58 mancanti e zero indebiti, con BLEU 49,53 e F1 0,3409. Si tratta
di una bozza parziale dopo una sola risposta, fuori dal protocollo
completo. I 531.036 token registrati riguardano la sessione. I tempi sono
242,4 s AI e 419,3 s dalla creazione all’export, inclusi i passaggi manuali
della diagnosi.

La riga `esplorativa-deepseek-api` è nel CSV con `valutazione=V01` e
`fase=prima_valutazione_esplorativa`. Le due prove precedenti hanno
`fase=diagnostica`. Per leggere lo storico aggiornato dalla radice del
repository:

```bash
python3 "valutazione sperimentale/vedi_storico.py"
python3 "valutazione sperimentale/vedi_storico.py" --filtro valutazione=V01 --dettagli
```

Il riepilogo riporta tentativi ed export per serie. Le variazioni di
BLEU, precision, recall e F1 confrontano la prova precedente con metriche
dello stesso caso e tipo. Per restringere il confronto a una serie, usare
`--filtro serie=NOME`.

DOCX, report di export,
fotografia successiva alla prova, tracce, richieste e risposte del modello
e valutazione sono in `backend/data/compilation-audit/2026-12-09-deepseek-api/`,
esclusa da Git.
