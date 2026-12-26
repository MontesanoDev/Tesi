"""v7: structured cards. Invented form and sources; the model is simulated and never called again
after the analysis."""

import json
import re
from io import BytesIO

import pytest
from docx import Document
from test_clarification_loop import CLAUSE, LINE, SOURCE, analysis, route
from test_compilation_catalog import native_checkbox
from test_compilation_global_sessions import BASE, api, provider, resolve
from test_compilation_sessions import source
from test_mixed_turn import PERSON, SIGNATORY

from app import compilation_cards as cards
from app import compilation_global_dialogue as dialogue
from app import compilation_global_sessions as adapter
from app import compilation_sessions as sessions
from app.compilation_profile import SECTIONS, new_session_flags
from app.db import connection

__all__ = ["api", "provider"]

TRUTH = " che i fatti, stati e qualità riportati corrispondono a verità:"
TRUTH_BODY = "di non trovarsi in alcuna situazione di esclusione;"
DESIGNATION = (" che in caso di conferimento dell'incarico i professionisti che eseguiranno "
               "la prestazione sono:")


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def with_cards(monkeypatch):
    monkeypatch.delenv("MAPI_COMPILATION_PROFILE", raising=False)
    monkeypatch.setenv(cards.ENVIRONMENT, "1")


def form():
    doc = Document()
    for line in (CLAUSE, "Denominazione ____________", LINE, SIGNATORY):
        doc.add_paragraph(line)
    p = doc.add_paragraph()
    native_checkbox(p, legacy=False)
    p.add_run(TRUTH)
    doc.add_paragraph(TRUTH_BODY)
    p = doc.add_paragraph()
    native_checkbox(p, legacy=False)
    p.add_run(DESIGNATION)
    doc.add_paragraph("________________________")
    doc.add_paragraph("________________________")
    doc.add_paragraph("Luogo e data, ________________________")
    stream = BytesIO()
    doc.save(stream)
    return stream.getvalue()


async def analyzed(api, monkeypatch, analysis=analysis):
    uploaded = (await api.post("/api/projects/alpha/forms",
                               files={"file": ("modulo.docx", form())})).json()
    await source(api, SOURCE + PERSON, name="societa.md")
    calls = {"analysis": 0, "narrator": 0}

    async def model(client, settings, body, timeout, **kwargs):
        calls["analysis"] += 1
        return json.dumps(analysis(json.loads(body["messages"][1]["content"]))), "simulated", {}

    summarize = dialogue.request_model_content

    async def narrator(*args, **kwargs):
        calls["narrator"] += 1
        return await summarize(*args, **kwargs)

    monkeypatch.setattr(adapter, "request_model_content", model)
    monkeypatch.setattr(dialogue, "request_model_content", narrator)
    created = await api.post(BASE, json={"form_id": uploaded["id"], "engine": "global",
                                         "start_in_chat": True})
    s = await resolve(api, created.json())
    calls.update(analysis=0, narrator=0)
    return s, calls


def card(s):
    return s["global_compilation"]["schede"]


def every(s):
    """All the open questions, also the ones after the first five."""
    with connection() as db:
        row = db.execute("SELECT state_json FROM compilation_sessions WHERE id=?",
                         (s["id"],)).fetchone()
    data = json.loads(row["state_json"])["global_compilation"]
    return cards.describe_all(data, cards.open_questions(data))


def find(s, text, kind=None):
    return next(q for q in every(s) if text in f"{q['etichetta']} {q['clausola']}"
                and kind in {None, q["tipo"]})


async def send(api, s, *answers, status=200):
    response = await api.post(f"{BASE}/{s['id']}/risposte", json={
        "version": s["version"], "risposte": [
            {"id_domanda": q["id"] if isinstance(q, dict) else q,
             **({"id_opzioni": a} if isinstance(a, list) else
                {"valore": a[1]} if isinstance(a, tuple) else {"id_opzione": a})}
            for q, a in answers]})
    assert response.status_code == status, response.text
    return response.json()


def users(s):
    return {c: v["value"] for c, v in s["global_compilation"]["dialogue"]["user_values"].items()}


def text(value):
    return ("", value)


def test_the_flag_is_off_unless_the_server_asks_for_it(monkeypatch):
    assert new_session_flags()[cards.FLAG] == 1
    for value in (None, "0", "sì"):
        monkeypatch.delenv(cards.ENVIRONMENT, raising=False)
        if value:
            monkeypatch.setenv(cards.ENVIRONMENT, value)
        flags = new_session_flags()
        assert cards.FLAG not in flags
        assert {k: v for k, v in flags.items() if k.endswith("revision")} == SECTIONS


@pytest.mark.anyio
async def test_without_the_flag_the_session_has_no_cards_and_refuses_their_endpoints(
    api, provider, monkeypatch,
):
    monkeypatch.delenv(cards.ENVIRONMENT)
    s, _ = await analyzed(api, monkeypatch)
    assert "schede" not in s["global_compilation"]
    assert "schede" not in s["global_compilation"]["dialogue"]
    await send(api, s, ("field:p3.s0", text("Ada Neri")), status=409)
    refused = await api.post(f"{BASE}/{s['id']}/bozza", json={"version": s["version"]})
    assert refused.status_code == 409


@pytest.mark.anyio
async def test_open_questions_are_structured_data(api, provider, monkeypatch):
    s, _ = await analyzed(api, monkeypatch)
    shown = card(s)
    assert 1 <= len(shown["domande"]) <= cards.PER_TURN
    assert shown["altre"] == len(every(s)) - len(shown["domande"])
    for q in every(s):
        assert set(q) == {"id", "tipo", "argomento", "etichetta", "clausola", "opzioni", "campi",
                          "proposto", "dichiarazione", "nota", "sblocca", "spazi"}
        assert q["tipo"] in {"si_no", "scelta_singola", "scelta_multipla", "testo", "data",
                             "persona"}
        assert q["argomento"] in cards.TOPICS and q["etichetta"]
        assert not (q["dichiarazione"] and q["proposto"])  # A declaration is never preselected.
        assert all("___" not in c["etichetta"] for c in q["campi"])
    counts = shown["avanzamento"]
    assert sum(v for k, v in counts.items() if k != "totale") == counts["totale"]
    branch = next(q for q in every(s) if q["id"].startswith("condition:"))
    assert branch["clausola"] == CLAUSE and branch["opzioni"] == [
        {"id": "si", "etichetta": "Sì"}, {"id": "no", "etichetta": "No"}]
    name = next(c for c in branch["campi"] if c["etichetta"] == "Denominazione")
    assert name["valore"] == "Aurora S.r.l." and name["fonte"]["nome"] == "societa.md"


@pytest.mark.anyio
async def test_a_declaration_shows_its_whole_clause_and_the_box_is_apart_from_the_names(
    api, provider, monkeypatch,
):
    s, _ = await analyzed(api, monkeypatch)
    truth = find(s, "corrispondono a verità")
    assert truth["dichiarazione"] and TRUTH_BODY in truth["clausola"]
    names = find(s, "eseguiranno", "testo")
    box = find(s, "eseguiranno", "si_no")
    assert box["id"] == names["id"] + cards.BOX and box["dichiarazione"]
    assert not names["dichiarazione"]
    s = await send(api, s, (names, text("Ada Neri e Ugo Bianchi")))
    assert True not in users(s).values()  # Names never tick a declaration.
    assert find(s, "eseguiranno")["id"] == box["id"]  # Still asked, on its own.
    s = await send(api, s, (box, "si"))
    assert list(users(s).values()).count(True) == 1
    assert not any("eseguiranno" in q["clausola"] for q in every(s))


@pytest.mark.anyio
async def test_many_answers_in_one_submission_without_any_model_call(api, provider, monkeypatch):
    s, calls = await analyzed(api, monkeypatch)
    before = s["version"]
    branch = next(q for q in every(s) if q["id"].startswith("condition:"))
    s = await send(api, s, (branch, "si"), (find(s, "sottoscritto", "persona"), text("Ada Neri")),
                   (find(s, "corrispondono"), "no"),
                   (find(s, "Luogo e data"), text("Bari, 15/10/2026")))
    assert calls == {"analysis": 0, "narrator": 0}
    assert s["version"] == before + 1 and s["chat"]["auto_continue"] is False
    d = s["global_compilation"]["dialogue"]
    assert d["phase"] == "READY" and d["message"].count(".") <= 2
    assert {"Ada Neri", "Bari, 15/10/2026"} <= set(users(s).values())
    answer = d["answers"][branch["id"]]
    assert answer["provenance"] == "USER" and answer["origin"] == "scheda"
    assert answer["domanda"]["clausola"] == CLAUSE and answer["risposta"] == {"id_opzione": "si"}
    assert True not in users(s).values()
    # What the answers filled from the sources is said, with its source.
    filled = {c["etichetta"]: c for c in card(s)["nuovi"]}
    assert filled["Denominazione"]["valore"] == "Aurora S.r.l."
    assert filled["Denominazione"]["fonte"]["nome"] == "societa.md"
    # Decided questions never come back; only the ones the answers opened are new.
    asked = {q["id"] for q in every(s)}
    assert not asked & {a["id"] for a in card(s)["risposte"]}
    number = find(s, "Quale iscrizione devo indicare?", "scelta_singola")
    assert {o["etichetta"] for o in number["opzioni"]} == {"BA-654321", "01234560981"}
    assert all(o["fonte"]["nome"] == "societa.md" for o in number["opzioni"])
    s = await send(api, s, (number, number["opzioni"][0]["id"]))
    assert number["opzioni"][0]["etichetta"] in users(s).values()


@pytest.mark.anyio
@pytest.mark.parametrize(("answer", "error"), [
    ("forse", "Opzione non prevista"),
    (["si", "no"], "Scegli una sola opzione"),
    (text("certo"), "Scegli una delle opzioni"),
])
async def test_an_invalid_answer_is_refused_and_nothing_is_stored(
    api, provider, monkeypatch, answer, error,
):
    s, _ = await analyzed(api, monkeypatch)
    branch = next(q for q in every(s) if q["id"].startswith("condition:"))
    place = find(s, "Luogo e data")
    refused = await send(api, s, (place, text("Bari, 15/10/2026")), (branch, answer), status=422)
    [item] = refused["detail"]["risposte"]
    assert item["id_domanda"] == branch["id"] and error in item["errore"]
    now = sessions.get_session("alpha", s["id"])
    assert now["version"] == s["version"] and not users(now)


@pytest.mark.anyio
async def test_unknown_repeated_and_stale_questions_are_refused(api, provider, monkeypatch):
    s, _ = await analyzed(api, monkeypatch)
    place = find(s, "Luogo e data")
    unknown = await send(api, s, ("field:inventato", text("x")), status=422)
    assert "non più aperta" in unknown["detail"]["risposte"][0]["errore"]
    twice = await send(api, s, *[(place, text("Bari, 15/10/2026"))] * 2, status=422)
    assert twice["detail"]["risposte"][0]["errore"] == "Risposta ripetuta"
    name = await send(api, s, (find(s, "sottoscritto", "persona"), text("non so, forse Ada")),
                      status=422)
    assert name["detail"]["risposte"][0]["errore"] == "Scrivi soltanto nome e cognome"
    partial = await send(api, s, (place, text("Bari")), status=422)
    assert "incompleta" in partial["detail"]["risposte"][0]["errore"]
    assert "Roma, " in place["nota"]
    after = await send(api, s, (place, text("Bari, 15/10/2026")))
    await send(api, {**after, "version": s["version"]}, (place, text("Roma, 16/10/2026")),
               status=409)


def test_one_answer_is_one_option_or_one_value():
    from app.compilation_session_models import CardAnswer

    for wrong in ({}, {"id_opzione": "si", "valore": "x"}, {"valore": ""}, {"id_opzioni": []}):
        with pytest.raises(ValueError):
            CardAnswer(id_domanda="q", **wrong)


@pytest.mark.parametrize(("value", "expected"), [
    ("2026-10-15", "15/10/2026"), ("15/10/2026", "15/10/2026"), ("15 ottobre", None),
    ("31/02/2026", None)])
def test_dates_are_validated_by_the_backend(value, expected):
    assert cards._date(value) == expected


@pytest.mark.anyio
async def test_leave_empty_is_valid_and_final_for_every_question(api, provider, monkeypatch):
    s, calls = await analyzed(api, monkeypatch)
    for _ in range(6):
        if not (questions := every(s)):
            break
        s = await send(api, s, *((q, cards.EMPTY) for q in questions))
    assert not every(s) and not users(s) and calls == {"analysis": 0, "narrator": 0}
    assert card(s)["avanzamento"]["da_decidere"] == 0
    assert {a["risposta"] for a in card(s)["risposte"]} == {"Lasciato vuoto"}
    assert "Non ho altre domande" in s["global_compilation"]["dialogue"]["message"]


@pytest.mark.anyio
async def test_an_answer_can_be_changed_and_takes_its_consequences_with_it(
    api, provider, monkeypatch,
):
    s, _ = await analyzed(api, monkeypatch)
    branch = next(q for q in every(s) if q["id"].startswith("condition:"))
    truth, place = find(s, "corrispondono"), find(s, "Luogo e data")
    s = await send(api, s, (branch, "si"), (truth, "si"), (place, text("Bari, 15/10/2026")))
    assert "Aurora S.r.l." in exported(s).values() and True in users(s).values()
    listed = {a["id"]: a for a in card(s)["risposte"]}
    assert listed[truth["id"]]["domanda"]["id"] == truth["id"]
    s = await send(api, s, (truth, cards.EMPTY), (branch, "no"), (place, text("Roma, 16/10/2026")))
    assert True not in users(s).values() and "Roma, 16/10/2026" in users(s).values()
    assert "Aurora S.r.l." not in exported(s).values()
    assert {a["id"]: a["risposta"] for a in card(s)["risposte"]} == {
        truth["id"]: "Lasciato vuoto", branch["id"]: "No", place["id"]: "Roma, 16/10/2026"}
    reasons = [x["reason"] for x in s["global_compilation"]["dialogue"]["superseded"]]
    assert set(reasons) == {"user_correction"} and len(reasons) >= 3
    s = await send(api, s, (branch, "si"))
    assert "Aurora S.r.l." in exported(s).values()


def exported(s):
    ids, _, user_ids = dialogue.export_selection(s)
    fields = {f["candidate_id"]: f["value"] for f in s["global_compilation"]["fields"]}
    return {**{c: fields[c] for c in ids}, **{c: users(s)[c] for c in user_ids}}


@pytest.mark.anyio
async def test_the_draft_is_available_before_and_after_the_answers(api, provider, monkeypatch):
    s, calls = await analyzed(api, monkeypatch)
    response = await api.post(f"{BASE}/{s['id']}/bozza", json={"version": s["version"]})
    assert response.status_code == 200, response.text
    s = response.json()
    assert s["last_generation"] and s["chat"]["question"]["slots"]
    assert card(s)["domande"]  # The card stays: a draft never closes the questions.
    assert s["global_compilation"]["dialogue"]["message"].count(".") <= 2
    s = await send(api, s, (find(s, "Luogo e data"), text("Bari, 15/10/2026")))
    assert s["last_generation"]["changes_since_export"] is True
    s = (await api.post(f"{BASE}/{s['id']}/bozza", json={"version": s["version"]})).json()
    report = (await api.get("/api/projects/alpha/document-compilations/"
                            f"{s['last_generation']['id']}/download/report")).json()
    assert report["ready_for_submission"] is False and report["status"] == "needs_review"
    [place] = [f for f in report["fields"] if f["written_value"] == "Bari, 15/10/2026"]
    assert place["provenance"] == "USER" and not any(report["checkbox_values"].values())
    assert calls == {"analysis": 0, "narrator": 0}


@pytest.mark.anyio
async def test_the_free_chat_still_answers_without_the_narrator(api, provider, monkeypatch):
    s, calls = await analyzed(api, monkeypatch)
    slot = next(q for q in s["chat"]["question"]["slots"] if q["kind"] == "applicability")
    assert len(s["chat"]["question"]["slots"]) <= 4
    message = "Sì, confermo che partecipiamo come società di ingegneria."
    s, _, _ = await route(s, monkeypatch, message, {"intent": "answer_fields", "replies": [
        {"slot": slot["slot"], "action": "CONDITION_TRUE", "user_quote": message}]})
    assert calls == {"analysis": 0, "narrator": 0}
    assert "Aurora S.r.l." in exported(s).values()
    [answer] = card(s)["risposte"]
    assert answer["origine"] == "chat" and answer["risposta"] == "Sì" and answer["domanda"]
    assert slot["key"] not in {q["id"] for q in every(s)}
    s = await send(api, s, (slot["key"], "no"))
    assert "Aurora S.r.l." not in exported(s).values()


@pytest.mark.anyio
async def test_resuming_a_reviewed_session_does_not_call_the_model(api, provider, monkeypatch):
    s, calls = await analyzed(api, monkeypatch)
    for kind in ("pause", "resume"):
        s = adapter.control_session("alpha", s["id"], s["version"], kind)
    if s["chat"]["auto_continue"]:
        s = await resolve(api, s)
    assert calls == {"analysis": 0, "narrator": 0} and card(s)["domande"]


@pytest.mark.anyio
async def test_proposals_the_model_did_not_review_stay_out_of_the_draft(
    api, provider, monkeypatch,
):
    async def broken(*args, **kwargs):
        return "non è json", "simulated", {}

    analyze = analyzed

    async def failing(*args):
        monkeypatch.setattr(dialogue, "request_model_content", broken)
        return await analyze(*args)

    s, _ = await failing(api, monkeypatch)
    d = s["global_compilation"]["dialogue"]
    assert d["narration_recovery"]["mode"] == "degraded" and "riprovare" in d["message"]
    branch = next(q for q in every(s) if q["id"].startswith("condition:"))
    name = next(c["id"] for c in branch["campi"] if c["valore"] == "Aurora S.r.l.")
    with connection() as db:
        row, state = adapter._row_state(db, "alpha", s["id"], s["version"])
        state["global_compilation"]["dialogue"]["narration_recovery"][
            "unreviewed_candidate_ids"] = [name]
        s = sessions.save_state(db, row, state, "test")
    s = await send(api, s, (branch, "si"))
    assert "Aurora S.r.l." not in exported(s).values()


def test_an_authorization_is_never_answered_by_a_value_and_keeps_its_own_question():
    q = {"key": "authorization:x", "kind": "applicability", "field_ids": ["a"],
         "authorization": {"form_evidence": {"paragraph_id": "p"}},
         "question": "Autorizzi espressamente la dichiarazione seguente?\nDi eleggere domicilio."}
    data = {"catalog": {"candidates": {}, "blocks": []}, "audit": {"fields": [
        {"candidate_id": "a", "label": "PEC"}]}, "writable_ids": ["a"], "dialogue": {}}
    shown = cards.describe(data, q)
    assert shown["dichiarazione"] and shown["tipo"] == "si_no"
    assert shown["clausola"] == "Di eleggere domicilio." and shown["proposto"] is None


@pytest.mark.parametrize(("questions", "expected"), [
    ([("a", 1), ("b", 5), ("c", 3)], ["b", "c", "a"]),
    ([("a", 1), ("a:casella", 9), ("b", 5)], ["b", "a", "a:casella"]),
    ([("a:casella", 1), ("b", 5)], ["b", "a:casella"]),
])
def test_what_unlocks_more_comes_first_and_a_box_follows_its_names(questions, expected):
    assert cards._order([{"key": k, "unlocks": n} for k, n in questions]) == expected


@pytest.mark.anyio
async def test_the_chat_question_names_the_documented_values_to_choose_from(
    api, provider, monkeypatch,
):
    from test_identifier_types import SAME_TYPE, session

    state = await session(api, monkeypatch, SAME_TYPE)
    [slot] = [q for q in state["chat"]["question"]["slots"]
              if "Numero iscrizione" in str(q.get("label"))]
    assert "«01234560981» oppure «BA-654321»" in slot["question"]
    [card] = [q for q in state["global_compilation"]["schede"]["domande"]
              if q["id"] == slot["key"]]
    assert [o["etichetta"] for o in card["opzioni"]] == ["01234560981", "BA-654321"]


@pytest.mark.anyio
async def test_a_designation_under_a_condition_of_its_own_clause_reaches_the_draft(
    api, provider, monkeypatch,
):
    """Real run of 22/12/2026: the names and the box were registered, but the condition they
    confirm («in caso di conferimento…») was lost at the derivation and the draft had neither."""
    def conditional(inp):
        result = analysis(inp)
        clause = next(p for b in inp["form"]["blocks"] for p in b["paragraphs"]
                      if DESIGNATION.strip() in p["text"])
        texts = [p for b in inp["form"]["blocks"] for p in b["paragraphs"]]
        lines = [re.search(r"\[\[(.+?)\]\]", p["text_with_fields"])[1]
                 for p in texts[texts.index(clause) + 1:][:2]]
        result["conditions"]["incarico"] = {
            "form": {"paragraph_id": clause["id"], "quote": DESIGNATION.strip()},
            "aspect": "other", "operator": "semantic", "fact_ids": [],
            "reason": "Vale in caso di incarico",
            "scope": [{"kind": "candidate", "id": c} for c in lines]}
        return result

    s, calls = await analyzed(api, monkeypatch, conditional)
    s = await send(api, s, (find(s, "conferimento", "testo"), text("Ada Neri, Ugo Bianchi")),
                   (find(s, "conferimento", "si_no"), "si"))
    names = {c for c, v in users(s).items() if v in {"Ada Neri", "Ugo Bianchi", True}}
    assert len(names) == 3
    assert names <= set(dialogue.export_selection(s)[2])
    # A later answer derives everything again: they stay.
    s = await send(api, s, (find(s, "Luogo e data"), text("Bari, 15/10/2026")))
    assert names <= set(dialogue.export_selection(s)[2])
    assert not calls["analysis"] and not calls["narrator"]
