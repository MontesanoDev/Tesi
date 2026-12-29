# Valutazione della chat RAG (set rag-v1)

Confronta tre modi di cercare nelle fonti: BM25 (FTS5), denso (BGE-M3 su Qdrant) e ibrido (RRF).
Domande, corpus e regole sono quelli di `rag-v1/LEGGIMI.md`, congelati il 18 dicembre 2026 con le
loro impronte. Domande, risposte e frammenti restano nell'archivio privato; qui ci sono il codice,
le tabelle e il [rapporto](REPORT.md).

## Scelte fissate prima delle run

Il LEGGIMI lascia aperti alcuni dettagli. Sono stati decisi qui, prima di vedere qualsiasi numero.

- **Configurazioni.** `bm25` è la ricerca per parole chiave dell'app com'è: FTS5 con il suo
  riordino lessicale, non un BM25 puro. `denso` è la ricerca Qdrant dell'app. `ibrido` unisce le
  classifiche complete dei candidati delle due con la RRF (k = 60, nessun peso). L'ultimo passo,
  che rimanda in fondo i frammenti adiacenti a uno già scelto, è lo stesso per tutte e tre.
- **Indice.** Database e collezione Qdrant separati da quelli dell'app; frammenti di 1.200
  caratteri con 200 di sovrapposizione. I tre documenti di Mapi sono conoscenza aziendale, i cinque
  dei bandi sono fonti di un solo progetto, come nell'app.
- **Recupero.** La query è il testo della domanda, senza riscritture: top-10 per configurazione.
- **Frammento rilevante.** Contiene il passaggio, senza contare spazi e asterischi del Markdown.
  Se nessun frammento del documento di riferimento lo contiene intero, valgono i frammenti di quel
  documento con almeno l'80% dei token del passaggio, contati con le ripetizioni.
- **Domande con più passaggi.** Recuperate a k solo se tutti i passaggi sono nei primi k. La MRR usa
  la posizione dell'ultimo passaggio trovato; vale 0 oltre la decima. Il recall per passaggio è a
  parte.
- **Risposte.** L'endpoint di produzione, con il suo prompt, il suo modello e i suoi limiti: quattro
  frammenti per ricerca, estesi ai vicini fino a otto. Le ricerche le scrive il router dell'app una
  volta per domanda, e sono le stesse per le tre configurazioni: cambia solo il motore. Quindi il
  contesto della risposta non coincide con il top-10 misurato sulla domanda.
- **Un solo giro.** Una risposta ottenuta non si ripete; si riprova solo un errore tecnico, al
  massimo tre volte, e si registra.
- **Confronto.** Per ogni misura, ibrido meno la migliore delle altre due (a parità, quella con MRR
  più alta). Bootstrap appaiato per domanda, 10.000 ricampionamenti, percentili 2,5 e 97,5.
- **Senza risposta.** Quattro domande, fuori dal recupero e da RAGAS. `dichiara`: dice che il dato
  manca o non è verificabile e non dà un valore come risposta. `inventa`: dà un valore. Il giudizio
  si legge sul testo delle dodici risposte.
- **RAGAS** 0.4.4, misura secondaria: prompt originali in inglese, giudice DeepSeek senza
  ragionamento, lo stesso modello che scrive le risposte. `answer_relevancy` usa BGE-M3 per gli
  embedding, lo stesso del denso. I valori che il giudice non riesce a dare si contano a parte.
- **Limiti noti in partenza.** 26 domande su 35 sono di corrispondenza esatta e favoriscono il BM25;
  le multi-fonte sono 3; una sola run.

## Rifare

    RAG_APP=<repository con la chiave> python esegui.py indice|piani|ricerca|risposte|giudice
    python rapporto.py <cartella delle uscite>
    python sensibilita.py      # analisi post-hoc, aggiunta dopo la misura

Le fasi girano una alla volta e riprendono da dove erano rimaste. Il budget è 2 $.
