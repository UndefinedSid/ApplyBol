from typing import Literal
from pydantic import BaseModel, Field


class FormFieldInput(BaseModel):
    """Lightweight metadata for a single DOM form field extracted by the browser extension."""

    field_id: str = Field(..., description="Unique identifier for the DOM element")
    label: str = Field(default="", description="Visible label text associated with the field")
    name: str = Field(default="", description="HTML name attribute")
    placeholder: str = Field(default="", description="HTML placeholder attribute")
    aria_label: str = Field(default="", description="ARIA label if present")
    input_type: str = Field(default="text", description="HTML input type or 'textarea'/'select'")
    max_length: int | None = Field(default=None, description="Optional character limit")
    options: list[str] = Field(default_factory=list, description="Options list if select/radio")


class FormMapRequest(BaseModel):
    """Request payload for mapping a job application form using a user's profile and voice intent."""

    user_id: str = Field(..., min_length=1, max_length=64)
    job_title: str = Field(default="", description="Target job title from the active tab")
    company_name: str = Field(default="", description="Company name from the active tab")
    job_description: str = Field(default="", description="Optional job description snippet")
    voice_intent: str = Field(
        default="",
        description="Spoken instruction, e.g. 'Fill my details and tailor my ML project for this backend role'",
    )
    fields: list[FormFieldInput] = Field(..., min_length=1)


class MappedFieldResult(BaseModel):
    """Mapping result for a single form field."""

    field_id: str
    mapped_value: str
    source: Literal["profile_ml", "llm_tailored", "unmapped"]
    matched_key: str | None = None
    confidence: float = Field(..., ge=0.0, le=1.0)
    needs_review: bool = False
    reasoning: str = ""


class FormMapResponse(BaseModel):
    """Aggregated response returned to the browser extension for one-tap review & autofill."""

    user_id: str
    job_title: str
    total_fields: int
    mapped_count: int
    ml_mapped_count: int
    llm_mapped_count: int
    mapping_latency_ms: float
    results: list[MappedFieldResult]


class LearnedFieldItem(BaseModel):
    """A new or user-corrected form label -> value pair to remember for future applications."""

    label: str = Field(..., min_length=1, max_length=200)
    value: str = Field(..., min_length=1, max_length=2000)


class FormLearnRequest(BaseModel):
    """Request payload to persist newly learned form facts into the user's profile."""

    user_id: str = Field(..., min_length=1, max_length=64)
    learned_fields: list[LearnedFieldItem] = Field(..., min_length=1)


class FormLearnResponse(BaseModel):
    """Response summarizing newly learned facts saved to the user's profile."""

    user_id: str
    learned_count: int
    custom_facts: dict[str, str]
