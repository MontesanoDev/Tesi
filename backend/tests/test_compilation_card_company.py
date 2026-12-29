"""v7: the data of the company in the clause of whoever signs (ADR-30). Invented form and
sources; the model is simulated and never called again after the analysis."""

import json
from io import BytesIO

import pytest
from docx import Document
from test_compilation_card_questions import analysis as base_analysis
from test_compilation_card_questions import boxed, option, stored
from test_compilation_cards import BASE, api, card, exported, provider, send, users
from test_compilation_global_sessions import resolve
from test_compilation_sessions import source

from app import compilation_card_company as company
from app import compilation_cards as cards
from app import compilation_global_sessions as adapter

__all__ = ["api", "provider"]

SOURCE = """# Cooperativa Alba

Denominazione: Cooperativa Alba
Sede legale: Via dei Tigli 5, 70100 Bari (BA)
PEC: alba@pec.demo
Telefono: 080 1234567

### Ada Neri - presidente del consiglio di amministrazione

- Nome e cognome: Ada Neri.
- Luogo di nascita: Lecce.
- Data di nascita: 01/01/1980.
- Codice fiscale: NRADAA80A41A662K.

### Eva Rosa - direttore tecnico

- Nome e cognome: Eva Rosa.
- Codice fiscale: RSOVEA75A41A662J.
"""
SIGNER = ("Il sottoscritto ____________ nato a ____________ il ____________ codice fiscale "
          "____________ con sede in ____________ via ____________ numero ____________ PEC "
          "____________ telefono ____________ iscritto all'albo al n. ____________")
RESIDENT = ("Il sottoscritto ____________ nato a ____________ il ____________ residente in "
            "____________ via ____________ numero ____________ telefono ____________")
WRITTEN = {"Bari", "dei Tigli", "5", "alba@pec.demo", "080 1234567"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def with_cards(monkeypatch):
    monkeypatch.delenv("MAPI_COMPILATION_PROFILE", raising=False)
    monkeypatch.setenv(cards.ENVIRONMENT, "1")


def form(signer=SIGNER):
    doc = Document()
    doc.add_paragraph(signer)
    doc.add_paragraph("In nome e per conto:")
    for line in ("Proprio", "Della cooperativa ____________", "Altro ____________"):
        boxed(doc, line)
    doc.add_paragraph("e elegge domicilio presso la casella PEC ____________")
    stream = BytesIO()
    doc.save(stream)
    return stream.getvalue()


async def opened(api, monkeypatch, *, signer=SIGNER, text=SOURCE, more=None, group=True):
    uploaded = (await api.post("/api/projects/alpha/forms", files={
        "file": ("modulo.docx", form(signer))})).json()
    await source(api, text, name="alba.md")
    if more:
        await source(api, more, name="altro.md")

    async def model(client, settings, body, timeout, **kwargs):
        return json.dumps(base_analysis(json.loads(body["messages"][1]["content"]),
                                        group=group)), "simulated", {}

    monkeypatch.setattr(adapter, "request_model_content", model)
    return await resolve(api, (await api.post(BASE, json={
        "form_id": uploaded["id"], "engine": "global", "start_in_chat": True})).json())


def boxes(s):
    return [q for q in card(s)["domande"] if q["tipo"] == "dati"]


async def signed(api, s, participation="Della cooperativa", name="Ada"):
    [who] = [q for q in card(s)["domande"] if q["tipo"] == "persona"]
    [how] = [q for q in card(s)["domande"] if q["tipo"] == "scelta_singola"]
    return await send(api, s, (who, option(who, name)["id"]),
                      (how, option(how, participation)["id"]))


def seen(s, *values):
    return set(values) & set(exported(s).values())


async def confirm(api, s, q, option_id, status=200, **campi):
    response = await api.post(f"{BASE}/{s['id']}/risposte", json={
        "version": s["version"], "risposte": [{"id_domanda": q["id"], "id_opzione": option_id,
                                               **({"campi": campi} if campi else {})}]})
    assert response.status_code == status, response.text
    return response.json()


@pytest.mark.anyio
async def test_the_company_data_are_proposed_in_one_box_and_written_after_the_yes(
    api, provider, monkeypatch,
):
    s = await opened(api, monkeypatch)
    [who] = [q for q in card(s)["domande"] if q["tipo"] == "persona"]
    assert not boxes(s)  # First the USER says who signs, and for whom.
    assert [c["motivo"] for c in who["campi"]].count("societa") == 5
    s = await signed(api, s)
    [q] = boxes(s)
    assert q["etichetta"] == "Uso i dati di Cooperativa Alba per questi campi?"
    assert {c["valore"] for c in q["campi"]} == WRITTEN and q["proposto"] is None
    assert all(c["fonte"]["nome"] == "alba.md" and c["fonte"]["citazione"] for c in q["campi"])
    assert not {c["id"] for c in q["campi"]} & set(exported(s))  # Nothing before the yes.
    s = await confirm(api, s, q, "si")
    out, given = exported(s), users(s)
    assert {out[c["id"]] for c in q["campi"]} == WRITTEN
    assert not {c["id"] for c in q["campi"]} & set(given)  # The values stay SOURCE…
    receipt = stored(s)["dialogue"]["answers"][q["id"]]  # …the confirmation is USER.
    assert receipt["provenance"] == "USER" and receipt["societa"] == "Cooperativa Alba"
    known = {f["candidate_id"]: f for f in stored(s)["audit"]["fields"]}
    for c in q["campi"]:
        assert known[c["id"]]["source_evidence"] and known[c["id"]]["company_data"][
            "receipt"] == q["id"]
    assert not boxes(s)
    draft = await api.post(f"{BASE}/{s['id']}/bozza", json={"version": s["version"]})
    assert draft.status_code == 200
    report = (await api.get("/api/projects/alpha/document-compilations/"
                            f"{draft.json()['last_generation']['id']}/download/report")).json()
    written = {f.get("candidate_id") or f["cell_id"]: f for f in report["fields"]
               if f.get("written_value")}
    assert {written[c["id"]]["provenance"] for c in q["campi"]} == {"SOURCE"}


@pytest.mark.anyio
@pytest.mark.parametrize("answer", ["no", cards.EMPTY])
async def test_without_a_yes_nothing_of_the_company_is_written(api, provider, monkeypatch, answer):
    s = await signed(api, await opened(api, monkeypatch))
    [q] = boxes(s)
    s = await confirm(api, s, q, answer)
    assert not {c["id"] for c in q["campi"]} & set(exported(s)) and not boxes(s)


@pytest.mark.anyio
async def test_a_no_does_not_carry_values(api, provider, monkeypatch):
    s = await signed(api, await opened(api, monkeypatch))
    [q] = boxes(s)
    refused = await confirm(api, s, q, "no", status=422, **{q["campi"][0]["id"]: "Lecce"})
    assert "scegli Sì" in refused["detail"]["risposte"][0]["errore"]


@pytest.mark.anyio
async def test_who_signs_in_their_own_name_is_never_offered_the_company(
    api, provider, monkeypatch,
):
    s = await signed(api, await opened(api, monkeypatch), "Proprio")
    assert not boxes(s) and not seen(s, *WRITTEN - {"alba@pec.demo"})


@pytest.mark.anyio
async def test_changing_to_their_own_name_takes_the_company_data_away(
    api, provider, monkeypatch,
):
    s = await opened(api, monkeypatch)
    [how] = [q for q in card(s)["domande"] if q["tipo"] == "scelta_singola"]
    s = await signed(api, s)
    [q] = boxes(s)
    s = await confirm(api, s, q, "si")
    s = await send(api, s, (how, option(how, "Proprio")["id"]))
    assert not {c["id"] for c in q["campi"]} & set(exported(s)) and not boxes(s)
    assert q["id"] not in stored(s)["dialogue"]["answers"]


@pytest.mark.anyio
async def test_a_corrected_value_is_the_users_and_an_emptied_one_is_not_written(
    api, provider, monkeypatch,
):
    s = await signed(api, await opened(api, monkeypatch))
    [q] = boxes(s)
    ids = {c["etichetta"]: c["id"] for c in q["campi"]}
    s = await confirm(api, s, q, "si", **{ids["Comune"]: "Lecce", ids["Telefono"]: ""})
    out = exported(s)
    assert out[ids["Comune"]] == "Lecce" and users(s)[ids["Comune"]] == "Lecce"
    assert ids["Telefono"] not in out and out[ids["Via"]] == "dei Tigli"
    assert ids["Via"] not in users(s)


@pytest.mark.anyio
async def test_personal_data_are_never_in_the_box(api, provider, monkeypatch):
    s = await signed(api, await opened(api, monkeypatch))
    [q] = boxes(s)
    assert {c["etichetta"] for c in q["campi"]} == {
        "Comune", "Via", "Numero civico", "Indirizzo PEC", "Telefono"}
    s = await signed(api, await opened(api, monkeypatch, signer=RESIDENT))
    assert not boxes(s) and not seen(s, *WRITTEN - {"alba@pec.demo"})


@pytest.mark.parametrize("before", [
    "nato a", "residente in", "con domicilio in", "codice fiscale", "C.F.", "iscritto all'albo",
    "iscritto all'Ordine di", "posizione INPS", "in qualità di"])
def test_words_that_ask_for_a_personal_datum(before):
    assert company._asked(before, "company", None)[0] is None


def test_after_a_residence_street_and_contacts_are_of_the_person():
    _, scope = company._asked("residente in", "company", None)
    assert [company._asked(x, scope, None)[0] for x in ("via", "PEC", "telefono")] == [None] * 3


@pytest.mark.anyio
@pytest.mark.parametrize("shape", [
    # Two seats for one company, a person's number, a value of another company.
    {"text": SOURCE.replace("PEC:", "Sede legale: Via dei Pini 9, 70100 Bari (BA)\nPEC:")},
    {"text": SOURCE.replace("Sede legale:", "Sede legale precedente:")},
    {"text": SOURCE.replace("Sede legale:", "Sede legale di Impresa Beta S.r.l.:")}])
async def test_a_seat_that_is_not_certain_is_not_proposed(api, provider, monkeypatch, shape):
    s = await signed(api, await opened(api, monkeypatch, **shape))
    assert not {c["valore"] for q in boxes(s) for c in q["campi"]} & {"Bari", "dei Tigli", "5"}


@pytest.mark.anyio
async def test_without_the_flag_nothing_is_proposed(api, provider, monkeypatch):
    monkeypatch.setenv(cards.ENVIRONMENT, "0")
    s = await opened(api, monkeypatch)
    assert company.STORE not in stored(s)["audit"] and not s["global_compilation"].get("schede")
