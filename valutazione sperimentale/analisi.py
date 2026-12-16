"""Riepilogo statistico di storico-v1.1.csv, per serie × caso e per serie su tutti i casi.

Per ogni gruppo: numero di run; media, deviazione standard campionaria (n−1), mediana,
minimo e massimo di F1, precision, recall, bleu_campi e chrf_campi; F1 micro (dai TP/FP/FN
sommati su tutte le run e tutti i campi del gruppo) e, per serie, F1 macro (media delle F1
medie dei casi); intervallo di confidenza al 95% della F1 media con bootstrap percentile
(10.000 ricampionamenti, seme fisso), solo quando ogni caso del gruppo ha almeno 3 run (per
serie il ricampionamento è stratificato per caso e ricalcola la F1 macro); costo, token e
tempi medi, con l'avviso quando nel gruppo ci sono run sovrapposte nel tempo (in_parallelo):
i loro tempi non sono confrontabili con quelli di run sequenziali.

Convenzione: precision non definita (il sistema non scrive nulla) è «–» nel CSV e resta
fuori dalle statistiche della precision (si riporta quante run la hanno); F1 di quelle run
vale 0 se il gold aveva valori da scrivere ed entra nelle medie.

Indebiti e vuoti rispettati: media ± deviazione standard per run (vuoti rispettati come quota
dei vuoti attesi). Run senza export: contate a parte («senza export») e fuori dalle medie.

Solo libreria standard. Dalla cartella «valutazione sperimentale»:

    uv run python analisi.py [--equivalenze V1.1] [--storico storico-v1.1.csv]
"""

import argparse
import csv
import random
import statistics
from pathlib import Path

CARTELLA = Path(__file__).resolve().parent
MISURE = ("f1", "precision", "recall", "bleu_campi", "chrf_campi", "indebiti", "vuoti_quota")
RICAMPIONAMENTI, SEME, N_MINIMO = 10_000, 20261211, 3


def _num(valore):
    try:
        return float(valore)
    except (TypeError, ValueError):
        return None


def descrivi(valori: list[float]) -> dict:
    if not valori:
        return {"n": 0, "media": None, "dev_std": None, "mediana": None, "min": None,
                "max": None}
    return {"n": len(valori), "media": statistics.fmean(valori),
            "dev_std": statistics.stdev(valori) if len(valori) > 1 else None,
            "mediana": statistics.median(valori), "min": min(valori), "max": max(valori)}


def micro(righe: list[dict]) -> tuple[int, int, int, float | None]:
    tp, fp, fn = (sum(int(_num(r[k]) or 0) for r in righe) for k in ("tp", "fp", "fn"))
    return tp, fp, fn, (2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None)


def bootstrap(per_caso: dict[str, list[float]]) -> tuple[float, float] | None:
    """IC 95% percentile della F1 macro: run ricampionate con reinserimento dentro ogni caso."""
    if not per_caso or any(len(v) < N_MINIMO for v in per_caso.values()):
        return None
    caso_rng = random.Random(SEME)
    stime = sorted(
        statistics.fmean(statistics.fmean(caso_rng.choices(v, k=len(v)))
                         for v in per_caso.values())
        for _ in range(RICAMPIONAMENTI))
    return stime[int(0.025 * RICAMPIONAMENTI)], stime[int(0.975 * RICAMPIONAMENTI) - 1]


def _quota_vuoti(riga: dict):
    rispettati, totale = _num(riga.get("vuoti_rispettati")), _num(riga.get("vuoti_totale"))
    return rispettati / totale if rispettati is not None and totale else None


def gruppo(serie: str, caso: str, righe: list[dict], casi: list[str]) -> dict:
    senza_export = sum(1 for r in righe if r.get("esito") != "esportata")
    righe = [r | {"vuoti_quota": _quota_vuoti(r)} for r in righe if r.get("esito") == "esportata"]
    voce = {"serie": serie, "caso": caso, "n_run": len(righe), "senza_export": senza_export,
            "n_casi": len({r["caso"] for r in righe})}
    for misura in MISURE:
        valori = [v for r in righe if (v := _num(r.get(misura))) is not None]
        voce |= {f"{misura}_{k}": v for k, v in descrivi(valori).items()}
    voce["precision_non_definita"] = sum(1 for r in righe if _num(r.get("precision")) is None)
    voce["tp"], voce["fp"], voce["fn"], voce["f1_micro"] = micro(righe)
    per_caso = {c: [_num(r["f1"]) or 0.0 for r in righe if r["caso"] == c] for c in casi
                if any(r["caso"] == c for r in righe)}
    voce["f1_macro"] = (statistics.fmean(statistics.fmean(v) for v in per_caso.values())
                        if per_caso else None)
    intervallo = bootstrap(per_caso)
    voce["f1_ic95_inf"], voce["f1_ic95_sup"] = intervallo or (None, None)
    for chiave, colonna in (("costo_medio_usd", "costo_usd"), ("token_medi", "token_totali"),
                            ("secondi_medi", "secondi_totali")):
        voce[chiave] = statistics.fmean(_num(r[colonna]) or 0 for r in righe) if righe else None
    voce["errati"] = sum(int(_num(r.get("errati")) or 0) for r in righe)
    voce["indebiti"] = sum(int(_num(r.get("indebiti")) or 0) for r in righe)
    voce["run_in_parallelo"] = sum(1 for r in righe if r.get("in_parallelo") == "sì")
    voce["tempi_confrontabili"] = "no" if voce["run_in_parallelo"] else "sì"
    return voce


def _f(valore, cifre=3) -> str:
    return "–" if valore is None else f"{valore:.{cifre}f}"


def tabella_md(voci: list[dict], equivalenze: str, origine: str) -> str:
    righe = [
        f"# Riepilogo delle serie (equivalenze {equivalenze})", "",
        f"Fonte: `{origine}`, generato da `analisi.py`. F1, precision e recall: media ± "
        "deviazione standard campionaria delle run (mediana, minimo–massimo). F1 micro: dai "
        "TP/FP/FN sommati. F1 macro (righe «tutti»): media delle F1 medie dei casi. IC 95%: "
        f"bootstrap percentile, {RICAMPIONAMENTI} ricampionamenti, seme {SEME}, solo con almeno "
        f"{N_MINIMO} run per caso. Precision «–»: il sistema non ha scritto nulla (n run tra "
        "parentesi quadre). † tempi non confrontabili: run sovrapposte nel tempo.", "",
        "| Serie | Caso | n | F1 media ± ds | F1 mediana [min–max] | F1 micro | F1 macro "
        "| IC 95% F1 | Precision ± ds | Recall ± ds | Indebiti ± ds | Vuoti rispettati ± ds "
        "| BLEU campi | chrF campi | Errati | $ medio | Token medi | Secondi medi |",
        "|" + "---|" * 18,
    ]
    for v in voci:
        ic = (f"{_f(v['f1_ic95_inf'])}–{_f(v['f1_ic95_sup'])}"
              if v["f1_ic95_inf"] is not None else "–")
        p = f"{_f(v['precision_media'])} ± {_f(v['precision_dev_std'])}" + (
            f" [{v['precision_non_definita']} –]" if v["precision_non_definita"] else "")
        n = f"{v['n_run']}" + (f" (+{v['senza_export']} senza export)"
                               if v["senza_export"] else "")
        ds = v["vuoti_quota_dev_std"]
        quota = "–" if v["vuoti_quota_media"] is None else (
            f"{100 * v['vuoti_quota_media']:.1f}% ± "
            + ("–" if ds is None else f"{100 * ds:.1f}"))
        righe.append(
            f"| {v['serie']} | {v['caso']} | {n} "
            f"| {_f(v['f1_media'])} ± {_f(v['f1_dev_std'])} "
            f"| {_f(v['f1_mediana'])} [{_f(v['f1_min'])}–{_f(v['f1_max'])}] "
            f"| {_f(v['f1_micro'])} | {_f(v['f1_macro']) if v['caso'] == 'tutti' else '–'} "
            f"| {ic} | {p} "
            f"| {_f(v['recall_media'])} ± {_f(v['recall_dev_std'])} "
            f"| {_f(v['indebiti_media'], 1)} ± {_f(v['indebiti_dev_std'], 1)} | {quota} "
            f"| {_f(v['bleu_campi_media'], 1)} "
            f"| {_f(v['chrf_campi_media'], 1)} | {v['errati']} "
            f"| {_f(v['costo_medio_usd'], 4)} | {_f(v['token_medi'], 0)} "
            f"| {_f(v['secondi_medi'], 0)}{'' if v['tempi_confrontabili'] == 'sì' else ' †'} |")
    return "\n".join(righe) + "\n"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--storico", default=str(CARTELLA / "storico-v1.1.csv"))
    p.add_argument("--equivalenze", default="V1.1", help="righe da usare (V1 o V1.1)")
    p.add_argument("--uscita", default=str(CARTELLA / "analisi"))
    a = p.parse_args(argv)
    with open(a.storico, newline="", encoding="utf-8") as ingresso:
        righe = [r for r in csv.DictReader(ingresso) if r["gold_equivalenze"] == a.equivalenze]
    if not righe:
        raise SystemExit(f"Nessuna riga con gold_equivalenze={a.equivalenze}")
    serie = list(dict.fromkeys(r["serie"] for r in righe))
    casi = list(dict.fromkeys(r["caso"] for r in righe))
    voci = []
    for s in serie:
        della_serie = [r for r in righe if r["serie"] == s]
        for c in casi:
            if sel := [r for r in della_serie if r["caso"] == c]:
                voci.append(gruppo(s, c, sel, casi))
        voci.append(gruppo(s, "tutti", della_serie, casi))
    for v in voci:
        if v["caso"] != "tutti":
            v["f1_macro"] = None  # la media dei casi ha senso solo su più casi
    uscita = Path(a.uscita)
    uscita.mkdir(parents=True, exist_ok=True)
    colonne = list(voci[0])
    with (uscita / "riepilogo.csv").open("w", newline="", encoding="utf-8") as f:
        scrittore = csv.DictWriter(f, fieldnames=colonne)
        scrittore.writeheader()
        scrittore.writerows({k: ("" if x is None else round(x, 4) if isinstance(x, float)
                                 else x) for k, x in v.items()} for v in voci)
    origine = Path(a.storico).name
    (uscita / "riepilogo.md").write_text(tabella_md(voci, a.equivalenze, origine),
                                         encoding="utf-8")
    print(f"{len(voci)} gruppi da {len(righe)} run → {uscita}/riepilogo.csv, riepilogo.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
