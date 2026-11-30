import json
import time
from dataclasses import dataclass

import httpx
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.core.config import Settings
from app.schemas.form_map import FormFieldInput, MappedFieldResult
from app.schemas.profile import UserProfilePayload

# Canonical profile keys mapped to rich synonym phrases for TF-IDF character/word similarity.
CANONICAL_FIELD_SYNONYMS: dict[str, str] = {
    "full_name": "full name applicant name candidate name your name first last name",
    "email": "email address e-mail mail id contact email",
    "phone": "phone number mobile number contact number whatsapp telephone",
    "linkedin_url": "linkedin profile url linkedin link",
    "github_url": "github profile url portfolio repository link",
    "degree": "degree qualification education level highest degree mca btech",
    "institution": "college university institute school campus name",
    "graduation_year": "graduation year passing year batch year year of completion",
    "cgpa": "cgpa gpa percentage marks grade academic score",
    "skills": "technical skills key skills programming languages tools tech stack",
    "preferred_locations": "preferred location city current city relocation city",
    "open_to_relocate": "willing to relocate open to relocation relocate",
    "notice_period_days": "notice period joining availability how soon can you join",
}

OPEN_ENDED_HINTS = (
    "why should we hire",
    "why do you want",
    "describe",
    "tell us about",
    "capstone",
    "project",
    "cover letter",
    "summary",
    "about yourself",
    "strength",
    "challenge",
)


@dataclass
class MappingBatchResult:
    """Output of running the two-stage hybrid form mapper."""

    results: list[MappedFieldResult]
    ml_mapped_count: int
    llm_mapped_count: int
    latency_ms: float


class FieldMapperService:
    """Two-stage form mapper: Stage 1 (Scikit-learn TF-IDF) + Stage 2 (Grounded LLM)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._keys = list(CANONICAL_FIELD_SYNONYMS.keys())
        corpus = [CANONICAL_FIELD_SYNONYMS[k] for k in self._keys]
        self._vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), lowercase=True)
        self._key_matrix = self._vectorizer.fit_transform(corpus)

    async def map_fields(
        self,
        profile: UserProfilePayload,
        fields: list[FormFieldInput],
        job_title: str = "",
        company_name: str = "",
        job_description: str = "",
        voice_intent: str = "",
    ) -> MappingBatchResult:
        """Map all form fields using Stage 1 ML first, routing open-ended fields to Stage 2."""
        start = time.perf_counter()
        results: list[MappedFieldResult] = []
        open_ended_queue: list[tuple[int, FormFieldInput]] = []

        for idx, field in enumerate(fields):
            if self._is_open_ended(field):
                open_ended_queue.append((idx, field))
                results.append(
                    MappedFieldResult(
                        field_id=field.field_id,
                        mapped_value="",
                        source="unmapped",
                        confidence=0.0,
                    )
                )
                continue

            ml_result = self._match_with_ml(field, profile)
            results.append(ml_result)

        ml_count = sum(1 for r in results if r.source == "profile_ml")
        llm_count = 0

        if open_ended_queue:
            tailored_answers = await self._generate_tailored_answers(
                profile=profile,
                open_fields=[f for _, f in open_ended_queue],
                job_title=job_title,
                company_name=company_name,
                job_description=job_description,
                voice_intent=voice_intent,
            )
            for (idx, field), answer in zip(open_ended_queue, tailored_answers):
                if field.max_length and len(answer) > field.max_length:
                    answer = answer[: field.max_length - 3].rstrip() + "..."
                results[idx] = MappedFieldResult(
                    field_id=field.field_id,
                    mapped_value=answer,
                    source="llm_tailored",
                    matched_key="open_ended_tailored",
                    confidence=0.88,
                    needs_review=True,
                    reasoning="Tailored from verified profile and spoken intent.",
                )
                llm_count += 1

        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return MappingBatchResult(
            results=results,
            ml_mapped_count=ml_count,
            llm_mapped_count=llm_count,
            latency_ms=latency_ms,
        )

    def _field_text(self, field: FormFieldInput) -> str:
        """Combine DOM metadata into a single normalized query string."""
        parts = [field.label, field.name, field.placeholder, field.aria_label]
        return " ".join(p.strip() for p in parts if p and p.strip()).lower()

    def _is_open_ended(self, field: FormFieldInput) -> bool:
        """Detect free-text screening questions that require tailored prose."""
        text = self._field_text(field)
        if field.input_type.lower() == "textarea":
            return True
        return any(hint in text for hint in OPEN_ENDED_HINTS)

    def _match_with_ml(self, field: FormFieldInput, profile: UserProfilePayload) -> MappedFieldResult:
        """Stage 1: Match a standard field using TF-IDF char n-gram cosine similarity (canonical + learned)."""
        query = self._field_text(field)
        if not query:
            return MappedFieldResult(
                field_id=field.field_id,
                mapped_value="",
                source="unmapped",
                confidence=0.0,
                needs_review=True,
                reasoning="Empty field metadata.",
            )

        # Merge canonical keys with any user-specific learned custom_facts keys
        custom_keys = [k for k, v in profile.custom_facts.items() if str(v).strip()]
        if custom_keys:
            all_keys = self._keys + [f"custom:{k}" for k in custom_keys]
            all_corpus = [CANONICAL_FIELD_SYNONYMS[k] for k in self._keys] + [
                k.replace("_", " ") for k in custom_keys
            ]
            vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), lowercase=True)
            matrix = vec.fit_transform(all_corpus)
            query_vec = vec.transform([query])
        else:
            all_keys = self._keys
            matrix = self._key_matrix
            query_vec = self._vectorizer.transform([query])

        sims = cosine_similarity(query_vec, matrix).flatten()
        best_idx = int(np.argmax(sims))
        best_score = float(sims[best_idx])
        best_key = all_keys[best_idx]

        if best_score < 0.22:
            return MappedFieldResult(
                field_id=field.field_id,
                mapped_value="",
                source="unmapped",
                matched_key=best_key,
                confidence=round(best_score, 3),
                needs_review=True,
                reasoning="Low similarity score; needs manual input.",
            )

        if best_key.startswith("custom:"):
            raw_custom_key = best_key.removeprefix("custom:")
            value = str(profile.custom_facts.get(raw_custom_key, "")).strip()
            return MappedFieldResult(
                field_id=field.field_id,
                mapped_value=value,
                source="profile_ml",
                matched_key=best_key,
                confidence=round(min(best_score * 1.35, 0.99), 3),
                needs_review=best_score < 0.40,
                reasoning=f"Matched learned custom fact '{raw_custom_key}'",
            )

        value = self._extract_profile_value(profile, best_key)
        if not value:
            return MappedFieldResult(
                field_id=field.field_id,
                mapped_value="",
                source="unmapped",
                matched_key=best_key,
                confidence=round(best_score, 3),
                needs_review=True,
                reasoning=f"Matched '{best_key}', but profile has no value yet.",
            )

        return MappedFieldResult(
            field_id=field.field_id,
            mapped_value=value,
            source="profile_ml",
            matched_key=best_key,
            confidence=round(min(best_score * 1.35, 0.99), 3),
            needs_review=best_score < 0.40,
            reasoning=f"TF-IDF cosine match to '{best_key}'",
        )

    def _extract_profile_value(self, profile: UserProfilePayload, key: str) -> str:
        """Read a canonical key from UserProfilePayload as a form-ready string."""
        primary_edu = profile.education[0] if profile.education else None
        mapping: dict[str, str] = {
            "full_name": profile.full_name or "",
            "email": profile.email or "",
            "phone": profile.phone or "",
            "linkedin_url": profile.linkedin_url or "",
            "github_url": profile.github_url or "",
            "degree": primary_edu.degree if primary_edu else "",
            "institution": primary_edu.institution if primary_edu else "",
            "graduation_year": str(primary_edu.graduation_year) if primary_edu and primary_edu.graduation_year else "",
            "cgpa": primary_edu.cgpa_or_percentage or "" if primary_edu else "",
            "skills": ", ".join(profile.skills),
            "preferred_locations": ", ".join(profile.preferences.preferred_locations),
            "open_to_relocate": "Yes" if profile.preferences.open_to_relocate else "No",
            "notice_period_days": f"{profile.preferences.notice_period_days} days"
            if profile.preferences.notice_period_days > 0
            else "Immediate",
        }
        return mapping.get(key, "")

    async def _generate_tailored_answers(
        self,
        profile: UserProfilePayload,
        open_fields: list[FormFieldInput],
        job_title: str,
        company_name: str,
        job_description: str,
        voice_intent: str,
    ) -> list[str]:
        """Stage 2: Generate grounded, role-tailored answers for open-ended questions."""
        provider = self.settings.llm_provider.lower()
        if provider in {"groq", "openai"} and self.settings.llm_api_key:
            try:
                return await self._generate_with_llm(
                    profile, open_fields, job_title, company_name, job_description, voice_intent
                )
            except httpx.HTTPError:
                pass
        return [
            self._generate_grounded_fallback(profile, field, job_title, company_name, voice_intent)
            for field in open_fields
        ]

    async def _generate_with_llm(
        self,
        profile: UserProfilePayload,
        open_fields: list[FormFieldInput],
        job_title: str,
        company_name: str,
        job_description: str,
        voice_intent: str,
    ) -> list[str]:
        """Call LLM API with strict anti-hallucination grounding against the user's profile."""
        questions = [{"field_id": f.field_id, "question": self._field_text(f)} for f in open_fields]
        system_prompt = (
            "You are ApplyBol, a career copilot for Indian college students and freshers. "
            "Write concise, recruiter-ready English answers for each open-ended form question.\n"
            "STRICT RULES:\n"
            "1. Only reference skills, projects, degrees, and metrics present in the provided UserProfile JSON.\n"
            "2. Never invent companies, percentages, or tools.\n"
            "3. Adapt framing to match the target job_title and user's voice_intent.\n"
            "4. Return JSON: {\"answers\": [\"answer1\", \"answer2\", ...]} in the exact order of questions."
        )
        user_payload = {
            "job_title": job_title,
            "company_name": company_name,
            "job_description": job_description[:1200],
            "voice_intent": voice_intent,
            "user_profile": profile.model_dump(),
            "questions": questions,
        }
        headers = {
            "Authorization": f"Bearer {self.settings.llm_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.settings.llm_model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(user_payload)},
            ],
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{self.settings.llm_base_url.rstrip('/')}/chat/completions",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = json.loads(resp.json()["choices"][0]["message"]["content"])
            answers = data.get("answers", [])
            if len(answers) != len(open_fields):
                return [
                    self._generate_grounded_fallback(profile, f, job_title, company_name, voice_intent)
                    for f in open_fields
                ]
            return [str(a).strip() for a in answers]

    def _generate_grounded_fallback(
        self,
        profile: UserProfilePayload,
        field: FormFieldInput,
        job_title: str,
        company_name: str,
        voice_intent: str,
    ) -> str:
        """Deterministic grounded answer builder for mock/offline testing."""
        role = job_title or (profile.preferences.target_roles[0] if profile.preferences.target_roles else "Software Engineer")
        company_phrase = f" at {company_name}" if company_name else ""
        top_skills = ", ".join(profile.skills[:5]) if profile.skills else "Python and software engineering"
        edu_phrase = (
            f"Currently pursuing {profile.education[0].degree} at {profile.education[0].institution}"
            if profile.education
            else "As a hands-on engineering candidate"
        )

        if profile.projects:
            proj = profile.projects[0]
            tech = ", ".join(proj.tech_stack[:4]) if proj.tech_stack else top_skills
            metric = f" ({proj.impact_metrics})" if proj.impact_metrics else ""
            project_sentence = (
                f"In my project {proj.title}, I built {proj.summary.rstrip('.')} using {tech}{metric}."
            )
        else:
            project_sentence = f"I have hands-on experience building systems with {top_skills}."

        q_text = self._field_text(field)
        if "project" in q_text or "capstone" in q_text:
            intent_note = f" Tailored focus: {voice_intent}." if voice_intent else ""
            return f"{project_sentence} This aligns directly with the {role} responsibilities{company_phrase}.{intent_note}"

        return (
            f"{edu_phrase}, I bring strong practical skills in {top_skills}. "
            f"{project_sentence} I am excited to contribute to the {role} role{company_phrase} "
            f"and grow with the engineering team."
        )
