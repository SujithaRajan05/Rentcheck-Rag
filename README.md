# RentCheck

Bilingual (**English and Tamil / தமிழ்**) residential tenancy information assistant for Tamil Nadu, grounded in statutory text from *The Tamil Nadu Regulation of Rights and Responsibilities of Landlords and Tenants Act, 2017* (Tamil Nadu Act 42 of 2017, as amended).

> **Disclaimer:** RentCheck provides general legal information based on retrieved statutory text, **never legal advice**. Always consult a qualified lawyer or your District Legal Services Authority (NALSA helpline `15100` / TNSLSA helpline `1800-4252-441`) for advice on your specific situation.

---

## Scope (Version 1)

- **Jurisdiction:** Tamil Nadu urban areas only
- **Law covered:** *The Tamil Nadu Regulation of Rights and Responsibilities of Landlords and Tenants Act, 2017* (Tamil Nadu Act 42 of 2017, with appended amendments from 2018, 2019, 2020, and 2022)
- **Agreement type:** Residential rent agreements only
- **Languages:** English and Tamil (தமிழ்), using a controlled legal glossary (`app/prompts/glossary_ta.json`)
- **Explicit V1 Exclusion:** Court, Rent Authority, and Rent Tribunal filing procedures, appeals, and court fees (original Chapters VI–VII / Sections 30–39 and replacement procedural sections) return a safe out-of-scope refusal.

---

## What RentCheck Does & Does Not Do

| What it does | What it does **not** do |
|---|---|
| Reads uploaded rent agreements (PDF, TXT, or image via OCR) **in memory** | Does **not** store uploaded files or retain user agreements |
| Redacts phone numbers, emails, and 12-digit IDs before LLM calls + lets users review names/addresses | Does **not** act as a substitute for reviewing personal details |
| Splits agreements into clauses, labels clause types (`rent_amount`, `security_deposit`, etc.), and assigns colour-coded flags (`green`, `yellow`, `red`, `unknown`) | Does **not** give legal advice or tell a tenant what to sue/file |
| Explains clauses & answers Q&A in plain English/Tamil citing exact Act section/amendment IDs | Does **not** invent section numbers (code-enforced citation check blocks unretrieved IDs) |
| Drafts tenant notices from 5 **fixed statutory templates** (EN & TA) | Does **not** freely generate unverified legal claims in notices |

---

## Architecture & System Flows

```mermaid
flowchart LR
    subgraph Client["Frontend (React + Vite + Tailwind)"]
        UI["Upload / Privacy Review / Clause Flags / Q&A / Notice Form"]
    end

    subgraph API["FastAPI Backend (app/api/main.py)"]
        EX["In-Memory Extract & PII Redact"]
        AN["Clause Split & Label"]
        RET["Hybrid Retrieval (Chroma + BM25 + RRF) -> BGE Reranker"]
        LLM["Explain / Q&A / Notice Polish (LLM + glossary_ta.json)"]
        VER["Deterministic Safety Layer (verify.py)"]
    end

    subgraph Data["Static Statutory Corpus (indexes/, data/processed/)"]
        SEC["47 Sections + 38 Amendments"]
    end

    UI --> EX --> AN --> RET
    SEC --> RET
    RET --> LLM --> VER --> UI
```

### A. One-Time Data & Index Setup

```text
Official Act PDF (data/raw/2017TN42.pdf)
  -> Extract body text + strip page artifacts & side marginal notes (PyMuPDF)
  -> Split into 47 principal sections + 38 amendment records; validate against Arrangement of Sections
  -> Save JSONL metadata (data/processed/sections.jsonl, amendments.jsonl; status & applicability flags)
  -> Embed active sections/amendments (intfloat/multilingual-e5-base) + build BM25 index (rank_bm25)
  -> Persist local indexes (indexes/chroma, indexes/bm25.pkl)
```

### B. Every User Request

```text
Upload PDF/Image/TXT (or paste text)
  -> Extract text in memory + redact phone/email/12-digit ID (app/privacy/redact.py)
  -> [Optional UI review step] User inspects & edits extracted text manually before analysis
  -> Split into clauses (app/analysis/clauses.py) + label clause_type (app/analysis/label.py)
  -> Hybrid retrieval: Chroma vector + BM25 merged via RRF (top 20, ss. 30-39 excluded)
  -> Cross-encoder rerank sequentially (BAAI/bge-reranker-base, top 5 + attached amendments)
  -> LLM explanation / Q&A using ONLY retrieved SOURCES + app/prompts/glossary_ta.json
  -> Safety verification (app/analysis/verify.py, strict order):
       1. Citation check (code): block if any citation id is not in retrieved set
       2. Red-needs-proof + human_verified gate: downgrade unverified red -> yellow ("check with a lawyer")
       3. Score threshold check (< SCORE_THRESHOLD -> safe refusal)
       4. Sentence-level LLM support check: drop unsupported sentences
       5. Scope guard (procedure, criminal, property title, commercial lease, other states)
  -> Return JSON with verified sources + statutory disclaimer (or safe refusal with DLSA/TNSLSA contacts)
```

---

## Data Sources

- **Primary Act PDF:** *The Tamil Nadu Regulation of Rights and Responsibilities of Landlords and Tenants Act, 2017* (Tamil Nadu Act 42 of 2017), with appended Amendment Acts **39 of 2018**, **22 of 2019**, **3 of 2020**, and **19 of 2022**.
- **Source URL:** https://prsindia.org/files/bills_acts/acts_states/tamil-nadu/2017/2017TN42.pdf
- **Cross-reference Repository:** https://www.indiacode.nic.in/ (Tamil Nadu State Legislation — note: one India Code listing displays Act No. 38 while the official Gazette PDF displays Act No. 42 of 2017).
- **Download Date:** `2026-12-02` (`data/raw/2017TN42.pdf`, 38 pages, 626,453 bytes; recorded in [`data/raw/SOURCE_NOTES.txt`](data/raw/SOURCE_NOTES.txt)).
- **Processed Corpus Counts:** `47` principal Act sections (`data/processed/sections.jsonl`) and `38` amendment records (`data/processed/amendments.jsonl`).
- **Statutory Applicability Facts:** Applies to urban areas of Tamil Nadu, came into force on **22 February 2019**, requires written agreements for tenancies created after commencement, and replaced the *Tamil Nadu Buildings (Lease and Rent Control) Act, 1960*.

---

## Evaluation Status & Commands

Following the project's no-placeholder-metrics rule, **no synthetic or unmeasured benchmark numbers are reported here**.

### Verified Engineering Checks
- **Section Extraction Completeness:** `47 / 47` sections matched against the Act's *Arrangement of Sections*, with automated page-artifact and ligature-normalization tests.
- **Automated Test Suites:** Python suite (`pytest`) and React frontend suite (`vitest`) validate retrieval isolation (ss. 30–39 excluded, `attach_only` vs `ranked`), citation blocking, `human_verified` red-flag downgrade, in-memory PII non-leakage across 5 synthetic agreements, bilingual notices, and evaluation scoring math (using mocked LLM calls where API keys are absent).

### Pending Live Evaluation (Requires User Datasets & API Key)
To run full Phase 7 benchmarks and record measured results:
1. Copy `.env.example` to `.env` and set `LLM_API_KEY`, `LLM_PROVIDER`, and `LLM_MODEL`.
2. Populate `data/eval/questions.json` (60+ EN/TA questions + 15–20 trap questions; schema in `data/eval/questions.example.json`) and `data/eval/annotated_clauses.json` (clauses from 10+ agreements; schema in `data/eval/annotated_clauses.example.json`).
3. Run the evaluation scripts:
   ```bash
   python -m eval.run_eval --language all           # Recall@5, MRR@5, and Tamil vs English gap
   python -m eval.compare_chatgpt                   # RentCheck vs plain LLM baseline
   python -m eval.eval_clauses                      # Clause type accuracy, risky recall, false alarms
   python -m eval.eval_clauses --prepare-review-sample eval/results/compare_*.json eval/results/clauses_*.json
   python -m eval.eval_clauses --score-review data/eval/law_student_review.json
   ```

---

## Privacy Statement

- **No storage of uploads:** `POST /extract-text` and `POST /analyze` read uploaded bytes strictly in memory (`MAX_UPLOAD_BYTES = 10 MB`) and discard them immediately after processing.
- **Automatic PII redaction:** `app/privacy/redact.py` replaces email addresses (`[EMAIL]`), 12-digit ID numbers such as Aadhaar (`[ID_NUMBER]`), and Indian phone numbers (`[PHONE]`) while preserving monetary amounts before any LLM prompt is constructed.
- **Manual user review:** The frontend provides an **Extract & Review Privacy** flow so users can remove names, street addresses, or remaining personal details before submitting text for clause analysis.
- **Secrets management:** API keys live only in `.env` (gitignored and excluded via `.dockerignore`). Real user agreements must never be committed (`data/agreements/` media extensions are gitignored).

---

## Limitations

1. **Geographic & legal scope:** Covers Tamil Nadu urban residential tenancies under Act 42 of 2017 (as amended) only; excludes commercial/industrial leases, agricultural land, property title disputes, criminal matters, other states, and Chapters VI–VII court/tribunal procedures (ss. 30–39).
2. **Human verification status:** All records in `sections.jsonl` and `amendments.jsonl` currently have `human_verified: false` until listed in `data/processed/verified_ids.txt`, so `verify.py` conservatively downgrades every `red` flag to `yellow` with `"Note: check with a lawyer."`.
3. **Evaluation dataset pending:** Final recall@5, ChatGPT baseline comparison, Tamil-vs-English gap, and law-student review numbers require populated `data/eval/questions.json` and `annotated_clauses.json`.
4. **OCR accuracy:** Scanned images depend on `tesseract-ocr` with `eng+tam` traineddata; glare or skew in phone photos can introduce text errors.
5. **Statutory currency:** Reflects amendments up to Tamil Nadu Act 19 of 2022 as published in `data/raw/2017TN42.pdf` (downloaded `2026-12-02`); subsequent legislative changes are not automatically included.

---

## Similar Existing Tools

RentCheck does not claim to be the first legal assistant or contract analyzer. Existing alternatives include:
- **General-purpose AI assistants** (ChatGPT, Claude, Gemini): strong general fluency, including Tamil, but without deterministic local retrieval gating, section-ID validation, or TN Act 42/2017 amendment attachment.
- **Official & Indian legal search portals** ([India Code](https://www.indiacode.nic.in/), [PRS India](https://prsindia.org/), [Indian Kanoon](https://indiankanoon.org/)): authoritative primary statutes and case search, but not clause-by-clause plain-language agreement reviewers.
- **Commercial contract review tools** (e.g., LawGeex, Spellbook, Ironclad): built primarily for corporate/commercial English contracts rather than bilingual English/Tamil residential tenant agreements in Tamil Nadu.

---

## Local Setup & Development

### Backend (Python 3.12+)
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env to set LLM_API_KEY and optional model/OCR settings
python -m app.ingest.build_index
uvicorn app.api.main:app --reload --port 8000
```

### Frontend (Node 20+)
```powershell
npm --prefix frontend install
npm --prefix frontend run dev
```

### Tests
```powershell
.venv\Scripts\python.exe -m pytest -v
npm --prefix frontend test
npm --prefix frontend run build
```

---

## Docker & Deployment (Render / Railway / Hugging Face Spaces)

The multi-stage [`Dockerfile`](Dockerfile) builds the React frontend (`VITE_API_BASE_URL=/`), installs `tesseract-ocr` + English/Tamil language packs (`tesseract-ocr-eng`, `tesseract-ocr-tam`), and serves both the built UI and FastAPI endpoints from a single Uvicorn process on `$PORT` (default `8000`).

```bash
# Build image (pass --build-arg PREBUILD_INDEX=1 to bundle indexes at build time)
docker build -t rentcheck:latest .

# Run locally with API key and persisted model/index caches
docker run --rm -p 8000:8000 --env-file .env \
  -v $(pwd)/indexes:/app/indexes \
  -v $(pwd)/models_cache:/app/models_cache \
  rentcheck:latest
```

- **Render / Railway:** Connect the repository using Docker runtime and configure `LLM_API_KEY` (plus `LLM_PROVIDER` / `LLM_MODEL`) as environment secrets; both platforms inject `$PORT` automatically.
- **Hugging Face Spaces (Docker SDK):** Add `app_port: 7860` in Space metadata or set `PORT=7860` in Space variables and configure `LLM_API_KEY` as a Space secret.
