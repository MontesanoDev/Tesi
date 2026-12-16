"""Gruppi di campi per l'analisi delle run di sviluppo (15 dicembre 2026).

Assegna ogni destinazione del gold dei sei casi di sviluppo a un gruppo, con regole sui
metadati del gold (tipo, etichetta, soggetto, ramo) fissate prima di guardare i risultati
delle run. Le regole si applicano in quest'ordine:

1. caselle: ogni checkbox;
2. luogo_data: etichetta «luogo e data», «data» o «data della bozza» della sottoscrizione
   (mai la data di nascita);
3. designazioni: etichette dei professionisti esecutori o incaricati e dell'integrazione
   delle prestazioni specialistiche (anche le righe di continuazione);
4. ruoli: direttore tecnico, soci e tabelle art. 94 (ramo, soggetto o etichetta), anche
   quando la persona è il firmatario;
5. firmatario: soggetto «firmatario della pratica»;
6. societa: soggetto «Mapi Ingegneria S.r.l.»;
7. altro: tutto il resto (rami alternativi, firme, campi non applicabili).

Scrive casi/gruppi-campi.json con l'ID di catalogo di ogni destinazione e lo sha256 del
gold usato. Dalla cartella «valutazione sperimentale»:

    uv run python laboratorio/gruppi_campi.py
"""

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

CARTELLA = Path(__file__).resolve().parents[1]
CASI = ["minervino-v2", "catanzaro-v1", "trapani-v1", "craa-v1", "cesano-v1", "bella-v1"]
USCITA = CARTELLA / "casi" / "gruppi-campi.json"


def gruppo(campo: dict) -> str:
    etichetta = campo["label"].casefold()
    soggetto = campo["subject"].casefold()
    ramo = (campo.get("branch") or "").casefold()
    if campo["kind"] in {"checkbox", "native_checkbox"}:
        return "caselle"
    if "nascita" not in etichetta and re.search(
            r"luogo e data|data e luogo|^data$|data della bozza", etichetta):
        return "luogo_data"
    if re.search(r"esecutor|integrazione (delle prestazioni|specialistica)|"
                 r"professionist\w* incaricat|designat", etichetta):
        return "designazioni"
    if (ramo in {"art94", "direttore_tecnico"}
            or re.search(r"/ soci[oa]\b|direttore tecnico", soggetto)
            or re.search(r"^socio|direttore tecnico|^dt\b|art\.?\s?94", etichetta)):
        return "ruoli"
    if "firmatario della pratica" in soggetto:
        return "firmatario"
    if soggetto.startswith("mapi ingegneria"):
        return "societa"
    return "altro"


def main() -> int:
    risultato = {"schema": "gruppi-campi-v1", "creato": "2026-12-15",
                 "regole": __doc__.split("\n\n")[1:3], "casi": {}}
    for caso in CASI:
        radice = CARTELLA / "gold-benchmark" / caso
        gold = json.loads((radice / "gold.json").read_text(encoding="utf-8"))
        allineamento = json.loads(
            (CARTELLA / "casi" / f"{caso}-allineamento.json").read_text(encoding="utf-8"))
        campi = {allineamento["campi"][c["id"]]: gruppo(c) for c in gold["fields"]}
        risultato["casi"][caso] = {
            "gold_json_sha256": hashlib.sha256((radice / "gold.json").read_bytes()).hexdigest(),
            "campi": campi}
        print(caso, dict(Counter(campi.values())))
    USCITA.write_text(json.dumps(risultato, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8")
    print(f"Scritto: {USCITA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
