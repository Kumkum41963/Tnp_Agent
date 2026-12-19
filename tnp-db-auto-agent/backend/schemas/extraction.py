from typing import Literal

from pydantic import BaseModel, Field


class SourceCitation(BaseModel):
    chunk_id: str
    source_file: str
    source_type: Literal["pdf", "tabular", "text"]
    page: int | None = None
    sheet: str | None = None
    quote: str = ""


class ConflictItem(BaseModel):
    field: str
    values: list[str] = Field(default_factory=list)
    sources: list[SourceCitation] = Field(default_factory=list)
    resolution_note: str | None = None


class FormFieldSpec(BaseModel):
    label: str
    field_type: Literal[
        "short_text", "paragraph", "dropdown", "checkbox", "number", "email", "date"
    ] = "short_text"
    required: bool = True
    options: list[str] = Field(default_factory=list)
    citations: list[SourceCitation] = Field(default_factory=list)


class ExtractedRequirements(BaseModel):
    company_name: str | None = None
    role_title: str | None = None
    eligible_branches: list[str] = Field(default_factory=list)
    min_cgpa: float | None = None
    ctc_or_stipend: str | None = None
    location: str | None = None
    deadline: str | None = None
    highlights: list[str] = Field(default_factory=list)
    form_fields: list[FormFieldSpec] = Field(default_factory=list)
    citations: list[SourceCitation] = Field(default_factory=list)
    conflicts: list[ConflictItem] = Field(default_factory=list)