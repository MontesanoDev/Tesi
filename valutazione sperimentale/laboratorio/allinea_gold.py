"""Allinea le destinazioni del gold agli ID del catalogo costruito dall'app.

Il gold descrive ogni destinazione con la sua posizione fisica nel modulo
(paragrafo, segnaposto, cella, controllo Word). L'app assegna a ogni posizione
compilabile un ID di catalogo (p12.s0, t0.r1.c1, p20.cb0). Lo script costruisce
il catalogo dell'ORIGINALE con il codice del laboratorio, abbina le due
numerazioni e verifica che il contesto coincida: stesso intervallo di testo,
stesso testo prima e dopo il segnaposto. Il risultato va congelato accanto al
caso e rigenerato solo se cambia il parser.

Va eseguito con l'ambiente Python del backend del laboratorio:

    uv run --project /home/montesano/tesi-valutazione-20261111/backend \
        python laboratorio/allinea_gold.py --caso casi/minervino-v1.json

I gold scritti direttamente sugli ID del catalogo (location.catalog_location, per
esempio quelli di gold-benchmark) non hanno bisogno di abbinamento: lo script
verifica che ogni ID esista nel catalogo del codice indicato con --backend, con lo
stesso tipo, intervallo e contesto.
"""

import argparse
import json
import subprocess
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from lxml import etree

CARTELLA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CARTELLA))

from valutatore.caso import carica, sha256  # noqa: E402

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"


def _q(tag: str, ns: str = W) -> str:
    return f"{{{ns}}}{tag}"


def _struttura(percorso: Path) -> tuple[dict[int, int], dict[int, list[str]]]:
    """Indice globale di ogni paragrafo del corpo e ID dei checkbox per paragrafo."""
    with zipfile.ZipFile(percorso) as archivio:
        corpo = etree.fromstring(archivio.read("word/document.xml")).find(_q("body"))
    fallback = _q("Fallback", MC)
    tutti = [p for p in corpo.iter(_q("p"))
             if not any(a.tag == fallback for a in p.iterancestors())]
    globale = {id(p): i for i, p in enumerate(tutti)}
    del_corpo = {k: globale[id(p)] for k, p in enumerate(corpo.findall(_q("p")))}
    controlli = {}
    for i, p in enumerate(tutti):
        ids = [sdt.find(f"{_q('sdtPr')}/{_q('id')}").get(_q("val"))
               for sdt in p.iter(_q("sdt"))
               if sdt.find(f"{_q('sdtPr')}/{_q('checkbox', W14)}") is not None]
        if ids:
            controlli[i] = ids
    return del_corpo, controlli


def _contesto(candidato: dict, luogo: dict) -> str:
    """«identico», «coerente» o il motivo della differenza.

    Coerente: il catalogo conta un carattere U+FFFC per ogni oggetto incorporato
    (gli offset slittano) e tronca il contesto a 120 caratteri; il segnaposto ha
    la stessa lunghezza e il testo adiacente coincide.
    """
    contesto = candidato.get("slot_context") or {}
    r, s = list(candidato.get("range") or []), list(luogo["original_span"])
    prima_c, dopo_c = contesto.get("before") or "", contesto.get("after") or ""
    if r == s and prima_c == luogo["prefix"] and dopo_c == luogo["suffix"]:
        return "identico"
    togli = "￼"
    prima_c, prima_g = prima_c.replace(togli, ""), luogo["prefix"].replace(togli, "")
    dopo_c, dopo_g = dopo_c.replace(togli, ""), luogo["suffix"].replace(togli, "")
    if len(r) != 2 or r[1] - r[0] != s[1] - s[0]:
        return "segnaposto di lunghezza diversa"
    if not (prima_c.endswith(prima_g) or prima_g.endswith(prima_c)):
        return "testo prima del segnaposto diverso"
    if not (dopo_c.startswith(dopo_g) or dopo_g.startswith(dopo_c)):
        return "testo dopo il segnaposto diverso"
    return "coerente"


def _commit(cartella: Path) -> str | None:
    try:
        return subprocess.run(["git", "-C", str(cartella), "rev-parse", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--caso", required=True)
    parser.add_argument("--backend", default="/home/montesano/tesi-valutazione-20261111/backend")
    parser.add_argument("--uscita", help="file di uscita (predefinito: accanto al caso)")
    argomenti = parser.parse_args()

    backend = Path(argomenti.backend).resolve()
    sys.path.insert(0, str(backend))
    from app.compilation_catalog import build_compilation_catalog
    from app.compilation_profile import new_session_flags
    from app.docx_templates import inspect_docx

    caso = carica(argomenti.caso)
    layout = inspect_docx(caso.originale.read_bytes())
    # Stessa configurazione di una sessione nuova (compilation_global_sessions.initial_state).
    layout.text_checkbox_revision = new_session_flags().get("text_checkbox_revision", 0)
    catalogo = build_compilation_catalog(layout)
    candidati = catalogo["candidates"]
    gold = json.loads(caso.gold_json.read_text(encoding="utf-8"))
    del_corpo, controlli = _struttura(caso.originale)

    campi, problemi = {}, []
    esiti_contesto = {"identico": 0, "coerente": 0}
    for campo in gold["fields"]:
        luogo, tipo = campo["location"], campo["kind"]
        if "catalog_location" in luogo:
            # Gold scritto direttamente sugli ID del catalogo: si verifica che l'ID esista,
            # che il tipo coincida e che intervallo e contesto siano quelli del parser.
            cid, candidato = campo["id"], candidati.get(campo["id"])
            atteso = "checkbox" if tipo in {"checkbox", "native_checkbox"} else "text"
            if candidato is None or candidato["type"] != atteso:
                problemi.append(f"{cid}: assente dal catalogo o di tipo diverso")
                continue
            confronti = (
                ("posizione", candidato.get("location"), luogo["catalog_location"]),
                ("contesto", candidato.get("context_id"), luogo.get("context_id")),
                ("intervallo", candidato.get("range"), luogo.get("range")),
                ("testo vicino", candidato.get("slot_context"), luogo.get("slot_context")),
            )
            # Le celle di tabella non hanno intervallo né testo vicino nel catalogo.
            diversi = [nome for nome, nel_catalogo, nel_gold in confronti
                       if nel_catalogo is not None and nel_catalogo != nel_gold]
            if diversi:
                problemi.append(f"{cid}: {', '.join(diversi)} diversi dal catalogo")
                continue
            if atteso == "text":
                esiti_contesto["identico"] += 1
            campi[cid] = cid
            continue
        if tipo == "text":
            cid = f"p{luogo['global_paragraph_zero_based']}.s{luogo['slot_zero_based']}"
        elif tipo == "table_selection":
            cid = (f"t{luogo['table_zero_based']}.r{luogo['row_zero_based']}"
                   f".c{luogo['column_zero_based']}")
        elif tipo == "native_checkbox":
            paragrafo = del_corpo[luogo["body_paragraph_zero_based"]]
            ordine = controlli.get(paragrafo, [])
            if luogo["word_control_id"] not in ordine:
                problemi.append(f"{campo['id']}: controllo Word non trovato nel paragrafo")
                continue
            cid = f"p{paragrafo}.cb{ordine.index(luogo['word_control_id'])}"
        else:
            problemi.append(f"{campo['id']}: tipo sconosciuto {tipo}")
            continue
        candidato = candidati.get(cid)
        atteso = "checkbox" if tipo == "native_checkbox" else "text"
        if candidato is None or candidato["type"] != atteso:
            problemi.append(f"{campo['id']}: {cid} assente dal catalogo o di tipo diverso")
            continue
        if tipo == "text":
            esito = _contesto(candidato, luogo)
            if esito not in esiti_contesto:
                problemi.append(f"{campo['id']} → {cid}: {esito}")
                continue
            esiti_contesto[esito] += 1
        campi[campo["id"]] = cid

    usati = list(campi.values())
    doppi = sorted({c for c in usati if usati.count(c) > 1})
    senza_gold = sorted(set(candidati) - set(usati))
    risultato = {
        "schema": "allineamento-gold-catalogo-v1",
        "caso": caso.id,
        "creato": datetime.now(UTC).isoformat(timespec="seconds"),
        "codice_catalogo": {"cartella": str(backend.parent), "commit": _commit(backend),
                            "versione_catalogo": catalogo.get("version")},
        "sha256": {"originale": caso.sha_originale, "gold_json": sha256(caso.gold_json)},
        "verifiche": {
            "destinazioni_gold": len(gold["fields"]),
            "candidati_catalogo": len(candidati),
            "allineate": len(campi),
            "testo_contesto_identico": esiti_contesto["identico"],
            "testo_contesto_coerente": esiti_contesto["coerente"],
            "problemi": problemi,
            "id_catalogo_doppi": doppi,
            "candidati_senza_gold": senza_gold,
        },
        "checkbox_iniziali": {cid: bool(c.get("initial_checked")) for cid, c in candidati.items()
                              if c["type"] == "checkbox"},
        "campi": campi,
    }
    uscita = Path(argomenti.uscita) if argomenti.uscita else (
        Path(argomenti.caso).resolve().with_name(f"{caso.id}-allineamento.json"))
    uscita.write_text(json.dumps(risultato, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8")
    v = risultato["verifiche"]
    print(f"{v['allineate']}/{v['destinazioni_gold']} destinazioni allineate su "
          f"{v['candidati_catalogo']} candidati. Campi di testo: contesto identico "
          f"{v['testo_contesto_identico']}, coerente (offset U+FFFC o contesto troncato) "
          f"{v['testo_contesto_coerente']}.")
    for voce in problemi + [f"ID doppio: {c}" for c in doppi] + \
            [f"candidato senza gold: {c}" for c in senza_gold]:
        print(f"- {voce}")
    print(f"Scritto: {uscita}")
    return 0 if not (problemi or doppi or senza_gold) else 1


if __name__ == "__main__":
    raise SystemExit(main())
