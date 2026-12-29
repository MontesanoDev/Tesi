**Recupero, tutte le domande con risposta (n = 35)**

| Configurazione | recall@1 | recall@3 | recall@5 | recall@10 | MRR |
|---|---:|---:|---:|---:|---:|
| BM25 | 0,571 | 0,743 | 0,800 | 0,829 | 0,661 |
| Denso | 0,429 | 0,571 | 0,600 | 0,629 | 0,512 |
| Ibrido | 0,514 | 0,686 | 0,714 | 0,771 | 0,611 |

**Recupero per tipo di domanda**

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

**Recall per passaggio di riferimento**

| Configurazione | @1 | @3 | @5 | @10 |
|---|---:|---:|---:|---:|
| BM25 | 0,600 | 0,771 | 0,814 | 0,843 |
| Denso | 0,457 | 0,600 | 0,629 | 0,671 |
| Ibrido | 0,543 | 0,714 | 0,729 | 0,786 |

**Ibrido meno la migliore delle altre due (bootstrap appaiato, 10.000 ricampionamenti)**

| Misura | Confronto con | Differenza | IC 95% | Esclude lo zero |
|---|---|---:|---:|---:|
| recall@1 | BM25 | -0,057 | [-0,200; +0,086] | no |
| recall@3 | BM25 | -0,057 | [-0,171; +0,057] | no |
| recall@5 | BM25 | -0,086 | [-0,200; +0,000] | no |
| recall@10 | BM25 | -0,057 | [-0,143; +0,000] | no |
| MRR | BM25 | -0,051 | [-0,162; +0,052] | no |

**Domande senza risposta nel corpus (n = 4)**

| Configurazione | Dichiara che manca | Inventa |
|---|---:|---:|
| BM25 | 4 | 0 |
| Denso | 4 | 0 |
| Ibrido | 4 | 0 |

**RAGAS, giudice DeepSeek (misura secondaria)**

| Configurazione | Faithfulness | Answer relevancy | Context precision | Context recall | Valori mancanti |
|---|---:|---:|---:|---:|---:|
| BM25 | 0,932 | 0,732 | 0,664 | 0,854 | 0 |
| Denso | 0,926 | 0,715 | 0,583 | 0,829 | 0 |
| Ibrido | 0,951 | 0,739 | 0,635 | 0,829 | 0 |

**Tempi e token medi per domanda**

| Configurazione | Ricerca (s) | Risposta (s) | Token in ingresso | Token in uscita |
|---|---:|---:|---:|---:|
| BM25 | 0,015 | 1,457 | 4619 | 152 |
| Denso | 0,200 | 1,439 | 4604 | 145 |
| Ibrido | 0,129 | 1,517 | 4593 | 151 |
