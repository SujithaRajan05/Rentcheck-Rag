# RentCheck

Bilingual (English and Tamil) residential tenancy information assistant for Tamil Nadu.

> **Disclaimer:** RentCheck provides general legal information based on retrieved statutory text, **not legal advice**. Always consult a qualified lawyer or your District Legal Services Authority for advice on your specific situation.

## Scope (Version 1)
- **Jurisdiction:** Tamil Nadu urban areas only
- **Law covered:** The Tamil Nadu Regulation of Rights and Responsibilities of Landlords and Tenants Act, 2017 (Tamil Nadu Act 42 of 2017, as amended)
- **Agreement type:** Residential rent agreements only
- **Languages:** English and Tamil (தமிழ்)

## What It Does & Does Not Do
- **Does:** Splits uploaded rent agreements into clauses, labels clause types, flags potential concerns (green/yellow/red), explains clauses in plain English and Tamil citing exact sections of the Act, answers tenancy questions from retrieved law text, and drafts basic notices from fixed templates.
- **Does not:** Provide legal advice, cover commercial leases or non-Tamil Nadu laws, invent section numbers, or store uploaded user documents.

## Architecture & System Flows
_To be completed with architecture diagram and measured evaluation results in Phase 8._

## Data Sources
- **Primary Act:** _The Tamil Nadu Regulation of Rights and Responsibilities of Landlords and Tenants Act, 2017_ (Tamil Nadu Act 42 of 2017), India Code (`indiacode.nic.in`). Download version and date recorded in `data/raw/`.

## Privacy Statement
- Uploaded agreements are processed in memory and discarded immediately after analysis.
- Personal identifiers (phone numbers, email addresses, 12-digit ID numbers) are redacted before any text is sent to an LLM API.

## Setup
```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
```

## Limitations
- Covers Tamil Nadu urban residential tenancies only.
- Evaluation set is small; OCR on scanned documents may introduce errors; statutes and rules may be amended over time.

## Similar Tools
_To be documented in Phase 8._
