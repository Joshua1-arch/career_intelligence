"""Phase 4 Stage 1 API endpoints for tailoring, comparison, approval, and application tracking."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.routes import get_db
from app.api.routes_matching import get_llm_provider
from app.integrations.llm_provider import LLMProvider
from app.repositories.tailoring_repo import TailoringRepository
from app.schemas.tailoring import (
    ApplicationRecordCreate,
    ApplicationRecordOut,
    ApplicationRecordUpdate,
    ApprovalDecisionRequest,
    ConfirmExternalSubmissionRequest,
    DocumentExportOut,
    TailoredPackageGenerateRequest,
    TailoredPackageOut,
    TailoredPackageUpdate,
)
from app.services.tailoring_service import TailoringService

router = APIRouter(tags=["tailoring", "applications"])


@router.post("/api/v1/tailoring/jobs/{job_id}/generate", response_model=TailoredPackageOut)
def generate_tailored_package(
    job_id: str,
    payload: TailoredPackageGenerateRequest = TailoredPackageGenerateRequest(),
    db: Session = Depends(get_db),
    llm: LLMProvider | None = Depends(get_llm_provider),
) -> TailoredPackageOut:
    """Generate a grounded tailored CV, cover letter, comparison diff, and warnings."""
    svc = TailoringService(db, llm_provider=llm)
    try:
        return svc.generate_for_job(
            job_id,
            force_refresh=payload.force_refresh,
            allow_ineligible_draft=payload.allow_ineligible_draft,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/v1/tailoring/packages", response_model=list[TailoredPackageOut])
def list_tailored_packages(
    approval_status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[TailoredPackageOut]:
    repo = TailoringRepository(db)
    rows = repo.list_packages(approval_status=approval_status, limit=limit)
    return [repo.to_package_out(r) for r in rows]


@router.get("/api/v1/tailoring/jobs/{job_id}", response_model=TailoredPackageOut)
def get_job_tailored_package(job_id: str, db: Session = Depends(get_db)) -> TailoredPackageOut:
    repo = TailoringRepository(db)
    pkg = repo.get_latest_package_for_job(job_id)
    if pkg is None:
        raise HTTPException(status_code=404, detail="No tailored package found for this job")
    return repo.to_package_out(pkg)


@router.get("/api/v1/tailoring/packages/{package_id}", response_model=TailoredPackageOut)
def get_tailored_package(package_id: str, db: Session = Depends(get_db)) -> TailoredPackageOut:
    repo = TailoringRepository(db)
    pkg = repo.get_package(package_id)
    if pkg is None:
        raise HTTPException(status_code=404, detail="Tailored package not found")
    return repo.to_package_out(pkg)


@router.patch("/api/v1/tailoring/packages/{package_id}", response_model=TailoredPackageOut)
def update_tailored_package(
    package_id: str,
    payload: TailoredPackageUpdate,
    db: Session = Depends(get_db),
) -> TailoredPackageOut:
    svc = TailoringService(db)
    try:
        return svc.update_package(package_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/api/v1/tailoring/packages/{package_id}/approve", response_model=TailoredPackageOut)
def approve_tailored_package(
    package_id: str,
    payload: ApprovalDecisionRequest = ApprovalDecisionRequest(),
    db: Session = Depends(get_db),
) -> TailoredPackageOut:
    svc = TailoringService(db)
    try:
        return svc.decide_approval(
            package_id, approve=True, reviewer_notes=payload.reviewer_notes
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/v1/tailoring/packages/{package_id}/reject", response_model=TailoredPackageOut)
def reject_tailored_package(
    package_id: str,
    payload: ApprovalDecisionRequest = ApprovalDecisionRequest(),
    db: Session = Depends(get_db),
) -> TailoredPackageOut:
    svc = TailoringService(db)
    try:
        return svc.decide_approval(
            package_id, approve=False, reviewer_notes=payload.reviewer_notes
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/api/v1/tailoring/packages/{package_id}/export", response_model=DocumentExportOut)
def export_tailored_documents(
    package_id: str,
    db: Session = Depends(get_db),
) -> DocumentExportOut:
    """Export DOCX and PDF documents for an explicitly approved package."""
    svc = TailoringService(db)
    try:
        return svc.export_documents(package_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/v1/tailoring/packages/{package_id}/download/{doc_type}/{fmt}")
def download_tailored_document(
    package_id: str,
    doc_type: str,
    fmt: str,
    db: Session = Depends(get_db),
) -> FileResponse:
    """Download an exported DOCX or PDF document for an approved package."""
    svc = TailoringService(db)
    try:
        path = svc.get_authorized_download(package_id, doc_type, fmt)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    media = (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        if fmt == "docx"
        else "application/pdf"
    )
    return FileResponse(path=str(path), media_type=media, filename=path.name)


@router.get("/api/v1/applications", response_model=list[ApplicationRecordOut])
def list_applications(
    status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[ApplicationRecordOut]:
    repo = TailoringRepository(db)
    rows = repo.list_applications(status=status, limit=limit)
    return [repo.to_application_out(r) for r in rows]


@router.post("/api/v1/applications", response_model=ApplicationRecordOut)
def prepare_application(
    payload: ApplicationRecordCreate,
    db: Session = Depends(get_db),
) -> ApplicationRecordOut:
    svc = TailoringService(db)
    try:
        return svc.prepare_application_record(
            job_id=payload.job_id,
            tailored_package_id=payload.tailored_package_id,
            notes=payload.notes,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/api/v1/applications/{app_id}", response_model=ApplicationRecordOut)
def update_application(
    app_id: str,
    payload: ApplicationRecordUpdate,
    db: Session = Depends(get_db),
) -> ApplicationRecordOut:
    svc = TailoringService(db)
    try:
        return svc.update_application_record(app_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/v1/applications/confirm-submission", response_model=ApplicationRecordOut)
def confirm_external_submission(
    payload: ConfirmExternalSubmissionRequest,
    db: Session = Depends(get_db),
) -> ApplicationRecordOut:
    svc = TailoringService(db)
    try:
        return svc.confirm_external_submission(
            job_id=payload.job_id,
            submitted=payload.submitted,
            submission_reference=payload.submission_reference,
            notes=payload.notes,
            submission_channel=payload.submission_channel,
            external_application_url=payload.external_application_url,
            eligibility_confirmed=payload.eligibility_confirmed,
            liveness_confirmed=payload.liveness_confirmed,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
