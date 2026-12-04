"""FastAPI application for RentCheck (in-memory agreement processing, Q&A, and fixed notices)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.analysis.clauses import split_clauses
from app.analysis.explain import answer_question, explain_clauses_batch
from app.analysis.label import label_clause
from app.analysis.llm import LLMCallable
from app.analysis.verify import DISCLAIMER_EN, DISCLAIMER_TA
from app.api.notices import draft_notice_from_template
from app.api.schemas import (
    AnalyzeResponse,
    AnalyzeTextRequest,
    AskRequest,
    AskResponse,
    ClauseResult,
    DraftNoticeRequest,
    DraftNoticeResponse,
    ExtractTextResponse,
    HealthResponse,
    LanguageOption,
)
from app.ingest.build_index import PROJECT_ROOT
from app.ingest.extract import extract_text_from_bytes
from app.privacy.redact import redact_pii


MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB in-memory limit


def create_app(
    *,
    retriever_fn: Callable[[str], list[dict[str, Any]]] | None = None,
    llm_fn: LLMCallable | None = None,
    verify_llm_fn: LLMCallable | None = None,
    use_llm_clause_fallback: bool | None = None,
) -> FastAPI:
    """Create a FastAPI app with optional injectable callables for deterministic testing."""
    load_dotenv()

    app = FastAPI(
        title="RentCheck API",
        version="0.1.0",
        description="Bilingual Tamil Nadu residential tenancy information assistant (not legal advice).",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Store optional test overrides on app.state (none in production)
    app.state.retriever_fn = retriever_fn
    app.state.llm_fn = llm_fn
    app.state.verify_llm_fn = verify_llm_fn
    app.state.use_llm_clause_fallback = use_llm_clause_fallback

    def _llm_fallback_enabled() -> bool:
        if app.state.use_llm_clause_fallback is not None:
            return bool(app.state.use_llm_clause_fallback)
        if app.state.llm_fn is not None:
            return True
        return bool(os.getenv("LLM_API_KEY", "").strip())

    def _run_analysis(raw_text: str, language: LanguageOption) -> AnalyzeResponse:
        redaction = redact_pii(raw_text)
        use_fb = _llm_fallback_enabled()
        raw_clauses = split_clauses(
            redaction.redacted_text,
            llm_fn=app.state.llm_fn,
            use_llm_fallback=use_fb,
        )
        if not raw_clauses:
            raise HTTPException(
                status_code=422,
                detail="Could not extract any clauses from the provided agreement text.",
            )

        labeled = [
            (
                ctext,
                label_clause(ctext, llm_fn=app.state.llm_fn, use_llm_fallback=use_fb),
            )
            for ctext in raw_clauses
        ]

        explained = explain_clauses_batch(
            labeled,
            language=language,
            retriever_fn=app.state.retriever_fn,
            llm_fn=app.state.llm_fn,
            verify_llm_fn=app.state.verify_llm_fn,
        )

        clause_models = [ClauseResult(**item) for item in explained]
        return AnalyzeResponse(
            language=language,
            clause_count=len(clause_models),
            redaction_counts=redaction.counts,
            clauses=clause_models,
            disclaimer=DISCLAIMER_EN,
            disclaimer_ta=DISCLAIMER_TA,
        )

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        bm25_path = PROJECT_ROOT / os.getenv("BM25_PATH", "indexes/bm25.pkl")
        chroma_dir = PROJECT_ROOT / os.getenv("CHROMA_DIR", "indexes/chroma")
        return HealthResponse(
            status="ok",
            version="0.1.0",
            index_ready=bm25_path.exists() and chroma_dir.exists(),
            disclaimer=DISCLAIMER_EN,
        )

    @app.post("/extract-text", response_model=ExtractTextResponse)
    async def extract_text_endpoint(file: UploadFile = File(...)) -> ExtractTextResponse:
        data = await file.read()
        if not data:
            raise HTTPException(status_code=422, detail="Uploaded file is empty.")
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Uploaded file exceeds 10 MB limit.")
        try:
            raw_text = extract_text_from_bytes(data, filename=file.filename or "agreement.pdf")
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        finally:
            await file.close()
            del data

        redaction = redact_pii(raw_text)
        return ExtractTextResponse(
            redacted_text=redaction.redacted_text,
            redaction_counts=redaction.counts,
            disclaimer=DISCLAIMER_EN,
            disclaimer_ta=DISCLAIMER_TA,
        )

    @app.post("/analyze", response_model=AnalyzeResponse)
    async def analyze_upload(
        file: UploadFile | None = File(default=None),
        text: str | None = Form(default=None),
        language: LanguageOption = Form(default="en"),
    ) -> AnalyzeResponse:
        if file is not None:
            data = await file.read()
            try:
                if not data:
                    raise HTTPException(status_code=422, detail="Uploaded file is empty.")
                if len(data) > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413, detail="Uploaded file exceeds 10 MB limit."
                    )
                raw_text = extract_text_from_bytes(
                    data, filename=file.filename or "agreement.pdf"
                )
            except HTTPException:
                raise
            except (ValueError, RuntimeError) as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            finally:
                await file.close()
                del data
        elif text and text.strip():
            raw_text = text
        else:
            raise HTTPException(
                status_code=422,
                detail="Provide either a 'file' upload or reviewed 'text' to analyze.",
            )
        return _run_analysis(raw_text, language)

    @app.post("/analyze-text", response_model=AnalyzeResponse)
    def analyze_json_text(req: AnalyzeTextRequest) -> AnalyzeResponse:
        return _run_analysis(req.text, req.language)

    @app.post("/ask", response_model=AskResponse)
    def ask_endpoint(req: AskRequest) -> AskResponse:
        redaction = redact_pii(req.question)
        res = answer_question(
            redaction.redacted_text,
            language=req.language,
            retriever_fn=app.state.retriever_fn,
            llm_fn=app.state.llm_fn,
            verify_llm_fn=app.state.verify_llm_fn,
        )
        return AskResponse(**res)

    @app.post("/draft-notice", response_model=DraftNoticeResponse)
    def draft_notice_endpoint(req: DraftNoticeRequest) -> DraftNoticeResponse:
        res = draft_notice_from_template(
            req.template_type,
            req.facts,
            language=req.language,
            polish=req.polish,
            llm_fn=app.state.llm_fn,
        )
        return DraftNoticeResponse(**res)

    dist_dir = PROJECT_ROOT / "frontend" / "dist"
    if dist_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(dist_dir), html=True), name="frontend")

    return app


app = create_app()
