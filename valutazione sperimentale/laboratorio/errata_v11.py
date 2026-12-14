"""Errata V1.1 delle equivalenze dichiarate (11 dicembre 2026).

Il gold V1 accetta le stesse varianti in modo diverso fra un caso e l'altro: il
suffisso «, Italia» della sede (la fonte M01 lo riporta) è accettato in CRAA e non
in Bella o Catanzaro; per la qualità del firmatario le note accettano l'ordine
«legale rappresentante» ma non la formula esatta di M03 «amministratore unico e
rappresentante legale». L'errata armonizza SOLO questi due punti, sui campi
elencati qui sotto. gold.json e gold.docx V1 non cambiano; le maiuscole contano
ancora, e soggetto, ruolo e identificativi restano senza tolleranza.

Legge casi/<caso>-equivalenze-v1.json (le regole V1, tratte dalle note del gold) e
scrive casi/<caso>-equivalenze.json (V1.1). Catanzaro non ha ancora regole V1: il
suo file V1.1 contiene solo i campi dell'errata. Documentazione:
gold-benchmark/ERRATA-V1.1.md.

    uv run python laboratorio/errata_v11.py
"""

import hashlib
import json
from pathlib import Path

CARTELLA = Path(__file__).resolve().parents[1]
CASI = CARTELLA / "casi"
PACCHETTO = CARTELLA / "gold-benchmark"
DATA = "2026-12-11"

SUFFISSO = ", Italia"
QUALITA = ["rappresentante legale", "legale rappresentante",
           "amministratore unico e rappresentante legale",
           "amministratore unico e legale rappresentante"]
SEDE = {"craa-v1": ["p13.s0"], "bella-v1": ["p21.s5"],
        "catanzaro-v1": ["t0.r7.c1", "t25.r4.c3"]}
FIRMATARIO = {"bella-v1": ["p21.s3"], "catanzaro-v1": ["t0.r3.c1", "t41.r1.c4"]}
TUTTI = ("craa-v1", "bella-v1", "cesano-v1", "trapani-v1", "catanzaro-v1")


def sha256(percorso: Path) -> str:
    return hashlib.sha256(percorso.read_bytes()).hexdigest()


def _aggiungi(regola: dict, alternative: list[str], atteso: str, motivo: str) -> dict:
    nuove = [a for a in alternative
             if a != atteso and a not in regola.get("alternative", [])]
    regola = dict(regola)
    if nuove:
        regola["alternative"] = [*regola.get("alternative", []), *nuove]
    regola["errata_v1_1"] = {"aggiunte": nuove, "motivo": motivo}
    return regola


def errata(caso: str) -> dict:
    gold_json = PACCHETTO / caso / "gold.json"
    gold = {f["id"]: f for f in json.loads(gold_json.read_text(encoding="utf-8"))["fields"]}
    v1_file = CASI / f"{caso}-equivalenze-v1.json"
    v1 = json.loads(v1_file.read_text(encoding="utf-8")) if v1_file.is_file() else None
    sha = sha256(gold_json)
    if v1 and v1["gold_json_sha256"] != sha:
        raise SystemExit(f"{caso}: le regole V1 sono state scritte per un gold diverso")
    campi = {k: dict(v) for k, v in ((v1 or {}).get("campi") or {}).items()}
    for cid in SEDE.get(caso, []):
        atteso = gold[cid]["expected"]["value"]
        variante = atteso[:-len(SUFFISSO)] if atteso.endswith(SUFFISSO) else atteso + SUFFISSO
        campi[cid] = _aggiungi(campi.get(cid, {}), [variante], atteso,
                               "sede con o senza «, Italia» (M01)")
    for cid in FIRMATARIO.get(caso, []):
        atteso = gold[cid]["expected"]["value"]
        campi[cid] = _aggiungi(campi.get(cid, {}), QUALITA, atteso,
                               "quattro formule della qualità del firmatario (M03)")
    return {
        "schema": "equivalenze-dichiarate-v1",
        "versione": "V1.1",
        "caso": caso,
        "origine": ((v1 or {}).get("origine") or "Nessuna regola V1: caso non ancora preparato.")
        + f" Errata V1.1 del {DATA}: gold-benchmark/ERRATA-V1.1.md.",
        "gold_json_sha256": sha,
        "equivalenze_v1_sha256": sha256(v1_file) if v1 else None,
        "campi": dict(sorted(campi.items())),
    }


def main() -> None:
    for caso in TUTTI:
        dati = errata(caso)
        (CASI / f"{caso}-equivalenze.json").write_text(
            json.dumps(dati, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        toccati = [k for k, v in dati["campi"].items() if "errata_v1_1" in v]
        print(f"{caso}: {len(dati['campi'])} campi con regole, errata su {toccati or 'nessuno'}")


if __name__ == "__main__":
    main()
