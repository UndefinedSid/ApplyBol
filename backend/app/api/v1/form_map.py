import json
import re
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.database import get_db
from app.models.profile import FormMappingLogDB, UserProfileDB
from app.schemas.form_map import (
    FormFieldInput,
    FormLearnRequest,
    FormLearnResponse,
    FormMapRequest,
    FormMapResponse,
)
from app.schemas.profile import UserProfilePayload
from app.services.asr_service import ASRService
from app.services.field_mapper import FieldMapperService

router = APIRouter(prefix="/api/v1/form", tags=["form-mapping"])


def _load_user_profile(db: Session, user_id: str) -> UserProfilePayload:
    """Fetch and validate a user's stored profile or raise 404."""
    record = db.query(UserProfileDB).filter(UserProfileDB.user_id == user_id).first()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Profile '{user_id}' not found. Complete voice onboarding first.",
        )
    return UserProfilePayload.model_validate(record.profile_json)


def _log_mapping_run(
    db: Session,
    user_id: str,
    job_title: str,
    total_fields: int,
    ml_mapped_count: int,
    llm_mapped_count: int,
    mapping_latency_ms: float,
) -> None:
    """Persist Stage-1 ML vs Stage-2 LLM telemetry for evaluation."""
    db.add(
        FormMappingLogDB(
            user_id=user_id,
            job_title=job_title[:128],
            total_fields=total_fields,
            ml_mapped_count=ml_mapped_count,
            llm_mapped_count=llm_mapped_count,
            mapping_latency_ms=mapping_latency_ms,
        )
    )
    db.commit()


@router.post("/map", response_model=FormMapResponse, status_code=status.HTTP_200_OK)
async def map_form_fields(
    payload: FormMapRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FormMapResponse:
    """Map active form fields to a user's profile and tailor open-ended answers."""
    profile = _load_user_profile(db, payload.user_id)
    mapper = FieldMapperService(settings)
    batch = await mapper.map_fields(
        profile=profile,
        fields=payload.fields,
        job_title=payload.job_title,
        company_name=payload.company_name,
        job_description=payload.job_description,
        voice_intent=payload.voice_intent,
    )

    _log_mapping_run(
        db=db,
        user_id=payload.user_id,
        job_title=payload.job_title,
        total_fields=len(payload.fields),
        ml_mapped_count=batch.ml_mapped_count,
        llm_mapped_count=batch.llm_mapped_count,
        mapping_latency_ms=batch.latency_ms,
    )

    mapped_count = sum(1 for r in batch.results if r.source != "unmapped")
    return FormMapResponse(
        user_id=payload.user_id,
        job_title=payload.job_title,
        total_fields=len(payload.fields),
        mapped_count=mapped_count,
        ml_mapped_count=batch.ml_mapped_count,
        llm_mapped_count=batch.llm_mapped_count,
        mapping_latency_ms=batch.latency_ms,
        results=batch.results,
    )


@router.post("/map-voice", response_model=FormMapResponse, status_code=status.HTTP_200_OK)
async def map_form_with_voice(
    user_id: str = Form(..., min_length=1, max_length=64),
    job_title: str = Form(default=""),
    company_name: str = Form(default=""),
    job_description: str = Form(default=""),
    fields_json: str = Form(..., description="JSON array of FormFieldInput objects"),
    language_hint: str | None = Form(default="hinglish"),
    audio: UploadFile = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FormMapResponse:
    """Transcribe live floating-mic voice intent and map the active form in one call."""
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded audio file is empty.")

    try:
        raw_fields = json.loads(fields_json)
        fields = [FormFieldInput.model_validate(item) for item in raw_fields]
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid fields_json payload: {exc}",
        ) from exc

    profile = _load_user_profile(db, user_id)

    asr_service = ASRService(settings)
    asr_result = await asr_service.transcribe(
        audio_bytes=audio_bytes,
        filename=audio.filename or "intent.webm",
        language_hint=language_hint,
    )

    mapper = FieldMapperService(settings)
    batch = await mapper.map_fields(
        profile=profile,
        fields=fields,
        job_title=job_title,
        company_name=company_name,
        job_description=job_description,
        voice_intent=asr_result.transcript,
    )

    _log_mapping_run(
        db=db,
        user_id=user_id,
        job_title=job_title,
        total_fields=len(fields),
        ml_mapped_count=batch.ml_mapped_count,
        llm_mapped_count=batch.llm_mapped_count,
        mapping_latency_ms=batch.latency_ms,
    )

    mapped_count = sum(1 for r in batch.results if r.source != "unmapped")
    return FormMapResponse(
        user_id=user_id,
        job_title=job_title,
        total_fields=len(fields),
        mapped_count=mapped_count,
        ml_mapped_count=batch.ml_mapped_count,
        llm_mapped_count=batch.llm_mapped_count,
        mapping_latency_ms=batch.latency_ms,
        results=batch.results,
    )


def _normalize_fact_key(label: str) -> str:
    """Convert a form label like 'Expected CTC (LPA)' into a clean key 'expected_ctc_lpa'."""
    cleaned = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
    return cleaned[:80] or "custom_field"


@router.post("/learn", response_model=FormLearnResponse, status_code=status.HTTP_200_OK)
def learn_from_form(
    payload: FormLearnRequest,
    db: Session = Depends(get_db),
) -> FormLearnResponse:
    """Persist new or user-edited form answers so future forms auto-fill them."""
    record = db.query(UserProfileDB).filter(UserProfileDB.user_id == payload.user_id).first()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Profile '{payload.user_id}' not found. Complete onboarding first.",
        )

    profile = UserProfilePayload.model_validate(record.profile_json)
    learned_count = 0
    for item in payload.learned_fields:
        key = _normalize_fact_key(item.label)
        val = item.value.strip()
        if not val:
            continue
        profile.custom_facts[key] = val
        learned_count += 1

    record.profile_json = profile.model_dump()
    db.commit()

    return FormLearnResponse(
        user_id=payload.user_id,
        learned_count=learned_count,
        custom_facts=profile.custom_facts,
    )
