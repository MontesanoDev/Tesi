"""Rivaluta le esecuzioni di storico.csv con le equivalenze V1 e V1.1, senza rilanciare il motore.

Per ogni riga di storico.csv valuta di nuovo la sessione salvata (dati isolati della run,
in esecuzione.json) con il valutatore attuale, una volta per versione delle equivalenze,
in <cartella>/valutazione-<versione>/. Nessuna chiamata al modello: cambiano solo le misure.

storico-v1.1.csv ha le colonne di storico.csv, con le misure ricalcolate, più:

- gold_equivalenze: V1 (casi/<caso>-equivalenze-v1.json) o V1.1 (casi/<caso>-equivalenze.json);
- bleu_vuoto, chrf_vuoto: il modulo originale non compilato contro il gold (pavimento);
- bleu_campi, chrf_campi: BLEU e chrF sui soli valori dei campi (valutatore/bleu.py);
- corretti, mancanti, tp, fp, fn: i conteggi dietro precision, recall e F1;
- vuoti_rispettati, vuoti_totale e, per provenienza, vuoti_rispettati_<p>, vuoti_totale_<p>,
  indebiti_<p> (valutatore/protocollo.py);
- in_parallelo, run_sovrapposte: la run si è sovrapposta nel tempo ad altre (inizio di
  esecuzione.json + secondi_totali): i suoi tempi non sono confrontabili con run sequenziali.

Token, costi, tempi e metadati della run restano quelli di storico.csv, che non cambia.
Le righe V1 devono riprodurre le misure di storico.csv: le differenze vengono segnalate.

    uv run python laboratorio/rivaluta.py

Per un altro storico (per esempio le run di sviluppo del 15 dicembre):

    uv run python laboratorio/rivaluta.py --storico storico-sviluppo.csv \\
        --uscita storico-sviluppo-v1.1.csv --versioni V1.1

Una versione delle equivalenze senza file per un caso (per esempio V1.2, solo CRAA) salta
quel caso. V1.2 cambia il gold, non solo le regole: per CRAA si valuta con
casi/craa-v1-gold-v1.2.json (gold-benchmark/craa-v1.2, ERRATA-V1.2.md: t6.r0.c1 e t6.r0.c3
attesi vuoti) e le regole V1.1 riscritte sul nuovo gold (casi/craa-v1-equivalenze-v1.2.json).
V1.3 (16 dicembre 2026, gold-benchmark/ERRATA-V1.3.md) aggiunge a V1.1 le
designazioni di Minervino V2:

    uv run python laboratorio/rivaluta.py --storico storico-sviluppo.csv \
        --uscita storico-sviluppo-v1.3.csv --versioni V1.3
 Il confronto con le misure originali vale solo per le righe V1 di storico.csv.
"""

import argparse
import contextlib
import csv
import io
import json
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path

CARTELLA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CARTELLA))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from storico import DAL_RIEPILOGO, MISURE, _somma, leggi  # noqa: E402

from valutatore.__main__ import main as valutatore  # noqa: E402
from valutatore.protocollo import PROVENIENZE_VUOTI, colonna  # noqa: E402

USCITA = CARTELLA / "storico-v1.1.csv"
VERSIONI = {"V1": "{caso}-equivalenze-v1.json", "V1.1": "{caso}-equivalenze.json",
            "V1.2": "{caso}-equivalenze-v1.2.json", "V1.3": "{caso}-equivalenze-v1.3.json"}
# Versioni che cambiano il gold: il caso da valutare, se esiste; altrimenti casi/<caso>.json.
CASI_GOLD = {"V1.2": "{caso}-gold-v1.2.json"}
PER_PROVENIENZA = [f"{misura}_{nome}" for nome in [*map(colonna, PROVENIENZE_VUOTI), "altre"]
                   for misura in ("vuoti_rispettati", "vuoti_totale", "indebiti")]
NUOVE = ["gold_equivalenze", "bleu_vuoto", "chrf_vuoto", "bleu_campi", "chrf_campi",
         "corretti", "mancanti", "tp", "fp", "fn", "vuoti_rispettati", "vuoti_totale",
         *PER_PROVENIENZA, "in_parallelo", "run_sovrapposte", "valutazione"]
# Misure confrontate con storico.csv per le righe V1.
CONTROLLO = ("f1", "precision", "recall", "errati", "indebiti", "bleu", "chrf")


def _intervallo(riga: dict) -> tuple[datetime, datetime]:
    esecuzione = json.loads((CARTELLA / riga["cartella"] / "esecuzione.json").read_text("utf-8"))
    inizio = datetime.fromisoformat(esecuzione["inizio"])
    return inizio, inizio + timedelta(seconds=float(riga["secondi_totali"] or 0))


def sovrapposte(righe: list[dict]) -> dict[str, int]:
    """Per sessione: quante altre run si sono sovrapposte nel tempo a questa."""
    intervalli = {r["sessione"]: _intervallo(r) for r in righe}
    return {s: sum(1 for t, (a2, b2) in intervalli.items() if t != s and a < b2 and a2 < b)
            for s, (a, b) in intervalli.items()}


def valuta(riga: dict, versione: str) -> dict:
    cartella = CARTELLA / riga["cartella"]
    esecuzione = json.loads((cartella / "esecuzione.json").read_text("utf-8"))
    uscita = cartella / f"valutazione-{versione}"
    shutil.rmtree(uscita, ignore_errors=True)
    equivalenze = CARTELLA / "casi" / VERSIONI[versione].format(caso=riga["caso"])
    caso = CARTELLA / "casi" / CASI_GOLD.get(versione, "{caso}.json").format(caso=riga["caso"])
    if not caso.is_file():
        caso = CARTELLA / "casi" / f"{riga['caso']}.json"
    with contextlib.redirect_stdout(io.StringIO()):
        codice = valutatore(["valuta", "--caso", str(caso),
                             "--dati", esecuzione["dati"], "--sessione", riga["sessione"],
                             "--uscita", str(uscita), "--equivalenze", str(equivalenze)])
    if codice:
        raise SystemExit(f"{riga['cartella']}: valutazione {versione} non riuscita ({codice})")
    with (uscita / "riepilogo.csv").open(newline="", encoding="utf-8") as ingresso:
        valutata = next(r for r in csv.DictReader(ingresso)
                        if r["sessione"] == riga["sessione"])
    if valutata["gold_equivalenze"] != versione:
        raise SystemExit(f"{riga['cartella']}: equivalenze {valutata['gold_equivalenze']} "
                         f"invece di {versione}")
    nuova = dict(riga)
    nuova |= {k: valutata.get(k, "") for k in DAL_RIEPILOGO}
    for nome, chiavi in MISURE.items():
        nuova[nome] = _somma(valutata, chiavi, "riusciti")
        nuova[f"{nome}_tot"] = _somma(valutata, chiavi, "totale")
    nuova["errati"] = valutata.get("errati", "")
    nuova |= {k: valutata.get(k, "") for k in NUOVE}
    nuova["valutazione"] = str(uscita.relative_to(CARTELLA))
    return nuova


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--storico", help="storico da rivalutare (predefinito: storico.csv)")
    p.add_argument("--uscita", default=str(USCITA))
    p.add_argument("--versioni", nargs="+", default=["V1", "V1.1"], choices=list(VERSIONI))
    a = p.parse_args(argv)
    colonne, righe = leggi(Path(a.storico) if a.storico else None)
    righe = [r for r in righe if r.get("sessione")]
    sovrapp = sovrapposte(righe)
    tutte, differenze = [], []
    for riga in righe:
        for versione in a.versioni:
            if not (CARTELLA / "casi" / VERSIONI[versione].format(caso=riga["caso"])).is_file():
                continue
            if riga.get("esito") != "esportata":
                tutte.append(dict(riga) | {"gold_equivalenze": versione})
                continue
            nuova = valuta(riga, versione)
            nuova["run_sovrapposte"] = sovrapp[riga["sessione"]]
            nuova["in_parallelo"] = "sì" if sovrapp[riga["sessione"]] else "no"
            if versione == "V1" and not a.storico:
                diverse = [f"{k} {riga.get(k)}→{nuova.get(k)}" for k in CONTROLLO
                           if str(riga.get(k, "")) != str(nuova.get(k, ""))]
                if diverse:
                    differenze.append(f"{riga['cartella']}: {', '.join(diverse)}")
            tutte.append(nuova)
        print(f"{riga['cartella']}: {', '.join(a.versioni)} rivalutate")
    intestazione = [*colonne, *[c for c in NUOVE if c not in colonne]]
    destinazione = Path(a.uscita)
    with destinazione.open("w", newline="", encoding="utf-8") as uscita:
        scrittore = csv.DictWriter(uscita, fieldnames=intestazione, extrasaction="ignore")
        scrittore.writeheader()
        scrittore.writerows(tutte)
    print(f"{len(tutte)} righe in {destinazione.name}")
    if differenze:
        print("Righe V1 diverse da storico.csv:", *differenze, sep="\n- ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
