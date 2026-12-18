"""BLEU e chrF sulle sezioni compilate, con la baseline del modulo vuoto.

- Punteggio principale: BLEU di corpus (sacreBLEU, impostazioni standard) fra
  le sezioni del GENERATO e quelle del MANUALE.
- Baseline: lo stesso BLEU calcolato sull'ORIGINALE non compilato. Le sezioni
  contengono anche il testo prestampato, identico nelle tre versioni, quindi il
  modulo vuoto ottiene già un punteggio alto: conta solo quanto il GENERATO lo supera.
- Guadagno: quota della distanza fra modulo vuoto e MANUALE coperta dal GENERATO,
  (G - B) / (100 - B). Vale 0 se il GENERATO non aggiunge nulla, 1 se coincide.
- chrF accanto al BLEU: lavora sui caratteri e regge meglio i valori brevi
  (nomi, date, codici), dove il BLEU a 4-grammi è instabile.
- Variante estesa: aggiunge i paragrafi che il GENERATO ha modificato e il
  MANUALE no. La procedura del relatore non li vede; qui un inserimento in un
  campo da lasciare vuoto abbassa il punteggio.
"""

import re

from sacrebleu.metrics import BLEU, CHRF

from valutatore.sezioni import Confronto

_NUMERI = re.compile(r"(\d+)")
METODO_CAMPI = ("valori dei campi di testo (tipo «testo») concatenati con un a capo, "
                "nell'ordine naturale degli ID del gold (p2.s10 dopo p2.s9); riferimento: "
                "valori da scrivere del gold; ipotesi: valori scritti dal sistema sugli stessi "
                "campi, indebiti compresi; spazi compressi; nessuna equivalenza applicata; "
                "BLEU con effective_order (un solo segmento, anche più corto di 4 parole)")


def _corpus(ipotesi: list[str], riferimenti: list[str]) -> dict:
    if not ipotesi:
        return {"bleu": None, "chrf": None}
    bleu, chrf = BLEU(), CHRF()
    return {
        "bleu": round(bleu.corpus_score(ipotesi, [riferimenti]).score, 2),
        "chrf": round(chrf.corpus_score(ipotesi, [riferimenti]).score, 2),
    }


def _guadagno(generato: float | None, base: float | None) -> float | None:
    if generato is None or base is None or base >= 100:
        return None
    return round((generato - base) / (100 - base), 4)


def _blocco(c: Confronto, indici: list[int]) -> dict:
    rif = [c.manuale[i] for i in indici]
    gen = _corpus([c.generato[i] for i in indici], rif)
    base = _corpus([c.originale[i] for i in indici], rif)
    return {
        "paragrafi": len(indici),
        "generato": gen,
        "originale_baseline": base,
        "guadagno": {m: _guadagno(gen[m], base[m]) for m in ("bleu", "chrf")},
    }


def _firma(metrica) -> str:
    """Firma sacreBLEU (versione e parametri), disponibile solo dopo un calcolo."""
    metrica.corpus_score(["x"], [["x"]])
    return str(metrica.get_signature())


def valuta(c: Confronto) -> dict:
    frase = BLEU(effective_order=True)
    chrf = CHRF()
    dettaglio = []
    for i in sorted(c.sezioni + c.fuori_gold):
        dettaglio.append({
            "paragrafo": i,
            "tipo": "sezione" if i in c.sezioni else "fuori_gold",
            "esatto": c.generato[i] == c.manuale[i],
            "bleu": round(frase.sentence_score(c.generato[i], [c.manuale[i]]).score, 2),
            "chrf": round(chrf.sentence_score(c.generato[i], [c.manuale[i]]).score, 2),
            "originale": c.originale[i],
            "manuale": c.manuale[i],
            "generato": c.generato[i],
        })
    return {
        "metodo": {
            "bleu": _firma(BLEU()),
            "chrf": _firma(CHRF()),
            "normalizzazione": "spazi compressi; segnaposto (__, ..., …) ridotti a un simbolo",
        },
        "sezioni": _blocco(c, c.sezioni),
        "estesa": _blocco(c, sorted(c.sezioni + c.fuori_gold)),
        "paragrafi_fuori_gold": len(c.fuori_gold),
        "sezioni_identiche": sum(1 for i in c.sezioni if c.generato[i] == c.manuale[i]),
        "note": c.note,
        "dettaglio": dettaglio,
    }


def _ordine(gold_id: str) -> list:
    return [int(p) if p.isdigit() else p for p in _NUMERI.split(gold_id)]


def campi(righe: list[dict]) -> dict:
    """BLEU e chrF sui soli valori dei campi, senza il testo prestampato del modulo.

    Il BLEU sulle sezioni parte dal punteggio del modulo vuoto (il testo prestampato
    è identico); qui il pavimento è 0: un sistema che non scrive nulla ottiene 0.
    Righe: gli esiti di campi.valuta. Restituisce None se il gold non ha testi da scrivere.
    """
    from valutatore.campi import vuoto

    # Le destinazioni «not_scored» del gold sono escluse anche da qui.
    testi = sorted((r for r in righe if r["tipo"] == "testo" and r["esito"] != "non_valutato"),
                   key=lambda r: _ordine(r["gold_id"]))
    riferimento = [" ".join(str(r["atteso"]).split()) for r in testi if not vuoto(r["atteso"])]
    ipotesi = [" ".join(str(r["sistema"]).split()) for r in testi if not vuoto(r["sistema"])]
    if not riferimento:
        return {"bleu": None, "chrf": None, "campi_gold": 0, "campi_sistema": len(ipotesi),
                "metodo": METODO_CAMPI}
    rif, ip = "\n".join(riferimento), "\n".join(ipotesi)
    return {"bleu": round(BLEU(effective_order=True).corpus_score([ip], [[rif]]).score, 2),
            "chrf": round(CHRF().corpus_score([ip], [[rif]]).score, 2),
            "campi_gold": len(riferimento), "campi_sistema": len(ipotesi),
            "metodo": METODO_CAMPI}
