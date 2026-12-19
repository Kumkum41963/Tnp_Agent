# import hashlib
# import io
# from pathlib import Path
# from typing import Any

# import fitz  # PyMuPDF
# import pandas as pd

# MAX_PDF_FILES = 20
# MAX_TABULAR_FILES = 20
# ALLOWED_PDF_EXT = {".pdf"}
# ALLOWED_TABULAR_EXT = {".xlsx", ".xls", ".csv"}


# def _sha256_bytes(data: bytes) -> str:
#     return hashlib.sha256(data).hexdigest()


# def parse_pdf_bytes(filename: str, data: bytes) -> dict[str, Any]:
#     """Extract text page-by-page from a PDF, preserving page numbers."""
#     pages: list[dict[str, Any]] = []
#     warnings: list[str] = []

#     if not data:
#         return {"filename": filename, "type": "pdf", "pages": [], "warnings": ["Empty file"]}

#     try:
#         with fitz.open(stream=data, filetype="pdf") as doc:
#             for idx, page in enumerate(doc, start=1):
#                 text = page.get_text("text").strip()
#                 if text:
#                     pages.append({"page": idx, "text": text})
#                 else:
#                     warnings.append(f"Page {idx} has no selectable text (might be scanned).")
#     except Exception as exc:
#         return {
#             "filename": filename,
#             "type": "pdf",
#             "pages": [],
#             "warnings": [f"Failed to parse PDF: {exc}"],
#         }

#     return {"filename": filename, "type": "pdf", "pages": pages, "warnings": warnings}


# def parse_tabular_bytes(filename: str, data: bytes) -> dict[str, Any]:
#     """Extract sheets, column headers, row counts, and sample rows from XLSX, XLS, or CSV."""
#     ext = Path(filename).suffix.lower()
#     sheets: list[dict[str, Any]] = []
#     warnings: list[str] = []

#     if not data:
#         return {"filename": filename, "type": "tabular", "sheets": [], "warnings": ["Empty file"]}

#     try:
#         if ext == ".csv":
#             df = pd.read_csv(io.BytesIO(data))
#             sheets.append(
#                 {
#                     "sheet": "CSV",
#                     "columns": list(df.columns.astype(str)),
#                     "row_count": len(df),
#                     "preview_rows": df.head(5).fillna("").to_dict(orient="records"),
#                 }
#             )
#         else:
#             excel_file = pd.ExcelFile(io.BytesIO(data))
#             for sheet_name in excel_file.sheet_names:
#                 df = excel_file.parse(sheet_name)
#                 sheets.append(
#                     {
#                         "sheet": sheet_name,
#                         "columns": list(df.columns.astype(str)),
#                         "row_count": len(df),
#                         "preview_rows": df.head(5).fillna("").to_dict(orient="records"),
#                     }
#                 )
#     except Exception as exc:
#         return {
#             "filename": filename,
#             "type": "tabular",
#             "sheets": [],
#             "warnings": [f"Failed to parse {ext}: {exc}"],
#         }

#     return {"filename": filename, "type": "tabular", "sheets": sheets, "warnings": warnings}


# def parse_uploaded_files(files: list[tuple[str, bytes]]) -> dict[str, Any]:
#     """
#     Accepts a list of (filename, file_bytes).
#     Deduplicates by SHA-256 and enforces the 20-file caps for PDFs and Excel/CSV sheets.
#     """
#     seen_hashes: set[str] = set()
#     pdfs: list[dict[str, Any]] = []
#     tabular: list[dict[str, Any]] = []
#     errors: list[str] = []

#     for filename, data in files:
#         ext = Path(filename).suffix.lower()
#         file_hash = _sha256_bytes(data)

#         if file_hash in seen_hashes:
#             errors.append(f"Skipped duplicate file: {filename}")
#             continue
#         seen_hashes.add(file_hash)

#         if ext in ALLOWED_PDF_EXT:
#             if len(pdfs) >= MAX_PDF_FILES:
#                 errors.append(f"PDF limit ({MAX_PDF_FILES}) reached; skipped {filename}")
#                 continue
#             parsed = parse_pdf_bytes(filename, data)
#             parsed["sha256"] = file_hash
#             pdfs.append(parsed)
#         elif ext in ALLOWED_TABULAR_EXT:
#             if len(tabular) >= MAX_TABULAR_FILES:
#                 errors.append(f"Excel/CSV limit ({MAX_TABULAR_FILES}) reached; skipped {filename}")
#                 continue
#             parsed = parse_tabular_bytes(filename, data)
#             parsed["sha256"] = file_hash
#             tabular.append(parsed)
#         else:
#             errors.append(f"Unsupported file type ({ext}): {filename}")

#     return {"pdfs": pdfs, "tabular": tabular, "errors": errors}



# def _split_text_with_overlap(text: str, max_chars: int = 1800, overlap: int = 200) -> list[str]:
#     """Split long text into bounded slices without losing context across boundaries."""
#     cleaned = " ".join(text.split())
#     if len(cleaned) <= max_chars:
#         return [cleaned] if cleaned else []

#     chunks: list[str] = []
#     start = 0
#     step = max(1, max_chars - overlap)
#     while start < len(cleaned):
#         piece = cleaned[start : start + max_chars].strip()
#         if piece:
#             chunks.append(piece)
#         start += step
#     return chunks


# def build_evidence_chunks(
#     parsed_files: dict[str, Any],
#     raw_email: str | None = None,
#     custom_instructions: str | None = None,
#     max_chars: int = 1800,
# ) -> list[dict[str, Any]]:
#     """
#     Convert parsed PDFs, Excel/CSV sheets, and optional text inputs into one
#     metadata-preserving evidence list for extraction, form drafting, and messaging.
#     No embeddings or vector DB are used.
#     """
#     evidence: list[dict[str, Any]] = []
#     chunk_idx = 0

#     if raw_email and raw_email.strip():
#         for piece in _split_text_with_overlap(raw_email, max_chars=max_chars):
#             chunk_idx += 1
#             evidence.append(
#                 {
#                     "chunk_id": f"chk_{chunk_idx}",
#                     "source_file": "raw_email",
#                     "source_type": "text",
#                     "page": None,
#                     "sheet": None,
#                     "text": piece,
#                 }
#             )

#     if custom_instructions and custom_instructions.strip():
#         for piece in _split_text_with_overlap(custom_instructions, max_chars=max_chars):
#             chunk_idx += 1
#             evidence.append(
#                 {
#                     "chunk_id": f"chk_{chunk_idx}",
#                     "source_file": "custom_instructions",
#                     "source_type": "text",
#                     "page": None,
#                     "sheet": None,
#                     "text": piece,
#                 }
#             )

#     for pdf in parsed_files.get("pdfs", []):
#         filename = pdf["filename"]
#         for page_obj in pdf.get("pages", []):
#             page_num = page_obj["page"]
#             for piece in _split_text_with_overlap(page_obj["text"], max_chars=max_chars):
#                 chunk_idx += 1
#                 evidence.append(
#                     {
#                         "chunk_id": f"chk_{chunk_idx}",
#                         "source_file": filename,
#                         "source_type": "pdf",
#                         "page": page_num,
#                         "sheet": None,
#                         "text": piece,
#                     }
#                 )

#     for tab in parsed_files.get("tabular", []):
#         filename = tab["filename"]
#         for sheet_obj in tab.get("sheets", []):
#             sheet_name = sheet_obj["sheet"]
#             cols = ", ".join(sheet_obj.get("columns", []))
#             preview = sheet_obj.get("preview_rows", [])
#             summary = (
#                 f"Sheet '{sheet_name}' | Rows: {sheet_obj.get('row_count', 0)} | "
#                 f"Columns: [{cols}] | Sample rows: {preview}"
#             )
#             for piece in _split_text_with_overlap(summary, max_chars=max_chars):
#                 chunk_idx += 1
#                 evidence.append(
#                     {
#                         "chunk_id": f"chk_{chunk_idx}",
#                         "source_file": filename,
#                         "source_type": "tabular",
#                         "page": None,
#                         "sheet": sheet_name,
#                         "text": piece,
#                     }
#                 )

#     return evidence


import hashlib
import io
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF
import pandas as pd

MAX_PDF_FILES = 20
MAX_TABULAR_FILES = 20
ALLOWED_PDF_EXT = {".pdf"}
ALLOWED_TABULAR_EXT = {".xlsx", ".xls", ".csv"}


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_pdf_bytes(filename: str, data: bytes) -> dict[str, Any]:
    """Extract text page-by-page from a PDF, preserving page numbers."""
    pages: list[dict[str, Any]] = []
    warnings: list[str] = []

    if not data:
        return {"filename": filename, "type": "pdf", "pages": [], "warnings": ["Empty file"]}

    try:
        with fitz.open(stream=data, filetype="pdf") as doc:
            for idx, page in enumerate(doc, start=1):
                text = page.get_text("text").strip()
                if text:
                    pages.append({"page": idx, "text": text})
                else:
                    warnings.append(f"Page {idx} has no selectable text (might be scanned).")
    except Exception as exc:
        return {
            "filename": filename,
            "type": "pdf",
            "pages": [],
            "warnings": [f"Failed to parse PDF: {exc}"],
        }

    return {"filename": filename, "type": "pdf", "pages": pages, "warnings": warnings}


def parse_tabular_bytes(filename: str, data: bytes) -> dict[str, Any]:
    """Extract sheets, column headers, row counts, and sample rows from XLSX, XLS, or CSV."""
    ext = Path(filename).suffix.lower()
    sheets: list[dict[str, Any]] = []
    warnings: list[str] = []

    if not data:
        return {"filename": filename, "type": "tabular", "sheets": [], "warnings": ["Empty file"]}

    try:
        if ext == ".csv":
            df = pd.read_csv(io.BytesIO(data))
            sheets.append(
                {
                    "sheet": "CSV",
                    "columns": list(df.columns.astype(str)),
                    "row_count": len(df),
                    "preview_rows": df.head(5).fillna("").to_dict(orient="records"),
                }
            )
        else:
            excel_file = pd.ExcelFile(io.BytesIO(data))
            for sheet_name in excel_file.sheet_names:
                df = excel_file.parse(sheet_name)
                sheets.append(
                    {
                        "sheet": sheet_name,
                        "columns": list(df.columns.astype(str)),
                        "row_count": len(df),
                        "preview_rows": df.head(5).fillna("").to_dict(orient="records"),
                    }
                )
    except Exception as exc:
        return {
            "filename": filename,
            "type": "tabular",
            "sheets": [],
            "warnings": [f"Failed to parse {ext}: {exc}"],
        }

    return {"filename": filename, "type": "tabular", "sheets": sheets, "warnings": warnings}


def parse_uploaded_files(files: list[tuple[str, bytes]]) -> dict[str, Any]:
    """
    Accepts a list of (filename, file_bytes).
    Deduplicates by SHA-256 and enforces the 20-file caps for PDFs and Excel/CSV sheets.
    """
    seen_hashes: set[str] = set()
    pdfs: list[dict[str, Any]] = []
    tabular: list[dict[str, Any]] = []
    errors: list[str] = []

    for filename, data in files:
        ext = Path(filename).suffix.lower()
        file_hash = _sha256_bytes(data)

        if file_hash in seen_hashes:
            errors.append(f"Skipped duplicate file: {filename}")
            continue
        seen_hashes.add(file_hash)

        if ext in ALLOWED_PDF_EXT:
            if len(pdfs) >= MAX_PDF_FILES:
                errors.append(f"PDF limit ({MAX_PDF_FILES}) reached; skipped {filename}")
                continue
            parsed = parse_pdf_bytes(filename, data)
            parsed["sha256"] = file_hash
            pdfs.append(parsed)
        elif ext in ALLOWED_TABULAR_EXT:
            if len(tabular) >= MAX_TABULAR_FILES:
                errors.append(f"Excel/CSV limit ({MAX_TABULAR_FILES}) reached; skipped {filename}")
                continue
            parsed = parse_tabular_bytes(filename, data)
            parsed["sha256"] = file_hash
            tabular.append(parsed)
        else:
            errors.append(f"Unsupported file type ({ext}): {filename}")

    return {"pdfs": pdfs, "tabular": tabular, "errors": errors}


def _split_text_with_overlap(text: str, max_chars: int = 1800, overlap: int = 200) -> list[str]:
    """Split long text into bounded slices without losing context across boundaries."""
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_chars:
        return [cleaned] if cleaned else []

    chunks: list[str] = []
    start = 0
    step = max(1, max_chars - overlap)
    while start < len(cleaned):
        piece = cleaned[start : start + max_chars].strip()
        if piece:
            chunks.append(piece)
        start += step
    return chunks


def build_evidence_chunks(
    parsed_files: dict[str, Any],
    raw_email: str | None = None,
    custom_instructions: str | None = None,
    max_chars: int = 1800,
) -> list[dict[str, Any]]:
    """
    Convert parsed PDFs, Excel/CSV sheets, and optional text inputs into one
    metadata-preserving evidence list for extraction, form drafting, and messaging.
    No embeddings or vector DB are used.
    """
    evidence: list[dict[str, Any]] = []
    chunk_idx = 0

    if raw_email and raw_email.strip():
        for piece in _split_text_with_overlap(raw_email, max_chars=max_chars):
            chunk_idx += 1
            evidence.append(
                {
                    "chunk_id": f"chk_{chunk_idx}",
                    "source_file": "raw_email",
                    "source_type": "text",
                    "page": None,
                    "sheet": None,
                    "text": piece,
                }
            )

    if custom_instructions and custom_instructions.strip():
        for piece in _split_text_with_overlap(custom_instructions, max_chars=max_chars):
            chunk_idx += 1
            evidence.append(
                {
                    "chunk_id": f"chk_{chunk_idx}",
                    "source_file": "custom_instructions",
                    "source_type": "text",
                    "page": None,
                    "sheet": None,
                    "text": piece,
                }
            )

    for pdf in parsed_files.get("pdfs", []):
        filename = pdf["filename"]
        for page_obj in pdf.get("pages", []):
            page_num = page_obj["page"]
            for piece in _split_text_with_overlap(page_obj["text"], max_chars=max_chars):
                chunk_idx += 1
                evidence.append(
                    {
                        "chunk_id": f"chk_{chunk_idx}",
                        "source_file": filename,
                        "source_type": "pdf",
                        "page": page_num,
                        "sheet": None,
                        "text": piece,
                    }
                )

    for tab in parsed_files.get("tabular", []):
        filename = tab["filename"]
        for sheet_obj in tab.get("sheets", []):
            sheet_name = sheet_obj["sheet"]
            cols = ", ".join(sheet_obj.get("columns", []))
            preview = sheet_obj.get("preview_rows", [])
            summary = (
                f"Sheet '{sheet_name}' | Rows: {sheet_obj.get('row_count', 0)} | "
                f"Columns: [{cols}] | Sample rows: {preview}"
            )
            for piece in _split_text_with_overlap(summary, max_chars=max_chars):
                chunk_idx += 1
                evidence.append(
                    {
                        "chunk_id": f"chk_{chunk_idx}",
                        "source_file": filename,
                        "source_type": "tabular",
                        "page": None,
                        "sheet": sheet_name,
                        "text": piece,
                    }
                )

    return evidence