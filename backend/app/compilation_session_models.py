"""Contracts for the backend-only, single-original compilation workflow."""

from typing import Annotated, Literal

from pydantic import Field, PrivateAttr, model_validator

from app.document_compilation import StrictModel
from app.requirement_checks import Requirement

BATCH_SIZE = 12
RESOLUTION_TIMEOUT = 180
LEASE_SECONDS = 240
MAX_ANSWERS = 40  # Of one card submission.
MAX_SLOTS = 200  # Destinations of one card submission: a signer's box holds many.
FieldStatus = Literal[
    "PENDING",
    "RESOLVED",
    "MISSING",
    "AMBIGUOUS",
    "CONFLICTING",
    "NOT_APPLICABLE",
    "USER_PROVIDED",
]


class CreateSession(StrictModel):
    form_id: int = Field(gt=0)
    conversation_id: str | None = Field(default=None, max_length=100)
    start_in_chat: bool = False
    engine: Literal["legacy", "global"] = "legacy"


class RevisionRequest(StrictModel):
    version: int = Field(ge=1)


class CardAnswer(StrictModel):
    """One answer of the card: an option (or several), or a value. `lascia_vuoto` is an option
    of every question. `campi`, only with a person or the data of their company: what the USER
    changed or typed. `conferma`: the other boxes of the same list that are true as well."""

    id_domanda: str = Field(min_length=1, max_length=120)
    id_opzione: str | None = Field(default=None, min_length=1, max_length=120)
    id_opzioni: list[str] | None = Field(default=None, min_length=1, max_length=32)
    valore: str | None = Field(default=None, min_length=1, max_length=1500)
    campi: dict[str, Annotated[str, Field(max_length=1500)]] | None = Field(
        default=None, max_length=60)
    conferma: list[Annotated[str, Field(min_length=1, max_length=120)]] | None = Field(
        default=None, max_length=60)

    @model_validator(mode="after")
    def one_answer(self):
        if sum(v is not None for v in (self.id_opzione, self.id_opzioni, self.valore)) != 1:
            raise ValueError("Indica una sola tra id_opzione, id_opzioni e valore")
        return self


class CardAnswersRequest(RevisionRequest):
    risposte: list[CardAnswer] = Field(min_length=1, max_length=MAX_ANSWERS)


class ResolveRequest(RevisionRequest):
    field_ids: list[str] | None = Field(default=None, min_length=1, max_length=BATCH_SIZE)
    automatic: bool = False


class UserFieldInput(StrictModel):
    field_id: str = Field(min_length=1, max_length=80)
    action: Literal["set", "not_applicable", "reset"] = "set"
    value: str | None = Field(default=None, min_length=1, max_length=1500)
    reason: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def check_action(self):
        if (self.action == "set") != (self.value is not None):
            raise ValueError("Solo set richiede un valore")
        if self.action == "not_applicable" and not self.reason:
            raise ValueError("Indica perché il campo non è applicabile")
        return self


class UpdateFields(RevisionRequest):
    fields: list[UserFieldInput] = Field(min_length=1, max_length=BATCH_SIZE)


class FinalizeRequest(RevisionRequest):
    allow_unresolved: bool = False


class GlobalDraftRequest(RevisionRequest):
    candidate_ids: list[str] = Field(default_factory=list, max_length=400)
    user_candidate_ids: list[str] = Field(default_factory=list, max_length=400)
    confirmed_condition_ids: list[str] = Field(default_factory=list, max_length=2048)
    allow_unresolved: bool = False
    allow_empty: bool = False
    user_quote: str = Field(default="", max_length=2000)


class SemanticBinding(StrictModel):
    """Interpretation of a physical slot, independently checked against its FORM."""

    # Empty in model output: the backend binds the immutable physical slot.
    form_anchor: str = Field(default="", max_length=3000)
    subject_anchor: str = Field(min_length=1, max_length=500)
    subject_relation: Literal[
        "organization", "represented_organization", "signatory", "professional",
        "contract_party", "other",
    ]
    context_role: Literal[
        "ORGANIZATION_PROFILE", "PERSON_PROFILE", "CURRENT_PROCEDURE",
        "PAST_SERVICE", "DECLARATION", "OTHER",
    ]
    context_quote: str = Field(default="", max_length=2000)
    section_id: str = Field(default="", max_length=80)
    condition_kind: Literal["subject_type", "participation", "other"] = "other"
    # Only a FORM instruction explicitly requiring mutually exclusive choices.
    exclusive_group_id: str = Field(default="", max_length=80)


class CandidateMeaning(StrictModel):
    candidate_id: str = Field(min_length=1, max_length=80)
    classification: Literal["data", "review", "decorative"]
    requirement: Requirement | None
    form_quote: str = Field(min_length=2, max_length=2000)
    entity: Literal["company", "person", "project", "authority", "other"] = "other"
    kind: Literal["data", "choice", "declaration", "signature"] = "data"
    # Exclusion is automatic only with an explicit, grounded SOURCE exclusion.
    condition: str = Field(default="", max_length=500)
    semantic: SemanticBinding | None = None
    reason: str = Field(min_length=1, max_length=2000)


class CandidateMeanings(StrictModel):
    fields: list[CandidateMeaning] = Field(max_length=BATCH_SIZE)
    _item_errors: dict[str, str] = PrivateAttr(default_factory=dict)
    _semantic_reviews: dict[str, dict] = PrivateAttr(default_factory=dict)


class ValueSupport(StrictModel):
    source_id: int = Field(ge=1)
    quote: str = Field(min_length=2, max_length=800)
    value: str = Field(min_length=2, max_length=300)
    _semantic_review: dict | None = PrivateAttr(default=None)


class ApplicabilitySupport(ValueSupport):
    applies: bool


class CandidateMatch(StrictModel):
    candidate_id: str = Field(min_length=1, max_length=80)
    relationship: Literal["single", "alternatives", "conflict"] = "single"
    supports: list[ValueSupport] = Field(max_length=4)
    exclusion: ValueSupport | None = None
    applicability: list[ApplicabilitySupport] = Field(default_factory=list, max_length=4)
    reason: str = Field(min_length=1, max_length=2000)


class CandidateMatches(StrictModel):
    fields: list[CandidateMatch] = Field(max_length=BATCH_SIZE)
    _item_errors: dict[str, str] = PrivateAttr(default_factory=dict)
