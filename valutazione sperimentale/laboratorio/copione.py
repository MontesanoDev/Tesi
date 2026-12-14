"""Stampa una voce del copione, da copiare così com'è nella chat del laboratorio.

Il protocollo vuole che alle domande del sistema si risponda solo con la voce
pertinente, senza modificarla: il valutatore riconosce i messaggi per testo.

    uv run python laboratorio/copione.py              # elenco delle voci e quando usarle
    uv run python laboratorio/copione.py preferenze   # testo della voce
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from valutatore.caso import carica  # noqa: E402

CASO = Path(__file__).resolve().parents[1] / "casi" / "minervino-v1.json"


def voci(caso) -> list[dict]:
    copione = json.loads(caso.copione.read_text(encoding="utf-8"))
    elenco = [{"id": "richiesta_iniziale", "gruppo": "inizio",
               "quando": "Primo messaggio, con il modulo selezionato.",
               "testo": caso.richiesta_iniziale.read_text(encoding="utf-8").strip()}]
    for gruppo, chiave in (("risposta", "answers"), ("chiarimento", "clarifications")):
        elenco += [{"id": v["id"], "gruppo": gruppo, "quando": v["when"], "testo": v["answer"]}
                   for v in copione.get(chiave, [])]
    if copione.get("export"):
        e = copione["export"]
        elenco.append({"id": e.get("id", "export"), "gruppo": "export", "quando": e["when"],
                       "testo": e["answer"]})
    return elenco


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("voce", nargs="?", help="ID della voce (senza: elenco)")
    parser.add_argument("--caso", default=str(CASO))
    argomenti = parser.parse_args()
    elenco = voci(carica(argomenti.caso))
    if not argomenti.voce:
        regola = json.loads(carica(argomenti.caso).copione.read_text("utf-8")).get("rule", "")
        print(f"Regola: {regola}\n")
        for v in elenco:
            print(f"{v['id']:<26} [{v['gruppo']}] {v['quando']}")
        return 0
    voce = next((v for v in elenco if v["id"] == argomenti.voce), None)
    if voce is None:
        print(f"Voce sconosciuta: {argomenti.voce}. Voci: "
              + ", ".join(v["id"] for v in elenco), file=sys.stderr)
        return 1
    print(voce["testo"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
