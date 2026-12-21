"""Analisi di sensibilità post-hoc sul Politecnico (21/12/2026), separata dalla misura finale.

Copione del set più la sola voce «decisione già comunicata» dell'errata del 16/12
(~/tesi-test/lab/DEVIAZIONE-COPIONE.md): 5 run v6-finale e 5 run v4 sul solo Politecnico,
giro «sensibilita-polimi-2026-12-21» di serie_sviluppo.py. Stesso operatore, stesso valutatore,
stesse equivalenze della misura finale. Scrive in --uscita:

- tabelle.md: le tabelle di rapporto_test.tabelle con le run della misura finale per Marina
  All.1–3 e le run della sensibilità per Politecnico, al posto delle sue: P/R/F1 per caso e
  versione, F1 macro ricalcolata sui 3 casi con valori attesi, bootstrap v6-finale − v4 (stesso
  test e stesso seme della misura);
- errori.md e run.csv: solo le run di Politecnico della sensibilità;
- voci.md: per run, le voci del copione inviate dall'operatore, con quante volte ha usato
  «decisione già comunicata».

La misura finale (test-terzi/tabelle.md, test-terzi/REPORT.md) non cambia.

    ../backend/.venv/bin/python laboratorio/sensibilita_test.py
"""

import argparse
import sys
from pathlib import Path

CARTELLA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from rapporto_test import ORDINE, errori, leggi, run_csv, tabelle  # noqa: E402

CASO = "polimi-v1"
SERIE = "sensibilita-polimi-*"
VOCE = "decisione_gia_comunicata"


def voci(righe: list[dict]) -> str:
    testo = ["# Voci del copione inviate dall'operatore (Politecnico, sensibilità)", "",
             f"Voce aggiunta: `{VOCE}`. F1 con le equivalenze generali; «–» per le run senza "
             "export.", "",
             "| Versione | Run | Esito | F1 | Turni | Usi della voce | Voci inviate (volte) |",
             "|---|---|---|---|---|---|---|"]
    for r in sorted(righe, key=lambda r: (ORDINE.index(r["versione"]), int(r["run"]))):
        inviate = r["esecuzione"].get("voci_inviate") or {}
        f1 = ((r["campi"] or {}).get("con_equivalenze") or {}).get("f1")
        testo.append(f"| {r['versione']} | {r['run']} | {r['esito']} | "
                     f"{'–' if f1 is None else f'{f1:.3f}'} | {r.get('turni_chat') or '–'} | "
                     f"{inviate.get(VOCE, 0)} | "
                     f"{', '.join(f'{k} ×{n}' for k, n in inviate.items()) or '–'} |")
    return "\n".join(testo) + "\n"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--misura", default=str(CARTELLA / "test-terzi" / "storico-test-terzi.csv"))
    p.add_argument("--storico", default=str(CARTELLA / "test-terzi" / "sensibilita-polimi"
                                            / "storico-sensibilita-polimi.csv"))
    p.add_argument("--casi", default=str(Path.home() / "tesi-test" / "lab" / "casi"))
    p.add_argument("--uscita", default=str(CARTELLA / "test-terzi" / "sensibilita-polimi"))
    a = p.parse_args(argv)
    casi = Path(a.casi).expanduser()
    misura, gold = leggi(Path(a.misura), casi)
    nuove, gold_s = leggi(Path(a.storico), casi, SERIE)
    nuove = [r for r in nuove if r["caso"] == CASO]
    if sorted(r["versione"] for r in nuove) != sorted(ORDINE * 5):
        print(f"attese 5 run per versione, trovate: {[(r['versione'], r['run']) for r in nuove]}")
    righe = [r for r in misura if r["caso"] != CASO] + nuove
    uscita = Path(a.uscita)
    uscita.mkdir(parents=True, exist_ok=True)
    intestazione = ("Analisi di sensibilità post-hoc (21/12/2026): Politecnico con il copione "
                    "v1.1 (copione del set + «decisione già comunicata»), Marina All.1–3 dalla "
                    "misura finale del 18/12. Non sostituisce la misura finale.\n\n")
    testo = tabelle(righe, gold | gold_s).replace(
        "# Misura finale sul set di test: tabelle",
        "# Sensibilità post-hoc sul Politecnico (copione v1.1): tabelle", 1)
    (uscita / "tabelle.md").write_text(testo.replace("\n\n", "\n\n" + intestazione, 1),
                                       encoding="utf-8")
    (uscita / "errori.md").write_text(
        errori(nuove, gold_s).replace("\n\n", "\n\n" + intestazione, 1), encoding="utf-8")
    (uscita / "voci.md").write_text(voci(nuove), encoding="utf-8")
    run_csv(nuove, uscita / "run.csv")
    print(f"{len(nuove)} run di {CASO} (sensibilità) + {len(righe) - len(nuove)} della misura "
          f"→ {uscita}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
