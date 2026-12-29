# Diagnosi del dialogo di compilazione (22/12/2026)

Fonte: le 30 run di sviluppo della serie `sviluppo-v6.1` (motore identico a v6-finale), 5 per
caso. Nessuna nuova chiamata al modello. Si rigenera con
`valutazione sperimentale/laboratorio/diagnosi_dialogo.py`. L'operatore invia solo voci del
copione, quindi una risposta rifiutata a una domanda posta è attrito del sistema. I turni
comprendono l'ultimo, che chiede la bozza. L'attesa per turno somma la risposta e il passo
automatico che la segue (il narratore); l'analisi iniziale è esclusa.

| Caso | Run | Turni | Domande poste | Altri temi aperti al primo messaggio | Ripetute | Già decise | Risposte valide rifiutate | Messaggi con parti perse | LLM per turno | Attesa per turno (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| bella-v1 | 5 | 2.2 | 1.2 | 0.6 | 0.0 | 0.0 | 0.4 | 1.0 | 3.2 | 5.3 |
| catanzaro-v1-solo-bando | 5 | 1.4 | 0.6 | 0.4 | 0.0 | 0.0 | 0.0 | 0.0 | 2.0 | 8.1 |
| cesano-v1 | 5 | 3.0 | 2.0 | 1.0 | 1.0 | 0.0 | 2.0 | 1.0 | 3.0 | 3.8 |
| craa-v1 | 5 | 3.2 | 2.8 | 2.2 | 0.0 | 0.0 | 0.4 | 0.0 | 2.3 | 2.9 |
| minervino-v2 | 5 | 2.8 | 2.4 | 3.6 | 0.2 | 0.0 | 0.8 | 1.2 | 3.9 | 12.8 |
| trapani-v1 | 5 | 3.6 | 2.4 | 2.8 | 0.6 | 0.0 | 0.8 | 0.8 | 3.1 | 4.2 |
| **Media** | 30 | 2.7 | 1.9 | 1.8 | 0.3 | 0.0 | 0.7 | 0.7 | 3.0 | 5.9 |

Totali: 109 chiamate del router, 73 della guardia, 58 del narratore; 26 seconde letture dello
stesso messaggio.

Motivi dei 22 rifiuti:

| Motivo | N |
|---|---|
| La conferma non riguarda la dichiarazione e i valori correnti | 16 |
| Risposta ambigua o non pertinente alla domanda | 3 |
| Valore non valido per la posizione DOCX | 1 |
| Istruzione libera senza verifica indipendente | 1 |
| Non riguarda questa domanda | 1 |

## Le 5 cause principali

1. **Le autorizzazioni delle dichiarazioni non si possono dare (16 rifiuti su 22).** Il formato
   compatto della v6 riscrive su una riga la domanda di autorizzazione; `receipt_scope` confronta
   poi quel testo con l'originale su due righe e fallisce sempre, anche per un rinvio. La domanda
   torna una seconda volta e poi la guardia dei cicli la chiude lasciando il campo vuoto. Spiega 8
   delle 9 domande ripetute (Cesano, Trapani). Riguarda anche v6-finale e v6.0.1: a flag spento il
   comportamento resta com'è.
2. **Un solo tema per messaggio.** Tutti i 57 messaggi con domande ne pongono una; le altre sono
   solo elencate in «Poi restano» (1,8 in media al primo messaggio, 3,6 a Minervino). Ogni tema
   costa un turno.
3. **Ogni risposta passa da tre modelli.** Router, guardia e narratore anche per un sì o una data:
   3,0 chiamate e 5,9 s per turno (12,8 s a Minervino).
4. **Parti del messaggio perse.** Rispondere a più temi insieme in testo libero supera i limiti del
   router: 0,7 messaggi per run tornano con «Non ho registrato questa parte», e 26 volte il
   messaggio è stato letto due volte.
5. **Messaggi lunghi che si ripetono e domande troncate.** Un messaggio del sistema ha in media 115 parole
   (fino a 296); in 47 messaggi su 81 almeno una frase è ripetuta identica. In 32 su 81 c'è un testo
   tagliato.
   Le clausole delle dichiarazioni sono tagliate
   con «…», quindi si chiede di confermare un testo che non si vede per intero.
