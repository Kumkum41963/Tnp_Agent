import json
import os
from typing import Any

import requests
import streamlit as st

API_BASE = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="TNP-DB Auto Agent", layout="wide")
st.title("TNP-DB Auto Agent — Intake & Conflict Review")

if "company_id" not in st.session_state:
    st.session_state.company_id = None
if "last_intake" not in st.session_state:
    st.session_state.last_intake = None

with st.sidebar:
    st.subheader("Connection")
    api_base = st.text_input("FastAPI Base URL", value=API_BASE)
    skip_extract = st.checkbox("Skip Gemini extraction (smoke test)", value=True)
    existing_id = st.text_input("Load existing company_id", value=st.session_state.company_id or "")
    if st.button("Load Intake") and existing_id.strip():
        st.session_state.company_id = existing_id.strip()

st.header("1. Upload Company Drive Inputs")
with st.form("intake_form", clear_on_submit=False):
    company_name = st.text_input("Company Name *", placeholder="e.g., Microsoft")
    raw_text = st.text_area(
        "Email / JD / Custom Instructions",
        height=140,
        placeholder="Paste recruiter email, eligibility rules, or deadline...",
    )
    uploads = st.file_uploader(
        "PDFs & Excel/CSV (max 20 PDFs, max 20 sheets)",
        type=["pdf", "xlsx", "xls", "csv"],
        accept_multiple_files=True,
    )
    submitted = st.form_submit_button("Run Intake")

if submitted:
    if not company_name.strip():
        st.error("Company Name is required.")
    else:
        data = {
            "company_name": company_name.strip(),
            "raw_text": raw_text,
            "skip_extract": str(skip_extract).lower(),
        }
        files_payload = [
            ("files", (f.name, f.getvalue(), f.type or "application/octet-stream"))
            for f in (uploads or [])
        ]
        try:
            resp = requests.post(
                f"{api_base.rstrip('/')}/intake",
                data=data,
                files=files_payload,
                timeout=120,
            )
            resp.raise_for_status()
            payload = resp.json()
            print('Intake created:', payload)
            st.session_state.company_id = payload["company_id"]
            st.session_state.last_intake = payload
            st.success(f"Intake created: {payload['company_id']} (chunks: {payload['chunk_count']})")
        except Exception as exc:
            st.error(f"Intake request failed: {exc}")

cid = st.session_state.company_id
if cid:
    st.divider()
    st.header(f"2. Review & Gates — `{cid}`")

    try:
        status_resp = requests.get(f"{api_base.rstrip('/')}/intake/{cid}/status", timeout=30)
        req_resp = requests.get(f"{api_base.rstrip('/')}/intake/{cid}/requirements", timeout=30)
        status_data = status_resp.json() if status_resp.ok else {}
        req_data = req_resp.json() if req_resp.ok else {}
    except Exception as exc:
        st.error(f"Failed to fetch intake state: {exc}")
        status_data, req_data = {}, {}

    col1, col2 = st.columns(2)
    with col1:
        st.metric("Status", status_data.get("status", "unknown"))
    with col2:
        next_nodes = status_data.get("next_nodes") or []
        st.write("**Next LangGraph Nodes:**", next_nodes if next_nodes else "None (completed)")

    conflicts = req_data.get("conflicts") or []
    st.subheader("Conflicts")
    if conflicts:
        st.json(conflicts)
        resolution_raw = st.text_area(
            "Conflict Resolution JSON",
            value=json.dumps({"min_cgpa": 7.5}, indent=2),
            height=100,
        )
        if st.button("Submit Conflict Resolution"):
            try:
                res_payload: dict[str, Any] = json.loads(resolution_raw)
                r = requests.post(
                    f"{api_base.rstrip('/')}/intake/{cid}/resume",
                    json=res_payload,
                    timeout=60,
                )
                r.raise_for_status()
                st.success("Conflict resumed.")
                st.rerun()
            except Exception as exc:
                st.error(f"Resume failed: {exc}")
    else:
        st.info("No conflicts detected.")

    st.subheader("Extracted Payload")
    st.json(req_data.get("extracted") or {})

    st.subheader("Form Approval Gate")
    approve = st.checkbox("Approve form fields for Google Form creation (Phase 4)", value=True)
    if st.button("Resume Approval Gate"):
        try:
            r = requests.post(
                f"{api_base.rstrip('/')}/intake/{cid}/resume",
                json={"approved": approve},
                timeout=60,
            )
            r.raise_for_status()
            st.json(r.json())
        except Exception as exc:
            st.error(f"Approval resume failed: {exc}")# --- Phase 5 (Minimal): WhatsApp Draft + Copy Button ---
if st.session_state.get('company_id'):
    import html as _html
    import streamlit.components.v1 as _components
    _cid = st.session_state['company_id']
    _base = os.getenv('BACKEND_URL', 'http://127.0.0.1:8000').rstrip('/')
    st.divider()
    st.header('3. WhatsApp Draft (Copy & Paste)')
    if st.button('Generate WhatsApp Draft', key='gen_wp_draft_btn'):
        try:
            _r = requests.post(f'{_base}/forms/{_cid}/whatsapp-draft', timeout=30)
            _r.raise_for_status()
            st.session_state['wp_draft'] = _r.json().get('whatsapp_draft')
        except Exception as _exc:
            st.error(f'Could not generate WhatsApp draft: {_exc}')
    _draft = st.session_state.get('wp_draft')
    if _draft:
        _msg = _draft.get('message', '')
        _form_url = _draft.get('form_url', '')
        st.markdown(f'**Google Form Link:** {_form_url}')
        st.text_area('Message Preview', value=_msg, height=220, key='wp_msg_preview')
        _escaped_msg = json.dumps(_msg)
        _safe_label = _html.escape('Copy WhatsApp Message')
        _components.html(
            f'''
            <button
                onclick='navigator.clipboard.writeText({_escaped_msg}).then(() => {{
                    this.innerText = "Copied!";
                }}).catch(() => {{
                    const ta = document.createElement("textarea");
                    ta.value = {_escaped_msg};
                    document.body.appendChild(ta);
                    ta.select();
                    document.execCommand("copy");
                    document.body.removeChild(ta);
                    this.innerText = "Copied!";
                }});'
                style="padding:8px 14px;border-radius:6px;border:1px solid #444;background:#1f2937;color:#fff;cursor:pointer;font-family:sans-serif;"
            >{_safe_label}</button>
            ''',
            height=52,
        )
