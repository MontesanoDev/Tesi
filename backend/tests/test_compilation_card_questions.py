"""v7: what the cards ask and what one answer writes (ADR-30). Invented form and sources; the
model is simulated and never called again after the analysis."""

import json
import re
from datetime import date
from io import BytesIO

import pytest
from docx import Document
from test_compilation_cards import BASE, api, card, every, exported, provider, send, users
from test_compilation_catalog import native_checkbox
from test_compilation_global_sessions import resolve
from test_compilation_sessions import source
from test_docx_formtext import form_text

from app import compilation_card_options as options_of
from app import compilation_card_text as wording
from app import compilation_cards as cards
from app import compilation_global_dialogue as dialogue
from app import compilation_global_sessions as adapter
from app.db import connection

__all__ = ["api", "provider"]

COMMITMENT = "elegge domicilio presso la casella PEC"
SOURCE = """# Cooperativa Alba

Denominazione: Cooperativa Alba
PEC: alba@pec.demo

### Ada Neri - presidente del consiglio di amministrazione

- Nome e cognome: Ada Neri.
- Luogo di nascita: Bari.
- Data di nascita: 01/01/1980.
- Codice fiscale: NRADAA80A41A662K.

### Ugo Bianchi - amministratore unico cessato il 01/02/2020

- Nome e cognome: Ugo Bianchi.
- Codice fiscale: BNCGUO70A01A662X.

### Eva Rosa - direttore tecnico

- Nome e cognome: Eva Rosa.
- Codice fiscale: RSOVEA75A41A662J.
"""
SERVICES = (("Progettazione, per le seguenti opere:", 0), ("Strade;", 1), ("Ponti;", 1),
            ("Direzione lavori, per le seguenti opere:", 0), ("Strade;", 1), ("Ponti;", 1),
            ("Perizie", 0), ("certificazione energetica", 0))


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def with_cards(monkeypatch):
    monkeypatch.delenv("MAPI_COMPILATION_PROFILE", raising=False)
    monkeypatch.setenv(cards.ENVIRONMENT, "1")


def boxed(doc, text):
    p = doc.add_paragraph()
    native_checkbox(p)
    label, slot, _ = text.partition("____________")
    p.add_run(" " + label)
    if slot:  # Beside a native box the parser writes only in the text fields of Word.
        form_text(p)


def form(option="Della cooperativa ____________"):
    doc = Document()
    doc.add_paragraph("Il sottoscritto ____________ nato a ____________ il ____________ "
                      "con recapito in ____________ interno ____________")
    doc.add_paragraph("In nome e per conto:")
    for line in ("Proprio", option, "Altro ____________"):
        boxed(doc, line)
    doc.add_paragraph("CHIEDE")
    doc.add_paragraph("di essere inserito nell'elenco per le seguenti categorie di servizi:")
    for text, level in SERVICES:
        boxed(doc, "     " * level + text)
    doc.add_paragraph("DICHIARA")
    boxed(doc, "di non trovarsi in alcuna situazione di esclusione;")
    doc.add_paragraph(f"e {COMMITMENT} ____________")
    doc.add_paragraph("data ____________")
    stream = BytesIO()
    doc.save(stream)
    return stream.getvalue()


def analysis(inp, *, group=True):
    """One option holds a documented name under a condition that only says «this option»."""
    paragraphs = [p for b in inp["form"]["blocks"] for p in b["paragraphs"]]
    chunk = next(s["chunk_id"] for s in inp["sources"] if "alba@pec.demo" in s["content"])
    heading = next(p for p in paragraphs if p["text"].startswith("In nome"))
    lines = paragraphs[paragraphs.index(heading) + 1:][:3]
    pec = next(p for p in paragraphs if COMMITMENT in p["text"])
    box = [re.search(r"\[\[(.+?)\]\]", p["text_with_choices"])[1] for p in lines]
    slot = {p["id"]: re.search(r"\[\[(.+?)\]\]", p["text_with_fields"])[1]
            for p in [lines[1], pec]}
    labels = [re.sub(r"[☐_]", "", p["text"]).strip() for p in lines]

    def fact(prop, value, quote):
        return {"subject": "Cooperativa Alba", "entity": "company", "aspect": "identity",
                "property": prop, "value": value,
                "evidence": [{"chunk_id": chunk, "quote": quote}]}

    def quoted(p, cid):
        return next(x for x in re.split(r"(?<=\]\])", p["text_with_fields"])
                    if f"[[{cid}]]" in x).strip(" ☐")

    def option(i):
        return {"label": labels[i], "form": {"paragraph_id": lines[i]["id"], "quote": lines[i][
            "text_with_choices"].split("_")[0].strip()}}

    name, mail = slot[lines[1]["id"]], slot[pec["id"]]
    return {"version": 12, "uncertain_paragraph_ids": [], "bindings": {}, "clarifications": {},
            "coverage": [], "facts": {
                "f_name": fact("denominazione", "Cooperativa Alba",
                               "Denominazione: Cooperativa Alba"),
                "f_pec": fact("pec", "alba@pec.demo", "PEC: alba@pec.demo")},
            "choice_groups": {"g": {
                "label": "Forma di partecipazione", "subject": "Richiedente",
                "property": "forma", "form": {"paragraph_id": heading["id"],
                                              "quote": heading["text"]},
                "selection": "single", "min_selected": 1, "conditions": [],
                "options": {cid: option(i) for i, cid in enumerate(box)}}} if group else {},
            "conditions": {"c": {
                "form": {"paragraph_id": lines[1]["id"], "quote": labels[1]},
                "aspect": "participation", "operator": "semantic", "fact_ids": [],
                "reason": "Vale solo per questa forma",
                "scope": [{"kind": "candidate", "id": name}, {"kind": "candidate",
                                                              "id": box[1]}]}},
            "fields": {
                name: {"label": "Denominazione", "kind": "data", "disposition": "conditional",
                       "conditions": ["c"], "fact_id": "f_name", "property": "denominazione",
                       "reason": "Da confermare", "form": {
                           "paragraph_id": lines[1]["id"], "quote": quoted(lines[1], name)}},
                mail: {"label": "PEC", "kind": "data", "disposition": "value", "conditions": [],
                       "fact_id": "f_pec", "property": "pec", "reason": "Documentata",
                       "form": {"paragraph_id": pec["id"], "quote": quoted(pec, mail)}}}}


async def opened(api, monkeypatch, *, document=None, **shape):
    uploaded = (await api.post("/api/projects/alpha/forms", files={
        "file": ("modulo.docx", document or form())})).json()
    await source(api, SOURCE, name="alba.md")

    async def model(client, settings, body, timeout, **kwargs):
        return json.dumps(analysis(json.loads(body["messages"][1]["content"]), **shape)), \
            "simulated", {}

    monkeypatch.setattr(adapter, "request_model_content", model)
    return await resolve(api, (await api.post(BASE, json={
        "form_id": uploaded["id"], "engine": "global", "start_in_chat": True})).json())


def of(s, kind=None, topic=None):
    [q] = [q for q in card(s)["domande"] if kind in {None, q["tipo"]}
           and topic in {None, q["argomento"]}]
    return q


def option(q, label):
    return next(o for o in q["opzioni"] if o["etichetta"].startswith(label))


def stored(s):
    with connection() as db:
        row = db.execute("SELECT state_json FROM compilation_sessions WHERE id=?",
                         (s["id"],)).fetchone()
    return json.loads(row["state_json"])["global_compilation"]


async def person(api, s, q, answer, status=200):
    response = await api.post(f"{BASE}/{s['id']}/risposte", json={
        "version": s["version"], "risposte": [{"id_domanda": q["id"], **answer}]})
    assert response.status_code == status, response.text
    return response.json()


# --------------------------------------------------------------------------- 1. the clause

def test_every_slot_is_a_blank_and_the_one_in_question_is_marked():
    slots = {c: {"type": "text"} for c in "abc"} | {"x": {"type": "checkbox"}}
    marked = "[[x]] Il sottoscritto [[a]]nato a [[b]]il __[[c]]__ prov. ______ , fine"
    text, about = wording.clause(marked, slots, ["b"])
    assert text == "Il sottoscritto ____ nato a ____ il ____ prov. ____, fine"
    assert about == [1]
    assert wording.clause(marked, slots, ["c", "a"])[1] == [0, 2]
    assert wording.lines("Socio ________ | CF .....\nSede: ☐ ______") == \
        "Socio ____ | CF ____\nSede: ____"


@pytest.mark.anyio
async def test_labels_of_a_clause_are_never_glued_together(api, provider, monkeypatch):
    s = await opened(api, monkeypatch)
    q = of(s, "persona")
    assert q["clausola"] == ("Il sottoscritto ____ nato a ____ il ____ con recapito in ____ "
                             "interno ____")
    assert q["spazi"] == [0]
    for shown in every(s):
        assert shown["clausola"].count(wording.BLANK) > max(shown["spazi"], default=-1)
        assert "_____" not in shown["clausola"] and "[[" not in shown["clausola"]


# --------------------------------------------------------------------------- 2. plain questions

@pytest.mark.parametrize(("label", "question"), [
    ("P.E.C.", "Che cosa scrivo nello spazio evidenziato?"),
    ("indirizzo pec", "Qual è l'indirizzo PEC?"), ("Partita IVA n.", "Qual è la partita IVA?"),
    ("nato a", "Dove è nata questa persona?"), ("CAP", "Qual è il CAP?"),
    ("dicitura mai vista", "Che cosa scrivo nello spazio evidenziato?")])
def test_a_value_is_asked_by_what_it_is(label, question):
    assert wording.value_question(label) == question


@pytest.mark.anyio
async def test_questions_are_plain_sentences_and_never_the_label_of_the_form(
    api, provider, monkeypatch,
):
    s = await opened(api, monkeypatch)
    asked = {q["tipo"]: q["etichetta"] for q in card(s)["domande"]}
    assert asked == {"persona": "Chi firma la domanda?", "data": "Con quale data firmi?",
                     "scelta_singola": "In quale forma partecipate?",
                     "si_no": wording.DECLARATION}


# --------------------------------------------------------------------------- 3. the signer

@pytest.mark.anyio
async def test_the_signer_is_chosen_among_the_persons_of_the_sources(api, provider, monkeypatch):
    s = await opened(api, monkeypatch)
    q = of(s, "persona")
    assert q["proposto"] is None  # Nobody is suggested, not even who may sign.
    assert [(o["etichetta"], o.get("dettaglio")) for o in q["opzioni"]] == [
        ("Ada Neri", "presidente del consiglio di amministrazione"),
        ("Eva Rosa", "direttore tecnico"), ("Altra persona", None)]  # Ugo Bianchi has ceased.
    ada = option(q, "Ada")
    assert ada["fonte"]["nome"] == "alba.md" and "Ada Neri" in ada["fonte"]["citazione"]
    names = {c["etichetta"]: c["id"] for c in q["campi"]}
    assert list(names) == ["Luogo di nascita", "Data di nascita", "Con recapito in", "Interno"]
    assert {c: v["valore"] for c, v in ada["valori"].items()} == {
        names["Luogo di nascita"]: "Bari", names["Data di nascita"]: "01/01/1980"}
    assert not option(q, "Eva")["valori"]

    s = await person(api, s, q, {"id_opzione": ada["id"], "campi": {
        names["Luogo di nascita"]: "Bari", names["Data di nascita"]: "02/01/1980",
        names["Con recapito in"]: "Lecce", names["Interno"]: ""}})
    out = exported(s)
    assert out[q["campi"][0]["id"]] == "Bari"
    given = {c: v for c, v in users(s).items() if type(v) is str}
    assert set(given.values()) == {"Ada Neri", "02/01/1980", "Lecce"}  # «Bari» keeps its source.
    assert set(given) <= set(out)
    answer = stored(s)["dialogue"]["answers"]["field:" + names["Con recapito in"]]
    assert answer["provenance"] == "USER" and answer["insieme_a"] == q["id"]
    [listed] = card(s)["risposte"]
    assert listed["risposta"] == "Ada Neri" and listed["scelta"]["id_opzione"] == ada["id"]


@pytest.mark.anyio
async def test_another_person_takes_the_data_of_the_first_away(api, provider, monkeypatch):
    s = await opened(api, monkeypatch)
    q = of(s, "persona")
    place, born, home, _ = [c["id"] for c in q["campi"]]
    s = await person(api, s, q, {"id_opzione": option(q, "Ada")["id"], "campi": {
        place: "", home: "Lecce"}})
    assert place not in exported(s) and exported(s)[born] == "01/01/1980"
    s = await person(api, s, q, {"valore": "Lia Verdi", "campi": {place: "Roma"}})
    out = exported(s)
    assert out[place] == "Roma" and born not in out and home not in out
    assert users(s)[q["id"].removeprefix("field:")] == "Lia Verdi"


@pytest.mark.anyio
@pytest.mark.parametrize(("answer", "error"), [
    ({"id_opzione": "altra_persona"}, "Scrivi nome e cognome"),
    ({"id_opzione": "persona_inventata"}, "non più presente"),
    ({"valore": "non so, forse Ada"}, "soltanto nome e cognome"),
    ({"valore": "Ada Neri", "campi": {"p99.s0": "x"}}, "non previsto")])
async def test_a_wrong_signer_is_refused_and_nothing_is_stored(
    api, provider, monkeypatch, answer, error,
):
    s = await opened(api, monkeypatch)
    refused = await person(api, s, of(s, "persona"), answer, status=422)
    assert error in refused["detail"]["risposte"][0]["errore"]
    assert not stored(s)["dialogue"].get("user_values")


@pytest.mark.anyio
async def test_a_wrong_date_in_the_box_is_told_beside_its_question(api, provider, monkeypatch):
    s = await opened(api, monkeypatch)
    q = of(s, "persona")
    refused = await person(api, s, q, {"valore": "Ada Neri", "campi": {
        q["campi"][1]["id"]: "ieri"}}, status=422)
    [item] = refused["detail"]["risposte"]
    assert item["id_domanda"] == q["id"] and item["errore"].startswith("Data di nascita: ")


# --------------------------------------------------------------------------- 4. the alternatives

@pytest.mark.anyio
async def test_alternatives_are_one_question_and_the_option_writes_its_datum(
    api, provider, monkeypatch,
):
    s = await opened(api, monkeypatch)
    q = of(s, "scelta_singola")
    assert [o["etichetta"] for o in q["opzioni"]] == ["Proprio", "Della cooperativa", "Altro"]
    chosen = option(q, "Della cooperativa")
    assert [d["valore"] for d in chosen["dati"]] == ["Cooperativa Alba"]
    assert q["proposto"] is None and not q["dichiarazione"]
    assert not any(x["id"].startswith("condition:") for x in every(s))  # Never a second question.
    s = await send(api, s, (q, chosen["id"]))
    out = exported(s)
    assert out[chosen["id"]] is True and out[chosen["dati"][0]["id"]] == "Cooperativa Alba"
    assert not any("cooperativa" in x["clausola"].lower() for x in every(s))
    # Another option takes the datum away and still ticks its own box.
    own = option(q, "Proprio")
    s = await send(api, s, (q, own["id"]))
    out = exported(s)
    assert out[own["id"]] is True and chosen["id"] not in out
    assert "Cooperativa Alba" not in out.values()
    s = await send(api, s, (q, chosen["id"]))
    assert exported(s)[chosen["dati"][0]["id"]] == "Cooperativa Alba"
    s = await send(api, s, (q, cards.EMPTY))
    assert "Cooperativa Alba" not in exported(s).values()
    assert not any("cooperativa" in x["clausola"].lower() for x in every(s))
    response = await api.post(f"{BASE}/{s['id']}/bozza", json={"version": s["version"]})
    assert response.status_code == 200


@pytest.mark.anyio
async def test_an_option_that_states_something_keeps_its_own_authorization(
    api, provider, monkeypatch,
):
    clause = "Dichiara di rappresentare la cooperativa ____________"
    s = await opened(api, monkeypatch, document=form(clause))
    q = of(s, "scelta_singola")
    chosen = option(q, "Dichiara")
    s = await send(api, s, (q, chosen["id"]))
    assert "Cooperativa Alba" not in exported(s).values()
    [asked] = [x for x in every(s) if "rappresentare" in x["clausola"]]
    assert asked["etichetta"] == wording.DECLARATION and asked["dichiarazione"]
    s = await send(api, s, (asked, "si"))
    assert "Cooperativa Alba" in exported(s).values()


# --------------------------------------------------------------------------- 5. declarations

@pytest.mark.anyio
async def test_only_a_declaration_is_authorized_and_its_clause_is_whole(
    api, provider, monkeypatch,
):
    s = await opened(api, monkeypatch)
    asked = [q for q in every(s) if q["etichetta"] == wording.DECLARATION]
    assert all(q["dichiarazione"] for q in asked) and len(asked) == 1
    assert asked[0]["clausola"] == f"e {COMMITMENT} alba@pec.demo"


@pytest.mark.anyio
async def test_a_datum_beside_a_lone_box_is_not_called_a_declaration(api, provider, monkeypatch):
    s = await opened(api, monkeypatch, group=False)
    [asked] = [q for q in every(s) if "cooperativa" in q["clausola"].lower()]
    assert asked["etichetta"] == "Questa voce del modulo vale per voi?"
    assert not asked["dichiarazione"]


@pytest.mark.anyio
async def test_neither_yes_nor_no_is_ever_preselected(api, provider, monkeypatch):
    """Whatever is asked, at the start and after every answer: no question says yes or no by
    itself, none is stored without an answer and leaving the card alone writes nothing."""
    s = await opened(api, monkeypatch)
    for answers in ((), ("scelta_singola",), ("persona",)):
        for kind in answers:
            q = of(s, kind)
            s = await send(api, s, (q, q["opzioni"][0]["id"]))
        closed = [q for q in [*every(s), *card(s)["facoltative"]]
                  if q["tipo"] in {"si_no", "scelta_singola", "scelta_multipla", "persona"}]
        assert any(q["tipo"] == "si_no" for q in closed)
        for q in closed:
            assert q["proposto"] is None
            assert not any({"selezionata", "scelta", "predefinita"} & set(o)
                           for o in q["opzioni"])
            assert q["id"] not in stored(s)["dialogue"]["answers"]
        assert "alba@pec.demo" not in exported(s).values()
        assert [o["etichetta"] for o in next(
            q for q in closed if q["tipo"] == "si_no")["opzioni"]] == ["Sì", "No"]


# --------------------------------------------------------------------------- 6. the date

@pytest.mark.anyio
async def test_today_is_a_proposal_written_only_once_confirmed(api, provider, monkeypatch):
    s = await opened(api, monkeypatch)
    today = date.today().strftime("%d/%m/%Y")
    q = of(s, "data")
    assert q["proposto"] == {"valore": today, "fonte": None, "etichetta": "Proposta: oggi"}
    assert today not in exported(s).values() and not users(s)
    s = await send(api, s, (of(s, "scelta_singola"), cards.EMPTY))
    assert today not in exported(s).values()
    s = await send(api, s, (q, ("", today)))
    assert today in exported(s).values()


# --------------------------------------------------------------------------- 7. counters and offer

@pytest.mark.anyio
async def test_categories_nobody_asked_are_offered_and_not_called_empty(
    api, provider, monkeypatch,
):
    s = await opened(api, monkeypatch)
    before = card(s)["avanzamento"]
    # 1 declaration box and 8 services: nobody asked them, so nobody left them empty.
    assert before["lasciati_vuoti"] == 0 and before["non_chiesti"] == 9
    offered = card(s)["facoltative"]
    assert [[(o["etichetta"], o.get("livello", 0)) for o in q["opzioni"]] for q in offered] == [
        [("Progettazione, per le seguenti opere", 0), ("Strade", 1), ("Ponti", 1)],
        [("Direzione lavori, per le seguenti opere", 0), ("Strade", 1), ("Ponti", 1)],
        [("Perizie", 0), ("certificazione energetica", 0)]]
    assert all(q["tipo"] == "scelta_multipla" for q in offered)
    assert not {q["id"] for q in offered} & {q["id"] for q in every(s)}
    ticked = [offered[1]["opzioni"][0]["id"], offered[1]["opzioni"][2]["id"]]
    s = await send(api, s, (offered[1], ticked), (offered[2], cards.EMPTY))
    assert {c for c, v in exported(s).items() if v is True} == set(ticked)
    after = card(s)["avanzamento"]
    assert after["compilati"] == before["compilati"] + 2
    assert after["lasciati_vuoti"] == 3 and after["non_chiesti"] == 4
    assert [q["id"] for q in card(s)["facoltative"]] == [offered[0]["id"]]
    s = await send(api, s, (offered[1], [offered[1]["opzioni"][1]["id"]]))  # Changed later.
    assert {c for c, v in exported(s).items() if v is True} == {offered[1]["opzioni"][1]["id"]}


@pytest.mark.anyio
async def test_every_slot_is_counted_once_in_its_own_voice(api, provider, monkeypatch):
    s = await opened(api, monkeypatch)

    def counts(s):
        found = card(s)["avanzamento"]
        assert sum(v for k, v in found.items() if k != "totale") == found["totale"]
        return found

    first = counts(s)
    # The signer and four slots, the group of alternatives, the PEC to authorize, the date.
    assert first["da_decidere"] == 8 and first["senza_dato"] == 0
    q = of(s, "persona")
    s = await person(api, s, q, {"id_opzione": option(q, "Ada")["id"]})
    now = counts(s)
    assert now["compilati"] == 3 and now["senza_dato"] == 2 and now["da_decidere"] == 3
    s = await send(api, s, (of(s, "si_no"), "no"), (of(s, "data"), cards.EMPTY))
    now = counts(s)
    assert now["lasciati_vuoti"] == 2 and now["da_decidere"] == 1


def test_a_line_that_states_something_is_never_offered_as_a_category():
    assert options_of._commits("dichiara di svolgere servizi di progettazione")
    assert not options_of._commits("attestazione di prestazione energetica")
    assert options_of._CLAUSE.search("☐ di essere iscritto alla categoria OG1")


@pytest.mark.anyio
async def test_without_the_flag_nothing_of_this_reaches_the_session(api, provider, monkeypatch):
    monkeypatch.setenv(cards.ENVIRONMENT, "0")
    s = await opened(api, monkeypatch)
    data = stored(s)
    assert not any(k.startswith("facoltativo_") for k in data["audit"]["choice_groups"])
    assert options_of.complete(data, data["audit"]) is data["audit"]
    assert cards.form_fields(data, data["audit"], None, "alpha", []) is data["audit"]
    assert options_of.asked_by_choice(data, "g") == set()
    pool = {q["key"] for q in dialogue.question_pool(data)}
    assert "choice:g" not in pool and "condition:c" in pool  # As in v6.
