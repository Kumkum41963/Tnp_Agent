import re
from typing import Any

_URL_RE = re.compile(r'https?://[^\s<>"]+')


def extract_fallback_url(intake_record: dict[str, Any] | None) -> str | None:
    if not intake_record:
        return None

    extracted = intake_record.get("extracted") or {}
    for key in ("application_url", "form_url", "apply_link", "registration_link", "link"):
        val = extracted.get(key)
        if isinstance(val, str) and val.startswith(("http://", "https://")):
            return val.strip()

    for key in ("raw_text", "email_body", "body", "text", "mail_text"):
        text = intake_record.get(key)
        if isinstance(text, str) and text:
            match = _URL_RE.search(text)
            if match:
                return match.group(0).rstrip(".,);]")

    return None


def build_whatsapp_draft(
    *,
    company_id: str,
    form_record: dict[str, Any],
    intake_record: dict[str, Any] | None = None,
) -> dict[str, Any]:
    google_form = form_record.get("google_form") or {}
    form_url = google_form.get("responder_uri") or extract_fallback_url(intake_record)
    source = (
        "google_form"
        if google_form.get("responder_uri")
        else ("email_fallback" if form_url else "none")
    )

    if not form_url:
        raise ValueError(
            "No Google Form URL or application link found in the email. "
            "Add a link or create the form first."
        )

    extracted = (intake_record or {}).get("extracted") or {}
    company = extracted.get("company_name") or form_record.get("title") or "Company"
    role = extracted.get("role") or extracted.get("job_role") or "Refer JD / Mail"
    ctc_or_stipend = extracted.get("ctc") or extracted.get("stipend") or "Refer JD"
    eligibility = extracted.get("eligibility") or "Refer mail details"
    deadline = extracted.get("deadline") or "ASAP"
    version = form_record.get("form_version", 1)

    link_note = (
        f"*Registration Form (Form v{version}):*\n{form_url}"
        if source == "google_form"
        else f"*Application Link (from email — refer to the mail for details):*\n{form_url}"
    )

    message = (
        f"*{company} — Placement Drive*\n\n"
        f"*Role:* {role}\n"
        f"*CTC / Stipend:* {ctc_or_stipend}\n"
        f"*Eligibility:* {eligibility}\n"
        f"*Deadline:* {deadline}\n\n"
        f"{link_note}\n\n"
        f"Please fill/check before the deadline.\n"
        f"— T&P Cell"
    )

    return {
        "company_id": company_id,
        "version": version,
        "status": "draft",
        "stale": False,
        "source": source,
        "form_url": form_url,
        "message": message,
    }