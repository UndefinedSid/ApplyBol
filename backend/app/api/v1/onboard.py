from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.database import get_db
from app.models.profile import UserProfileDB, VoiceOnboardingLogDB
from app.schemas.profile import (
    UserProfilePayload,
    UserProfileResponse,
    VoiceOnboardResponse,
    VoiceOnboardTextRequest,
)
from app.services.asr_service import ASRService
from app.services.profile_extractor import ProfileExtractorService

router = APIRouter(prefix="/api/v1", tags=["onboarding & profile"])


def _upsert_profile_and_log(
    db: Session,
    user_id: str,
    transcript: str,
    profile: UserProfilePayload,
    asr_provider: str,
    extractor_provider: str,
    asr_latency_ms: float,
    extraction_latency_ms: float,
) -> None:
    """Create or update the user's structured profile and record latency telemetry."""
    existing = db.query(UserProfileDB).filter(UserProfileDB.user_id == user_id).first()
    profile_dict = profile.model_dump()

    if existing:
        existing.profile_json = profile_dict
        existing.raw_transcript = transcript
    else:
        db.add(
            UserProfileDB(
                user_id=user_id,
                profile_json=profile_dict,
                raw_transcript=transcript,
            )
        )

    db.add(
        VoiceOnboardingLogDB(
            user_id=user_id,
            asr_provider=asr_provider,
            extractor_provider=extractor_provider,
            asr_latency_ms=asr_latency_ms,
            extraction_latency_ms=extraction_latency_ms,
        )
    )
    db.commit()


@router.post("/onboard/voice", response_model=VoiceOnboardResponse, status_code=status.HTTP_200_OK)
async def onboard_with_voice(
    user_id: str = Form(..., min_length=1, max_length=64),
    language_hint: str | None = Form(default="hinglish"),
    audio: UploadFile = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> VoiceOnboardResponse:
    """Upload spoken Hinglish/English/regional audio to build and persist a structured profile."""
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded audio file is empty.")

    asr_service = ASRService(settings)
    asr_result = await asr_service.transcribe(
        audio_bytes=audio_bytes,
        filename=audio.filename or "audio.webm",
        language_hint=language_hint,
    )

    extractor = ProfileExtractorService(settings)
    extraction_result = await extractor.extract(asr_result.transcript, language_hint=language_hint)

    _upsert_profile_and_log(
        db=db,
        user_id=user_id,
        transcript=asr_result.transcript,
        profile=extraction_result.profile,
        asr_provider=asr_result.provider,
        extractor_provider=extraction_result.provider,
        asr_latency_ms=asr_result.latency_ms,
        extraction_latency_ms=extraction_result.latency_ms,
    )

    return VoiceOnboardResponse(
        user_id=user_id,
        transcript=asr_result.transcript,
        asr_provider=asr_result.provider,
        extractor_provider=extraction_result.provider,
        asr_latency_ms=asr_result.latency_ms,
        extraction_latency_ms=extraction_result.latency_ms,
        profile=extraction_result.profile,
    )


@router.post("/onboard/text", response_model=VoiceOnboardResponse, status_code=status.HTTP_200_OK)
async def onboard_with_text(
    payload: VoiceOnboardTextRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> VoiceOnboardResponse:
    """Convert a Hinglish/English transcript directly into a structured profile (great for testing)."""
    extractor = ProfileExtractorService(settings)
    extraction_result = await extractor.extract(payload.transcript, language_hint=payload.language_hint)

    _upsert_profile_and_log(
        db=db,
        user_id=payload.user_id,
        transcript=payload.transcript,
        profile=extraction_result.profile,
        asr_provider="text_input",
        extractor_provider=extraction_result.provider,
        asr_latency_ms=0.0,
        extraction_latency_ms=extraction_result.latency_ms,
    )

    return VoiceOnboardResponse(
        user_id=payload.user_id,
        transcript=payload.transcript,
        asr_provider="text_input",
        extractor_provider=extraction_result.provider,
        asr_latency_ms=0.0,
        extraction_latency_ms=extraction_result.latency_ms,
        profile=extraction_result.profile,
    )


@router.get("/profile/{user_id}", response_model=UserProfileResponse)
def get_profile(user_id: str, db: Session = Depends(get_db)) -> UserProfileResponse:
    """Fetch a stored user profile by user_id."""
    record = db.query(UserProfileDB).filter(UserProfileDB.user_id == user_id).first()
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Profile '{user_id}' not found.")

    return UserProfileResponse(
        user_id=record.user_id,
        profile=UserProfilePayload.model_validate(record.profile_json),
        raw_transcript=record.raw_transcript,
        updated_at=record.updated_at,
    )


@router.put("/profile/{user_id}", response_model=UserProfileResponse)
def update_profile(
    user_id: str,
    profile: UserProfilePayload,
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    """Allow one-tap user edits/corrections to their structured profile."""
    record = db.query(UserProfileDB).filter(UserProfileDB.user_id == user_id).first()
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Profile '{user_id}' not found.")

    record.profile_json = profile.model_dump()
    db.commit()
    db.refresh(record)

    return UserProfileResponse(
        user_id=record.user_id,
        profile=UserProfilePayload.model_validate(record.profile_json),
        raw_transcript=record.raw_transcript,
        updated_at=record.updated_at,
    )
