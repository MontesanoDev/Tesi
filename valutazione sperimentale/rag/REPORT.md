# Valutazione della chat RAG: BM25, denso e ibrido

Set `rag-v1`, congelato il 18 dicembre 2026. Misura unica del 29 dicembre 2026, branch
`valutazione-rag`. Domande, corpus, regole, motore e misure erano fissati prima delle run
(commit `b6f0ed1`, impronta del backend `812b3b69a043`); le scelte aperte sono nel
[README](README.md). Dopo aver visto i numeri non è cambiato nulla nel motore né nelle misure.

In fondo c'è un [esperimento aggiuntivo](#esperimento-aggiuntivo-domande-naturali-v2), deciso dopo questa
misura: non la modifica e non la sostituisce.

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

---

# Esperimento aggiuntivo: domande naturali (v2)

**Deciso dopo aver visto i risultati di rag-v1, che restano la misura principale.** Le domande v1
riprendono i termini dei documenti e favoriscono il BM25. Qui le stesse 35 domande con risposta sono
riscritte come le farebbe un utente (`rag-v2-naturali`, congelato il 29 dicembre 2026). Tipo, risposta
attesa, passaggi, indice, motori ed etichette di rilevanza sono gli stessi. Secondo il LEGGIMI del
set, le parole della domanda presenti nel passaggio scendono in media dal 40% al 15%. Solo ricerca,
un solo giro. Protocollo e codice erano a commit prima delle run (`ac3cbd9`), nel [README](README.md). Costo:
0,006 $. Le 210 classifiche v1 rifatte coincidono tutte con quelle salvate.

**Che cosa misurava rag-v1.** Ai motori arrivava la domanda originale, senza riscrittura; le ricerche
scritte dal modello servivano solo alle risposte. A FTS5 basta un termine: le parole sono unite con
`OR`, poi l'app riordina i candidati e premia chi ne contiene di più.

## Sintesi dell'esperimento

1. **Con domande naturali il BM25 crolla.** Senza riscrittura la MRR passa da 0,661 a 0,213:
   differenza −0,448, IC 95% da −0,588 a −0,301. Il denso perde molto meno, da 0,512 a 0,375.
2. **Senza riscrittura l'ordine si rovescia.** Sulle v2 il denso supera il BM25 di 0,162 in MRR (IC da
   +0,033 a +0,294) e di 0,200 in recall@1. Sulle altre recall la differenza non esclude lo zero.
3. **La riscrittura del router attenua il problema.** Sul BM25 v2 la MRR sale da 0,213 a 0,385. Con la
   riscrittura nessuna differenza tra motori sulle v2 esclude lo zero.
4. **L'ibrido non è il migliore in modo misurabile.** Sulle v2 supera il BM25 in MRR senza riscrittura
   (+0,106, IC da +0,014 a +0,206), mai il denso.
5. **Il recupero resta debole per tutti.** Nel percorso dell'app, in più di un terzo delle domande v2
   dal contesto manca almeno un passaggio cercato: recall@10 tra 0,600 e 0,657.

## Domande v1 e v2, con e senza riscrittura

*Senza riscrittura*: la domanda al motore, top-10. *Con riscrittura*: il percorso dell'app, con le
ricerche del router, quattro frammenti e i vicini, al massimo otto in tutto.

| Motore | Ricerca | Domande | recall@1 | recall@3 | recall@5 | recall@10 | MRR |
|---|---|---|---:|---:|---:|---:|---:|
| BM25 | senza riscrittura | v1 | 0,571 | 0,743 | 0,800 | 0,829 | 0,661 |
| BM25 | senza riscrittura | v2 | 0,114 | 0,314 | 0,343 | 0,400 | 0,213 |
| BM25 | con riscrittura | v1 | 0,543 | 0,629 | 0,686 | 0,686 | 0,592 |
| BM25 | con riscrittura | v2 | 0,286 | 0,457 | 0,514 | 0,600 | 0,385 |
| Denso | senza riscrittura | v1 | 0,429 | 0,571 | 0,600 | 0,629 | 0,512 |
| Denso | senza riscrittura | v2 | 0,314 | 0,400 | 0,457 | 0,486 | 0,375 |
| Denso | con riscrittura | v1 | 0,429 | 0,629 | 0,714 | 0,771 | 0,547 |
| Denso | con riscrittura | v2 | 0,343 | 0,429 | 0,514 | 0,657 | 0,420 |
| Ibrido | senza riscrittura | v1 | 0,514 | 0,686 | 0,714 | 0,771 | 0,611 |
| Ibrido | senza riscrittura | v2 | 0,257 | 0,314 | 0,400 | 0,486 | 0,319 |
| Ibrido | con riscrittura | v1 | 0,543 | 0,629 | 0,657 | 0,714 | 0,590 |
| Ibrido | con riscrittura | v2 | 0,314 | 0,486 | 0,600 | 0,629 | 0,425 |

I due percorsi cambiano anche per profondità e vicini. A parità di profondità, con dieci frammenti per
ricerca e senza vicini, sulle v2 la riscrittura dà valori vicini a quelli dell'app:

| Motore | Domande | recall@1 | recall@3 | recall@5 | recall@10 | MRR |
|---|---|---:|---:|---:|---:|---:|
| BM25 | v1 | 0,543 | 0,629 | 0,714 | 0,771 | 0,606 |
| BM25 | v2 | 0,286 | 0,457 | 0,514 | 0,629 | 0,390 |
| Denso | v1 | 0,429 | 0,629 | 0,657 | 0,714 | 0,533 |
| Denso | v2 | 0,343 | 0,429 | 0,457 | 0,629 | 0,412 |
| Ibrido | v1 | 0,543 | 0,629 | 0,657 | 0,771 | 0,600 |
| Ibrido | v2 | 0,314 | 0,486 | 0,600 | 0,657 | 0,427 |

Con le domande v2 il router ha risposto direttamente a tre (Q11, Q26, Q32), senza cercare nelle fonti.
Con le v1 succede solo a Q35, letta come confronto con un modulo assente. Nel percorso dell'app queste
domande contano come non recuperate.

## Domande v2 meno domande v1

Bootstrap appaiato per domanda, 10.000 ricampionamenti.

Senza riscrittura:

| Motore | Misura | Differenza | IC 95% | Esclude lo zero |
|---|---|---:|---:|---:|
| BM25 | recall@1 | -0,457 | [-0,629; -0,257] | sì |
| BM25 | recall@3 | -0,429 | [-0,600; -0,257] | sì |
| BM25 | recall@5 | -0,457 | [-0,629; -0,286] | sì |
| BM25 | recall@10 | -0,429 | [-0,600; -0,257] | sì |
| BM25 | MRR | -0,448 | [-0,588; -0,301] | sì |
| Denso | recall@1 | -0,114 | [-0,286; +0,029] | no |
| Denso | recall@3 | -0,171 | [-0,314; -0,029] | sì |
| Denso | recall@5 | -0,143 | [-0,314; +0,029] | no |
| Denso | recall@10 | -0,143 | [-0,314; +0,029] | no |
| Denso | MRR | -0,137 | [-0,281; -0,006] | sì |
| Ibrido | recall@1 | -0,257 | [-0,429; -0,086] | sì |
| Ibrido | recall@3 | -0,371 | [-0,543; -0,229] | sì |
| Ibrido | recall@5 | -0,314 | [-0,486; -0,171] | sì |
| Ibrido | recall@10 | -0,286 | [-0,457; -0,114] | sì |
| Ibrido | MRR | -0,292 | [-0,443; -0,143] | sì |

Con riscrittura:

| Motore | Misura | Differenza | IC 95% | Esclude lo zero |
|---|---|---:|---:|---:|
| BM25 | recall@1 | -0,257 | [-0,400; -0,114] | sì |
| BM25 | recall@3 | -0,171 | [-0,343; +0,000] | no |
| BM25 | recall@5 | -0,171 | [-0,343; +0,000] | no |
| BM25 | recall@10 | -0,086 | [-0,257; +0,086] | no |
| BM25 | MRR | -0,207 | [-0,355; -0,069] | sì |
| Denso | recall@1 | -0,086 | [-0,257; +0,086] | no |
| Denso | recall@3 | -0,200 | [-0,371; -0,029] | sì |
| Denso | recall@5 | -0,200 | [-0,371; -0,029] | sì |
| Denso | recall@10 | -0,114 | [-0,314; +0,086] | no |
| Denso | MRR | -0,128 | [-0,272; +0,016] | no |
| Ibrido | recall@1 | -0,229 | [-0,400; -0,057] | sì |
| Ibrido | recall@3 | -0,143 | [-0,314; +0,029] | no |
| Ibrido | recall@5 | -0,057 | [-0,229; +0,114] | no |
| Ibrido | recall@10 | -0,086 | [-0,257; +0,086] | no |
| Ibrido | MRR | -0,166 | [-0,317; -0,008] | sì |

## Differenze tra motori sulle domande v2

Senza riscrittura:

| Coppia | Misura | Differenza | IC 95% | Esclude lo zero |
|---|---|---:|---:|---:|
| Denso - BM25 | recall@1 | +0,200 | [+0,057; +0,371] | sì |
| Denso - BM25 | recall@3 | +0,086 | [-0,086; +0,257] | no |
| Denso - BM25 | recall@5 | +0,114 | [-0,057; +0,286] | no |
| Denso - BM25 | recall@10 | +0,086 | [-0,086; +0,257] | no |
| Denso - BM25 | MRR | +0,162 | [+0,033; +0,294] | sì |
| Ibrido - BM25 | recall@1 | +0,143 | [+0,000; +0,286] | no |
| Ibrido - BM25 | recall@3 | +0,000 | [-0,114; +0,114] | no |
| Ibrido - BM25 | recall@5 | +0,057 | [-0,057; +0,171] | no |
| Ibrido - BM25 | recall@10 | +0,086 | [-0,029; +0,200] | no |
| Ibrido - BM25 | MRR | +0,106 | [+0,014; +0,206] | sì |
| Ibrido - Denso | recall@1 | -0,057 | [-0,171; +0,057] | no |
| Ibrido - Denso | recall@3 | -0,086 | [-0,200; +0,029] | no |
| Ibrido - Denso | recall@5 | -0,057 | [-0,200; +0,086] | no |
| Ibrido - Denso | recall@10 | +0,000 | [-0,114; +0,114] | no |
| Ibrido - Denso | MRR | -0,056 | [-0,152; +0,026] | no |

Con riscrittura:

| Coppia | Misura | Differenza | IC 95% | Esclude lo zero |
|---|---|---:|---:|---:|
| Denso - BM25 | recall@1 | +0,057 | [-0,114; +0,229] | no |
| Denso - BM25 | recall@3 | -0,029 | [-0,200; +0,143] | no |
| Denso - BM25 | recall@5 | +0,000 | [-0,200; +0,200] | no |
| Denso - BM25 | recall@10 | +0,057 | [-0,114; +0,229] | no |
| Denso - BM25 | MRR | +0,034 | [-0,118; +0,181] | no |
| Ibrido - BM25 | recall@1 | +0,029 | [-0,086; +0,171] | no |
| Ibrido - BM25 | recall@3 | +0,029 | [-0,086; +0,143] | no |
| Ibrido - BM25 | recall@5 | +0,086 | [-0,057; +0,229] | no |
| Ibrido - BM25 | recall@10 | +0,029 | [-0,143; +0,200] | no |
| Ibrido - BM25 | MRR | +0,039 | [-0,062; +0,132] | no |
| Ibrido - Denso | recall@1 | -0,029 | [-0,143; +0,086] | no |
| Ibrido - Denso | recall@3 | +0,057 | [-0,086; +0,200] | no |
| Ibrido - Denso | recall@5 | +0,086 | [-0,057; +0,229] | no |
| Ibrido - Denso | recall@10 | -0,029 | [-0,171; +0,114] | no |
| Ibrido - Denso | MRR | +0,005 | [-0,099; +0,107] | no |

## Denso contro BM25 sulle domande v1

| Ricerca | Misura | Differenza | IC 95% | Esclude lo zero |
|---|---|---:|---:|---:|
| senza riscrittura | recall@1 | -0,143 | [-0,343; +0,057] | no |
| senza riscrittura | recall@3 | -0,171 | [-0,314; -0,029] | sì |
| senza riscrittura | recall@5 | -0,200 | [-0,343; -0,057] | sì |
| senza riscrittura | recall@10 | -0,200 | [-0,343; -0,057] | sì |
| senza riscrittura | MRR | -0,149 | [-0,300; +0,001] | no |
| con riscrittura | recall@1 | -0,114 | [-0,314; +0,086] | no |
| con riscrittura | recall@3 | +0,000 | [-0,171; +0,171] | no |
| con riscrittura | recall@5 | +0,029 | [-0,143; +0,200] | no |
| con riscrittura | recall@10 | +0,086 | [-0,057; +0,229] | no |
| con riscrittura | MRR | -0,045 | [-0,193; +0,105] | no |

Sulle v1, senza riscrittura, il vantaggio del BM25 sul denso esclude lo zero per recall@3, @5 e @10;
per la MRR l'intervallo arriva appena allo zero. Con la riscrittura non resta alcuna differenza
misurabile.

## Per tipo di domanda

Senza riscrittura:

| Tipo | Motore | Domande | recall@1 | recall@3 | recall@5 | recall@10 | MRR |
|---|---|---|---:|---:|---:|---:|---:|
| esatta (n = 26) | BM25 | v1 | 0,692 | 0,846 | 0,885 | 0,885 | 0,766 |
| esatta (n = 26) | BM25 | v2 | 0,154 | 0,423 | 0,423 | 0,500 | 0,280 |
| esatta (n = 26) | Denso | v1 | 0,423 | 0,615 | 0,654 | 0,692 | 0,535 |
| esatta (n = 26) | Denso | v2 | 0,385 | 0,500 | 0,538 | 0,577 | 0,457 |
| esatta (n = 26) | Ibrido | v1 | 0,577 | 0,769 | 0,769 | 0,808 | 0,673 |
| esatta (n = 26) | Ibrido | v2 | 0,346 | 0,423 | 0,500 | 0,615 | 0,420 |
| descrittiva (n = 6) | BM25 | v1 | 0,333 | 0,500 | 0,500 | 0,667 | 0,440 |
| descrittiva (n = 6) | BM25 | v2 | 0,000 | 0,000 | 0,167 | 0,167 | 0,033 |
| descrittiva (n = 6) | Denso | v1 | 0,667 | 0,667 | 0,667 | 0,667 | 0,667 |
| descrittiva (n = 6) | Denso | v2 | 0,167 | 0,167 | 0,167 | 0,167 | 0,167 |
| descrittiva (n = 6) | Ibrido | v1 | 0,500 | 0,500 | 0,500 | 0,667 | 0,521 |
| descrittiva (n = 6) | Ibrido | v2 | 0,000 | 0,000 | 0,167 | 0,167 | 0,042 |
| multi-fonte (n = 3) | BM25 | v1 | 0,000 | 0,333 | 0,667 | 0,667 | 0,194 |
| multi-fonte (n = 3) | BM25 | v2 | 0,000 | 0,000 | 0,000 | 0,000 | 0,000 |
| multi-fonte (n = 3) | Denso | v1 | 0,000 | 0,000 | 0,000 | 0,000 | 0,000 |
| multi-fonte (n = 3) | Denso | v2 | 0,000 | 0,000 | 0,333 | 0,333 | 0,083 |
| multi-fonte (n = 3) | Ibrido | v1 | 0,000 | 0,333 | 0,667 | 0,667 | 0,250 |
| multi-fonte (n = 3) | Ibrido | v2 | 0,000 | 0,000 | 0,000 | 0,000 | 0,000 |

Con riscrittura:

| Tipo | Motore | Domande | recall@1 | recall@3 | recall@5 | recall@10 | MRR |
|---|---|---|---:|---:|---:|---:|---:|
| esatta (n = 26) | BM25 | v1 | 0,654 | 0,769 | 0,808 | 0,808 | 0,713 |
| esatta (n = 26) | BM25 | v2 | 0,308 | 0,462 | 0,538 | 0,654 | 0,410 |
| esatta (n = 26) | Denso | v1 | 0,423 | 0,692 | 0,808 | 0,885 | 0,583 |
| esatta (n = 26) | Denso | v2 | 0,346 | 0,462 | 0,577 | 0,654 | 0,434 |
| esatta (n = 26) | Ibrido | v1 | 0,615 | 0,731 | 0,769 | 0,808 | 0,674 |
| esatta (n = 26) | Ibrido | v2 | 0,308 | 0,538 | 0,692 | 0,731 | 0,456 |
| descrittiva (n = 6) | BM25 | v1 | 0,333 | 0,333 | 0,333 | 0,333 | 0,333 |
| descrittiva (n = 6) | BM25 | v2 | 0,333 | 0,500 | 0,500 | 0,500 | 0,389 |
| descrittiva (n = 6) | Denso | v1 | 0,667 | 0,667 | 0,667 | 0,667 | 0,667 |
| descrittiva (n = 6) | Denso | v2 | 0,333 | 0,333 | 0,333 | 0,667 | 0,378 |
| descrittiva (n = 6) | Ibrido | v1 | 0,500 | 0,500 | 0,500 | 0,667 | 0,521 |
| descrittiva (n = 6) | Ibrido | v2 | 0,333 | 0,333 | 0,333 | 0,333 | 0,333 |
| multi-fonte (n = 3) | BM25 | v1 | 0,000 | 0,000 | 0,333 | 0,333 | 0,067 |
| multi-fonte (n = 3) | BM25 | v2 | 0,000 | 0,333 | 0,333 | 0,333 | 0,167 |
| multi-fonte (n = 3) | Denso | v1 | 0,000 | 0,000 | 0,000 | 0,000 | 0,000 |
| multi-fonte (n = 3) | Denso | v2 | 0,333 | 0,333 | 0,333 | 0,667 | 0,381 |
| multi-fonte (n = 3) | Ibrido | v1 | 0,000 | 0,000 | 0,000 | 0,000 | 0,000 |
| multi-fonte (n = 3) | Ibrido | v2 | 0,333 | 0,333 | 0,333 | 0,333 | 0,333 |

## Le cinque domande in cui il BM25 perde di più

Posizione dell'ultimo passaggio cercato, senza riscrittura.

| Domanda | BM25 v1 | BM25 v2 | Denso v1 | Denso v2 | Ibrido v1 | Ibrido v2 |
|---|---:|---:|---:|---:|---:|---:|
| Q26 | 1 | oltre 10 | oltre 10 | oltre 10 | 2 | oltre 10 |
| Q31 | 1 | oltre 10 | oltre 10 | oltre 10 | oltre 10 | oltre 10 |
| Q21 | 1 | oltre 10 | 1 | 1 | 1 | 2 |
| Q29 | 1 | oltre 10 | 1 | oltre 10 | 1 | oltre 10 |
| Q01 | 1 | oltre 10 | 2 | oltre 10 | 1 | oltre 10 |

Nove domande hanno lo stesso calo massimo, dalla prima posizione a oltre la decima: Q01, Q08, Q15, Q18,
Q21, Q24, Q26, Q29 e Q31. Le cinque in tabella vengono dallo spareggio fissato prima, il calo con la
riscrittura.

## Analisi secondaria: senza il rinvio dei frammenti vicini

| Motore | Ricerca | Domande | recall@1 | recall@3 | recall@5 | recall@10 | MRR |
|---|---|---|---:|---:|---:|---:|---:|
| BM25 | senza riscrittura | v1 | 0,571 | 0,743 | 0,829 | 0,857 | 0,671 |
| BM25 | senza riscrittura | v2 | 0,114 | 0,371 | 0,429 | 0,543 | 0,248 |
| BM25 | con riscrittura | v1 | 0,543 | 0,657 | 0,771 | 0,771 | 0,621 |
| BM25 | con riscrittura | v2 | 0,286 | 0,486 | 0,543 | 0,629 | 0,395 |
| Denso | senza riscrittura | v1 | 0,429 | 0,629 | 0,743 | 0,800 | 0,555 |
| Denso | senza riscrittura | v2 | 0,314 | 0,457 | 0,571 | 0,657 | 0,413 |
| Denso | con riscrittura | v1 | 0,429 | 0,686 | 0,771 | 0,771 | 0,561 |
| Denso | con riscrittura | v2 | 0,343 | 0,457 | 0,543 | 0,657 | 0,431 |
| Ibrido | senza riscrittura | v1 | 0,514 | 0,771 | 0,829 | 0,914 | 0,655 |
| Ibrido | senza riscrittura | v2 | 0,257 | 0,400 | 0,514 | 0,657 | 0,362 |
| Ibrido | con riscrittura | v1 | 0,543 | 0,657 | 0,714 | 0,771 | 0,610 |
| Ibrido | con riscrittura | v2 | 0,314 | 0,486 | 0,600 | 0,657 | 0,429 |

Senza riscrittura tutti i motori salgono; nel percorso dell'app l'effetto sulle v2 è piccolo. Sulle v2 le differenze tra motori che escludono lo zero sono le stesse della tabella
principale. Sulle v1, invece, il vantaggio del BM25 sul denso non esclude più lo zero in nessuna
misura. Le altre tabelle sono in `tabelle-v2.md`.

## Limiti dell'esperimento

- È successivo alla prima misura e ne conosceva i risultati: esplora una spiegazione, non la conferma.
- Le domande v2 sono state scritte da un assistente AI e riviste dal candidato, non raccolte da utenti.
- Sono 35 domande, un solo giro, e molti intervalli senza correzione per i confronti multipli.
- Molte domande naturali non nominano l'azienda o il documento, come succede in una chat: parte del calo
  può venire da lì e non solo dalle parole diverse.
- L'effetto della riscrittura non era tra i confronti fissati prima: è riportato senza intervallo.
- Il router è un modello: un altro giro potrebbe scrivere ricerche diverse.

Tabelle in LaTeX: `tabelle-v2.tex`. Domande, ricerche del router e classifiche sono nell'archivio
privato, in `valutazione sperimentale/esecuzioni/rag-v2-naturali/`.
