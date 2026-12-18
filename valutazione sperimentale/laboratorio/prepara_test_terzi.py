"""Collega i casi del set di test (enti terzi) al laboratorio, senza copiarli nel repository.

Il set (moduli, gold, copioni) resta dov'è, fuori dal repository e in sola lettura. Per ogni
caso «<nome>-v1» del set, in --uscita (fuori dal repository) si crea:

- radici/<caso>/: collegamenti simbolici ai file del caso (modulo, gold, copione, richiesta
  iniziale, scenario, inventario) e alle stesse schede MAPI dei casi di sviluppo (fonti/),
  più sources.json e un manifest.json con gli SHA-256, come i casi di gold-benchmark;
- casi/<caso>.json: il caso per esegui_api.py e il valutatore (copione = risposte-user.json
  del set, senza l'errata del 16/12: le run lo usano così com'è);
- casi/<caso>-equivalenze.json: SOLO le equivalenze generali già in uso, scritte prima delle
  run dai valori del gold: sede con o senza «, Italia» e le quattro formule della qualità del
  firmatario (errata V1.1). Le altre tolleranze sono quelle generali del valutatore (spazi,
  date, titoli dove il gold li dichiara facoltativi, punteggiatura dei testi USER).

L'allineamento gold/catalogo si genera dopo, con laboratorio/allinea_gold.py.

    ../backend/.venv/bin/python laboratorio/prepara_test_terzi.py \\
        --set ~/tesi-test/test-reale --uscita ~/tesi-test/lab
"""

import argparse
import hashlib
import json
import shutil
from pathlib import Path

CARTELLA = Path(__file__).resolve().parents[1]
FONTI_SVILUPPO = CARTELLA / "gold-benchmark" / "craa-v1"  # stesse schede MAPI, nessun avviso
FILE_CASO = ("modulo.docx", "gold.json", "gold.docx", "richiesta-iniziale.txt",
             "risposte-user.json", "scenario.md", "inventario.md")
SEDE = "Via Giovanni Amendola 172/C, 70126 Bari (BA)"  # fonte M01, con o senza «, Italia»
QUALITA = ["rappresentante legale", "legale rappresentante",
           "amministratore unico e rappresentante legale",
           "amministratore unico e legale rappresentante"]


def sha256(percorso: Path) -> str:
    return hashlib.sha256(percorso.read_bytes()).hexdigest()


def _collega(destinazione: Path, origine: Path) -> None:
    if destinazione.is_symlink() or destinazione.exists():
        destinazione.unlink()
    destinazione.symlink_to(origine.resolve())


def equivalenze_generali(gold: dict, sha_gold: str, caso: str) -> dict:
    campi = {}
    for campo in gold["fields"]:
        valore = campo["expected"].get("value")
        if campo["expected"]["action"] != "write" or not isinstance(valore, str):
            continue
        if valore in (SEDE, SEDE + ", Italia"):
            altra = SEDE if valore.endswith(", Italia") else SEDE + ", Italia"
            campi[campo["id"]] = {"alternative": [altra],
                                  "regola": "sede con o senza «, Italia» (errata V1.1)"}
        elif valore in QUALITA:
            campi[campo["id"]] = {"alternative": [q for q in QUALITA if q != valore],
                                  "regola": "qualità del firmatario (errata V1.1)"}
    return {"schema": "equivalenze-dichiarate-v1", "versione": "generali", "caso": caso,
            "origine": "Solo equivalenze generali già in uso (errata V1.1), applicate ai valori "
                       "del gold prima delle run; nessuna regola scritta dopo gli output.",
            "gold_json_sha256": sha_gold, "campi": campi}


def prepara(cartella_caso: Path, uscita: Path) -> str:
    caso = cartella_caso.name
    radice = uscita / "radici" / caso
    (radice / "fonti").mkdir(parents=True, exist_ok=True)
    for nome in FILE_CASO:
        _collega(radice / nome, cartella_caso / nome)
    sorgenti = json.loads((FONTI_SVILUPPO / "sources.json").read_text(encoding="utf-8"))
    for fonte in sorgenti:
        _collega(radice / fonte["path"], FONTI_SVILUPPO / fonte["path"])
        if sha256(radice / fonte["path"]) != fonte["sha256"]:
            raise SystemExit(f"{fonte['path']}: scheda MAPI diversa da quella dei casi di sviluppo")
    shutil.copyfile(FONTI_SVILUPPO / "sources.json", radice / "sources.json")
    gold = json.loads((radice / "gold.json").read_text(encoding="utf-8"))
    autorizzati = ["modulo.docx", "richiesta-iniziale.txt", *(f["path"] for f in sorgenti)]
    file = [*FILE_CASO, "sources.json", *(f["path"] for f in sorgenti)]
    manifest = {
        "schema": "gold-benchmark-manifest-v1", "project_id": gold.get("project_id", caso),
        "prepared_at": "2026-12-18", "reference_date": gold.get("reference_date"),
        "form": "modulo.docx", "sources": "sources.json", "gold": "gold.json",
        "gold_docx": "gold.docx", "initial_user": "richiesta-iniziale.txt",
        "authorized_model_input_files": autorizzati,
        "evaluator_only_files": ["gold.json", "gold.docx", "risposte-user.json", "scenario.md",
                                 "inventario.md"],
        "checkpoint_rule": "Inviare solo la risposta pertinente effettivamente richiesta; mai "
                           "il copione intero.",
        "files": {nome: sha256(radice / nome) for nome in sorted(file)},
    }
    (radice / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)
                                          + "\n", encoding="utf-8")
    casi = uscita / "casi"
    casi.mkdir(parents=True, exist_ok=True)
    definizione = {
        "id": caso, "descrizione": f"Set di test (enti terzi), caso {caso}; gold del 18/12/2026.",
        "radice": f"../radici/{caso}", "manifest": "manifest.json", "originale": "modulo.docx",
        "manuale": "gold.docx", "gold_json": "gold.json", "copione": "risposte-user.json",
        "allineamento": f"{caso}-allineamento.json", "equivalenze": f"{caso}-equivalenze.json",
        "marcatori_manuale": [],
        "progetto": {"titolo": f"Test {caso}",
                     "descrizione": "Caso del set di test per la valutazione finale"},
    }
    (casi / f"{caso}.json").write_text(json.dumps(definizione, ensure_ascii=False, indent=1)
                                       + "\n", encoding="utf-8")
    equivalenze = equivalenze_generali(gold, manifest["files"]["gold.json"], caso)
    (casi / f"{caso}-equivalenze.json").write_text(
        json.dumps(equivalenze, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return f"{caso}: {len(gold['fields'])} destinazioni, equivalenze generali su " \
           f"{sorted(equivalenze['campi']) or 'nessun campo'}"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--set", required=True, help="cartella del set (test-reale)")
    p.add_argument("--uscita", required=True, help="cartella fuori dal repository")
    a = p.parse_args()
    insieme, uscita = Path(a.set).expanduser().resolve(), Path(a.uscita).expanduser().resolve()
    if CARTELLA.parent in (uscita, *uscita.parents):
        raise SystemExit("La cartella di uscita deve stare fuori dal repository")
    for cartella in sorted(insieme.glob("*-v1")):
        if (cartella / "gold.json").is_file():
            print(prepara(cartella, uscita))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
