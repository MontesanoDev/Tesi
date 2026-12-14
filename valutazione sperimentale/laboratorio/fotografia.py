"""Fotografia della configurazione prima di un'esecuzione.

Il protocollo chiede di fissare, prima della serie, commit, dipendenze bloccate,
versioni dei parser, provider, modello e parametri, senza segreti. Qui si
raccoglie tutto in un dizionario da salvare come ambiente.json accanto alla
registrazione:

- laboratorio: cartella, branch, commit, tag, modifiche non committate;
- dipendenze: hash dei lockfile e versioni dei pacchetti che leggono e scrivono i documenti;
- modello: profilo AI attivo (provider, indirizzo senza credenziali, modello,
  finestra di contesto, se la chiave c'è) e impostazioni del progetto. Mai la chiave;
- caso e valutatore: hash dei materiali e del codice di valutazione;
- allineamento: se il codice dell'app è cambiato rispetto al commit su cui è
  stato congelato l'abbinamento gold → catalogo.

Uso da solo:

    uv run python laboratorio/fotografia.py --caso casi/minervino-v1.json
"""

import argparse
import hashlib
import json
import platform
import sqlite3
import subprocess
import sys
import tomllib
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from valutatore.caso import carica, sha256  # noqa: E402

LAB = Path("/home/montesano/tesi-valutazione-20261111")
CARTELLA = Path(__file__).resolve().parents[1]
PACCHETTI = ("python-docx", "lxml", "pypdf", "pdfplumber", "pymupdf", "fastapi", "httpx",
             "openai", "anthropic", "pydantic", "qdrant-client")
# Codice da cui dipende il catalogo dei campi: se cambia, l'allineamento va verificato.
# Sono i moduli usati da allinea_gold.py, più quelli che importano.
CODICE_CATALOGO = ("backend/app/compilation_catalog.py", "backend/app/compilation_profile.py",
                   "backend/app/docx_templates.py", "backend/app/docx_text_checkboxes.py",
                   "backend/app/docx_checkboxes.py")


def _git(cartella: Path, *argomenti: str) -> str:
    esito = subprocess.run(["git", "-C", str(cartella), *argomenti], capture_output=True,
                           text=True, check=False)
    return esito.stdout.strip() if esito.returncode == 0 else ""


def senza_credenziali(url: str | None) -> str | None:
    """L'indirizzo del servizio senza utente, password, query o frammento."""
    if not url:
        return url
    parti = urlsplit(url)
    host = parti.hostname or ""
    if parti.port:
        host += f":{parti.port}"
    return urlunsplit((parti.scheme, host, parti.path, "", ""))


def _laboratorio(lab: Path) -> dict:
    modifiche = [r for r in _git(lab, "status", "--porcelain").splitlines() if r.strip()]
    return {"cartella": str(lab), "branch": _git(lab, "rev-parse", "--abbrev-ref", "HEAD"),
            "commit": _git(lab, "rev-parse", "HEAD"),
            "descrizione": _git(lab, "describe", "--tags", "--always"),
            "modifiche_non_committate": modifiche}


def _dipendenze(lab: Path) -> dict:
    lock = lab / "backend" / "uv.lock"
    risultato = {"backend_uv_lock": sha256(lock) if lock.is_file() else None}
    npm = lab / "frontend" / "package-lock.json"
    risultato["frontend_package_lock"] = sha256(npm) if npm.is_file() else None
    if lock.is_file():
        dati = tomllib.loads(lock.read_text(encoding="utf-8"))
        risultato["python_richiesto"] = dati.get("requires-python")
        risultato["pacchetti"] = {p["name"]: p["version"] for p in dati.get("package", [])
                                  if p["name"] in PACCHETTI}
    python = lab / "backend" / ".venv" / "bin" / "python"
    if python.exists():
        esito = subprocess.run([str(python), "--version"], capture_output=True, text=True,
                               check=False)
        risultato["python_backend"] = esito.stdout.strip() or esito.stderr.strip()
    return risultato


def modello(dati: Path, progetto: str | None = None) -> dict:
    """Profilo AI attivo e impostazioni del progetto, letti in sola lettura. Mai la chiave."""
    percorso = dati / "mapi.db"
    if not percorso.is_file():
        return {"configurato": False, "motivo": f"database non trovato: {percorso}"}
    with sqlite3.connect(f"file:{percorso}?mode=ro", uri=True) as db:
        profili = db.execute("SELECT id, name, provider, base_url, model, context_window, "
                             "encrypted_api_key IS NOT NULL AND encrypted_api_key != '' "
                             "FROM ai_profiles ORDER BY id").fetchall()
        predefinito = db.execute("SELECT default_profile_id FROM ai_preferences "
                                 "WHERE id = 1").fetchone()
        del_progetto = db.execute("SELECT profile_id, thinking_mode FROM project_ai_settings "
                                  "WHERE project_id = ?", (progetto,)).fetchone() \
            if progetto else None
    elenco = [{"id": p[0], "nome": p[1], "provider": p[2], "indirizzo": senza_credenziali(p[3]),
               "modello": p[4], "finestra_contesto": p[5], "chiave_presente": bool(p[6])}
              for p in profili]
    attivo_id = (del_progetto[0] if del_progetto and del_progetto[0] else None) or \
        (predefinito[0] if predefinito else None)
    attivo = next((p for p in elenco if p["id"] == attivo_id), None)
    if attivo is None and len(elenco) == 1:
        attivo = elenco[0]
    return {"configurato": attivo is not None, "attivo": attivo, "profili": elenco,
            "progetto": {"profilo": del_progetto[0], "thinking": del_progetto[1]}
            if del_progetto else None}


def _hash_cartella(file: list[Path]) -> str:
    h = hashlib.sha256()
    for percorso in sorted(file):
        h.update(str(percorso.relative_to(CARTELLA)).encode())
        h.update(percorso.read_bytes())
    return h.hexdigest()


def _allineamento(lab: Path, caso) -> dict:
    if not caso.allineamento:
        return {"presente": False}
    commit = caso.allineamento["codice_catalogo"]["commit"]
    attuale = _git(lab, "rev-parse", "HEAD")
    cambiati = _git(lab, "diff", "--name-only", commit, "HEAD", "--", *CODICE_CATALOGO)
    return {"presente": True, "commit_allineamento": commit, "commit_laboratorio": attuale,
            "codice_catalogo_cambiato": cambiati.splitlines() if cambiati else [],
            "valido": not cambiati}


def fotografa(caso, lab: Path = LAB, dati: Path | None = None,
              progetto: str | None = None) -> dict:
    dati = dati or lab / "backend" / "data"
    codice = [*(CARTELLA / "valutatore").glob("*.py"), *(CARTELLA / "laboratorio").glob("*.py"),
              *(CARTELLA / "casi").glob("*.json")]
    return {
        "schema": "fotografia-laboratorio-v1",
        "scattata": datetime.now().astimezone().isoformat(timespec="seconds"),
        "macchina": {"sistema": platform.platform(),
                     "python_valutatore": platform.python_version()},
        "laboratorio": _laboratorio(lab),
        "dipendenze": _dipendenze(lab),
        "modello": modello(dati, progetto),
        "caso": {"id": caso.id, "manifest": sha256(caso.radice / "manifest.json"),
                 "originale": caso.sha_originale,
                 "gold": caso.manifest["files"].get(str(caso.gold_json.relative_to(caso.radice))),
                 "copione": sha256(caso.copione) if caso.copione else None},
        "allineamento": _allineamento(lab, caso),
        "valutatore": {"codice": _hash_cartella(codice),
                       "uv_lock": sha256(CARTELLA / "uv.lock")},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--caso", required=True)
    parser.add_argument("--lab", default=str(LAB))
    parser.add_argument("--progetto", help="ID del progetto, per le sue impostazioni AI")
    argomenti = parser.parse_args()
    print(json.dumps(fotografa(carica(argomenti.caso), Path(argomenti.lab),
                               progetto=argomenti.progetto), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
