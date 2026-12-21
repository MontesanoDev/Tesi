"""Tabelle della misura finale sul set di test (enti terzi): v6-finale contro v4.

Legge lo storico del giro (test-terzi/storico-test-terzi.csv) e, per ogni run, i file del
valutatore (campi.json, bleu.json, bleu_campi.json) e dell'esecuzione (costo dell'operatore,
turni). Scrive in --uscita:

- tabelle.md: per caso e versione P, R, F1 (media ± ds), F1 rigorosa, F1 micro, indebiti, vuoti
  rispettati, BLEU e chrF (modulo, dallo storico; campi, da bleu_campi.json), costo, tempo e
  turni di chat; F1 macro e micro per versione;
  differenze v6-finale − v4 con lo stesso bootstrap dei casi di sviluppo
  (rapporto_sviluppo.differenza: percentile, 10.000 ricampionamenti, seme 20261211);
- errori.md: FP e FN ricorrenti (stessa destinazione in almeno 3 run esportate su 5), con
  valore atteso, valori prodotti e la nota di revisione del gold, se c'è;
- non_valutati.md: ciò che il sistema ha scritto nelle destinazioni «not_scored»;
- run.csv: una riga per run.

I casi senza valori attesi (nessun TP+FN possibile, come Marina All.3) non hanno P, R e F1:
solo valori indebiti e vuoti rispettati. Le macro escludono quei casi.

Run interrotte (cartella della run senza riga nello storico, per esempio un'eccezione del
motore): contate fra le run, escluse dalle medie come nei rapporti di sviluppo, con il costo
ricostruito dai dati della sessione (valutatore/consumi.py, stesse tariffe); una riga in più
dà la differenza con le run interrotte contate come F1 = 0.

    uv run python laboratorio/rapporto_test.py --storico test-terzi/storico-test-terzi.csv \\
        --casi ~/tesi-test/lab/casi --uscita test-terzi
"""

import argparse
import csv
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

CARTELLA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CARTELLA))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from esegui_api import costo  # noqa: E402
from rapporto_sviluppo import RICAMPIONAMENTI, SEME, differenza  # noqa: E402

from valutatore import consumi  # noqa: E402
from valutatore.caso import carica  # noqa: E402

ORDINE = ["v6-finale", "v4"]
NEGATIVI = {"errato", "mancante", "indebito"}
SOGLIA = 3


def _num(valore):
    try:
        return float(valore)
    except (TypeError, ValueError):
        return None


def _md(valori: list[float], cifre=3) -> str:
    valori = [v for v in valori if v is not None]
    if not valori:
        return "–"
    ds = statistics.stdev(valori) if len(valori) > 1 else 0.0
    return f"{statistics.fmean(valori):.{cifre}f} ± {ds:.{cifre}f}"


def _testo(valore, n=70) -> str:
    if valore is None or valore == "" or valore is False:
        return "(vuoto)"
    if valore is True:
        return "☒"
    testo = " ".join(str(valore).split()).replace("|", "/")
    return testo if len(testo) <= n else testo[:n - 1] + "…"


def interrotte(righe: list[dict], serie: str = "test-terzi-*") -> list[dict]:
    """Run con la cartella ma senza riga nello storico, con il costo ricostruito dalla sessione.

    serie: modello del nome delle serie del giro (sensibilita_test.py usa le proprie).
    """
    import sqlite3

    presenti = {r["cartella"] for r in righe}
    nuove = []
    for esecuzione in sorted(CARTELLA.glob(f"esecuzioni/serie-{serie}/*-run*/esecuzione.json")):
        cartella = esecuzione.parent
        relativa = str(cartella.relative_to(CARTELLA))
        if relativa in presenti:
            continue
        dati = Path(json.loads(esecuzione.read_text(encoding="utf-8"))["dati"])
        with sqlite3.connect(dati / "mapi.db") as db:
            sessioni = [r[0] for r in db.execute("select id from compilation_sessions")]
        token = Counter()
        secondi = 0.0
        for sessione in sessioni:
            k = consumi.consumi(dati, sessione)
            d = k["token"]["dettaglio_analisi_dialogo"]
            token.update({"input": d["input"], "cache": d["cache"], "output": d["output"]})
            secondi += k["secondi"]["totale"] or 0.0
        caso, _, run = cartella.name.rpartition("-run")
        nuove.append({"serie": cartella.parent.name.removeprefix("serie-"), "run": run,
                      "caso": caso, "esito": "interrotta", "cartella": relativa,
                      "costo_usd": costo(dict(token)), "secondi_totali": secondi,
                      "turni_chat": "", "sessione": ",".join(sessioni)})
    return nuove


def leggi(storico: Path, casi: Path, serie: str = "test-terzi-*") -> tuple[list[dict], dict]:
    with storico.open(newline="", encoding="utf-8") as f:
        righe = list(csv.DictReader(f))
    righe += interrotte(righe, serie)
    gold = {}
    for r in righe:
        r["versione"] = r.get("et_versione") or r["serie"].removeprefix("test-terzi-")
        cartella = CARTELLA / r["cartella"]
        r["esecuzione"] = json.loads((cartella / "esecuzione.json").read_text(encoding="utf-8"))
        r["campi"] = r["bleu_campi"] = None
        valutazioni = list((cartella / "valutazione").glob("*/campi.json"))
        if r.get("esito") == "esportata" and len(valutazioni) == 1:
            base = valutazioni[0].parent
            r["campi"] = json.loads(valutazioni[0].read_text(encoding="utf-8"))
            if (base / "bleu_campi.json").is_file():
                r["bleu_campi"] = json.loads((base / "bleu_campi.json").read_text(
                    encoding="utf-8"))
        if r["caso"] not in gold:
            caso = carica(casi / f"{r['caso']}.json")
            gold[r["caso"]] = {c["id"]: c for c in json.loads(
                caso.gold_json.read_text(encoding="utf-8"))["fields"]}
    return righe, gold


def _valutato(gold_caso: dict) -> bool:
    """Il caso ha valori attesi (almeno una destinazione da scrivere o selezionare)."""
    return any(c["expected"]["action"] == "write"
               or (c["expected"]["action"] == "set_boolean" and c["expected"].get("value"))
               for c in gold_caso.values())


def tabelle(righe: list[dict], gold: dict) -> str:
    casi = list(dict.fromkeys(r["caso"] for r in righe))
    versioni = [v for v in ORDINE if any(r["versione"] == v for r in righe)]
    per = defaultdict(list)
    for r in righe:
        per[(r["versione"], r["caso"])].append(r)
    testo = ["# Misura finale sul set di test: tabelle", "",
             "Media ± deviazione standard sulle run esportate. P, R, F1: con le sole equivalenze "
             "generali (spazi, date, titoli dichiarati facoltativi, punteggiatura dei testi USER, "
             "errata V1.1); F1 rigorosa: uguaglianza dopo la compressione degli spazi. "
             "Destinazioni «not_scored» escluse da TP, FP e FN. Indebiti: valori scritti dove il "
             "gold vuole il vuoto. Costo: sistema stimato con le tariffe di punta (laboratorio), "
             "più l'operatore. Tempo: durata della run (analisi, dialogo, operatore).", "",
             "| Caso | Versione | Run (esportate) | P | R | F1 | F1 rigorosa | F1 micro | "
             "Indebiti | Vuoti rispettati | BLEU | chrF | BLEU campi | chrF campi | $ per run | "
             "Secondi | Turni |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    f1 = defaultdict(dict)
    f1_zero = defaultdict(dict)  # run interrotte contate come F1 = 0
    micro = defaultdict(Counter)
    for caso in casi:
        valutato = _valutato(gold[caso])
        for v in versioni:
            gruppo = per[(v, caso)]
            esp = [r for r in gruppo if r["campi"]]
            c = [r["campi"]["con_equivalenze"] for r in esp]
            vuoti = [(sum(1 for x in r["campi"]["campi"] if x["esito"] == "vuoto_corretto"),
                      sum(1 for x in r["campi"]["campi"]
                          if x["esito"] in {"vuoto_corretto", "indebito"})) for r in esp]
            indebiti = [sum(1 for x in r["campi"]["campi"] if x["esito"] == "indebito")
                        for r in esp]
            costi = [(_num(r.get("costo_usd")) or 0.0)
                     + ((r["esecuzione"].get("operatore") or {}).get("costo_usd") or 0.0)
                     for r in gruppo]
            secondi = [_num(r.get("secondi_totali")) for r in gruppo]
            turni = [_num(r.get("turni_chat")) for r in gruppo]
            if valutato:
                valori = [x["f1"] or 0.0 for x in c]
                f1[v][caso] = valori
                f1_zero[v][caso] = valori + [0.0] * sum(1 for r in gruppo
                                                        if r["esito"] == "interrotta")
                for x in c:
                    micro[v].update({k: x[k] for k in ("tp", "fp", "fn")})
                tot = Counter()
                for x in c:
                    tot.update({k: x[k] for k in ("tp", "fp", "fn")})
                f1m = (2 * tot["tp"] / (2 * tot["tp"] + tot["fp"] + tot["fn"])
                       if tot["tp"] + tot["fp"] + tot["fn"] else None)
                p = _md([x["precision"] for x in c])
                rr = _md([x["recall"] for x in c])
                ff = _md(valori)
                rig = _md([r["campi"]["rigoroso"]["f1"] or 0.0 for r in esp])
                fmicro = f"{f1m:.3f}" if f1m is not None else "–"
            else:
                p = rr = ff = rig = fmicro = "n.a."
            rispettati = (f"{sum(a for a, _ in vuoti)}/{sum(b for _, b in vuoti)}"
                          if vuoti else "–")
            bl = [_num(r.get("bleu")) for r in esp]
            ch = [_num(r.get("chrf")) for r in esp]
            blc = [(r["bleu_campi"] or {}).get("bleu") for r in esp]
            chc = [(r["bleu_campi"] or {}).get("chrf") for r in esp]
            fermate = sum(1 for r in gruppo if r["esito"] == "interrotta")
            nota = f", {fermate} interrotta" if fermate else ""
            testo.append(
                f"| {caso} | {v} | {len(gruppo)} ({len(esp)}{nota}) | {p} | {rr} | {ff} | {rig} | "
                f"{fmicro} | {_md(indebiti, 1)} | {rispettati} | {_md(bl, 1)} | {_md(ch, 1)} | "
                f"{_md(blc, 1)} | {_md(chc, 1)} | {_md(costi, 4)} | {_md(secondi, 0)} | "
                f"{_md(turni, 1)} |")
    testo += ["", "## F1 macro e micro per versione (casi con valori attesi)", "",
              "| Versione | Casi | F1 macro | F1 micro (TP/FP/FN sommati) | Indebiti per run "
              "(tutti i casi) | $ totale |", "|---|---|---|---|---|---|"]
    for v in versioni:
        casi_v = list(f1[v])
        macro = statistics.fmean(statistics.fmean(f1[v][c]) for c in casi_v) if casi_v else None
        m = micro[v]
        fm = 2 * m["tp"] / (2 * m["tp"] + m["fp"] + m["fn"]) if m["tp"] + m["fp"] + m["fn"] \
            else None
        esp = [r for r in righe if r["versione"] == v and r["campi"]]
        ind = [sum(1 for x in r["campi"]["campi"] if x["esito"] == "indebito") for r in esp]
        spesa = sum((_num(r.get("costo_usd")) or 0.0)
                    + ((r["esecuzione"].get("operatore") or {}).get("costo_usd") or 0.0)
                    for r in righe if r["versione"] == v)
        testo.append(f"| {v} | {', '.join(casi_v)} | "
                     f"{'–' if macro is None else f'{macro:.3f}'} | "
                     f"{'–' if fm is None else f'{fm:.3f}'} ({m['tp']}/{m['fp']}/{m['fn']}) | "
                     f"{_md(ind, 2)} | {spesa:.2f} |")
    if {"v4", "v6-finale"} <= set(versioni):
        testo += ["", "## Differenze v6-finale − v4 della F1 media", "",
                  f"Stesso test dei casi di sviluppo: bootstrap percentile, {RICAMPIONAMENTI} "
                  f"ricampionamenti delle run di ciascuna versione, seme {SEME}; macro sui casi "
                  "con valori attesi esportati da entrambe.", "",
                  "| Caso | Differenza | IC 95% |", "|---|---|---|"]
        for caso in [c for c in casi if c in f1["v4"] and c in f1["v6-finale"]]:
            d = differenza({caso: f1["v4"][caso]}, {caso: f1["v6-finale"][caso]})
            testo.append(f"| {caso} | {d[0]:+.3f} | {d[1]:+.3f} … {d[2]:+.3f} |")
        d = differenza(dict(f1["v4"]), dict(f1["v6-finale"]))
        if d:
            testo.append(f"| macro | {d[0]:+.3f} | {d[1]:+.3f} … {d[2]:+.3f} |")
        if f1_zero != f1:
            testo += ["", "Sensibilità, run interrotte contate come F1 = 0:", "",
                      "| Caso | Differenza | IC 95% |", "|---|---|---|"]
            for caso in [c for c in casi if c in f1_zero["v4"] and c in f1_zero["v6-finale"]]:
                if f1_zero["v4"][caso] == f1["v4"][caso] and \
                        f1_zero["v6-finale"][caso] == f1["v6-finale"][caso]:
                    continue
                d = differenza({caso: f1_zero["v4"][caso]}, {caso: f1_zero["v6-finale"][caso]})
                testo.append(f"| {caso} | {d[0]:+.3f} | {d[1]:+.3f} … {d[2]:+.3f} |")
            d = differenza(dict(f1_zero["v4"]), dict(f1_zero["v6-finale"]))
            macro = statistics.fmean(statistics.fmean(x) for x in f1_zero["v6-finale"].values())
            testo.append(f"| macro | {d[0]:+.3f} | {d[1]:+.3f} … {d[2]:+.3f} |")
            testo += ["", f"F1 macro di v6-finale con le run interrotte a 0: {macro:.3f}."]
    return "\n".join(testo) + "\n"


def errori(righe: list[dict], gold: dict) -> str:
    testo = ["# FP e FN ricorrenti", "",
             f"Stessa destinazione con lo stesso tipo di errore in almeno {SOGLIA} run esportate "
             "(su 5). Errato = FP + FN; mancante = FN; indebito = FP. Valori prodotti: i più "
             "frequenti, con il numero di run. Nota del gold: `reviewed_format_note`, se c'è "
             "(non applicata alla misura).", "",
             "| Caso | Versione | Destinazione | Etichetta | Esito | Run | Atteso | Prodotto | "
             "Nota del gold |", "|---|---|---|---|---|---|---|---|---|"]
    gruppi = defaultdict(list)
    for r in righe:
        if r["campi"]:
            gruppi[(r["caso"], r["versione"])].append(r)
    for (caso, v), gruppo in sorted(gruppi.items(), key=lambda k: (k[0][0],
                                                                  ORDINE.index(k[0][1]))):
        conti = defaultdict(list)
        for r in gruppo:
            for x in r["campi"]["campi"]:
                if x["esito"] in NEGATIVI:
                    conti[(x["gold_id"], x["esito"])].append(x)
        for (gid, esito), voci in sorted(conti.items(), key=lambda k: (-len(k[1]), k[0])):
            if len(voci) < SOGLIA:
                continue
            campo = gold[caso][gid]
            prodotti = Counter(_testo(x["sistema"]) for x in voci).most_common(3)
            nota = (campo.get("equivalences") or {}).get("reviewed_format_note") or ""
            testo.append(
                f"| {caso} | {v} | {gid} | {_testo(campo.get('label'), 40)} | {esito} | "
                f"{len(voci)}/{len(gruppo)} | {_testo(campo['expected'].get('value'), 45)} | "
                f"{'; '.join(f'{p} ×{n}' for p, n in prodotti)} | {_testo(nota, 60)} |")
    return "\n".join(testo) + "\n"


def non_valutati(righe: list[dict]) -> str:
    testo = ["# Destinazioni «not_scored»: cosa ha scritto il sistema", "",
             "Escluse da TP, FP e FN (provenienza AMBIGUOUS nel gold).", "",
             "| Caso | Versione | Run esportate | Destinazioni | Scritte (run × destinazioni) | "
             "Valori scritti |", "|---|---|---|---|---|---|"]
    gruppi = defaultdict(list)
    for r in righe:
        if r["campi"] and r["campi"].get("non_valutati"):
            gruppi[(r["caso"], r["versione"])].append(r)
    for (caso, v), gruppo in sorted(gruppi.items()):
        voci = [x for r in gruppo for x in r["campi"]["non_valutati"]]
        scritte = [x for x in voci if x["scritto"]]
        valori = Counter(f"{x['gold_id']}: {_testo(x['sistema'], 40)}" for x in scritte)
        testo.append(f"| {caso} | {v} | {len(gruppo)} | "
                     f"{len({x['gold_id'] for x in voci})} | {len(scritte)} | "
                     f"{'; '.join(f'{k} ×{n}' for k, n in valori.most_common(6)) or '–'} |")
    return "\n".join(testo) + "\n"


def run_csv(righe: list[dict], percorso: Path) -> None:
    campi = ["caso", "versione", "run", "esito", "f1", "precision", "recall", "f1_rigoroso",
             "indebiti", "costo_usd", "costo_operatore", "secondi_totali", "turni", "sessione"]
    with percorso.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campi)
        w.writeheader()
        for r in sorted(righe, key=lambda r: (r["caso"], r["versione"], int(r["run"]))):
            c = (r["campi"] or {}).get("con_equivalenze") or {}
            w.writerow({"caso": r["caso"], "versione": r["versione"], "run": r["run"],
                        "esito": r["esito"], "f1": c.get("f1"), "precision": c.get("precision"),
                        "recall": c.get("recall"),
                        "f1_rigoroso": ((r["campi"] or {}).get("rigoroso") or {}).get("f1"),
                        "indebiti": sum(1 for x in (r["campi"] or {}).get("campi", [])
                                        if x["esito"] == "indebito") if r["campi"] else "",
                        "costo_usd": r.get("costo_usd"),
                        "costo_operatore": (r["esecuzione"].get("operatore") or {}).get(
                            "costo_usd"),
                        "secondi_totali": r.get("secondi_totali"),
                        "turni": r.get("turni_chat"),
                        "sessione": r.get("sessione")})


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--storico", default=str(CARTELLA / "test-terzi" / "storico-test-terzi.csv"))
    p.add_argument("--casi", default=str(Path.home() / "tesi-test" / "lab" / "casi"))
    p.add_argument("--uscita", default=str(CARTELLA / "test-terzi"))
    a = p.parse_args(argv)
    righe, gold = leggi(Path(a.storico), Path(a.casi).expanduser())
    uscita = Path(a.uscita)
    uscita.mkdir(parents=True, exist_ok=True)
    (uscita / "tabelle.md").write_text(tabelle(righe, gold), encoding="utf-8")
    (uscita / "errori.md").write_text(errori(righe, gold), encoding="utf-8")
    (uscita / "non_valutati.md").write_text(non_valutati(righe), encoding="utf-8")
    run_csv(righe, uscita / "run.csv")
    print(f"{len(righe)} run → {uscita}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
