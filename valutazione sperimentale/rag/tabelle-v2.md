**Domande v1 e v2 per motore, con e senza riscrittura (n = 35)**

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

**Per tipo di domanda, senza riscrittura**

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

**Domande v2 meno domande v1, senza riscrittura**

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

**Differenze tra motori sulle domande v2, senza riscrittura**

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

**Per tipo di domanda, con riscrittura**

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

**Domande v2 meno domande v1, con riscrittura**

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

**Differenze tra motori sulle domande v2, con riscrittura**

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

**Denso meno BM25 sulle domande v1**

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

**Controllo: ricerche del router con la stessa profondità della domanda originale**

| Motore | Domande | recall@1 | recall@3 | recall@5 | recall@10 | MRR |
|---|---|---:|---:|---:|---:|---:|
| BM25 | v1 | 0,543 | 0,629 | 0,714 | 0,771 | 0,606 |
| BM25 | v2 | 0,286 | 0,457 | 0,514 | 0,629 | 0,390 |
| Denso | v1 | 0,429 | 0,629 | 0,657 | 0,714 | 0,533 |
| Denso | v2 | 0,343 | 0,429 | 0,457 | 0,629 | 0,412 |
| Ibrido | v1 | 0,543 | 0,629 | 0,657 | 0,771 | 0,600 |
| Ibrido | v2 | 0,314 | 0,486 | 0,600 | 0,657 | 0,427 |

**Le cinque domande in cui il BM25 perde di più, posizione senza riscrittura**

| Domanda | BM25 v1 | BM25 v2 | Denso v1 | Denso v2 | Ibrido v1 | Ibrido v2 |
|---|---:|---:|---:|---:|---:|---:|
| Q26 | 1 | oltre 10 | oltre 10 | oltre 10 | 2 | oltre 10 |
| Q31 | 1 | oltre 10 | oltre 10 | oltre 10 | oltre 10 | oltre 10 |
| Q21 | 1 | oltre 10 | 1 | 1 | 1 | 2 |
| Q29 | 1 | oltre 10 | 1 | oltre 10 | 1 | oltre 10 |
| Q01 | 1 | oltre 10 | 2 | oltre 10 | 1 | oltre 10 |

**Domande v1 e v2 per motore, con e senza riscrittura (n = 35). Secondaria: senza rinvio dei vicini**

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

**Per tipo di domanda, senza riscrittura. Secondaria: senza rinvio dei vicini**

| Tipo | Motore | Domande | recall@1 | recall@3 | recall@5 | recall@10 | MRR |
|---|---|---|---:|---:|---:|---:|---:|
| esatta (n = 26) | BM25 | v1 | 0,692 | 0,846 | 0,923 | 0,923 | 0,780 |
| esatta (n = 26) | BM25 | v2 | 0,154 | 0,462 | 0,500 | 0,615 | 0,307 |
| esatta (n = 26) | Denso | v1 | 0,423 | 0,692 | 0,846 | 0,923 | 0,594 |
| esatta (n = 26) | Denso | v2 | 0,385 | 0,538 | 0,577 | 0,692 | 0,478 |
| esatta (n = 26) | Ibrido | v1 | 0,577 | 0,885 | 0,923 | 0,923 | 0,726 |
| esatta (n = 26) | Ibrido | v2 | 0,346 | 0,462 | 0,577 | 0,692 | 0,444 |
| descrittiva (n = 6) | BM25 | v1 | 0,333 | 0,500 | 0,500 | 0,667 | 0,435 |
| descrittiva (n = 6) | BM25 | v2 | 0,000 | 0,000 | 0,167 | 0,167 | 0,033 |
| descrittiva (n = 6) | Denso | v1 | 0,667 | 0,667 | 0,667 | 0,667 | 0,667 |
| descrittiva (n = 6) | Denso | v2 | 0,167 | 0,333 | 0,500 | 0,500 | 0,264 |
| descrittiva (n = 6) | Ibrido | v1 | 0,500 | 0,500 | 0,500 | 0,833 | 0,544 |
| descrittiva (n = 6) | Ibrido | v2 | 0,000 | 0,000 | 0,167 | 0,500 | 0,078 |
| multi-fonte (n = 3) | BM25 | v1 | 0,000 | 0,333 | 0,667 | 0,667 | 0,194 |
| multi-fonte (n = 3) | BM25 | v2 | 0,000 | 0,333 | 0,333 | 0,667 | 0,167 |
| multi-fonte (n = 3) | Denso | v1 | 0,000 | 0,000 | 0,000 | 0,000 | 0,000 |
| multi-fonte (n = 3) | Denso | v2 | 0,000 | 0,000 | 0,667 | 0,667 | 0,150 |
| multi-fonte (n = 3) | Ibrido | v1 | 0,000 | 0,333 | 0,667 | 1,000 | 0,267 |
| multi-fonte (n = 3) | Ibrido | v2 | 0,000 | 0,667 | 0,667 | 0,667 | 0,222 |

**Domande v2 meno domande v1, senza riscrittura. Secondaria: senza rinvio dei vicini**

| Motore | Misura | Differenza | IC 95% | Esclude lo zero |
|---|---|---:|---:|---:|
| BM25 | recall@1 | -0,457 | [-0,629; -0,257] | sì |
| BM25 | recall@3 | -0,371 | [-0,571; -0,171] | sì |
| BM25 | recall@5 | -0,400 | [-0,571; -0,229] | sì |
| BM25 | recall@10 | -0,314 | [-0,514; -0,114] | sì |
| BM25 | MRR | -0,423 | [-0,558; -0,274] | sì |
| Denso | recall@1 | -0,114 | [-0,286; +0,029] | no |
| Denso | recall@3 | -0,171 | [-0,314; -0,029] | sì |
| Denso | recall@5 | -0,171 | [-0,343; +0,000] | no |
| Denso | recall@10 | -0,143 | [-0,314; +0,029] | no |
| Denso | MRR | -0,142 | [-0,264; -0,028] | sì |
| Ibrido | recall@1 | -0,257 | [-0,429; -0,086] | sì |
| Ibrido | recall@3 | -0,371 | [-0,571; -0,171] | sì |
| Ibrido | recall@5 | -0,314 | [-0,486; -0,143] | sì |
| Ibrido | recall@10 | -0,257 | [-0,400; -0,114] | sì |
| Ibrido | MRR | -0,293 | [-0,439; -0,150] | sì |

**Differenze tra motori sulle domande v2, senza riscrittura. Secondaria: senza rinvio dei vicini**

| Coppia | Misura | Differenza | IC 95% | Esclude lo zero |
|---|---|---:|---:|---:|
| Denso - BM25 | recall@1 | +0,200 | [+0,057; +0,371] | sì |
| Denso - BM25 | recall@3 | +0,086 | [-0,086; +0,257] | no |
| Denso - BM25 | recall@5 | +0,143 | [-0,029; +0,314] | no |
| Denso - BM25 | recall@10 | +0,114 | [-0,086; +0,314] | no |
| Denso - BM25 | MRR | +0,165 | [+0,032; +0,299] | sì |
| Ibrido - BM25 | recall@1 | +0,143 | [+0,000; +0,286] | no |
| Ibrido - BM25 | recall@3 | +0,029 | [-0,086; +0,143] | no |
| Ibrido - BM25 | recall@5 | +0,086 | [-0,029; +0,200] | no |
| Ibrido - BM25 | recall@10 | +0,114 | [-0,029; +0,257] | no |
| Ibrido - BM25 | MRR | +0,114 | [+0,026; +0,207] | sì |
| Ibrido - Denso | recall@1 | -0,057 | [-0,171; +0,057] | no |
| Ibrido - Denso | recall@3 | -0,057 | [-0,200; +0,086] | no |
| Ibrido - Denso | recall@5 | -0,057 | [-0,200; +0,086] | no |
| Ibrido - Denso | recall@10 | +0,000 | [-0,114; +0,114] | no |
| Ibrido - Denso | MRR | -0,051 | [-0,148; +0,033] | no |

**Per tipo di domanda, con riscrittura. Secondaria: senza rinvio dei vicini**

| Tipo | Motore | Domande | recall@1 | recall@3 | recall@5 | recall@10 | MRR |
|---|---|---|---:|---:|---:|---:|---:|
| esatta (n = 26) | BM25 | v1 | 0,654 | 0,808 | 0,885 | 0,885 | 0,742 |
| esatta (n = 26) | BM25 | v2 | 0,308 | 0,500 | 0,577 | 0,692 | 0,423 |
| esatta (n = 26) | Denso | v1 | 0,423 | 0,769 | 0,885 | 0,885 | 0,602 |
| esatta (n = 26) | Denso | v2 | 0,346 | 0,462 | 0,577 | 0,654 | 0,436 |
| esatta (n = 26) | Ibrido | v1 | 0,615 | 0,769 | 0,846 | 0,885 | 0,702 |
| esatta (n = 26) | Ibrido | v2 | 0,308 | 0,538 | 0,654 | 0,731 | 0,452 |
| descrittiva (n = 6) | BM25 | v1 | 0,333 | 0,333 | 0,333 | 0,333 | 0,333 |
| descrittiva (n = 6) | BM25 | v2 | 0,333 | 0,500 | 0,500 | 0,500 | 0,389 |
| descrittiva (n = 6) | Denso | v1 | 0,667 | 0,667 | 0,667 | 0,667 | 0,667 |
| descrittiva (n = 6) | Denso | v2 | 0,333 | 0,500 | 0,500 | 0,667 | 0,438 |
| descrittiva (n = 6) | Ibrido | v1 | 0,500 | 0,500 | 0,500 | 0,667 | 0,521 |
| descrittiva (n = 6) | Ibrido | v2 | 0,333 | 0,333 | 0,500 | 0,500 | 0,375 |
| multi-fonte (n = 3) | BM25 | v1 | 0,000 | 0,000 | 0,667 | 0,667 | 0,150 |
| multi-fonte (n = 3) | BM25 | v2 | 0,000 | 0,333 | 0,333 | 0,333 | 0,167 |
| multi-fonte (n = 3) | Denso | v1 | 0,000 | 0,000 | 0,000 | 0,000 | 0,000 |
| multi-fonte (n = 3) | Denso | v2 | 0,333 | 0,333 | 0,333 | 0,667 | 0,381 |
| multi-fonte (n = 3) | Ibrido | v1 | 0,000 | 0,000 | 0,000 | 0,000 | 0,000 |
| multi-fonte (n = 3) | Ibrido | v2 | 0,333 | 0,333 | 0,333 | 0,333 | 0,333 |

**Domande v2 meno domande v1, con riscrittura. Secondaria: senza rinvio dei vicini**

| Motore | Misura | Differenza | IC 95% | Esclude lo zero |
|---|---|---:|---:|---:|
| BM25 | recall@1 | -0,257 | [-0,400; -0,114] | sì |
| BM25 | recall@3 | -0,171 | [-0,343; +0,000] | no |
| BM25 | recall@5 | -0,229 | [-0,400; -0,057] | sì |
| BM25 | recall@10 | -0,143 | [-0,314; +0,029] | no |
| BM25 | MRR | -0,226 | [-0,370; -0,090] | sì |
| Denso | recall@1 | -0,086 | [-0,257; +0,086] | no |
| Denso | recall@3 | -0,229 | [-0,400; -0,057] | sì |
| Denso | recall@5 | -0,229 | [-0,400; -0,057] | sì |
| Denso | recall@10 | -0,114 | [-0,314; +0,086] | no |
| Denso | MRR | -0,130 | [-0,269; +0,010] | no |
| Ibrido | recall@1 | -0,229 | [-0,400; -0,057] | sì |
| Ibrido | recall@3 | -0,171 | [-0,343; +0,000] | no |
| Ibrido | recall@5 | -0,114 | [-0,314; +0,086] | no |
| Ibrido | recall@10 | -0,114 | [-0,286; +0,057] | no |
| Ibrido | MRR | -0,182 | [-0,333; -0,024] | sì |

**Differenze tra motori sulle domande v2, con riscrittura. Secondaria: senza rinvio dei vicini**

| Coppia | Misura | Differenza | IC 95% | Esclude lo zero |
|---|---|---:|---:|---:|
| Denso - BM25 | recall@1 | +0,057 | [-0,114; +0,229] | no |
| Denso - BM25 | recall@3 | -0,029 | [-0,200; +0,143] | no |
| Denso - BM25 | recall@5 | +0,000 | [-0,200; +0,200] | no |
| Denso - BM25 | recall@10 | +0,029 | [-0,143; +0,200] | no |
| Denso - BM25 | MRR | +0,036 | [-0,108; +0,180] | no |
| Ibrido - BM25 | recall@1 | +0,029 | [-0,086; +0,171] | no |
| Ibrido - BM25 | recall@3 | +0,000 | [-0,143; +0,143] | no |
| Ibrido - BM25 | recall@5 | +0,057 | [-0,086; +0,200] | no |
| Ibrido - BM25 | recall@10 | +0,029 | [-0,114; +0,171] | no |
| Ibrido - BM25 | MRR | +0,034 | [-0,067; +0,125] | no |
| Ibrido - Denso | recall@1 | -0,029 | [-0,143; +0,086] | no |
| Ibrido - Denso | recall@3 | +0,029 | [-0,086; +0,143] | no |
| Ibrido - Denso | recall@5 | +0,057 | [-0,086; +0,200] | no |
| Ibrido - Denso | recall@10 | +0,000 | [-0,114; +0,114] | no |
| Ibrido - Denso | MRR | -0,003 | [-0,099; +0,087] | no |

**Denso meno BM25 sulle domande v1. Secondaria: senza rinvio dei vicini**

| Ricerca | Misura | Differenza | IC 95% | Esclude lo zero |
|---|---|---:|---:|---:|
| senza riscrittura | recall@1 | -0,143 | [-0,343; +0,057] | no |
| senza riscrittura | recall@3 | -0,114 | [-0,286; +0,057] | no |
| senza riscrittura | recall@5 | -0,086 | [-0,200; +0,029] | no |
| senza riscrittura | recall@10 | -0,057 | [-0,171; +0,057] | no |
| senza riscrittura | MRR | -0,116 | [-0,250; +0,022] | no |
| con riscrittura | recall@1 | -0,114 | [-0,314; +0,086] | no |
| con riscrittura | recall@3 | +0,029 | [-0,114; +0,171] | no |
| con riscrittura | recall@5 | +0,000 | [-0,171; +0,171] | no |
| con riscrittura | recall@10 | +0,000 | [-0,171; +0,171] | no |
| con riscrittura | MRR | -0,060 | [-0,201; +0,088] | no |
