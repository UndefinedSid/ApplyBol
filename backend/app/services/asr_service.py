import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.core.config import Settings


@dataclass
class ASRResult:
    """Result returned by the speech-to-text provider."""

    transcript: str
    provider: str
    latency_ms: float


class ASRService:
    """Pluggable speech-to-text service supporting Mock, Groq Whisper, and local faster-whisper."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "audio.webm",
        language_hint: str | None = None,
    ) -> ASRResult:
        """Transcribe uploaded audio bytes into text and record latency."""
        start = time.perf_counter()
        provider = self.settings.asr_provider.lower()

        if provider == "groq" and self.settings.groq_api_key:
            transcript = await self._transcribe_groq(audio_bytes, filename, language_hint)
            used_provider = "groq"
        elif provider == "faster_whisper":
            transcript = self._transcribe_local_whisper(audio_bytes, filename, language_hint)
            used_provider = "faster_whisper"
        else:
            transcript = (
                "Hi, mera naam Siddharth Kumar hai. Main MANIT Bhopal se MCA kar raha hoon, "
                "2027 mein graduate hounga aur mera CGPA 7.88 hai. Mujhe Python, FastAPI, Docker, "
                "GitHub Actions, PyTorch aur LLMs aate hain. Maine PipelineIQ banaya jo CI/CD failures "
                "triage karta hai aur MTTT 20 minutes se 30 seconds pe laya. Main AI/ML aur DevOps "
                "Engineer roles ke liye Bengaluru, Pune ya Remote relocate karne ke liye open hoon."
            )
            used_provider = "mock"

        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return ASRResult(transcript=transcript, provider=used_provider, latency_ms=latency_ms)

    async def _transcribe_groq(
        self,
        audio_bytes: bytes,
        filename: str,
        language_hint: str | None,
    ) -> str:
        """Call Groq's OpenAI-compatible Whisper endpoint for fast Hinglish/English ASR."""
        headers = {"Authorization": f"Bearer {self.settings.groq_api_key}"}
        data: dict[str, str] = {"model": self.settings.groq_asr_model}
        if language_hint and language_hint.lower() in {"en", "hi"}:
            data["language"] = language_hint.lower()

        files = {"file": (filename, audio_bytes, "audio/webm")}
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers=headers,
                data=data,
                files=files,
            )
            response.raise_for_status()
            return response.json().get("text", "").strip()

    def _transcribe_local_whisper(
        self,
        audio_bytes: bytes,
        filename: str,
        language_hint: str | None,
    ) -> str:
        """Run local faster-whisper inference if installed in the environment."""
        try:
            from faster_whisper import WhisperModel  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "faster-whisper is not installed. Install it or set ASR_PROVIDER=groq/mock."
            ) from exc

        suffix = Path(filename).suffix or ".webm"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:
            tmp.write(audio_bytes)
            tmp.flush()
            model = WhisperModel(self.settings.whisper_model_size, device="cpu", compute_type="int8")
            lang = language_hint if language_hint in {"en", "hi"} else None
            segments, _ = model.transcribe(tmp.name, language=lang, beam_size=5)
            return " ".join(seg.text.strip() for seg in segments).strip()
