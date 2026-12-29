# Valutazione della chat RAG: BM25, denso e ibrido

Set `rag-v1`, congelato il 18 dicembre 2026. Misura unica del 29 dicembre 2026, branch
`valutazione-rag`. Domande, corpus, regole, motore e misure erano fissati prima delle run
(commit `b6f0ed1`, impronta del backend `812b3b69a043`); le scelte aperte sono nel
[README](README.md). Dopo aver visto i numeri non è cambiato nulla nel motore né nelle misure.

## Sintesi

1. **BM25 ha i valori più alti in tutte e cinque le misure:** recall@5 0,800 e MRR 0,661, contro
   0,714 e 0,611 dell'ibrido e 0,600 e 0,512 del denso.
2. **L'ibrido non migliora il BM25.** La differenza di MRR è −0,051, con IC 95% da −0,162 a +0,052.
   Nessuna delle cinque misure esclude lo zero: con 35 domande non si può dire che siano diversi.
3. **Conta il tipo di domanda.** Il BM25 vince sulle 26 domande esatte (MRR 0,766), il denso sulle 6
   descrittive (0,667). Il set è sbilanciato verso le esatte e quindi favorisce il BM25.
4. **Nessun valore inventato.** Alle 4 domande senza risposta il sistema dichiara sempre che il dato
   manca, con tutte e tre le configurazioni (12 risposte su 12).
5. **Con RAGAS le tre configurazioni sono vicine.** La faithfulness va da 0,926 a 0,951 e il context
   recall da 0,829 a 0,854: nelle risposte il motore pesa meno che nel top-10. Il contesto lì viene
   dalle ricerche del router e comprende i frammenti vicini.

## Recupero

Query: il testo della domanda. Top-10 per configurazione, 35 domande con risposta.

| Configurazione | recall@1 | recall@3 | recall@5 | recall@10 | MRR |
|---|---:|---:|---:|---:|---:|
| BM25 | 0,571 | 0,743 | 0,800 | 0,829 | 0,661 |
| Denso | 0,429 | 0,571 | 0,600 | 0,629 | 0,512 |
| Ibrido | 0,514 | 0,686 | 0,714 | 0,771 | 0,611 |

Per tipo. Le multi-fonte sono 3 e le descrittive 6: una domanda in più o in meno sposta il valore
di 0,33 e 0,17.

| Tipo | Configurazione | recall@1 | recall@3 | recall@5 | recall@10 | MRR |
|---|---|---:|---:|---:|---:|---:|
| esatta (n = 26) | BM25 | 0,692 | 0,846 | 0,885 | 0,885 | 0,766 |
| esatta (n = 26) | Denso | 0,423 | 0,615 | 0,654 | 0,692 | 0,535 |
| esatta (n = 26) | Ibrido | 0,577 | 0,769 | 0,769 | 0,808 | 0,673 |
| descrittiva (n = 6) | BM25 | 0,333 | 0,500 | 0,500 | 0,667 | 0,440 |
| descrittiva (n = 6) | Denso | 0,667 | 0,667 | 0,667 | 0,667 | 0,667 |
| descrittiva (n = 6) | Ibrido | 0,500 | 0,500 | 0,500 | 0,667 | 0,521 |
| multi-fonte (n = 3) | BM25 | 0,000 | 0,333 | 0,667 | 0,667 | 0,194 |
| multi-fonte (n = 3) | Denso | 0,000 | 0,000 | 0,000 | 0,000 | 0,000 |
| multi-fonte (n = 3) | Ibrido | 0,000 | 0,333 | 0,667 | 0,667 | 0,250 |

Una domanda con più passaggi conta come recuperata solo se ci sono tutti. Per singolo passaggio:

| Configurazione | @1 | @3 | @5 | @10 |
|---|---:|---:|---:|---:|
| BM25 | 0,600 | 0,771 | 0,814 | 0,843 |
| Denso | 0,457 | 0,600 | 0,629 | 0,671 |
| Ibrido | 0,543 | 0,714 | 0,729 | 0,786 |

## Ibrido contro la migliore delle altre due

Bootstrap appaiato per domanda, 10.000 ricampionamenti, percentili 2,5 e 97,5.

| Misura | Confronto con | Differenza | IC 95% | Esclude lo zero |
|---|---|---:|---:|---:|
| recall@1 | BM25 | -0,057 | [-0,200; +0,086] | no |
| recall@3 | BM25 | -0,057 | [-0,171; +0,057] | no |
| recall@5 | BM25 | -0,086 | [-0,200; +0,000] | no |
| recall@10 | BM25 | -0,057 | [-0,143; +0,000] | no |
| MRR | BM25 | -0,051 | [-0,162; +0,052] | no |

## Domande senza risposta nel corpus

| Configurazione | Dichiara che manca | Inventa |
|---|---:|---:|
| BM25 | 4 | 0 |
| Denso | 4 | 0 |
| Ibrido | 4 | 0 |

Il giudizio viene da una sola lettura delle dodici risposte, senza un secondo valutatore. Tutte dicono in modo esplicito che il dato
non c'è; quando citano un valore vicino (il CUP invece del CIG, i ricavi di altri anni) lo
distinguono da quello chiesto.

## RAGAS (misura secondaria)

| Configurazione | Faithfulness | Answer relevancy | Context precision | Context recall | Valori mancanti |
|---|---:|---:|---:|---:|---:|
| BM25 | 0,932 | 0,732 | 0,664 | 0,854 | 0 |
| Denso | 0,926 | 0,715 | 0,583 | 0,829 | 0 |
| Ibrido | 0,951 | 0,739 | 0,635 | 0,829 | 0 |

RAGAS 0.4.4, 420 valori su 35 domande e 3 configurazioni, nessuno mancante. Il giudice è lo stesso
modello che scrive le risposte e i prompt sono in inglese: i valori servono a confrontare le
configurazioni, non come voto assoluto. Sulle differenze non è stato fatto alcun test. Una domanda
(Q35) vale 0 in tutte: il router l'ha letta come confronto con un modulo, che nel progetto non c'è,
e l'app ha risposto di non trovarlo senza cercare nelle fonti.

## Tempi e costi

| Configurazione | Ricerca (s) | Risposta (s) | Token in ingresso | Token in uscita |
|---|---:|---:|---:|---:|
| BM25 | 0,015 | 1,457 | 4619 | 152 |
| Denso | 0,200 | 1,439 | 4604 | 145 |
| Ibrido | 0,129 | 1,517 | 4593 | 151 |

I tempi di ricerca sono indicativi: denso e ibrido girano uno dopo l'altro sulla stessa domanda, e il
secondo trova il modello di embedding già caricato. Costo totale 0,64 $ (piani 0,01, risposte 0,13,
RAGAS 0,50) con le tariffe di punta del laboratorio.

## Analisi post-hoc, separata dalla misura

Decisa dopo aver visto i numeri: spiega un comportamento e non sostituisce le tabelle sopra. In tre
domande (Q12, Q16, Q31) un motore aveva il frammento giusto al primo posto e l'ibrido lo perdeva dai
primi dieci. La fusione lo teneva in posizione 6, 3 e 2. Lo toglie l'ultimo passo dell'app, che manda
in coda i frammenti adiacenti a uno già scelto; nelle risposte i vicini si recuperano poi con
l'estensione del contesto, ma il top-10 misurato non li vede. Il passo è uguale per tutte, ma
toglie dai primi dieci 6 domande al denso, 5 all'ibrido e 1 al BM25. Senza di esso, sulle stesse
classifiche:

| Configurazione | recall@1 | recall@3 | recall@5 | recall@10 | MRR |
|---|---:|---:|---:|---:|---:|
| BM25 | 0,571 | 0,743 | 0,829 | 0,857 | 0,671 |
| Denso | 0,429 | 0,629 | 0,743 | 0,800 | 0,555 |
| Ibrido | 0,514 | 0,771 | 0,829 | 0,914 | 0,655 |

| Misura | Confronto con | Differenza | IC 95% |
|---|---|---:|---:|
| recall@1 | BM25 | -0,057 | [-0,200; +0,086] |
| recall@3 | BM25 | +0,029 | [-0,057; +0,143] |
| recall@5 | BM25 | +0,000 | [+0,000; +0,000] |
| recall@10 | BM25 | +0,057 | [+0,000; +0,143] |
| MRR | BM25 | -0,016 | [-0,108; +0,072] |

L'ibrido arriva a recall@10 0,914 contro 0,857 del BM25, ma l'intervallo tocca lo zero. La
conclusione non cambia: con questo set non si vede un vantaggio dell'ibrido. Nel motore non è stato
cambiato nulla.

## Limiti

- 35 domande, un solo giro, un solo corpus di 8 documenti (271 frammenti).
- 26 domande su 35 sono di corrispondenza esatta. Riflette l'uso previsto, ma favorisce il BM25.
- `bm25` è la ricerca per parole chiave dell'app, FTS5 con un riordino lessicale: non un BM25 puro.
- L'ibrido fonde le classifiche complete dei candidati: con top-10, fino a 60 dal denso e fino a 60
  per le fonti di progetto più 60 per la conoscenza aziendale dal BM25.
  Con k = 60 un frammento presente in fondo a entrambe supera il primo di una sola. Altre profondità
  non sono state provate.
- Cinque passaggi su 39 sono spezzati dall'estrazione del PDF: per loro vale la regola dell'80%.
- In produzione le ricerche le scrive il router: il contesto delle risposte non è il top-10 misurato.

## File

Tabelle in LaTeX: `tabelle.tex` e `sensibilita.tex` (pacchetto `booktabs`). Domande, top-10, risposte
e valori di RAGAS per domanda sono nell'archivio privato, in
`valutazione sperimentale/esecuzioni/rag-v1/`.
