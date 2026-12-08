"""Pydantic request and response schemas for the RentCheck FastAPI service."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


ClauseType = Literal[
    "rent_amount",
    "security_deposit",
    "lock_in",
    "notice_period",
    "eviction",
    "rent_increase",
    "repairs",
    "maintenance",
    "subletting",
    "other",
]
RiskLevel = Literal["green", "yellow", "red", "unknown"]
LanguageOption = Literal["en", "ta", "both"]
NoticeTemplateType = Literal[
    "repair_request",
    "deposit_refund",
    "vacate_notice",
    "rent_receipt_request",
    "essential_service_restoration",
]


class SourceReference(BaseModel):
    id: str
    type: str = "section"
    text: str = ""
    score: float = 0.0
    attached: bool = False
    human_verified: bool = False
    source_url: str = ""


class ClauseResult(BaseModel):
    clause_text: str
    clause_type: ClauseType = "other"
    risk: RiskLevel = "unknown"
    explanation_en: str = ""
    explanation_ta: str = ""
    citations: list[str] = Field(default_factory=list)
    confidence: float = 0.0
    refused: bool = False
    blocked: bool = False
    refusal_reason: str = ""
    sources: list[SourceReference] = Field(default_factory=list)
    disclaimer: str = ""


class AnalyzeTextRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=100_000)
    language: LanguageOption = "en"


class ExtractTextResponse(BaseModel):
    redacted_text: str
    redaction_counts: dict[str, int]
    disclaimer: str
    disclaimer_ta: str


class AnalyzeResponse(BaseModel):
    language: LanguageOption
    clause_count: int
    redaction_counts: dict[str, int]
    clauses: list[ClauseResult]
    disclaimer: str
    disclaimer_ta: str
    mode: str = "full"
    notice: str = ""


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2_000)
    language: LanguageOption = "en"


class AskResponse(BaseModel):
    question: str
    answer_en: str
    answer_ta: str = ""
    citations: list[str] = Field(default_factory=list)
    confidence: float = 0.0
    answered: bool = False
    refused: bool = False
    blocked: bool = False
    refusal_reason: str = ""
    sources: list[SourceReference] = Field(default_factory=list)
    disclaimer: str
    disclaimer_ta: str
    mode: str = "full"
    notice: str = ""


class DraftNoticeRequest(BaseModel):
    template_type: NoticeTemplateType
    facts: dict[str, str] = Field(default_factory=dict)
    language: LanguageOption = "en"
    polish: bool = False


class DraftNoticeResponse(BaseModel):
    template_type: NoticeTemplateType
    subject: str
    subject_ta: str = ""
    draft_en: str
    draft_ta: str = ""
    citations: list[str] = Field(default_factory=list)
    disclaimer: str
    disclaimer_ta: str


class HealthResponse(BaseModel):
    status: str
    version: str
    index_ready: bool
    llm_configured: bool = False
    disclaimer: str
