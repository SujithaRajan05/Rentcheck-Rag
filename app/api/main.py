"""FastAPI application for RentCheck (in-memory agreement processing, Q&A, and fixed notices)."""

from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Callable

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.analysis.clauses import split_clauses
from app.analysis.explain import (
    _default_retrieve,
    _default_retrieve_batch,
    answer_question,
    explain_clauses_batch,
)
from app.analysis.label import label_clause
from app.analysis.llm import LLMCallable
from app.analysis.verify import (
    DISCLAIMER_EN,
    DISCLAIMER_TA,
    build_refusal_message,
    build_refusal_message_ta,
    check_scope,
)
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


MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB default in-memory limit
MAX_UPLOAD_PAGES = 50
MAX_TEXT_CHARS = 100_000
DEFAULT_ALLOWED_ORIGINS = (
    "http://127.0.0.1:8000,http://localhost:8000,http://127.0.0.1:5173,http://localhost:5173"
)
_RATE_LIMITED_PATHS = frozenset(
    {"/extract-text", "/analyze", "/analyze-text", "/ask", "/draft-notice"}
)


def _resolve_allowed_origins() -> list[str]:
    raw = os.getenv("ALLOWED_ORIGINS", DEFAULT_ALLOWED_ORIGINS)
    origins = [item.strip() for item in raw.split(",") if item.strip()]
    return origins or [item.strip() for item in DEFAULT_ALLOWED_ORIGINS.split(",")]


def create_app(
    *,
    retriever_fn: Callable[[str], list[dict[str, Any]]] | None = None,
    llm_fn: LLMCallable | None = None,
    verify_llm_fn: LLMCallable | None = None,
    use_llm_clause_fallback: bool | None = None,
    rate_limit_requests: int | None = None,
    rate_limit_window_seconds: int | None = None,
    max_upload_bytes: int | None = None,
    max_upload_pages: int | None = None,
) -> FastAPI:
    """Create a FastAPI app with optional injectable callables for deterministic testing."""
    load_dotenv()

    upload_byte_limit = (
        int(max_upload_bytes)
        if max_upload_bytes is not None
        else int(os.getenv("MAX_UPLOAD_BYTES", str(MAX_UPLOAD_BYTES)))
    )
    upload_page_limit = (
        int(max_upload_pages)
        if max_upload_pages is not None
        else int(os.getenv("MAX_UPLOAD_PAGES", str(MAX_UPLOAD_PAGES)))
    )
    text_char_limit = int(os.getenv("MAX_TEXT_CHARS", str(MAX_TEXT_CHARS)))
    rl_limit = (
        int(rate_limit_requests)
        if rate_limit_requests is not None
        else int(os.getenv("RATE_LIMIT_REQUESTS", "30"))
    )
    rl_window = (
        int(rate_limit_window_seconds)
        if rate_limit_window_seconds is not None
        else int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
    )

    app = FastAPI(
        title="RentCheck API",
        version="0.1.0",
        description="Bilingual Tamil Nadu residential tenancy information assistant (not legal advice).",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_resolve_allowed_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    rate_buckets: dict[str, deque[float]] = defaultdict(deque)
    rate_lock = threading.Lock()

    @app.middleware("http")
    async def rate_limit_middleware(request: Request, call_next):
        if rl_limit > 0 and rl_window > 0 and request.url.path in _RATE_LIMITED_PATHS:
            client_ip = request.client.host if request.client else "unknown"
            now = time.monotonic()
            cutoff = now - rl_window
            with rate_lock:
                bucket = rate_buckets[client_ip]
                while bucket and bucket[0] <= cutoff:
                    bucket.popleft()
                if len(bucket) >= rl_limit:
                    retry_after = max(1, int(bucket[0] + rl_window - now) + 1)
                    return JSONResponse(
                        status_code=429,
                        content={
                            "detail": f"Rate limit exceeded ({rl_limit} requests per {rl_window}s). Please wait and retry.",
                            "disclaimer": DISCLAIMER_EN,
                            "disclaimer_ta": DISCLAIMER_TA,
                        },
                        headers={"Retry-After": str(retry_after)},
                    )
                bucket.append(now)
        return await call_next(request)

    @app.exception_handler(HTTPException)
    async def http_exception_with_disclaimer(_request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "detail": exc.detail,
                "disclaimer": DISCLAIMER_EN,
                "disclaimer_ta": DISCLAIMER_TA,
            },
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_sanitized(_request: Request, exc: RequestValidationError):
        # Strip raw user "input" values so uploaded/submitted text is never reflected in error payloads.
        safe_errors = [
            {"loc": err.get("loc", []), "msg": err.get("msg", ""), "type": err.get("type", "")}
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "detail": "Invalid request payload.",
                "errors": safe_errors,
                "disclaimer": DISCLAIMER_EN,
                "disclaimer_ta": DISCLAIMER_TA,
            },
        )

    # Store optional test overrides on app.state (none in production)
    app.state.retriever_fn = retriever_fn
    app.state.llm_fn = llm_fn
    app.state.verify_llm_fn = verify_llm_fn
    app.state.use_llm_clause_fallback = use_llm_clause_fallback

    def _llm_configured() -> bool:
        if app.state.llm_fn is not None:
            return True
        return bool(os.getenv("LLM_API_KEY", "").strip())

    def _llm_fallback_enabled() -> bool:
        if app.state.use_llm_clause_fallback is not None:
            return bool(app.state.use_llm_clause_fallback)
        return _llm_configured()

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

        if not _llm_configured():
            notice_msg = (
                "Running in statutory retrieval-only mode because LLM_API_KEY is not configured in .env. "
                "Matched sections of Tamil Nadu Act 42 of 2017 are shown below; add LLM_API_KEY in .env "
                "and restart the server for plain-language AI explanations and green/yellow/red grading."
            )
            in_scope_indices: list[int] = []
            in_scope_texts: list[str] = []
            scope_reasons: dict[int, str] = {}
            for idx, (ctext, _) in enumerate(labeled):
                reason = check_scope(ctext)
                if reason:
                    scope_reasons[idx] = reason
                else:
                    in_scope_indices.append(idx)
                    in_scope_texts.append(ctext)

            retrieved_map: dict[int, list[dict[str, Any]]] = {}
            if in_scope_texts:
                if app.state.retriever_fn is not None:
                    for idx, ctext in zip(in_scope_indices, in_scope_texts):
                        retrieved_map[idx] = app.state.retriever_fn(ctext)
                else:
                    batch_res = _default_retrieve_batch(in_scope_texts)
                    for idx, ret in zip(in_scope_indices, batch_res):
                        retrieved_map[idx] = ret

            clause_models: list[ClauseResult] = []
            for idx, (ctext, ctype) in enumerate(labeled):
                if idx in scope_reasons:
                    reason = scope_reasons[idx]
                    clause_models.append(
                        ClauseResult(
                            clause_text=ctext,
                            clause_type=ctype,
                            risk="unknown",
                            explanation_en=build_refusal_message(reason),
                            explanation_ta=(
                                build_refusal_message_ta(reason) if language in ("ta", "both") else ""
                            ),
                            citations=[],
                            confidence=0.0,
                            refused=True,
                            blocked=False,
                            refusal_reason=reason,
                            sources=[],
                            disclaimer=DISCLAIMER_EN,
                        )
                    )
                else:
                    ret = retrieved_map.get(idx, [])
                    clause_models.append(
                        ClauseResult(
                            clause_text=ctext,
                            clause_type=ctype,
                            risk="unknown",
                            explanation_en=(
                                "Statutory retrieval-only mode (LLM_API_KEY is not configured in .env). "
                                "Review the matched Tamil Nadu Act 42 of 2017 sections below for this clause. "
                                "Note: check with a lawyer."
                            ),
                            explanation_ta=(
                                "சட்டப் பிரிவு தேடல் நிலை மட்டுமே (.env கோப்பில் LLM_API_KEY இல்லை). "
                                "கீழே காட்டப்பட்டுள்ள தமிழ்நாடு சட்டம் 42 / 2017 பிரிவுகளைப் பார்க்கவும். "
                                "குறிப்பு: வழக்கறிஞரிடம் சரிபார்க்கவும்."
                                if language in ("ta", "both")
                                else ""
                            ),
                            citations=[],
                            confidence=0.0,
                            refused=False,
                            blocked=False,
                            refusal_reason="",
                            sources=ret,
                            disclaimer=DISCLAIMER_EN,
                        )
                    )

            return AnalyzeResponse(
                language=language,
                clause_count=len(clause_models),
                redaction_counts=redaction.counts,
                clauses=clause_models,
                disclaimer=DISCLAIMER_EN,
                disclaimer_ta=DISCLAIMER_TA,
                mode="retrieval_only",
                notice=notice_msg,
            )

        try:
            explained = explain_clauses_batch(
                labeled,
                language=language,
                retriever_fn=app.state.retriever_fn,
                llm_fn=app.state.llm_fn,
                verify_llm_fn=app.state.verify_llm_fn,
            )
        except (RuntimeError, httpx.HTTPError, ValueError) as exc:
            detail = (
                f"LLM service request failed ({type(exc).__name__})."
                if isinstance(exc, httpx.HTTPError)
                else str(exc)
            )
            raise HTTPException(status_code=503, detail=detail) from exc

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
            llm_configured=_llm_configured(),
            disclaimer=DISCLAIMER_EN,
        )

    @app.post("/extract-text", response_model=ExtractTextResponse)
    async def extract_text_endpoint(file: UploadFile = File(...)) -> ExtractTextResponse:
        data = await file.read()
        try:
            if not data:
                raise HTTPException(status_code=422, detail="Uploaded file is empty.")
            if len(data) > upload_byte_limit:
                raise HTTPException(
                    status_code=413,
                    detail=f"Uploaded file exceeds {upload_byte_limit} byte limit.",
                )
            raw_text = extract_text_from_bytes(
                data,
                filename=file.filename or "agreement.pdf",
                max_pages=upload_page_limit,
            )
        except HTTPException:
            raise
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
                if len(data) > upload_byte_limit:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Uploaded file exceeds {upload_byte_limit} byte limit.",
                    )
                raw_text = extract_text_from_bytes(
                    data,
                    filename=file.filename or "agreement.pdf",
                    max_pages=upload_page_limit,
                )
            except HTTPException:
                raise
            except (ValueError, RuntimeError) as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            finally:
                await file.close()
                del data
        elif text and text.strip():
            if len(text) > text_char_limit:
                raise HTTPException(
                    status_code=413,
                    detail=f"Agreement text exceeds {text_char_limit} character limit.",
                )
            raw_text = text
        else:
            raise HTTPException(
                status_code=422,
                detail="Provide either a 'file' upload or reviewed 'text' to analyze.",
            )
        return _run_analysis(raw_text, language)

    @app.post("/analyze-text", response_model=AnalyzeResponse)
    def analyze_json_text(req: AnalyzeTextRequest) -> AnalyzeResponse:
        if len(req.text) > text_char_limit:
            raise HTTPException(
                status_code=413,
                detail=f"Agreement text exceeds {text_char_limit} character limit.",
            )
        return _run_analysis(req.text, req.language)

    @app.post("/ask", response_model=AskResponse)
    def ask_endpoint(req: AskRequest) -> AskResponse:
        redaction = redact_pii(req.question)
        if not _llm_configured():
            reason = check_scope(redaction.redacted_text)
            if reason:
                return AskResponse(
                    question=redaction.redacted_text,
                    answer_en=build_refusal_message(reason),
                    answer_ta=(
                        build_refusal_message_ta(reason) if req.language in ("ta", "both") else ""
                    ),
                    citations=[],
                    confidence=0.0,
                    answered=False,
                    refused=True,
                    blocked=False,
                    refusal_reason=reason,
                    sources=[],
                    disclaimer=DISCLAIMER_EN,
                    disclaimer_ta=DISCLAIMER_TA,
                    mode="retrieval_only",
                )
            retrieved = (
                app.state.retriever_fn(redaction.redacted_text)
                if app.state.retriever_fn is not None
                else _default_retrieve(redaction.redacted_text)
            )
            notice_msg = (
                "Running in statutory retrieval-only mode because LLM_API_KEY is not configured in .env. "
                "Showing the top retrieved sections of Tamil Nadu Act 42 of 2017 below."
            )
            return AskResponse(
                question=redaction.redacted_text,
                answer_en=(
                    "AI answer synthesis is paused because LLM_API_KEY is not configured in .env. "
                    "Review the retrieved sections of Tamil Nadu Act 42 of 2017 below, or add LLM_API_KEY in .env."
                ),
                answer_ta=(
                    ".env கோப்பில் LLM_API_KEY இல்லாததால் AI பதில் உருவாக்கம் இடைநிறுத்தப்பட்டுள்ளது. "
                    "கீழே உள்ள தமிழ்நாடு சட்டம் 42 / 2017 பிரிவுகளைப் பார்க்கவும்."
                    if req.language in ("ta", "both")
                    else ""
                ),
                citations=[],
                confidence=0.0,
                answered=False,
                refused=False,
                blocked=False,
                refusal_reason="",
                sources=retrieved,
                disclaimer=DISCLAIMER_EN,
                disclaimer_ta=DISCLAIMER_TA,
                mode="retrieval_only",
                notice=notice_msg,
            )

        try:
            res = answer_question(
                redaction.redacted_text,
                language=req.language,
                retriever_fn=app.state.retriever_fn,
                llm_fn=app.state.llm_fn,
                verify_llm_fn=app.state.verify_llm_fn,
            )
        except (RuntimeError, httpx.HTTPError, ValueError) as exc:
            detail = (
                f"LLM service request failed ({type(exc).__name__})."
                if isinstance(exc, httpx.HTTPError)
                else str(exc)
            )
            raise HTTPException(status_code=503, detail=detail) from exc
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
