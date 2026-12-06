"""Phase 4 Stage 3 Slice 4: persistent grounded interview briefs."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.integrations.llm_provider import (
    AIProviderUnavailableError,
    StructuredLLMResponse,
)
from app.main import create_app
from app.models.interview import InterviewBriefModel, InterviewSessionModel
from app.models.job import Base
from app.schemas.interview import (
    InterviewBriefDraft,
    InterviewBriefGenerateRequest,
    InterviewBriefUpdate,
    LikelyQuestion,
    StarStory,
)
from app.services.interview_prep_service import (
    BriefConflictError,
    BriefDailyLimitError,
    BriefGenerationBusyError,
    BriefNotEligibleError,
    InterviewPrepService,
    reset_generation_guard,
)
from tests.test_application_timeline import _seed_app


class _UnavailableProvider:
    name = "unavailable"

    def is_available(self) -> bool:
        return False

    def complete_structured(self, **_kwargs):
        raise AIProviderUnavailableError("not configured")


class _DraftProvider:
    name = "draft"

    def __init__(self, draft: InterviewBriefDraft) -> None:
        self._draft = draft

    def is_available(self) -> bool:
        return True

    def complete_structured(self, *, response_schema, **_kwargs):
        return StructuredLLMResponse(
            parsed=response_schema(**self._draft.model_dump()),
            raw_text="{}",
            model="fake-model",
            tokens_in=120,
            tokens_out=80,
            estimated_cost_usd=0.002,
        )


class _FailingRefreshProvider:
    name = "failing"

    def is_available(self) -> bool:
        return True

    def complete_structured(self, **_kwargs):
        raise AIProviderUnavailableError("provider down")


class _NeverCallProvider:
    name = "never-call"

    def is_available(self) -> bool:
        return True

    def complete_structured(self, **_kwargs):
        raise AssertionError("The provider must not be called by a read")


class _CapturingProvider(_DraftProvider):
    name = "capturing"

    def __init__(self, draft: InterviewBriefDraft) -> None:
        super().__init__(draft)
        self.prompts: list[str] = []

    def complete_structured(self, *, system_prompt: str, user_prompt: str, **kwargs):
        self.prompts.append(user_prompt)
        return super().complete_structured(
            system_prompt=system_prompt, user_prompt=user_prompt, **kwargs
        )


class _BlockingProvider(_DraftProvider):
    name = "blocking"

    def __init__(self, draft: InterviewBriefDraft) -> None:
        super().__init__(draft)
        self.started = threading.Event()
        self.release = threading.Event()

    def complete_structured(self, **kwargs):
        self.started.set()
        assert self.release.wait(timeout=10), "test did not release the blocking provider"
        return super().complete_structured(**kwargs)


@pytest.fixture(autouse=True)
def _reset_guard() -> None:
    reset_generation_guard()


def _seed(db: Session, *, status: str = "applied_manually", sid: str = "prep-1"):
    app_rec, _ = _seed_app(db, status=status, sid=sid)
    db.flush()
    return app_rec


def _profile_ref(db: Session) -> str:
    from app.services.profile_service import ProfileService

    profile = ProfileService(db).get_or_seed_profile()
    for exp in profile.experiences:
        if exp.verification_status != "rejected":
            return f"experience:{exp.id}"
    for project in profile.projects:
        if project.verification_status != "rejected":
            return f"project:{project.id}"
    raise AssertionError("test profile has no evidence")


def _verified_refs(db: Session) -> set[str]:
    from app.services.profile_service import ProfileService

    profile = ProfileService(db).get_or_seed_profile()
    return {
        *(f"experience:{e.id}" for e in profile.experiences if e.verification_status != "rejected"),
        *(f"project:{p.id}" for p in profile.projects if p.verification_status != "rejected"),
        *(f"claim:{c.id}" for c in profile.claims if c.verification_status != "rejected"),
        *(
            f"skill:{s.name.lower()}"
            for s in profile.skills
            if s.verification_status in {"cv_stated", "user_confirmed"}
        ),
    }


def _good_draft(db: Session) -> InterviewBriefDraft:
    ref = _profile_ref(db)
    return InterviewBriefDraft(
        likely_questions=[
            LikelyQuestion(
                question="Why this role?",
                category="motivation",
                why_asked="Fit.",
                answer_outline="Use verified facts.",
            )
        ],
        star_stories=[
            StarStory(
                question="Tell me about a delivery you owned.",
                situation="A verified role.",
                task="Deliver the work.",
                action="I did the documented work.",
                result="It shipped.",
                evidence_refs=[ref],
            )
        ],
        questions_to_ask=["What are the first-90-day priorities?"],
        prep_checklist=["Review the job description."],
    )


def test_fallback_persists_one_row_with_grounded_stories(db_session: Session) -> None:
    app_rec = _seed(db_session)
    service = InterviewPrepService(db_session, llm_provider=_UnavailableProvider())

    out = service.generate(app_rec.id)
    db_session.flush()

    assert out.analysis_mode == "deterministic_fallback"
    assert out.ai_status == "unavailable"
    assert len(out.likely_questions) >= 8
    assert len(out.star_stories) >= 2
    assert out.prep_checklist
    assert out.is_stale is False
    assert out.generated_at is not None

    from app.services.profile_service import ProfileService

    profile = ProfileService(db_session).get_or_seed_profile()
    allowed = {
        *(f"experience:{e.id}" for e in profile.experiences if e.verification_status != "rejected"),
        *(f"project:{p.id}" for p in profile.projects if p.verification_status != "rejected"),
        *(f"claim:{c.id}" for c in profile.claims if c.verification_status != "rejected"),
        *(
            f"skill:{s.name.lower()}"
            for s in profile.skills
            if s.verification_status in {"cv_stated", "user_confirmed"}
        ),
    }
    for story in out.star_stories:
        assert story.evidence_refs
        assert all(ref in allowed for ref in story.evidence_refs)

    rows = db_session.scalars(select(InterviewBriefModel)).all()
    assert len(rows) == 1
    assert rows[0].application_id == app_rec.id


def test_ineligible_status_is_rejected_without_creating_a_row(db_session: Session) -> None:
    app_rec = _seed(db_session, status="ready_for_review")
    service = InterviewPrepService(db_session, llm_provider=_UnavailableProvider())

    with pytest.raises(BriefNotEligibleError) as exc:
        service.generate(app_rec.id)
    assert "applied_manually" in str(exc.value)
    assert service.get_row(app_rec.id) is None
    assert app_rec.status == "ready_for_review"


def test_brief_update_rejects_unknown_fields_and_over_length_notes() -> None:
    with pytest.raises(ValidationError):
        InterviewBriefUpdate(company_notes="x" * 20001)
    with pytest.raises(ValidationError):
        InterviewBriefUpdate(unexpected_field="nope")


def test_ai_draft_round_trips_and_patch_persists_manual_fields(db_session: Session) -> None:
    app_rec = _seed(db_session, sid="prep-2")
    service = InterviewPrepService(
        db_session, llm_provider=_DraftProvider(_good_draft(db_session))
    )
    out = service.generate(app_rec.id)
    db_session.flush()

    assert out.analysis_mode == "ai_assisted"
    assert out.ai_status == "ok"
    assert out.model_used == "fake-model"
    assert out.tokens_in == 120
    assert out.tokens_out == 80
    assert out.estimated_cost_usd == pytest.approx(0.002)
    assert out.likely_questions[0].answer_outline == "Use verified facts."
    assert out.star_stories[0].evidence_refs
    assert out.truthfulness_checks["passed"] is True

    item_id = out.prep_checklist[0].id
    patched = service.update_brief(
        app_rec.id,
        InterviewBriefUpdate(
            company_notes="They use Python.",
            logistics_notes="Video call at 10:00.",
            checklist_done={item_id: True},
        ),
    )
    db_session.flush()
    assert patched.company_notes == "They use Python."
    assert patched.logistics_notes == "Video call at 10:00."
    assert patched.prep_checklist[0].done is True

    reloaded = service.read_brief(app_rec.id)
    assert reloaded.company_notes == "They use Python."
    assert reloaded.prep_checklist[0].done is True

    cleared = service.update_brief(app_rec.id, InterviewBriefUpdate(company_notes=None))
    assert cleared.company_notes is None


def test_hallucinated_story_is_dropped_and_recorded(db_session: Session) -> None:
    app_rec = _seed(db_session, sid="prep-3")
    draft = _good_draft(db_session)
    draft.star_stories.append(
        StarStory(
            question="Tell me about your Google role.",
            situation="At Google.",
            task="Led everything.",
            action="Did it all.",
            result="Huge impact.",
            evidence_refs=["experience:not-a-real-id"],
        )
    )
    service = InterviewPrepService(db_session, llm_provider=_DraftProvider(draft))
    out = service.generate(app_rec.id)

    assert len(out.star_stories) == 1
    assert out.truthfulness_checks["stories_checked"] == 2
    assert out.truthfulness_checks["stories_kept"] == 1
    dropped = out.truthfulness_checks["dropped_stories"]
    assert dropped[0]["question"] == "Tell me about your Google role."


def test_user_notes_never_enter_model_prompt_and_all_retained_refs_resolve(
    db_session: Session,
) -> None:
    app_rec = _seed(db_session, sid="prep-notes")
    fallback = InterviewPrepService(
        db_session, llm_provider=_UnavailableProvider()
    )
    fallback.generate(app_rec.id)
    db_session.flush()

    company_marker = "COMPANY-NOTE-MUST-NOT-BE-EVIDENCE"
    logistics_marker = "LOGISTICS-NOTE-MUST-NOT-BE-EVIDENCE"
    interview_marker = "INTERVIEW-NOTE-MUST-NOT-BE-EVIDENCE"
    fallback.update_brief(
        app_rec.id,
        InterviewBriefUpdate(
            company_notes=company_marker,
            logistics_notes=logistics_marker,
        ),
    )
    db_session.add(
        InterviewSessionModel(
            application_id=app_rec.id,
            label="Round 1",
            overall_reflection=interview_marker,
            questions=[{"question": "Tell me about yourself", "answer": interview_marker}],
        )
    )
    db_session.flush()

    provider = _CapturingProvider(_good_draft(db_session))
    regenerated = InterviewPrepService(db_session, llm_provider=provider).generate(
        app_rec.id, InterviewBriefGenerateRequest(force_refresh=True)
    )

    assert provider.prompts, "the refresh should call the provider once"
    prompt = provider.prompts[0]
    assert company_marker not in prompt
    assert logistics_marker not in prompt
    assert interview_marker not in prompt
    assert "company_notes" not in prompt
    assert "logistics_notes" not in prompt

    allowed = _verified_refs(db_session)
    assert regenerated.star_stories
    for story in regenerated.star_stories:
        assert story.evidence_refs
        assert set(story.evidence_refs).issubset(allowed)
    assert regenerated.company_notes == company_marker
    assert regenerated.logistics_notes == logistics_marker


def test_database_uniqueness_prevents_duplicate_briefs(db_session: Session) -> None:
    from app.services.profile_service import ProfileService

    app_rec = _seed(db_session, sid="prep-unique")
    profile = ProfileService(db_session).get_or_seed_profile()
    first = InterviewBriefModel(
        application_id=app_rec.id, job_id=app_rec.job_id, profile_id=profile.id
    )
    db_session.add(first)
    db_session.commit()

    db_session.add(
        InterviewBriefModel(
            application_id=app_rec.id, job_id=app_rec.job_id, profile_id=profile.id
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    rows = db_session.scalars(select(InterviewBriefModel)).all()
    assert len(rows) == 1
    assert rows[0].id == first.id


def test_concurrent_generation_same_application_is_rejected_and_keeps_one_row(
    db_session: Session,
) -> None:
    app_rec = _seed(db_session, sid="prep-concurrent")
    InterviewPrepService(db_session, llm_provider=_UnavailableProvider()).generate(
        app_rec.id
    )
    db_session.commit()
    app_id = app_rec.id
    engine = db_session.get_bind()

    blocking = _BlockingProvider(_good_draft(db_session))
    other_draft = _good_draft(db_session)

    def first_worker():
        with Session(bind=engine) as session:
            try:
                result = InterviewPrepService(
                    session, llm_provider=blocking
                ).generate(app_id, InterviewBriefGenerateRequest(force_refresh=True))
                session.commit()
                return result
            except Exception:
                session.rollback()
                raise

    def second_worker():
        with Session(bind=engine) as session:
            try:
                InterviewPrepService(
                    session, llm_provider=_DraftProvider(other_draft)
                ).generate(app_id, InterviewBriefGenerateRequest(force_refresh=True))
                return None
            except BriefGenerationBusyError as exc:
                return exc
            finally:
                session.rollback()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(first_worker)
        assert blocking.started.wait(timeout=5), "first generation did not start"
        second = pool.submit(second_worker)
        second_result = second.result(timeout=5)
        blocking.release.set()
        first_result = first.result(timeout=10)

    assert isinstance(second_result, BriefGenerationBusyError)
    assert first_result.id
    with Session(bind=engine) as session:
        rows = session.scalars(select(InterviewBriefModel)).all()
        assert len(rows) == 1
        assert rows[0].star_stories


def test_failed_generation_refunds_daily_allowance_and_cap_blocks_next(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "app.services.interview_prep_service.get_settings",
        lambda: SimpleNamespace(interview_brief_daily_limit=1),
    )
    app_rec = _seed(db_session, sid="prep-cap")
    good = InterviewPrepService(
        db_session, llm_provider=_DraftProvider(_good_draft(db_session))
    )
    good.generate(app_rec.id)
    db_session.flush()
    reset_generation_guard()

    failed = InterviewPrepService(db_session, llm_provider=_FailingRefreshProvider())
    preserved = failed.generate(
        app_rec.id, InterviewBriefGenerateRequest(force_refresh=True)
    )
    assert preserved.analysis_mode == "ai_assisted"

    after_refund = good.generate(
        app_rec.id, InterviewBriefGenerateRequest(force_refresh=True)
    )
    assert after_refund.id == preserved.id

    with pytest.raises(BriefDailyLimitError):
        good.generate(app_rec.id, InterviewBriefGenerateRequest(force_refresh=True))


def test_failed_refresh_keeps_current_ai_payload_and_metadata_intact(
    db_session: Session,
) -> None:
    app_rec = _seed(db_session, sid="prep-4")
    service = InterviewPrepService(
        db_session, llm_provider=_DraftProvider(_good_draft(db_session))
    )
    first = service.generate(app_rec.id)
    db_session.flush()
    before = service.read_brief(app_rec.id)

    failed = InterviewPrepService(
        db_session, llm_provider=_FailingRefreshProvider()
    ).generate(app_rec.id, InterviewBriefGenerateRequest(force_refresh=True))

    assert failed.model_dump() == before.model_dump()
    assert failed.model_used == "fake-model"
    assert failed.tokens_in == 120
    assert failed.tokens_out == 80
    assert failed.estimated_cost_usd == pytest.approx(0.002)
    assert failed.generated_at is not None
    rows = db_session.scalars(select(InterviewBriefModel)).all()
    assert len(rows) == 1
    assert rows[0].id == before.id


def test_failed_refresh_keeps_stale_ai_payload_and_get_never_generates(
    db_session: Session,
) -> None:
    from app.models.job import JobOpportunityModel
    from app.services.profile_service import ProfileService

    app_rec = _seed(db_session, sid="prep-5")
    service = InterviewPrepService(
        db_session, llm_provider=_DraftProvider(_good_draft(db_session))
    )
    first = service.generate(app_rec.id)
    db_session.flush()

    profile = ProfileService(db_session).get_or_seed_profile()
    profile.version += 1
    db_session.flush()

    reader = InterviewPrepService(db_session, llm_provider=_NeverCallProvider())
    stale_before = reader.read_brief(app_rec.id)
    assert stale_before.id == first.id
    assert stale_before.is_stale is True
    assert stale_before.stale_reason == "profile_changed"

    failed = InterviewPrepService(
        db_session, llm_provider=_FailingRefreshProvider()
    ).generate(app_rec.id, InterviewBriefGenerateRequest(force_refresh=True))
    assert failed.model_dump() == stale_before.model_dump()
    assert failed.is_stale is True
    assert failed.stale_reason == "profile_changed"

    stale_after = reader.read_brief(app_rec.id)
    assert stale_after.model_dump() == stale_before.model_dump()
    rows = db_session.scalars(select(InterviewBriefModel)).all()
    assert len(rows) == 1

    refreshed = service.generate(app_rec.id)
    assert refreshed.is_stale is False
    assert refreshed.profile_version == profile.version
    assert refreshed.id == first.id

    job = db_session.get(JobOpportunityModel, app_rec.job_id)
    job.title = "Senior Backend Engineer"
    db_session.flush()
    changed_job = reader.read_brief(app_rec.id)
    assert changed_job.is_stale is True
    assert changed_job.stale_reason == "job_changed"


def test_unknown_checklist_item_is_rejected(db_session: Session) -> None:
    app_rec = _seed(db_session, sid="prep-6")
    service = InterviewPrepService(db_session, llm_provider=_UnavailableProvider())
    service.generate(app_rec.id)
    db_session.flush()

    with pytest.raises(BriefConflictError):
        service.update_brief(
            app_rec.id, InterviewBriefUpdate(checklist_done={"not-a-real-item": True})
        )


def test_http_generate_get_patch_and_eligibility(tmp_path: Path) -> None:
    db_path = tmp_path / "brief_api.db"
    app = create_app(database_url=f"sqlite:///{db_path.as_posix()}")
    Base.metadata.create_all(bind=app.state.engine)

    factory = app.state.session_factory
    with factory() as db:
        app_rec = _seed(db, status="applied_manually", sid="prep-http")
        db.commit()
        app_id = app_rec.id

    with TestClient(app) as client:
        generated = client.post(f"/api/v1/applications/{app_id}/interview-brief/generate")
        assert generated.status_code == 200
        body = generated.json()
        assert body["analysis_mode"] == "deterministic_fallback"
        assert len(body["likely_questions"]) >= 8

        read = client.get(f"/api/v1/applications/{app_id}/interview-brief")
        assert read.status_code == 200
        assert read.json()["id"] == body["id"]

        checklist_id = body["prep_checklist"][0]["id"]
        patched = client.patch(
            f"/api/v1/applications/{app_id}/interview-brief",
            json={"company_notes": "Remote team", "checklist_done": {checklist_id: True}},
        )
        assert patched.status_code == 200
        assert patched.json()["company_notes"] == "Remote team"

        unknown = client.patch(
            f"/api/v1/applications/{app_id}/interview-brief",
            json={"checklist_done": {"bogus": True}},
        )
        assert unknown.status_code == 422

    with factory() as db:
        ineligible = _seed(db, status="rejected", sid="prep-http-2")
        db.commit()
        ineligible_id = ineligible.id

    with TestClient(app) as client:
        rejected = client.post(
            f"/api/v1/applications/{ineligible_id}/interview-brief/generate"
        )
        assert rejected.status_code == 400
        assert "applied_manually" in rejected.json()["detail"]
        missing = client.get(f"/api/v1/applications/{ineligible_id}/interview-brief")
        assert missing.status_code == 404
