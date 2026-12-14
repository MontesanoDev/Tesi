"""Carica un caso di valutazione nell'istanza del laboratorio, tramite le API dell'app.

- verifica gli hash dei materiali congelati;
- carica le fonti globali (conoscenza aziendale e generale) una sola volta;
- crea un progetto nuovo con le fonti di progetto e il modulo da compilare.

Il gold e i file di valutazione non vengono mai caricati: si usa solo l'elenco
dei file autorizzati del manifest. Ogni esecuzione dovrebbe usare un progetto
nuovo (--titolo diverso), così sessioni e conversazioni restano separate.

Uso, dalla cartella «valutazione sperimentale»:

    uv run python laboratorio/prepara_caso.py --caso casi/minervino-v1.json \
        --titolo "Minervino V1 - run 1"
"""

import argparse
import json
import mimetypes
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from valutatore.caso import CasoNonValido, carica  # noqa: E402

MIME = {".md": "text/markdown", ".txt": "text/plain", ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


def _richiesta(api: str, metodo: str, percorso: str, corpo: bytes | None = None,
               tipo: str | None = None):
    req = urllib.request.Request(api + percorso, data=corpo, method=metodo)
    if tipo:
        req.add_header("Content-Type", tipo)
    try:
        with urllib.request.urlopen(req, timeout=300) as risposta:
            return json.loads(risposta.read() or b"null")
    except urllib.error.HTTPError as exc:
        dettaglio = exc.read().decode("utf-8", "replace")
        raise SystemExit(f"{metodo} {percorso}: HTTP {exc.code} {dettaglio}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"Istanza non raggiungibile su {api}: {exc.reason}. "
                         "Avviarla con laboratorio/avvia.sh") from exc


def _carica_file(api: str, percorso: str, file: Path, campi: dict | None = None):
    confine = uuid.uuid4().hex
    parti = []
    for nome, valore in (campi or {}).items():
        parti.append(f'--{confine}\r\nContent-Disposition: form-data; name="{nome}"'
                     f"\r\n\r\n{valore}\r\n".encode())
    tipo = MIME.get(file.suffix.lower()) or mimetypes.guess_type(file.name)[0] \
        or "application/octet-stream"
    parti.append(f'--{confine}\r\nContent-Disposition: form-data; name="file"; '
                 f'filename="{file.name}"\r\nContent-Type: {tipo}\r\n\r\n'.encode())
    parti.append(file.read_bytes() + b"\r\n")
    parti.append(f"--{confine}--\r\n".encode())
    return _richiesta(api, "POST", percorso, b"".join(parti),
                      f"multipart/form-data; boundary={confine}")


def prepara(caso, titolo: str | None = None, api: str = "http://127.0.0.1:8100",
            forza: bool = False) -> str:
    """Carica fonti e modulo in un progetto nuovo e ne restituisce l'ID."""
    sorgenti = json.loads((caso.radice / caso.manifest["sources"]).read_text(encoding="utf-8"))
    autorizzati = set(caso.manifest["authorized_model_input_files"])
    for fonte in sorgenti:
        if fonte["path"] not in autorizzati:
            raise SystemExit(f"{fonte['path']} non è fra i file autorizzati del manifest")
    api = api.rstrip("/")

    # Fonti globali: caricate una volta, riconosciute per nome.
    globali = [f for f in sorgenti if f["scope"] == "global"]
    panoramica = _richiesta(api, "GET", "/api/global-knowledge")
    presenti = {d["name"]: d for d in panoramica["documents"]}
    estranei = sorted(set(presenti) - {Path(f["path"]).name for f in globali})
    if estranei and not forza:
        raise SystemExit("La conoscenza globale dell'istanza contiene documenti estranei al caso: "
                         f"{', '.join(estranei)}. Usare un'istanza pulita o --forza.")
    for fonte in globali:
        nome = Path(fonte["path"]).name
        if nome in presenti:
            print(f"fonte globale già presente: {nome}")
            continue
        doc = _carica_file(api, "/api/global-knowledge/files", caso.radice / fonte["path"],
                           {"category": fonte["category"]})
        print(f"fonte globale caricata: {nome} "
              f"({fonte['category']}, {doc['chunk_count']} frammenti)")

    # Progetto nuovo con le fonti di progetto e il modulo.
    titolo = titolo or caso.progetto.get("titolo", caso.id)
    progetto = _richiesta(api, "POST", "/api/projects", json.dumps({
        "title": titolo,
        "description": caso.progetto.get("descrizione", f"Caso {caso.id}"),
    }).encode(), "application/json")
    pid = progetto["id"]
    print(f"progetto creato: {titolo} ({pid})")
    for fonte in sorgenti:
        if fonte["scope"] == "global":
            continue
        doc = _carica_file(api, f"/api/projects/{pid}/files", caso.radice / fonte["path"])
        print(f"fonte di progetto caricata: {doc['name']}")
    modulo = _carica_file(api, f"/api/projects/{pid}/forms", caso.originale)
    print(f"modulo caricato: {modulo['name']}")
    return pid


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--caso", required=True)
    parser.add_argument("--titolo", help="titolo del progetto (predefinito: quello del caso)")
    parser.add_argument("--api", default="http://127.0.0.1:8100")
    parser.add_argument("--forza", action="store_true",
                        help="procede anche se la conoscenza globale contiene altri documenti")
    argomenti = parser.parse_args()
    try:
        caso = carica(argomenti.caso)
    except CasoNonValido as exc:
        print(f"Caso non valido: {exc}", file=sys.stderr)
        return 2
    prepara(caso, argomenti.titolo, argomenti.api, argomenti.forza)
    richiesta = caso.radice / caso.manifest["initial_user"]
    print("\nPronto. Nella chat del progetto selezionare il modulo "
          "e inviare la richiesta iniziale:")
    print(f"\n    {richiesta.read_text(encoding='utf-8').strip()}\n")
    print("Alle domande rispondere solo con la voce pertinente del copione "
          f"({caso.manifest['checkpoint_rule']}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
