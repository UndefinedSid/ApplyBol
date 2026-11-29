import asyncio
import json
from dataclasses import dataclass

from app.core.config import Settings
from app.schemas.form_map import FormFieldInput
from app.schemas.profile import EducationItem, Preferences, ProjectItem, UserProfilePayload
from app.services.field_mapper import FieldMapperService


@dataclass
class EvalCase:
    """Labeled form field test case representing real-world portal variations."""

    portal: str
    field: FormFieldInput
    expected_source: str
    expected_key: str


EVAL_DATASET: list[EvalCase] = [
    EvalCase("Google Forms", FormFieldInput(field_id="g1", label="Your Full Name"), "profile_ml", "full_name"),
    EvalCase("Google Forms", FormFieldInput(field_id="g2", label="Email ID"), "profile_ml", "email"),
    EvalCase("Google Forms", FormFieldInput(field_id="g3", label="Contact / WhatsApp Number"), "profile_ml", "phone"),
    EvalCase("Superset", FormFieldInput(field_id="s1", label="College / University Name"), "profile_ml", "institution"),
    EvalCase("Superset", FormFieldInput(field_id="s2", label="Current CGPA / Percentage"), "profile_ml", "cgpa"),
    EvalCase("Superset", FormFieldInput(field_id="s3", label="Passing Year / Batch"), "profile_ml", "graduation_year"),
    EvalCase("Workday", FormFieldInput(field_id="w1", label="Highest Degree / Qualification"), "profile_ml", "degree"),
    EvalCase("Workday", FormFieldInput(field_id="w2", label="LinkedIn Profile URL"), "profile_ml", "linkedin_url"),
    EvalCase("Workday", FormFieldInput(field_id="w3", label="GitHub Repository / Portfolio Link"), "profile_ml", "github_url"),
    EvalCase("Workday", FormFieldInput(field_id="w4", label="Willing to relocate?"), "profile_ml", "open_to_relocate"),
    EvalCase("LinkedIn", FormFieldInput(field_id="l1", label="Preferred City / Location"), "profile_ml", "preferred_locations"),
    EvalCase("LinkedIn", FormFieldInput(field_id="l2", label="Notice Period / Joining Availability"), "profile_ml", "notice_period_days"),
    EvalCase("LinkedIn", FormFieldInput(field_id="l3", label="Key Technical Skills"), "profile_ml", "skills"),
    EvalCase(
        "Google Forms",
        FormFieldInput(field_id="g4", label="Why should we hire you?", input_type="textarea"),
        "llm_tailored",
        "open_ended_tailored",
    ),
    EvalCase(
        "Workday",
        FormFieldInput(field_id="w5", label="Describe your capstone project", input_type="textarea"),
        "llm_tailored",
        "open_ended_tailored",
    ),
]


SAMPLE_PROFILE = UserProfilePayload(
    full_name="Siddharth Kumar",
    email="iamsid0654@gmail.com",
    phone="+91 7277401306",
    linkedin_url="https://linkedin.com/in/siddharth",
    github_url="https://github.com/UndefinedSid",
    skills=["Python", "FastAPI", "Docker", "GitHub Actions", "PyTorch", "LLMs"],
    education=[
        EducationItem(
            degree="MCA",
            institution="MANIT Bhopal",
            graduation_year=2027,
            cgpa_or_percentage="7.88",
        )
    ],
    projects=[
        ProjectItem(
            title="PipelineIQ",
            summary="AI-powered CI/CD failure triage assistant",
            tech_stack=["Python", "FastAPI", "Docker", "GitHub Actions", "LLMs"],
            impact_metrics="Reduced MTTT from 20 minutes to 30 seconds",
        )
    ],
    preferences=Preferences(
        target_roles=["AI/ML Engineer", "DevOps Engineer"],
        preferred_locations=["Bengaluru", "Pune", "Remote"],
        open_to_relocate=True,
        notice_period_days=0,
    ),
)


async def run_benchmark() -> dict:
    """Evaluate Stage-1 ML & Stage-2 routing accuracy and latency."""
    settings = Settings(llm_provider="mock", asr_provider="mock")
    mapper = FieldMapperService(settings)

    fields = [case.field for case in EVAL_DATASET]
    batch = await mapper.map_fields(
        profile=SAMPLE_PROFILE,
        fields=fields,
        job_title="AI/ML & DevOps Engineer",
        company_name="ApplyBol Eval",
        voice_intent="Highlight PipelineIQ and FastAPI/Docker experience",
    )

    correct = 0
    details = []
    for case, res in zip(EVAL_DATASET, batch.results):
        is_match = res.source == case.expected_source and res.matched_key == case.expected_key
        if is_match:
            correct += 1
        details.append(
            {
                "portal": case.portal,
                "label": case.field.label,
                "expected": f"{case.expected_source}:{case.expected_key}",
                "predicted": f"{res.source}:{res.matched_key}",
                "confidence": res.confidence,
                "correct": is_match,
            }
        )

    total = len(EVAL_DATASET)
    accuracy = round((correct / total) * 100, 2)
    return {
        "total_cases": total,
        "correct": correct,
        "accuracy_pct": accuracy,
        "ml_routed": batch.ml_mapped_count,
        "llm_routed": batch.llm_mapped_count,
        "total_latency_ms": batch.latency_ms,
        "avg_latency_per_field_ms": round(batch.latency_ms / total, 3),
        "details": details,
    }


if __name__ == "__main__":
    report = asyncio.run(run_benchmark())
    print(json.dumps(report, indent=2))
    assert report["accuracy_pct"] >= 85.0, f"Benchmark accuracy dropped below 85%: {report['accuracy_pct']}%"
