import os
from pathlib import Path
from typing import Any
from uuid import uuid4

import pandas as pd


def _lock_to_central_admin(
    drive_service: Any,
    file_id: str,
    admin_email: str | None,
) -> list[str]:
    """Remove non-admin user permissions so only the central email retains control."""
    if not admin_email:
        return []
    removed: list[str] = []
    admin_lower = admin_email.strip().lower()
    perms = (
        drive_service.permissions()
        .list(fileId=file_id, fields="permissions(id,type,role,emailAddress)")
        .execute()
        .get("permissions", [])
    )
    for perm in perms:
        email = (perm.get("emailAddress") or "").lower()
        role = perm.get("role")
        perm_id = perm.get("id")
        if perm_id and role != "owner" and email and email != admin_lower:
            drive_service.permissions().delete(fileId=file_id, permissionId=perm_id).execute()
            removed.append(email)
    return removed


def _write_excel_template(
    *,
    export_dir: Path,
    company_slug: str,
    form_version: int,
    form_fields: list[dict[str, Any]],
) -> str:
    export_dir.mkdir(parents=True, exist_ok=True)
    columns = ["Timestamp"] + [
        str(f.get("label") or f.get("key") or f"Field_{i + 1}")
        for i, f in enumerate(form_fields)
    ]
    out_path = export_dir / f"{company_slug}_v{form_version}_responses_template.xlsx"
    pd.DataFrame(columns=columns).to_excel(out_path, index=False)
    return str(out_path)


def create_google_form(
    *,
    title: str,
    description: str,
    form_fields: list[dict[str, Any]],
    form_version: int = 1,
    admin_email: str | None = None,
) -> dict[str, Any]:
    """
    Create a Google Form + linked responses Google Sheet under the central admin account,
    enforce admin-only permissions, and optionally write a local Excel template.
    """
    central_email = admin_email or os.getenv("TNP_ADMIN_EMAIL")
    slug = "".join(ch.lower() if ch.isalnum() else "_" for ch in title).strip("_")[:40] or "form"
    excel_backup_path = _write_excel_template(
        export_dir=Path(os.getenv("FORM_EXCEL_EXPORT_DIR", "exports/forms")),
        company_slug=slug,
        form_version=form_version,
        form_fields=form_fields,
    )

    if os.getenv("GOOGLE_FORMS_MOCK", "true").lower() == "true":
        form_id = f"mock-form-{uuid4().hex[:8]}"
        sheet_id = f"mock-sheet-{uuid4().hex[:8]}"
        return {
            "form_id": form_id,
            "responder_uri": f"https://docs.google.com/forms/d/e/{form_id}/viewform",
            "edit_url": f"https://docs.google.com/forms/d/{form_id}/edit",
            "spreadsheet_id": sheet_id,
            "spreadsheet_url": f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit",
            "excel_template_path": excel_backup_path,
            "admin_email": central_email,
            "revoked_editors": [],
            "sheet_link_required": True,
            "field_count": len(form_fields),
            "mode": "mock",
        }

    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    token_file = os.getenv("GOOGLE_FORMS_TOKEN_FILE", "token.json")
    scopes = [
        "https://www.googleapis.com/auth/forms.body",
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_authorized_user_file(token_file, scopes=scopes)
    forms_service = build("forms", "v1", credentials=creds)
    sheets_service = build("sheets", "v4", credentials=creds)
    drive_service = build("drive", "v3", credentials=creds)

    # 1. Create responses Google Sheet owned by the central admin OAuth account.
    sheet_meta = (
        sheets_service.spreadsheets()
        .create(
            body={
                "properties": {"title": f"{title} — Responses"},
                "sheets": [{"properties": {"title": "Form Responses 1"}}],
            }
        )
        .execute()
    )
    spreadsheet_id = sheet_meta["spreadsheetId"]
    headers = ["Timestamp"] + [
        str(f.get("label") or f.get("key") or f"Field {i + 1}")
        for i, f in enumerate(form_fields)
    ]
    sheets_service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range="Form Responses 1!A1",
        valueInputOption="RAW",
        body={"values": [headers]},
    ).execute()

    # 2. Create Google Form owned by the same central admin OAuth account.
    created = forms_service.forms().create(body={"info": {"title": title}}).execute()
    form_id = created["formId"]

    requests_body: list[dict[str, Any]] = []
    if description:
        requests_body.append(
            {
                "updateFormInfo": {
                    "info": {"description": description},
                    "updateMask": "description",
                }
            }
        )
    for idx, field in enumerate(form_fields):
        label = str(field.get("label") or field.get("key") or f"Field {idx + 1}")
        required = bool(field.get("required", True))
        requests_body.append(
            {
                "createItem": {
                    "item": {
                        "title": label,
                        "questionItem": {
                            "question": {
                                "required": required,
                                "textQuestion": {"paragraph": False},
                            }
                        },
                    },
                    "location": {"index": idx},
                }
            }
        )
    if requests_body:
        forms_service.forms().batchUpdate(formId=form_id, body={"requests": requests_body}).execute()

    # 3. Lock both files so only the central admin email holds control.
    revoked = _lock_to_central_admin(drive_service, form_id, central_email)
    revoked += _lock_to_central_admin(drive_service, spreadsheet_id, central_email)

    return {
        "form_id": form_id,
        "responder_uri": created.get("responderUri")
        or f"https://docs.google.com/forms/d/e/{form_id}/viewform",
        "edit_url": f"https://docs.google.com/forms/d/{form_id}/edit",
        "spreadsheet_id": spreadsheet_id,
        "spreadsheet_url": f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit",
        "excel_template_path": excel_backup_path,
        "admin_email": central_email,
        "revoked_editors": revoked,
        "sheet_link_required": True,
        "field_count": len(form_fields),
        "mode": "live",
    }