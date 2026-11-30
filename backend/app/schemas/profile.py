from datetime import datetime
from pydantic import BaseModel, Field


class EducationItem(BaseModel):
    """Structured academic background entry."""

    degree: str = Field(..., description="Degree name, e.g., MCA, B.Tech CSE")
    institution: str = Field(..., description="College or university name")
    graduation_year: int | None = Field(None, description="Expected or actual graduation year")
    cgpa_or_percentage: str | None = Field(None, description="CGPA or percentage score")


class ProjectItem(BaseModel):
    """Structured project story used for role-specific tailoring."""

    title: str = Field(..., description="Project title")
    summary: str = Field(..., description="One-line summary of what was built")
    tech_stack: list[str] = Field(default_factory=list, description="Technologies used")
    impact_metrics: str | None = Field(None, description="Measurable outcome or metric")


class Preferences(BaseModel):
    """Job search and relocation preferences."""

    target_roles: list[str] = Field(default_factory=list, description="Target job titles")
    preferred_locations: list[str] = Field(default_factory=list, description="Preferred cities or Remote")
    open_to_relocate: bool = Field(True, description="Whether willing to relocate")
    notice_period_days: int = Field(0, description="Notice period in days (0 for immediate/fresher)")


class UserProfilePayload(BaseModel):
    """Canonical structured profile extracted from voice onboarding."""

    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    linkedin_url: str | None = None
    github_url: str | None = None
    preferred_language: str = Field(
        default="hinglish",
        description="Primary spoken language during onboarding (english, hinglish, hindi, etc.)",
    )
    skills: list[str] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    preferences: Preferences = Field(default_factory=Preferences)
    custom_facts: dict[str, str] = Field(
        default_factory=dict,
        description="Flexible key-value memory for extra onboarding details and facts learned from forms",
    )


class UserProfileResponse(BaseModel):
    """API response model for a stored user profile."""

    user_id: str
    profile: UserProfilePayload
    raw_transcript: str | None = None
    updated_at: datetime


class VoiceOnboardTextRequest(BaseModel):
    """Request body for text/transcript-based onboarding (useful for testing without audio)."""

    user_id: str = Field(..., min_length=1, max_length=64)
    transcript: str = Field(..., min_length=10, description="Spoken Hinglish/English/regional transcript")
    language_hint: str | None = Field(default="hinglish")


class VoiceOnboardResponse(BaseModel):
    """Response returned after voice or transcript onboarding."""

    user_id: str
    transcript: str
    asr_provider: str
    extractor_provider: str
    asr_latency_ms: float
    extraction_latency_ms: float
    profile: UserProfilePayload
