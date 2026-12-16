"""Prepara i casi del pacchetto gold-benchmark (11 dicembre 2026) per il laboratorio.

Il pacchetto contiene per ogni caso modulo, gold, copione, scenario e richiesta
iniziale, ma non le fonti né il manifest con gli hash. Lo script, per i casi
piccoli scelti per contenere i costi:

- copia nella cartella del caso le fonti autorizzate (le tre schede MAPI congelate
  con Minervino V1 e, per Trapani, avviso e disciplinare del bando);
- scrive sources.json e manifest.json con gli hash di tutti i materiali;
- scrive casi/<id>.json e casi/<id>-equivalenze-v1.json (regole V1); la versione in uso,
  casi/<id>-equivalenze.json, la scrive laboratorio/errata_v11.py (errata V1.1).

Le equivalenze traducono in regole leggibili dalla macchina le sole note del gold
(«reviewed_format_note») che dichiarano un'alternativa accettata. Sono fissate prima
della prima esecuzione: non vanno aggiunte regole dopo aver visto gli output. Le note
che descrivono un errore (CF del firmatario, REA scambiato per Registro Imprese) non
servono come regola: il confronto rigoroso le conta già come errori. Le date sono già
coperte dalla regola generale del valutatore.

    uv run python laboratorio/prepara_gold_benchmark.py [caso ...]
    uv run python laboratorio/errata_v11.py

Catanzaro e Minervino V2 sono stati aggiunti il 15 dicembre 2026, prima della loro prima
esecuzione nel laboratorio.
"""

import hashlib
import json
import shutil
from pathlib import Path

CARTELLA = Path(__file__).resolve().parents[1]
REPO = CARTELLA.parent
PACCHETTO = CARTELLA / "gold-benchmark"
MAPI = REPO / "demo-documents/benchmark-minervino/v1/input/sources"
BANDI = REPO / "demo-documents/bandi"

FONTI_MAPI = [
    ("M01", "generalita-mapi.md", "company"),
    ("M02", "visura-mapi-ingegneria-simulata.pdf", "company"),
    ("M03", "integrazione-company.md", "company"),
]
# Hash delle schede MAPI congelate con Minervino V1 (demo-documents/benchmark-minervino/v1).
HASH_MAPI = {
    "generalita-mapi.md": "0404c209cc312e7bef3371797c836b48d983f5ff83ea38a44fd78eea0b451e3b",
    "visura-mapi-ingegneria-simulata.pdf":
        "74edda8cd65ef67e50c2195cdd6059114115aa47b5bc595b37fa6de962ce52aa",
    "integrazione-company.md": "4817c4f567e04e183a90cfc59f15d2e5a5105925ff674536e83531218ed04507",
    "progettazione-opere-pubbliche.txt":
        "21340bc17677bde1118df2eeeeb36652c87303b14c2c9e606a83a3d36be4cf33",
}

CASI = {
    "craa-v1": {
        "titolo": "Benchmark CRAA V1",
        "descrizione": "Dichiarazione cumulativa per l'elenco SIA del CRAA; azienda sintetica "
                       "Mapi Ingegneria. Gold dell'11 dicembre 2026.",
        "bando": [],
        "equivalenze": {
            "p13.s0": {
                "nota": "Accettati ordine diverso e «Italia»; la residenza di Leonardo è "
                        "errore di soggetto.",
                "ordine_libero": True, "parole_facoltative": ["Italia"]},
        },
    },
    "bella-v1": {
        "titolo": "Benchmark Bella V1",
        "descrizione": "Allegato A del Comune di Bella (PZ); azienda sintetica Mapi Ingegneria. "
                       "Gold dell'11 dicembre 2026.",
        "bando": [],
        "equivalenze": {
            "p21.s1": {"nota": "Accettato «Lecce».", "alternative": ["Lecce"]},
            "p21.s3": {
                "nota": "Accettati «legale rappresentante», «amministratore unico e legale "
                        "rappresentante».",
                "alternative": ["legale rappresentante",
                                "amministratore unico e legale rappresentante"]},
        },
    },
    "cesano-v1": {
        "titolo": "Benchmark Cesano Maderno V1",
        "descrizione": "Istanza per l'elenco SIA del Comune di Cesano Maderno; azienda sintetica "
                       "Mapi Ingegneria. Gold dell'11 dicembre 2026.",
        "bando": [],
        "equivalenze": {
            "p12.ft1": {"nota": "Accettato «Lecce» senza sigla.", "alternative": ["Lecce"]},
            "p12.ft12": {"nota": "Spazi e prefisso facoltativi.",
                         "solo_cifre": True, "prefissi_facoltativi": ["39"]},
            "p12.ft4": {"nota": "Accettato senza «Via». Via Amedeo (residenza) è errore di "
                                "soggetto.", "alternative": ["Giovanni Amendola"]},
            "p12.ft6": {"nota": "Accettato 01234567890 senza IT. Nessuna correzione.",
                        "alternative": ["01234567890"]},
        },
    },
    "catanzaro-v1": {
        "preparato": "2026-12-15",
        "titolo": "Benchmark Catanzaro V1",
        "descrizione": "Allegato 1, Fondazione UMG di Catanzaro (DL e CSE); azienda sintetica "
                       "Mapi Ingegneria. Gold dell'11 dicembre 2026.",
        "bando": [("P01", BANDI / "catanzaro-dl-cse/originali/bando.pdf", "bando.pdf"),
                  ("P02", BANDI / "catanzaro-dl-cse/originali/disciplinare.pdf",
                   "disciplinare.pdf")],
        # Preparato il 15 dicembre 2026, prima della prima esecuzione. Le note che descrivono
        # un errore (t0.r11.c1, t25.r3.c1, t41.r1.c2) non sono regole.
        "equivalenze": {
            "t0.r1.c1": {"nota": "Ordine e formato della data liberi.", "ordine_libero": True},
            "t0.r3.c1": {
                "nota": "Accettati «legale rappresentante», «amministratore unico e legale "
                        "rappresentante».",
                "alternative": ["legale rappresentante",
                                "amministratore unico e legale rappresentante"]},
            "t0.r6.c1": {"nota": "Accettati «S.r.l.» e la grafia senza accenti delle fonti.",
                         "alternative": ["S.r.l.", "Societa a responsabilita limitata"]},
            "t25.r4.c1": {"nota": "Accettato «S.r.l.».", "alternative": ["S.r.l."]},
            "t26.r4.c1": {"nota": "Accettato «8421, sezione A».",
                          "alternative": ["8421, sezione A"]},
        },
    },
    "minervino-v2": {
        "preparato": "2026-12-15",
        "titolo": "Benchmark Minervino V2",
        "descrizione": "Domanda di iscrizione all'elenco professionisti del Comune di Minervino "
                       "di Lecce; azienda sintetica Mapi Ingegneria. Gold V2 dell'11 dicembre "
                       "2026 (senza le celle delle preferenze).",
        # Stesse cinque fonti della V1 (modulo, richiesta e copione identici): le tre schede
        # MAPI, la fonte generale G01 e l'avviso come P01.
        "globali_extra": [("G01", "progettazione-opere-pubbliche.txt", "general",
                           "general_distractor")],
        "bando": [("P01", PACCHETTO / "minervino-v2/avviso.pdf", "avviso.pdf")],
        # Nessuna regola: le note del gold V2 rientrano nella policy di equivalenza del gold
        # (titoli facoltativi, date equivalenti, Bari/BA nel campo provincia), già applicata
        # dal valutatore come per la V1.
        "equivalenze": {},
    },
    "trapani-v1": {
        "titolo": "Benchmark Trapani V1",
        "descrizione": "Manifestazione di interesse «Trapani Green» del Comune di Trapani; "
                       "azienda sintetica Mapi Ingegneria. Gold dell'11 dicembre 2026.",
        "bando": [("P01", BANDI / "trapani-green/originali/avviso.pdf", "avviso.pdf"),
                  ("P02", BANDI / "trapani-green/originali/disciplinare.pdf",
                   "disciplinare.pdf")],
        "equivalenze": {
            "p12.s1": {"nota": "Accettato «Lecce».", "alternative": ["Lecce"]},
            "p12.s6": {"nota": "Accettato «Via Amedeo». Via Giovanni Amendola (sede) è errore "
                               "di soggetto.", "alternative": ["Via Amedeo"]},
            "p75.s1": {"nota": "Manca uno spazio per il civico: accettati «Via Giovanni Amendola "
                               "172/C» o senza civico.",
                       "alternative": ["Via Giovanni Amendola 172/C", "Giovanni Amendola",
                                       "Via Giovanni Amendola"]},
        },
    },
}

VALUTATORE = ["gold.json", "gold.docx", "risposte-user.json", "scenario.md", "inventario.md"]


def sha256(percorso: Path) -> str:
    return hashlib.sha256(percorso.read_bytes()).hexdigest()


def scrivi(percorso: Path, dati) -> None:
    percorso.write_text(json.dumps(dati, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def prepara(caso_id: str, voce: dict) -> None:
    radice = PACCHETTO / caso_id
    gold = json.loads((radice / "gold.json").read_text(encoding="utf-8"))
    assert sha256(radice / "modulo.docx") == gold["original_sha256"], caso_id
    fonti = radice / "fonti"
    fonti.mkdir(exist_ok=True)
    sorgenti = []
    for sid, nome, categoria in FONTI_MAPI:
        assert sha256(MAPI / nome) == HASH_MAPI[nome], nome
        shutil.copy2(MAPI / nome, fonti / nome)
        sorgenti.append({"id": sid, "path": f"fonti/{nome}", "role": "SOURCE", "scope": "global",
                         "category": categoria, "name": nome, "sha256": HASH_MAPI[nome],
                         "use": "company_facts"})
    for sid, nome, categoria, uso in voce.get("globali_extra", []):
        assert sha256(MAPI / nome) == HASH_MAPI[nome], nome
        shutil.copy2(MAPI / nome, fonti / nome)
        sorgenti.append({"id": sid, "path": f"fonti/{nome}", "role": "SOURCE", "scope": "global",
                         "category": categoria, "name": nome, "sha256": HASH_MAPI[nome],
                         "use": uso})
    for sid, originale, nome in voce["bando"]:
        shutil.copy2(originale, fonti / nome)
        sorgenti.append({"id": sid, "path": f"fonti/{nome}", "role": "SOURCE",
                         "scope": f"project:{gold['project_id']}", "category": "procedure",
                         "name": nome, "sha256": sha256(fonti / nome),
                         "use": "procedure_requirements_not_company_facts"})
    scrivi(radice / "sources.json", sorgenti)

    ammessi = ["modulo.docx", "richiesta-iniziale.txt", *(s["path"] for s in sorgenti)]
    file = sorted([*ammessi, *VALUTATORE, "sources.json"])
    scrivi(radice / "manifest.json", {
        "schema": "gold-benchmark-manifest-v1",
        "project_id": gold["project_id"],
        "prepared_at": voce.get("preparato", "2026-12-11"),
        "reference_date": gold["reference_date"],
        "form": "modulo.docx",
        "sources": "sources.json",
        "gold": "gold.json",
        "gold_docx": "gold.docx",
        "initial_user": "richiesta-iniziale.txt",
        "authorized_model_input_files": ammessi,
        "evaluator_only_files": VALUTATORE,
        "checkpoint_rule": "Inviare solo la risposta pertinente effettivamente richiesta; "
                           "mai il copione intero.",
        "files": {nome: sha256(radice / nome) for nome in file},
    })

    note = {f["id"]: (f.get("equivalences") or {}).get("reviewed_format_note")
            for f in gold["fields"]}
    for cid, regola in voce["equivalenze"].items():
        assert note.get(cid) == regola["nota"], f"{caso_id} {cid}: nota del gold diversa"
    casi = CARTELLA / "casi"
    scrivi(casi / f"{caso_id}-equivalenze-v1.json", {
        "schema": "equivalenze-dichiarate-v1",
        "versione": "V1",
        "caso": caso_id,
        "origine": "Note «reviewed_format_note» del gold che dichiarano un'alternativa "
                   "accettata, tradotte in regole l'11 dicembre 2026 prima della prima "
                   "esecuzione. Le note che descrivono errori non sono regole.",
        "gold_json_sha256": sha256(radice / "gold.json"),
        "campi": voce["equivalenze"],
    })
    scrivi(casi / f"{caso_id}.json", {
        "id": caso_id,
        "descrizione": voce["descrizione"],
        "radice": f"../gold-benchmark/{caso_id}",
        "manifest": "manifest.json",
        "originale": "modulo.docx",
        "manuale": "gold.docx",
        "gold_json": "gold.json",
        "copione": "risposte-user.json",
        "allineamento": f"{caso_id}-allineamento.json",
        "equivalenze": f"{caso_id}-equivalenze.json",
        "marcatori_manuale": [],
        "progetto": {"titolo": voce["titolo"],
                     "descrizione": "Caso per la valutazione sperimentale della compilazione"},
    })
    print(f"{caso_id}: {len(sorgenti)} fonti, {len(file)} file nel manifest, "
          f"{len(voce['equivalenze'])} equivalenze")


if __name__ == "__main__":
    import sys

    # Senza argomenti prepara tutti i casi; con argomenti solo quelli indicati.
    scelti = sys.argv[1:] or list(CASI)
    for caso_id in scelti:
        prepara(caso_id, CASI[caso_id])
