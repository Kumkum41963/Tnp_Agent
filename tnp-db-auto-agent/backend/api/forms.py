import os
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.api.intake import _INTAKE_STORE
from backend.integrations.google_forms import create_google_form

router = APIRouter(prefix="/forms", tags=["forms"])

# Local dev store keyed by company_id; mirrors Phase 4 form versions & draft staleness.
_FORMS_STORE: dict[str, dict[str, Any]] = {}


class FormUpdateRequest(BaseModel):
    title: str | None = None
    description: str | None = None
    form_fields: list[dict[str, Any]] = Field(default_factory=list)


class FormApproveRequest(BaseModel):
    approved_by: str = "tp_coordinator"


def _ensure_record(company_id: str) -> dict[str, Any]:
    intake = _INTAKE_STORE.get(company_id)
    if not intake:
        raise HTTPException(status_code=404, detail="Intake not found.")

    record = _FORMS_STORE.get(company_id)
    if record is None:
        extracted = intake.get("extracted") or {}
        record = {
            "company_id": company_id,
            "company_name": intake.get("company_name", "Company"),
            "title": f"{intake.get('company_name', 'Company')} — Application Form",
            "description": "Auto-drafted from verified placement drive requirements.",
            "form_fields": list(extracted.get("form_fields") or []),
            "form_version": 1,
            "approved": False,
            "approved_at": None,
            "google_form": None,
            "whatsapp_draft": {
                "version": 0,
                "status": "none",
                "stale": False,
            },
        }
        _FORMS_STORE[company_id] = record
    return record


@router.get("/{company_id}/preview")
def preview_form(company_id: str) -> dict[str, Any]:
    return _ensure_record(company_id)


@router.put("/{company_id}/draft")
def edit_form_draft(company_id: str, body: FormUpdateRequest) -> dict[str, Any]:
    record = _ensure_record(company_id)
    if body.title is not None:
        record["title"] = body.title
    if body.description is not None:
        record["description"] = body.description
    record["form_fields"] = body.form_fields

    # Bump version on edit and invalidate any older WhatsApp draft.
    record["form_version"] = int(record["form_version"]) + 1
    record["approved"] = False
    record["approved_at"] = None

    draft = record["whatsapp_draft"]
    if draft.get("status") != "none":
        draft["stale"] = True
        draft["status"] = "stale_invalidated"

    return record


@router.post("/{company_id}/regenerate")
def regenerate_form_fields(company_id: str) -> dict[str, Any]:
    intake = _INTAKE_STORE.get(company_id)
    if not intake:
        raise HTTPException(status_code=404, detail="Intake not found.")

    record = _ensure_record(company_id)
    extracted = intake.get("extracted") or {}
    fields = list(extracted.get("form_fields") or [])
    if not fields:
        fields = [
            {"key": "full_name", "label": "Full Name", "required": True},
            {"key": "roll_number", "label": "Roll Number", "required": True},
            {"key": "email", "label": "College Email", "required": True},
            {"key": "cgpa", "label": "Current CGPA", "required": True},
        ]

    record["form_fields"] = fields
    record["form_version"] = int(record["form_version"]) + 1
    record["approved"] = False
    record["approved_at"] = None

    draft = record["whatsapp_draft"]
    if draft.get("status") != "none":
        draft["stale"] = True
        draft["status"] = "stale_invalidated"

    return record


@router.post("/{company_id}/approve-and-create")
def approve_and_create_form(company_id: str, body: FormApproveRequest) -> dict[str, Any]:
    record = _ensure_record(company_id)
    if not record["form_fields"]:
        raise HTTPException(status_code=400, detail="Cannot create Google Form with 0 fields.")

    created = create_google_form(
        title=f"{record['title']} (v{record['form_version']})",
        description=record["description"],
        form_fields=record["form_fields"],
        form_version=record["form_version"],
        admin_email=os.getenv("TNP_ADMIN_EMAIL"),
    )
    record["approved"] = True
    record["approved_by"] = body.approved_by
    record["approved_at"] = datetime.now(timezone.utc).isoformat()
    record["google_form"] = created
    return record