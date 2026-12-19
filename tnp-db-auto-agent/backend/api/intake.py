from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from langgraph.types import Command
from sqlalchemy.orm import Session

from backend.ai_workflow.intake_graph import intake_graph
from backend.database.db import get_db
from backend.database.models import Company, Requirement
from backend.schemas.extraction import ExtractedRequirements
from backend.services.document_parser import build_evidence_chunks, parse_uploaded_files

router = APIRouter(prefix="/intake", tags=["intake"])

# In-memory index for local dev/smoke tests; DB holds durable company/requirement rows.
_INTAKE_STORE: dict[str, dict[str, Any]] = {}


def _parse_files_and_text(
    files: list[UploadFile],
    raw_text: str | None,
) -> tuple[list[dict[str, Any]], list[str]]:
    file_tuples: list[tuple[str, bytes]] = []
    for upload in files:
        if not upload.filename:
            continue
        safe_name = Path(upload.filename).name
        data = upload.file.read()
        file_tuples.append((safe_name, data))

    parsed_files = (
        parse_uploaded_files(file_tuples)
        if file_tuples
        else {"pdfs": [], "tabular": [], "errors": []}
    )
    chunks = build_evidence_chunks(parsed_files, raw_email=raw_text)
    errors = parsed_files.get("errors", [])
    return chunks, errors


def _persist_intake_to_db(
    db: Session,
    *,
    company_id: str,
    company_name: str,
    thread_id: str,
    status: str,
    extracted: dict[str, Any],
) -> None:
    company = Company(id=company_id, name=company_name) if hasattr(Company, "id") else Company(name=company_name)
    if hasattr(company, "status"):
        company.status = status
    if hasattr(company, "thread_id"):
        company.thread_id = thread_id

    db.add(company)
    db.flush()

    req_kwargs: dict[str, Any] = {}
    if hasattr(Requirement, "company_id"):
        req_kwargs["company_id"] = company_id
    if hasattr(Requirement, "payload_json"):
        req_kwargs["payload_json"] = extracted
    elif hasattr(Requirement, "data_json"):
        req_kwargs["data_json"] = extracted
    elif hasattr(Requirement, "extracted_json"):
        req_kwargs["extracted_json"] = extracted

    req = Requirement(**req_kwargs)
    db.add(req)
    db.commit()


@router.post("")
def create_intake(
    company_name: str = Form(...),
    raw_text: str | None = Form(default=None),
    skip_extract: bool = Form(default=False),
    files: list[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    pdfs = [f for f in files if (f.filename or "").lower().endswith(".pdf")]
    sheets = [
        f for f in files if (f.filename or "").lower().endswith((".xlsx", ".xls", ".csv"))
    ]
    if len(pdfs) > 20:
        raise HTTPException(status_code=400, detail="Maximum 20 PDF files allowed.")
    if len(sheets) > 20:
        raise HTTPException(status_code=400, detail="Maximum 20 Excel/CSV files allowed.")

    company_id = str(uuid4())
    thread_id = f"intake-{company_id}"
    config = {"configurable": {"thread_id": thread_id}}

    try:
        chunks, parse_errors = _parse_files_and_text(files, raw_text)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse inputs: {exc}") from exc

    initial_state: dict[str, Any] = {
        "company_hint": company_name,
        "chunks": chunks,
        "skip_extract": skip_extract,
        "extracted": ExtractedRequirements(company_name=company_name).model_dump()
        if skip_extract
        else {},
        "has_conflicts": False,
    }

    state_out = intake_graph.invoke(initial_state, config)
    interrupts = state_out.get("__interrupt__") or []
    active_gate = interrupts[0].value if interrupts else None
    status = state_out.get("status") or ("paused" if active_gate else "completed")
    extracted = state_out.get("extracted") or {}

    try:
        _persist_intake_to_db(
            db,
            company_id=company_id,
            company_name=company_name,
            thread_id=thread_id,
            status=status,
            extracted=extracted,
        )
    except Exception:
        db.rollback()

    record = {
        "company_id": company_id,
        "company_name": company_name,
        "thread_id": thread_id,
        "status": status,
        "active_gate": active_gate,
        "chunk_count": len(chunks),
        "parse_errors": parse_errors,
        "extracted": extracted,
    }
    _INTAKE_STORE[company_id] = record
    return record


@router.get("/{company_id}/status")
def get_intake_status(company_id: str) -> dict[str, Any]:
    record = _INTAKE_STORE.get(company_id)
    if not record:
        raise HTTPException(status_code=404, detail="Intake not found.")
    config = {"configurable": {"thread_id": record["thread_id"]}}
    snap = intake_graph.get_state(config)
    interrupts = []
    for task in getattr(snap, "tasks", ()) or ():
        for intr in getattr(task, "interrupts", ()) or ():
            interrupts.append(getattr(intr, "value", intr))
    return {
        "company_id": company_id,
        "thread_id": record["thread_id"],
        "status": snap.values.get("status") or record["status"],
        "next_nodes": list(getattr(snap, "next", ()) or ()),
        "interrupts": interrupts,
    }


@router.get("/{company_id}/requirements")
def get_intake_requirements(company_id: str) -> dict[str, Any]:
    record = _INTAKE_STORE.get(company_id)
    if not record:
        raise HTTPException(status_code=404, detail="Intake not found.")
    config = {"configurable": {"thread_id": record["thread_id"]}}
    snap = intake_graph.get_state(config)
    extracted = snap.values.get("extracted") or record["extracted"]
    return {
        "company_id": company_id,
        "company_name": record["company_name"],
        "conflicts": extracted.get("conflicts", []),
        "form_fields": extracted.get("form_fields", []),
        "extracted": extracted,
    }


@router.post("/{company_id}/resume")
def resume_intake(company_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    record = _INTAKE_STORE.get(company_id)
    if not record:
        raise HTTPException(status_code=404, detail="Intake not found.")
    config = {"configurable": {"thread_id": record["thread_id"]}}
    state_out = intake_graph.invoke(Command(resume=payload), config)
    interrupts = state_out.get("__interrupt__") or []
    active_gate = interrupts[0].value if interrupts else None
    status = state_out.get("status") or record["status"]
    record["status"] = status
    record["active_gate"] = active_gate
    return {
        "company_id": company_id,
        "status": status,
        "active_gate": active_gate,
        "form_approved": state_out.get("form_approved", False),
    }