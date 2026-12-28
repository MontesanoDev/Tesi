"""Un'esecuzione completa con il dialogo a schede: stesso percorso di `esegui_api.py`, ma le
risposte passano dalla scheda (POST …/risposte) e la bozza dal suo pulsante (POST …/bozza).

L'operatore è lo stesso modello separato: traduce le voci del copione nelle risposte alle domande
della scheda. Può usare solo il copione e la richiesta iniziale; se non dicono niente, «Lascia
vuoto». Ogni risposta registra la voce usata, così la traduzione si controlla a mano.

Casi, gold, valutatore, dati e chiave sono quelli del repository principale:

    LAB_PRINCIPALE=<…/tesi/valutazione sperimentale> LAB_BACKEND=<worktree>/backend \\
        <python del backend> laboratorio/esegui_schede.py --caso casi/<caso>.json --serie S --run 1
"""

import argparse
import asyncio
import hashlib
import json
import mimetypes
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

PRINCIPALE = Path(os.environ["LAB_PRINCIPALE"]).resolve()
sys.path.insert(0, str(PRINCIPALE / "laboratorio"))

import esegui_api as lab  # noqa: E402

VUOTO = "lascia_vuoto"
OPERATORE = """Sei l'operatore di un protocollo di valutazione. Un sistema sta compilando un \
modulo e ti mostra una scheda di domande. Rispondi a OGNI domanda usando SOLO quello che dicono \
la richiesta iniziale e le voci del copione: sono le decisioni dell'utente. Regole:
- se una voce o la richiesta decide la domanda, traducila: id_opzione per si_no e scelta_singola, \
id_opzioni (lista) per scelta_multipla, valore per testo e data (data come AAAA-MM-GG);
- domanda di tipo persona: id_opzione della persona indicata, oppure valore con nome e cognome se \
non è fra le opzioni. Aggiungi campi ({id del campo: valore}) SOLO per i dati che una voce dice;
- domanda di tipo dati: propone i dati documentati della società per i campi indicati. id_opzione \
"si" se chi firma agisce per quella società e nessuna voce lo esclude, altrimenti "no". Aggiungi \
campi SOLO se una voce dice un valore diverso da quello proposto;
- domanda con «casella»: il sì spunta quella casella e scrive i dati mostrati; rispondi sì solo se \
la richiesta o una voce dice che quella voce del modulo vale;
- nella scelta multipla seleziona solo le opzioni che la voce nomina, con la stessa fascia se \
la fascia fa parte dell'opzione;
- se la domanda ha un valore «proposto» con la fonte e nessuna voce lo contraddice, conferma quel \
valore: la richiesta dice di usare i dati documentati;
- una domanda con facoltativa=true si salta (non metterla fra le risposte) se nessuna voce la decide;
- se né la richiesta né il copione decidono, id_opzione "lascia_vuoto". Non dedurre, non inventare;
- non rispondere sì a una dichiarazione che il copione non conferma;
- se fra le risposte rifiutate c'è «da_confermare», hai detto sì a più voci dello stesso elenco: se \
il copione dice che valgono insieme aggiungi "conferma": [id da confermare], altrimenti cambia la \
risposta sbagliata.
Rispondi in JSON: {"risposte": [{"id_domanda": "...", "id_opzione" oppure "id_opzioni" oppure \
"valore": ..., "voce": "id della voce, richiesta_iniziale, fonte o nessuna", "motivo": "breve"}]}."""


async def traduci(profilo, copione, richiesta, domande, errori):
    voci = [*copione.get("answers", []), *copione.get("clarifications", [])]
    testo = (f"Richiesta iniziale:\n<<<\n{richiesta}\n>>>\n\nVoci del copione:\n"
             + "\n".join(f"- {v['id']} (quando: {v['when']}): {v['answer']}" for v in voci)
             + "\n\nDomande della scheda:\n" + json.dumps(domande, ensure_ascii=False, indent=1))
    if errori:
        testo += "\n\nRisposte rifiutate, da correggere:\n" + json.dumps(errori, ensure_ascii=False)
    grezzo, usage = await lab.chiama(profilo, [{"role": "system", "content": OPERATORE},
                                               {"role": "user", "content": testo}], max_tokens=4000)
    note = {d["id"]: d for d in domande}
    risposte = [r for r in json.loads(grezzo).get("risposte", []) if r.get("id_domanda") in note]
    return risposte, usage


def corpo(risposta, tipo):
    chiave = next(k for k in ("id_opzione", "id_opzioni", "valore") if risposta.get(k))
    con_campi = tipo == "persona" or tipo == "dati" and risposta[chiave] == "si"
    altro = {"campi": risposta["campi"]} if con_campi and risposta.get("campi") else {}
    if risposta.get("conferma"):
        altro["conferma"] = risposta["conferma"]
    return {"id_domanda": risposta["id_domanda"], chiave: risposta[chiave], **altro}


async def esegui(a) -> int:
    os.environ["MAPI_DIALOGO_A_SCHEDE"] = "1"
    caso = lab.carica(a.caso)
    copione = json.loads(caso.copione.read_text(encoding="utf-8"))
    richiesta = caso.richiesta_iniziale.read_text(encoding="utf-8").strip()
    nome = f"{caso.id}-run{a.run}"
    cartella = lab.CARTELLA / "esecuzioni" / f"serie-{a.serie}" / nome
    dati = lab.DATI_VALUTAZIONE / a.serie / nome
    if cartella.exists() or dati.exists():
        raise SystemExit(f"Esecuzione già presente: {cartella} o {dati}")
    profilo = lab.profilo_deepseek()
    cartella.mkdir(parents=True)
    dati.mkdir(parents=True)
    os.environ.update(MAPI_DB_PATH=str(dati / "mapi.db"), MAPI_STORAGE_PATH=str(dati / "uploads"),
                      MAPI_KNOWLEDGE_PATH=str(dati / "knowledge"), DEEPSEEK_API_KEY=profilo.api_key,
                      DEEPSEEK_MODEL=profilo.model, DEEPSEEK_BASE_URL=profilo.base_url)
    os.environ.pop("MAPI_COMPILATION_PROFILE", None)

    import httpx
    from app.db import init_database
    from app.main import app
    from app.retrieval_settings import RetrievalInput, save_settings

    init_database()
    save_settings(RetrievalInput(backend="fts5"))
    ambiente = {"esecuzione": nome, "inizio": datetime.now().astimezone().isoformat(timespec="seconds"),
                "codice_app": lab.codice_app(), "dialogo_a_schede": True, "dati": str(dati),
                "modello_usato": {"provider": profilo.provider, "indirizzo": profilo.base_url,
                                  "modello": profilo.model, "finestra_contesto": profilo.context_window},
                "tariffe_usd_per_milione": lab.TARIFFE}
    lab._scrivi(cartella / "esecuzione.json", ambiente)
    turni, usi, inviate = [], [], {}
    t0 = time.monotonic()
    ammessi = set(caso.manifest["authorized_model_input_files"])

    def letto(r):
        if r.is_error:
            raise RuntimeError(f"{r.request.method} {r.request.url.path}: {r.status_code} {r.text[:500]}")
        return r.json()

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://lab",
                                 timeout=None) as api:
        async def carica_file(percorso, rel, campi=None):
            assert rel in ammessi, f"file fuori dal perimetro del caso: {rel}"
            byte = (caso.radice / rel).read_bytes()
            assert hashlib.sha256(byte).hexdigest() == caso.manifest["files"][rel], rel
            tipo = mimetypes.guess_type(rel)[0] or "application/octet-stream"
            return letto(await api.post(percorso, files={"file": (Path(rel).name, byte, tipo)},
                                        data=campi or {}))

        progetto = letto(await api.post("/api/projects", json={
            "title": caso.progetto.get("titolo", caso.id),
            "description": caso.progetto.get("descrizione", "")}))
        base = f"/api/projects/{progetto['id']}"
        for fonte in json.loads((caso.radice / caso.manifest["sources"]).read_text(encoding="utf-8")):
            if fonte["scope"] == "global":
                await carica_file("/api/global-knowledge/files", fonte["path"],
                                  {"category": fonte["category"]})
            else:
                await carica_file(base + "/files", fonte["path"])
        modulo = await carica_file(base + "/forms", caso.manifest["form"])
        print(f"{nome}: richiesta iniziale", flush=True)
        inizio = time.monotonic()
        risposta = letto(await api.post(base + "/answer", json={
            "question": richiesta, "request_id": uuid.uuid4().hex, "conversation_id": None,
            "document_id": modulo["id"]}))
        turni.append({"utente": "richiesta_iniziale", "sistema": risposta.get("answer"),
                      "secondi": round(time.monotonic() - inizio, 1)})
        sid = risposta["compilation"]["session_id"]
        percorso = f"{base}/compilation-sessions/{sid}"
        stato = letto(await api.get(percorso))
        for passo in range(12):
            if not stato["chat"]["auto_continue"] or stato["chat"]["paused"] or stato["status"] == "FAILED":
                break
            inizio = time.monotonic()
            r = await api.post(percorso + "/resolve", json={"version": stato["version"], "automatic": True})
            print(f"  passo automatico {passo + 1}: {r.status_code} in "
                  f"{time.monotonic() - inizio:.0f} s", flush=True)
            stato = letto(await api.get(percorso))
            if r.is_error:
                break
        errori = []
        for turno in range(1, a.max_turni + 1):
            scheda = (stato.get("global_compilation") or {}).get("schede") or {}
            if not scheda.get("domande"):
                break
            domande = [*scheda["domande"], *({**d, "facoltativa": True}
                                             for d in scheda.get("facoltative", []))]
            risposte, usage = await traduci(profilo, copione, richiesta, domande, errori)
            usi.append(usage)
            for v in {r.get("voce") or "nessuna" for r in risposte}:
                inviate[v] = inviate.get(v, 0) + 1
            tipi = {d["id"]: d["tipo"] for d in domande}
            inizio = time.monotonic()
            r = await api.post(percorso + "/risposte", json={
                "version": stato["version"], "risposte": [
                    corpo(x, tipi[x["id_domanda"]]) for x in risposte]})
            secondi = time.monotonic() - inizio
            errori = r.json()["detail"]["risposte"] if r.status_code == 422 else []
            if not errori:
                stato = letto(r)
            print(f"  scheda {turno}: {len(risposte)} risposte, {r.status_code} in {secondi:.1f} s",
                  flush=True)
            turni.append({"turno": turno, "messaggio_sistema": None, "domande": scheda["domande"],
                          "facoltative": scheda.get("facoltative", []),
                          "altre": scheda["altre"], "avanzamento": scheda["avanzamento"],
                          "risposte": risposte, "errori": errori, "voci": [], "secondi": round(secondi, 2),
                          "sistema": stato["global_compilation"]["dialogue"]["message"]})
        inizio = time.monotonic()
        stato = letto(await api.post(percorso + "/bozza", json={"version": stato["version"]}))
        turni.append({"turno": len(turni), "bozza": True, "voci": [], "messaggio_sistema": None,
                      "secondi": round(time.monotonic() - inizio, 2),
                      "sistema": stato["global_compilation"]["dialogue"]["message"]})
        lab._scrivi(cartella / "stato-finale.json", stato)
    esito = "esportata" if stato.get("last_generation") else "senza export"
    lab._scrivi(cartella / "dialogo-operatore.json", turni)
    from valutatore.consumi import normalizza

    op = [normalizza(u) or {} for u in usi]
    ambiente |= {"fine": datetime.now().astimezone().isoformat(timespec="seconds"), "esito": esito,
                 "sessione": sid, "progetto": progetto["id"], "voci_inviate": inviate,
                 "secondi_driver": round(time.monotonic() - t0, 1),
                 "operatore": {"chiamate": len(op), "token": sum(u.get("totale") or 0 for u in op),
                               "costo_usd": round(sum(lab.costo(u) for u in op), 6)}}
    lab._scrivi(cartella / "esecuzione.json", ambiente)
    print(f"{nome}: {esito} in {ambiente['secondi_driver']} s", flush=True)
    comune = ["--caso", a.caso, "--dati", str(dati), "--sessione", sid]
    if esito == "esportata":
        subprocess.run([str(lab.PYTHON_VALUTATORE), "-m", "valutatore", "valuta", *comune, "--uscita",
                        str(cartella / "valutazione")], cwd=lab.CARTELLA, check=False)
    subprocess.run([str(lab.PYTHON_VALUTATORE), str(PRINCIPALE / "laboratorio" / "storico_api.py"),
                    *comune, "--serie", a.serie, "--run", str(a.run), "--nota", a.nota,
                    "--cartella", str(cartella), "--storico", a.storico], cwd=lab.CARTELLA, check=True)
    return 0 if esito == "esportata" else 1


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--caso", required=True)
    p.add_argument("--serie", required=True)
    p.add_argument("--run", type=int, required=True)
    p.add_argument("--storico", required=True, help="file dello storico, diverso da quello della tesi")
    p.add_argument("--nota", default="")
    p.add_argument("--max-turni", type=int, default=8)
    return asyncio.run(esegui(p.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
