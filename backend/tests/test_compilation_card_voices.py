"""v7: a voice with one box outside any recognized group (ADR-30). Invented form and sources;
the model is simulated and never called again after the analysis."""

import json
import re
from io import BytesIO

import pytest
from docx import Document
from test_clarification_loop import route
from test_compilation_card_questions import boxed, stored
from test_compilation_cards import BASE, api, every, exported, provider, send, users
from test_compilation_global_sessions import resolve
from test_compilation_sessions import source

from app import compilation_card_text as wording
from app import compilation_cards as cards
from app import compilation_global_sessions as adapter

__all__ = ["api", "provider"]

SOURCE = "Denominazione: Cooperativa Alba\nMarchio: Alba Servizi"
FACTS = {"denominazione": ("Cooperativa Alba", "Denominazione: Cooperativa Alba"),
         "marchio": ("Alba Servizi", "Marchio: Alba Servizi")}
LINES = ("Della persona che firma", "Della cooperativa ____________",
         "Del marchio registrato ____________")
VOICE = "Questa voce del modulo vale per voi?"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def with_cards(monkeypatch):
    monkeypatch.delenv("MAPI_COMPILATION_PROFILE", raising=False)
    monkeypatch.setenv(cards.ENVIRONMENT, "1")


def form(lines=LINES, above="In nome e per conto:", between=None):
    doc = Document()
    doc.add_paragraph(above)
    for i, line in enumerate(lines):
        if i == 2 and between:
            doc.add_paragraph(between)
        boxed(doc, line)
    doc.add_paragraph("data ____________")
    stream = BytesIO()
    doc.save(stream)
    return stream.getvalue()


def analysis(inp):
    """No group: each datum is documented, under a condition stated by its own line."""
    lines = [p for b in inp["form"]["blocks"] for p in b["paragraphs"]
             if "[[" in (p.get("text_with_choices") or "")]
    chunk = inp["sources"][0]["chunk_id"]
    result = {"version": 12, "uncertain_paragraph_ids": [], "bindings": {}, "clarifications": {},
              "coverage": [], "facts": {}, "choice_groups": {}, "conditions": {}, "fields": {}}
    for line, (prop, (value, quote)) in zip(lines[1:], FACTS.items(), strict=True):
        slot = re.search(r"\[\[(.+?)\]\]", line["text_with_fields"])[1]
        label = re.sub(r"[☐_]", "", line["text"]).strip()
        result["facts"]["f_" + prop] = {
            "subject": "Cooperativa Alba", "entity": "company", "aspect": "identity",
            "property": prop, "value": value, "evidence": [{"chunk_id": chunk, "quote": quote}]}
        result["conditions"]["c_" + prop] = {
            "form": {"paragraph_id": line["id"], "quote": label}, "aspect": "participation",
            "operator": "semantic", "fact_ids": [], "reason": "Vale solo per questa voce",
            "scope": [{"kind": "candidate", "id": slot}]}
        result["fields"][slot] = {
            "label": prop, "kind": "data", "disposition": "conditional",
            "conditions": ["c_" + prop], "fact_id": "f_" + prop, "property": prop,
            "reason": "Da confermare", "form": {
                "paragraph_id": line["id"], "quote": line["text_with_fields"].strip(" ☐")}}
    return result


async def opened(api, monkeypatch, document=None):
    uploaded = (await api.post("/api/projects/alpha/forms", files={
        "file": ("modulo.docx", document or form())})).json()
    await source(api, SOURCE, name="alba.md")

    async def model(client, settings, body, timeout, **kwargs):
        return json.dumps(analysis(json.loads(body["messages"][1]["content"]))), "simulated", {}

    monkeypatch.setattr(adapter, "request_model_content", model)
    return await resolve(api, (await api.post(BASE, json={
        "form_id": uploaded["id"], "engine": "global", "start_in_chat": True})).json())


def voice(s, word):
    [q] = [q for q in every(s) if word in q["clausola"]]
    return q


async def answer(api, s, *answers, status=200):
    response = await api.post(f"{BASE}/{s['id']}/risposte", json={
        "version": s["version"], "risposte": list(answers)})
    assert response.status_code == status, response.text
    return response.json()


def yes(q, **more):
    return {"id_domanda": q["id"], "id_opzione": "si", **more}


@pytest.mark.anyio
async def test_the_card_says_what_yes_does_and_yes_does_exactly_that(api, provider, monkeypatch):
    s = await opened(api, monkeypatch)
    q = voice(s, "cooperativa")
    assert (q["tipo"], q["etichetta"], q["proposto"]) == ("si_no", VOICE, None)
    assert q["casella"]["etichetta"] == "Della cooperativa" and not q["dichiarazione"]
    [datum] = q["campi"]
    assert datum["valore"] == "Cooperativa Alba" and datum["fonte"]["nome"] == "alba.md"
    assert not exported(s)  # Nothing before the answer.
    s = await send(api, s, (q, "si"))
    assert exported(s) == {q["casella"]["id"]: True, datum["id"]: "Cooperativa Alba"}
    assert users(s) == {q["casella"]["id"]: True}  # The tick is USER, the datum stays SOURCE.
    receipt = stored(s)["dialogue"]["answers"][q["id"]]
    assert receipt["provenance"] == "USER" and receipt["casella"] == q["casella"]["id"]
    assert not any("cooperativa" in x["clausola"] for x in every(s))  # Asked once.
    response = await api.post(f"{BASE}/{s['id']}/bozza", json={"version": s["version"]})
    assert response.status_code == 200


@pytest.mark.anyio
@pytest.mark.parametrize("option", ["no", cards.EMPTY])
async def test_no_neither_ticks_nor_writes(api, provider, monkeypatch, option):
    s = await opened(api, monkeypatch)
    s = await send(api, s, (voice(s, "cooperativa"), option))
    assert not exported(s) and not users(s)


@pytest.mark.anyio
async def test_a_yes_taken_back_takes_the_tick_and_the_datum_away(api, provider, monkeypatch):
    s = await opened(api, monkeypatch)
    q = voice(s, "cooperativa")
    s = await send(api, s, (q, "si"))
    s = await send(api, s, (q, "no"))
    assert not exported(s) and not users(s)
    s = await send(api, s, (q, "si"))
    assert exported(s)[q["casella"]["id"]] is True


@pytest.mark.anyio
async def test_two_voices_of_one_list_need_a_confirmation(api, provider, monkeypatch):
    s = await opened(api, monkeypatch)
    first, second = voice(s, "cooperativa"), voice(s, "marchio")
    refused = await answer(api, s, yes(first), yes(second), status=422)
    told = {r["id_domanda"]: r["da_confermare"] for r in refused["detail"]["risposte"]}
    assert told == {first["id"]: [second["casella"]], second["id"]: [first["casella"]]}
    assert not users(s) and not stored(s)["dialogue"]["answers"]  # Nothing was chosen for them.
    s = await answer(api, s, yes(first, conferma=[second["casella"]["id"]]),
                     yes(second, conferma=[first["casella"]["id"]]))
    assert users(s) == {first["casella"]["id"]: True, second["casella"]["id"]: True}
    assert set(exported(s).values()) == {True, "Cooperativa Alba", "Alba Servizi"}
    assert stored(s)["dialogue"]["answers"][first["id"]]["confermato_con"] == [
        second["casella"]["id"]]


@pytest.mark.anyio
async def test_a_second_yes_given_later_is_told_as_well(api, provider, monkeypatch):
    s = await opened(api, monkeypatch)
    first = voice(s, "cooperativa")
    s = await send(api, s, (first, "si"))
    assert "Alba Servizi" not in exported(s).values()  # The same company, but another voice.
    second = voice(s, "marchio")
    refused = await answer(api, s, yes(second), status=422)
    [item] = refused["detail"]["risposte"]
    assert item["da_confermare"] == [first["casella"]] and "Della cooperativa" in item["errore"]
    assert users(s) == {first["casella"]["id"]: True}
    # Moving the yes from one voice to the other contradicts nothing.
    s = await answer(api, s, {"id_domanda": first["id"], "id_opzione": "no"}, yes(second))
    assert users(s) == {second["casella"]["id"]: True}


@pytest.mark.anyio
async def test_voices_of_different_lists_do_not_ask_for_a_confirmation(api, provider, monkeypatch):
    s = await opened(api, monkeypatch, form(between="Dati per la pubblicazione nell'elenco."))
    s = await answer(api, s, yes(voice(s, "cooperativa")), yes(voice(s, "marchio")))
    assert len(users(s)) == 2


@pytest.mark.anyio
@pytest.mark.parametrize("shape", [
    {"lines": (LINES[0], "Dichiara di rappresentare la cooperativa ____________", LINES[2])},
    {"above": "Il sottoscritto DICHIARA:"}])
async def test_what_declares_something_is_never_ticked_with_the_datum(
    api, provider, monkeypatch, shape,
):
    s = await opened(api, monkeypatch, form(**shape))
    q = voice(s, "cooperativa")
    assert "casella" not in q
    if "lines" in shape:
        assert q["etichetta"] == wording.DECLARATION and q["dichiarazione"]
    else:
        assert "spuntala tu nella bozza" in q["nota"]  # Said before the answer.
    s = await send(api, s, (q, "si"))
    assert True not in exported(s).values() and not users(s)


@pytest.mark.anyio
async def test_a_yes_written_in_the_chat_never_ticks_the_box(api, provider, monkeypatch):
    s = await opened(api, monkeypatch)
    slot = next(q for q in s["chat"]["question"]["slots"] if "cooperativa" in q["question"])
    s, _, _ = await route(s, monkeypatch, "Sì, confermo.", {"intent": "answer_fields", "replies": [
        {"slot": slot["slot"], "action": "CONDITION_TRUE", "user_quote": "Sì, confermo."}]})
    assert True not in users(s).values() and True not in exported(s).values()


@pytest.mark.anyio
async def test_without_the_flag_no_box_is_ticked(api, provider, monkeypatch):
    monkeypatch.setenv(cards.ENVIRONMENT, "0")
    s = await opened(api, monkeypatch)
    assert not s["global_compilation"].get("schede") and not users(s) and not exported(s)


