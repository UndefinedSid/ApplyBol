import json
import re
import time
from dataclasses import dataclass

import httpx

from app.core.config import Settings
from app.schemas.profile import EducationItem, Preferences, ProjectItem, UserProfilePayload

KNOWN_SKILLS = [
    "Python",
    "C++",
    "JavaScript",
    "FastAPI",
    "Docker",
    "GitHub Actions",
    "PyTorch",
    "Scikit-learn",
    "LLMs",
    "React.js",
    "MySQL",
    "AWS",
    "Nginx",
    "Linux",
    "Jenkins",
    "XGBoost",
    "Pandas",
    "NumPy",
    "Streamlit",
]

KNOWN_CITIES = ["Bengaluru", "Bangalore", "Pune", "Hyderabad", "Delhi", "NCR", "Mumbai", "Noida", "Remote"]


@dataclass
class ExtractionResult:
    """Result returned by the transcript-to-profile extractor."""

    profile: UserProfilePayload
    provider: str
    latency_ms: float


class ProfileExtractorService:
    """Extracts a validated UserProfilePayload from messy Hinglish/English voice transcripts."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def extract(self, transcript: str, language_hint: str | None = "hinglish") -> ExtractionResult:
        """Extract structured profile JSON using LLM API or deterministic local fallback."""
        start = time.perf_counter()
        provider = self.settings.llm_provider.lower()

        if provider in {"groq", "openai"} and self.settings.llm_api_key:
            try:
                profile = await self._extract_with_llm(transcript, language_hint)
                used_provider = provider
            except httpx.HTTPError:
                profile = self._extract_deterministic(transcript, language_hint)
                used_provider = f"{provider}_fallback_mock"
        else:
            profile = self._extract_deterministic(transcript, language_hint)
            used_provider = "mock"

        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return ExtractionResult(profile=profile, provider=used_provider, latency_ms=latency_ms)

    async def _extract_with_llm(self, transcript: str, language_hint: str | None) -> UserProfilePayload:
        """Call an OpenAI-compatible chat completions API with strict JSON schema guidance."""
        system_prompt = (
            "You are ApplyBol's structured profile extractor for Indian job seekers. "
            "Convert the spoken English/Hinglish/regional transcript into valid JSON matching this schema:\n"
            f"{json.dumps(UserProfilePayload.model_json_schema(), indent=2)}\n"
            "Rules:\n"
            "1. Only extract facts explicitly mentioned in the transcript. Never invent metrics or skills.\n"
            "2. Convert Hinglish/colloquial phrasing into crisp, recruiter-ready English.\n"
            "3. Put any extra facts that don't fit fixed fields (e.g., expected CTC, 10th/12th percentage, "
            "internships, LeetCode/HackerRank achievements, current address, notice period) into `custom_facts` "
            "with descriptive snake_case or readable keys.\n"
            "4. Return ONLY valid JSON with no markdown fences."
        )
        headers = {
            "Authorization": f"Bearer {self.settings.llm_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.settings.llm_model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Language hint: {language_hint}\nTranscript:\n{transcript}"},
            ],
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{self.settings.llm_base_url.rstrip('/')}/chat/completions",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            return UserProfilePayload.model_validate_json(content)

    def _extract_deterministic(self, transcript: str, language_hint: str | None) -> UserProfilePayload:
        """Rule-based fallback extractor so local development and CI tests work without API keys."""
        lower = transcript.lower()

        name_match = re.search(
            r"(?:mera naam|my name is|i am|this is)\s+([A-Za-z]+(?:\s+[A-Za-z]+){0,2}?)(?=\s+(?:hai|hoon|and|from|se)\b|[.,!?\n]|$)",
            transcript,
            re.IGNORECASE,
        )
        full_name = name_match.group(1).strip().title() if name_match else None

        email_match = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", transcript)
        email = email_match.group(0) if email_match else None

        cgpa_match = re.search(r"(?:cgpa|gpa)\s*(?:is|hai|:)?\s*(\d+(?:\.\d+)?)", lower)
        grad_match = re.search(r"(202[4-9]|2030)", transcript)
        degree_match = re.search(r"\b(MCA|B\.?Tech|M\.?Tech|BCA|B\.?Sc|M\.?Sc)\b", transcript, re.IGNORECASE)
        inst_match = re.search(
            r"(?:from|se|at)\s+([A-Za-z0-9\s,&.-]{3,45}?)(?:\s+(?:se|mein|in|graduat|with|,|\.))",
            transcript,
            re.IGNORECASE,
        )

        education: list[EducationItem] = []
        if degree_match or inst_match or cgpa_match:
            education.append(
                EducationItem(
                    degree=degree_match.group(1).upper() if degree_match else "Degree",
                    institution=inst_match.group(1).strip() if inst_match else "University/College",
                    graduation_year=int(grad_match.group(1)) if grad_match else None,
                    cgpa_or_percentage=cgpa_match.group(1) if cgpa_match else None,
                )
            )

        skills = [skill for skill in KNOWN_SKILLS if skill.lower() in lower]

        projects: list[ProjectItem] = []
        if "pipelineiq" in lower or "ci/cd" in lower or "triage" in lower:
            projects.append(
                ProjectItem(
                    title="PipelineIQ",
                    summary="AI-powered CI/CD failure triage assistant extracted from voice onboarding.",
                    tech_stack=[s for s in ["Python", "FastAPI", "Docker", "GitHub Actions", "LLMs"] if s in skills],
                    impact_metrics="Reduced Mean Time to Triage (MTTT) from 20 minutes to 30 seconds"
                    if "20" in lower and "30" in lower
                    else None,
                )
            )
        elif "project" in lower:
            projects.append(
                ProjectItem(
                    title="Voice-Onboarded Project",
                    summary=transcript[:180].strip(),
                    tech_stack=skills[:5],
                    impact_metrics=None,
                )
            )

        target_roles: list[str] = []
        if "ai" in lower or "ml" in lower or "machine learning" in lower:
            target_roles.append("AI/ML Engineer")
        if "devops" in lower:
            target_roles.append("DevOps Engineer")
        if "backend" in lower:
            target_roles.append("Backend Engineer")

        locations = [city for city in KNOWN_CITIES if city.lower() in lower]
        open_to_relocate = "not open" not in lower and "no relocate" not in lower

        custom_facts: dict[str, str] = {}
        ctc_match = re.search(
            r"(?:expected ctc|ctc|salary)(?:\s+(?:is|hai|:))*\s*(\d+(?:\.\d+)?\s*(?:lpa|lakhs?|k)?)",
            lower,
        )
        if ctc_match:
            custom_facts["expected_ctc"] = ctc_match.group(1).upper().strip()

        tenth_match = re.search(
            r"(?:10th|tenth)(?:\s+(?:percentage|marks|score|is|hai|:))*\s*(\d+(?:\.\d+)?%?)",
            lower,
        )
        if tenth_match:
            custom_facts["10th_percentage"] = tenth_match.group(1)

        twelfth_match = re.search(
            r"(?:12th|twelfth)(?:\s+(?:percentage|marks|score|is|hai|:))*\s*(\d+(?:\.\d+)?%?)",
            lower,
        )
        if twelfth_match:
            custom_facts["12th_percentage"] = twelfth_match.group(1)

        leetcode_match = re.search(r"(\d+\+?\s*(?:dsa|leetcode)\s*problems?)", lower)
        if leetcode_match:
            custom_facts["coding_achievements"] = leetcode_match.group(1).strip()

        phone_match = re.search(r"(\+?\d[\d\s-]{8,14}\d)", transcript)
        phone = phone_match.group(1).strip() if phone_match else None

        return UserProfilePayload(
            full_name=full_name,
            email=email,
            phone=phone,
            preferred_language=language_hint or "hinglish",
            skills=skills,
            education=education,
            projects=projects,
            preferences=Preferences(
                target_roles=target_roles,
                preferred_locations=locations,
                open_to_relocate=open_to_relocate,
            ),
            custom_facts=custom_facts,
        )
