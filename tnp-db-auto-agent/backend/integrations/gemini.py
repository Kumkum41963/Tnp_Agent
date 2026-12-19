import json
import os
import time
from typing import Any

from google import genai
from google.genai import types
from pydantic import ValidationError

from backend.schemas.extraction import ExtractedRequirements

DEFAULT_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

SYSTEM_INSTRUCTION = """You are a precise placement-cell extraction assistant.
Read ONLY the provided evidence chunks (each has chunk_id, source_file, source_type, page, sheet, text).
Rules:
1. Never invent missing facts (CGPA, CTC, deadline, branches, dates). Use null when absent.
2. Every extracted fact or form field should cite the exact chunk_id(s) and source_file it came from.
3. If two or more chunks disagree on a field (e.g., CGPA, CTC, deadline, eligible branches), record a ConflictItem with every conflicting value and its sources instead of silently picking one.
4. Derive form_fields from both explicit form requirements in text/sheets and standard candidate-collection fields needed for the drive.
"""


def _get_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set in the environment.")
    return genai.Client(api_key=api_key)


def _format_evidence_prompt(
    chunks: list[dict[str, Any]],
    company_hint: str | None = None,
) -> str:
    payload = {
        "company_hint": company_hint,
        "evidence_chunks": chunks,
    }
    return (
        "Extract placement requirements, Google Form fields, citations, and conflicts "
        "from this evidence JSON:\n"
        + json.dumps(payload, ensure_ascii=False)
    )


def _strip_invalid_citations(
    extracted: ExtractedRequirements,
    valid_chunk_ids: set[str],
) -> ExtractedRequirements:
    """Keep citations grounded in the chunks actually sent to Gemini."""
    if not valid_chunk_ids:
        return extracted

    extracted.citations = [
        c for c in extracted.citations if c.chunk_id in valid_chunk_ids
    ]
    for field in extracted.form_fields:
        field.citations = [
            c for c in field.citations if c.chunk_id in valid_chunk_ids
        ]
    for conflict in extracted.conflicts:
        conflict.sources = [
            s for s in conflict.sources if s.chunk_id in valid_chunk_ids
        ]
    return extracted


def extract_requirements_from_chunks(
    chunks: list[dict[str, Any]],
    *,
    company_hint: str | None = None,
    model: str | None = None,
    max_retries: int = 3,
    base_delay_sec: float = 1.5,
) -> ExtractedRequirements:
    """
    Call Gemini with structured JSON output validated against ExtractedRequirements.
    Retries transient API errors and schema validation failures with backoff.
    """
    if not chunks:
        return ExtractedRequirements(company_name=company_hint)

    client = _get_client()
    model_name = model or DEFAULT_GEMINI_MODEL
    prompt = _format_evidence_prompt(chunks, company_hint=company_hint)
    valid_chunk_ids = {
        str(c["chunk_id"]) for c in chunks if c.get("chunk_id") is not None
    }

    last_error: Exception | None = None

    for attempt in range(max_retries):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_schema=ExtractedRequirements,
                    temperature=0.1,
                ),
            )

            if response.parsed is not None:
                if isinstance(response.parsed, ExtractedRequirements):
                    parsed = response.parsed
                else:
                    parsed = ExtractedRequirements.model_validate(response.parsed)
            else:
                raw_text = (response.text or "").strip()
                parsed = ExtractedRequirements.model_validate_json(raw_text)

            return _strip_invalid_citations(parsed, valid_chunk_ids)

        except (ValidationError, json.JSONDecodeError) as exc:
            last_error = exc
            prompt_retry = (
                f"{prompt}\n\nPrevious output failed schema validation: {exc}. "
                "Return valid JSON strictly matching the schema."
            )
            prompt = prompt_retry
        except Exception as exc:
            last_error = exc

        if attempt < max_retries - 1:
            time.sleep(base_delay_sec * (2**attempt))

    raise RuntimeError(
        f"Gemini extraction failed after {max_retries} attempts: {last_error}"
    ) from last_error