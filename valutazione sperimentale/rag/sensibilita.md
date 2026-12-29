**Post-hoc: recupero senza il rinvio dei frammenti adiacenti (n = 35)**

| Configurazione | recall@1 | recall@3 | recall@5 | recall@10 | MRR |
|---|---:|---:|---:|---:|---:|
| BM25 | 0,571 | 0,743 | 0,829 | 0,857 | 0,671 |
| Denso | 0,429 | 0,629 | 0,743 | 0,800 | 0,555 |
| Ibrido | 0,514 | 0,771 | 0,829 | 0,914 | 0,655 |

**Post-hoc: ibrido meno la migliore delle altre due**

| Misura | Confronto con | Differenza | IC 95% |
|---|---|---:|---:|
| recall@1 | BM25 | -0,057 | [-0,200; +0,086] |
| recall@3 | BM25 | +0,029 | [-0,057; +0,143] |
| recall@5 | BM25 | +0,000 | [+0,000; +0,000] |
| recall@10 | BM25 | +0,057 | [+0,000; +0,143] |
| MRR | BM25 | -0,016 | [-0,108; +0,072] |
