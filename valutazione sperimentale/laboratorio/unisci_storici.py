"""Unisce storici rivalutati in uno solo, scegliendo la versione del gold per caso.

Per la regola di scelta di v6-finale (PIANO.md, sezione 1-quater): equivalenze V1.3 per ogni
caso e, per CRAA, gold V1.2. Le righe tenute prendono gold_equivalenze = l'etichetta data
(predefinita «V1.3+CRAA-V1.2»), così analisi.py e rapporto_sviluppo.py le leggono con
--equivalenze <etichetta>; la cartella di valutazione di ogni riga resta quella della sua
versione (valutazione-V1.2 per CRAA).

    uv run python laboratorio/unisci_storici.py \\
        --storico storico-sviluppo-v1.3.csv storico-sviluppo-v1.2.csv ... \\
        --versione V1.3 --per-caso craa-v1=V1.2 \\
        --serie sviluppo-v4 sviluppo-v6.1 sviluppo-v6.2 \\
        --casi minervino-v2 catanzaro-v1-solo-bando trapani-v1 craa-v1 cesano-v1 bella-v1 \\
        --uscita analisi/sviluppo-2026-12-17/storico-unito.csv
"""

import argparse
import csv
from pathlib import Path


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--storico", nargs="+", required=True)
    p.add_argument("--versione", default="V1.3", help="versione del gold per ogni caso")
    p.add_argument("--per-caso", nargs="*", default=[], help="caso=versione, per eccezione")
    p.add_argument("--serie", nargs="+", required=True)
    p.add_argument("--casi", nargs="+", required=True)
    p.add_argument("--etichetta", default="V1.3+CRAA-V1.2")
    p.add_argument("--uscita", required=True)
    a = p.parse_args(argv)
    eccezioni = dict(x.split("=", 1) for x in a.per_caso)
    righe, colonne, viste = [], None, set()
    for storico in a.storico:
        with Path(storico).open(newline="", encoding="utf-8") as f:
            lettore = csv.DictReader(f)
            colonne = colonne or lettore.fieldnames
            for r in lettore:
                voluta = eccezioni.get(r["caso"], a.versione)
                if (r["serie"] in a.serie and r["caso"] in a.casi
                        and r.get("gold_equivalenze") == voluta):
                    chiave = (r["serie"], r["caso"], r["run"], r["sessione"])
                    if chiave in viste:
                        raise SystemExit(f"riga doppia: {chiave}")
                    viste.add(chiave)
                    righe.append({**r, "gold_equivalenze": a.etichetta})
    mancanti = [(s, c) for s in a.serie for c in a.casi
                if not any(r["serie"] == s and r["caso"] == c for r in righe)]
    uscita = Path(a.uscita)
    uscita.parent.mkdir(parents=True, exist_ok=True)
    with uscita.open("w", newline="", encoding="utf-8") as f:
        scrittore = csv.DictWriter(f, fieldnames=colonne)
        scrittore.writeheader()
        scrittore.writerows(righe)
    print(f"{len(righe)} righe in {uscita}")
    if mancanti:
        print("Senza righe:", ", ".join(f"{s}/{c}" for s, c in mancanti))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
