"""DOCX and PDF generation for approved tailored CVs and cover letters.

Both formats render from the exact same structured section model so DOCX and
PDF exports always carry equivalent, truthfulness-verified content.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from fpdf import FPDF

from app.models.job import JobOpportunityModel
from app.models.profile import CareerProfileModel
from app.models.tailoring import TailoredPackageModel
from app.schemas.tailoring import ApprovalStatus

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{8,64}$")
GENERATED_ROOT = Path(__file__).resolve().parents[3] / "data" / "generated"

_UNICODE_REPLACEMENTS = {
    "\u2014": "--",
    "\u2013": "-",
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2022": "-",
    "\u2026": "...",
    "\u00a0": " ",
}


def _ascii_safe(text: str) -> str:
    out = text or ""
    for src, dst in _UNICODE_REPLACEMENTS.items():
        out = out.replace(src, dst)
    return out.encode("latin-1", errors="replace").decode("latin-1")


def safe_package_dir(package_id: str) -> Path:
    """Resolve and validate per-package directory strictly inside ``GENERATED_ROOT``."""
    if not _SAFE_ID_RE.match(package_id or ""):
        raise ValueError(f"Invalid package identifier: {package_id!r}")
    root = GENERATED_ROOT.resolve()
    root.mkdir(parents=True, exist_ok=True)
    target = (root / package_id).resolve()
    if not target.is_relative_to(root) or target == root:
        raise ValueError("Unsafe export path rejected.")
    target.mkdir(parents=True, exist_ok=True)
    return target


_INTERNAL_LABEL_RE = re.compile(
    r"\b(verified\s+skills?|user[- ]confirmed\s+skills?|verification\s+status|"
    r"confirmed\s+skills?|user_confirmed|cv_stated|needs_confirmation)\b",
    re.IGNORECASE,
)


def _clean_cv_text(text: str) -> str:
    """Remove any accidental internal verification labels from CV/cover-letter prose."""
    cleaned = _INTERNAL_LABEL_RE.sub("", text or "")
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()


@dataclass
class CVRenderModel:
    full_name: str
    location_line: str
    headline: str
    summary: str
    skills_line: str
    experiences: list[tuple[str, str, list[str]]]  # (header, dates_line, bullets)
    projects: list[tuple[str, str, str, str | None]]  # (display_name, tech_line, desc, url)
    education: list[str]
    languages: list[str]
    certifications: list[str]


@dataclass
class CoverLetterRenderModel:
    full_name: str
    location_line: str
    recipient_line: str
    subject_line: str
    paragraphs: list[str]


def build_cv_render_model(
    *, pkg: TailoredPackageModel, profile: CareerProfileModel
) -> CVRenderModel:
    skills_names = [str(s.get("name", "")).strip() for s in (pkg.selected_skills or []) if s.get("name")]
    skills_line = ", ".join(skills_names) if skills_names else "Core technical and analytical skills"

    experiences: list[tuple[str, str, list[str]]] = []
    for exp in pkg.tailored_experiences or []:
        role = str(exp.get("role_title", ""))
        org = str(exp.get("organization", ""))
        start = exp.get("start_date")
        end = exp.get("end_date")
        is_cur = bool(exp.get("is_current"))
        if start:
            dates = f"{start} - {end or ('Present' if is_cur else 'Dates unconfirmed')}"
        else:
            dates = "Dates unconfirmed in CV"
        bullets = [_clean_cv_text(str(b)) for b in (exp.get("responsibilities") or []) if str(b).strip()]
        experiences.append((f"{role} — {org}", dates, bullets))

    projects: list[tuple[str, str, str, str | None]] = []
    for proj in pkg.tailored_projects or []:
        name = str(proj.get("name", ""))
        status = str(proj.get("status", "completed") or "completed")
        display_name = f"{name} (In Progress)" if status == "in_progress" else name
        tech = ", ".join(str(t) for t in (proj.get("technologies") or []))
        desc = _clean_cv_text(str(proj.get("description", "")))
        url = str(proj.get("url")).strip() if proj.get("url") else None
        projects.append((display_name, tech, desc, url))

    education: list[str] = []
    for edu in pkg.education_snapshot or []:
        deg = str(edu.get("degree_or_program", ""))
        inst = str(edu.get("institution", ""))
        yrs = f"{edu.get('start_year') or '?'} - {edu.get('end_year') or '?'}"
        grade = edu.get("grade_or_classification")
        grade_part = f" | Grade: {grade}" if grade else ""
        education.append(f"{deg} — {inst} ({yrs}){grade_part}")

    languages: list[str] = []
    for lang in pkg.languages_snapshot or []:
        lname = str(lang.get("language", ""))
        prof = lang.get("proficiency")
        languages.append(f"{lname}: {prof or 'Proficiency unconfirmed in CV'}")

    certs: list[str] = []
    for cert in pkg.certifications_snapshot or []:
        cname = str(cert.get("name", ""))
        issuer = cert.get("issuer")
        certs.append(f"{cname} ({issuer})" if issuer else cname)

    location_line = profile.primary_location or "Location: Remote / Unconfirmed"
    return CVRenderModel(
        full_name=profile.full_name,
        location_line=location_line,
        headline=_clean_cv_text(pkg.tailored_headline),
        summary=_clean_cv_text(pkg.tailored_summary),
        skills_line=skills_line,
        experiences=experiences,
        projects=projects,
        education=education,
        languages=languages,
        certifications=certs,
    )


def build_cover_letter_render_model(
    *, pkg: TailoredPackageModel, profile: CareerProfileModel, job: JobOpportunityModel
) -> CoverLetterRenderModel:
    paragraphs = [_clean_cv_text(p) for p in re.split(r"\n\s*\n+", pkg.cover_letter or "") if p.strip()]
    return CoverLetterRenderModel(
        full_name=profile.full_name,
        location_line=profile.primary_location or "Remote Candidate",
        recipient_line=f"Hiring Team — {job.company_name}",
        subject_line=f"Application for {job.title}",
        paragraphs=paragraphs or [pkg.cover_letter or ""],
    )


def _add_docx_heading(doc: Document, title: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(3)
    run = p.add_run(title.upper())
    run.bold = True
    run.font.name = "Calibri"
    run.font.size = Pt(10.5)
    run.font.color.rgb = RGBColor(30, 41, 59)
    pPr = p._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "2")
    bottom.set(qn("w:color"), "CBD5E1")
    pBdr.append(bottom)
    pPr.append(pBdr)


def _render_cv_docx(model: CVRenderModel, out_path: Path) -> None:
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Inches(0.65)
        sec.bottom_margin = Inches(0.65)
        sec.left_margin = Inches(0.75)
        sec.right_margin = Inches(0.75)

    title_p = doc.add_paragraph()
    title_p.paragraph_format.space_after = Pt(2)
    r_name = title_p.add_run(model.full_name)
    r_name.bold = True
    r_name.font.name = "Calibri"
    r_name.font.size = Pt(18)

    sub_p = doc.add_paragraph()
    sub_p.paragraph_format.space_after = Pt(6)
    r_head = sub_p.add_run(f"{model.headline}\n{model.location_line}")
    r_head.font.name = "Calibri"
    r_head.font.size = Pt(10)
    r_head.font.color.rgb = RGBColor(71, 85, 105)

    _add_docx_heading(doc, "Professional Summary")
    p_sum = doc.add_paragraph(model.summary)
    p_sum.paragraph_format.space_after = Pt(4)

    _add_docx_heading(doc, "Technical Skills")
    p_sk = doc.add_paragraph(model.skills_line)
    p_sk.paragraph_format.space_after = Pt(4)

    _add_docx_heading(doc, "Work Experience")
    for header, dates, bullets in model.experiences:
        pe = doc.add_paragraph()
        pe.paragraph_format.space_before = Pt(4)
        pe.paragraph_format.space_after = Pt(1)
        rh = pe.add_run(f"{header}  ({dates})")
        rh.bold = True
        rh.font.size = Pt(10.5)
        for b in bullets:
            pb = doc.add_paragraph(b, style="List Bullet")
            pb.paragraph_format.space_after = Pt(1)

    if model.projects:
        _add_docx_heading(doc, "Projects")
        for name, tech, desc, url in model.projects:
            pp = doc.add_paragraph()
            pp.paragraph_format.space_before = Pt(3)
            pp.paragraph_format.space_after = Pt(2)
            rn = pp.add_run(f"{name}" + (f" [{tech}]" if tech else ""))
            rn.bold = True
            pp.add_run(f": {desc}")
            if url:
                pp.add_run(f"\nRepository: {url}")

    _add_docx_heading(doc, "Education")
    for edu_line in model.education:
        pe = doc.add_paragraph(edu_line)
        pe.paragraph_format.space_after = Pt(2)

    _add_docx_heading(doc, "Languages")
    doc.add_paragraph(" | ".join(model.languages))

    if model.certifications:
        _add_docx_heading(doc, "Certifications")
        for c in model.certifications:
            doc.add_paragraph(c)

    doc.save(str(out_path))


def _render_cover_letter_docx(model: CoverLetterRenderModel, out_path: Path) -> None:
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Inches(0.85)
        sec.bottom_margin = Inches(0.85)
        sec.left_margin = Inches(0.9)
        sec.right_margin = Inches(0.9)

    p_hdr = doc.add_paragraph()
    rn = p_hdr.add_run(model.full_name)
    rn.bold = True
    rn.font.size = Pt(16)
    p_hdr.add_run(f"\n{model.location_line}")

    p_meta = doc.add_paragraph(f"{model.recipient_line}\nRe: {model.subject_line}")
    p_meta.paragraph_format.space_before = Pt(8)
    p_meta.paragraph_format.space_after = Pt(8)

    for para in model.paragraphs:
        p = doc.add_paragraph(para)
        p.paragraph_format.space_after = Pt(8)

    doc.save(str(out_path))


class _CareerPDF(FPDF):
    def header_section(self, title: str) -> None:
        self.ln(3)
        self.set_x(self.l_margin)
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(30, 41, 59)
        self.cell(self.epw, 6, _ascii_safe(title.upper()), new_x="LMARGIN", new_y="NEXT")
        y = self.get_y()
        self.set_draw_color(203, 213, 225)
        self.line(self.l_margin, y, self.w - self.r_margin, y)
        self.ln(2)
        self.set_x(self.l_margin)
        self.set_text_color(15, 23, 42)


def _write_block(pdf: _CareerPDF, height: float, text: str) -> None:
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, height, _ascii_safe(text), new_x="LMARGIN", new_y="NEXT")


def _render_cv_pdf(model: CVRenderModel, out_path: Path) -> None:
    pdf = _CareerPDF()
    pdf.set_auto_page_break(auto=True, margin=14)
    pdf.set_margins(16, 14, 16)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 16)
    _write_block(pdf, 8, model.full_name)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(71, 85, 105)
    _write_block(pdf, 4.8, f"{model.headline}\n{model.location_line}")
    pdf.set_text_color(15, 23, 42)

    pdf.header_section("Professional Summary")
    pdf.set_font("Helvetica", "", 9.5)
    _write_block(pdf, 4.8, model.summary)

    pdf.header_section("Technical Skills")
    pdf.set_font("Helvetica", "", 9.5)
    _write_block(pdf, 4.8, model.skills_line)

    pdf.header_section("Work Experience")
    for header, dates, bullets in model.experiences:
        pdf.set_font("Helvetica", "B", 9.5)
        _write_block(pdf, 5, f"{header}  ({dates})")
        pdf.set_font("Helvetica", "", 9.2)
        for b in bullets:
            _write_block(pdf, 4.6, f"  - {b}")
        pdf.ln(1)

    if model.projects:
        pdf.header_section("Projects")
        for name, tech, desc, url in model.projects:
            pdf.set_font("Helvetica", "B", 9.5)
            _write_block(pdf, 4.8, f"{name}" + (f" [{tech}]" if tech else ""))
            pdf.set_font("Helvetica", "", 9.2)
            _write_block(pdf, 4.6, f"{desc}" + (f"\nRepository: {url}" if url else ""))

    pdf.header_section("Education")
    pdf.set_font("Helvetica", "", 9.5)
    for edu_line in model.education:
        _write_block(pdf, 4.8, edu_line)

    pdf.header_section("Languages")
    pdf.set_font("Helvetica", "", 9.5)
    _write_block(pdf, 4.8, " | ".join(model.languages))

    if model.certifications:
        pdf.header_section("Certifications")
        pdf.set_font("Helvetica", "", 9.5)
        for c in model.certifications:
            _write_block(pdf, 4.8, c)

    pdf.output(str(out_path))


def _render_cover_letter_pdf(model: CoverLetterRenderModel, out_path: Path) -> None:
    pdf = _CareerPDF()
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.set_margins(20, 18, 20)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 15)
    _write_block(pdf, 7, model.full_name)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(71, 85, 105)
    _write_block(pdf, 5, model.location_line)
    pdf.ln(4)
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "B", 10)
    _write_block(pdf, 5, f"{model.recipient_line}\nRe: {model.subject_line}")
    pdf.ln(4)

    pdf.set_font("Helvetica", "", 10)
    for para in model.paragraphs:
        _write_block(pdf, 5.2, para)
        pdf.ln(3)

    pdf.output(str(out_path))


def export_approved_package_documents(
    *,
    pkg: TailoredPackageModel,
    profile: CareerProfileModel,
    job: JobOpportunityModel,
) -> tuple[Path, Path, Path, Path]:
    """Generate DOCX and PDF CV + cover letter files for an explicitly approved package."""
    if pkg.approval_status != ApprovalStatus.APPROVED.value:
        raise PermissionError(
            "Only explicitly approved packages can be exported as final application documents."
        )
    if job.country_eligibility_status == "excluded":
        raise ValueError("Cannot export final application documents for a job that excludes Nigeria.")
    if not job.is_active or job.application_availability == "closed_verified":
        raise ValueError("Cannot export final application documents for a closed or expired job.")

    pkg_dir = safe_package_dir(pkg.id)
    cv_model = build_cv_render_model(pkg=pkg, profile=profile)
    cl_model = build_cover_letter_render_model(pkg=pkg, profile=profile, job=job)

    docx_cv = pkg_dir / f"cv_{pkg.id}.docx"
    pdf_cv = pkg_dir / f"cv_{pkg.id}.pdf"
    docx_cl = pkg_dir / f"cover_letter_{pkg.id}.docx"
    pdf_cl = pkg_dir / f"cover_letter_{pkg.id}.pdf"

    _render_cv_docx(cv_model, docx_cv)
    _render_cv_pdf(cv_model, pdf_cv)
    _render_cover_letter_docx(cl_model, docx_cl)
    _render_cover_letter_pdf(cl_model, pdf_cl)

    return docx_cv, pdf_cv, docx_cl, pdf_cl


def resolve_authorized_download_path(
    *,
    pkg: TailoredPackageModel,
    job: JobOpportunityModel,
    doc_type: str,
    fmt: str,
) -> Path:
    """Validate ownership, approval, eligibility, and path safety before file download."""
    if pkg.approval_status != ApprovalStatus.APPROVED.value:
        raise PermissionError("Package is not approved; final documents cannot be downloaded.")
    if pkg.job_id != job.id:
        raise PermissionError("Package does not belong to the requested job.")
    if job.country_eligibility_status == "excluded":
        raise ValueError("Excluded job documents cannot be downloaded as final applications.")
    if not job.is_active or job.application_availability == "closed_verified":
        raise ValueError("Closed/expired job documents cannot be downloaded as final applications.")

    if doc_type not in {"cv", "cover_letter"}:
        raise ValueError("doc_type must be 'cv' or 'cover_letter'")
    if fmt not in {"docx", "pdf"}:
        raise ValueError("fmt must be 'docx' or 'pdf'")

    field_map = {
        ("cv", "docx"): pkg.docx_cv_path,
        ("cv", "pdf"): pkg.pdf_cv_path,
        ("cover_letter", "docx"): pkg.docx_cover_letter_path,
        ("cover_letter", "pdf"): pkg.pdf_cover_letter_path,
    }
    raw_path = field_map[(doc_type, fmt)]
    if not raw_path:
        raise FileNotFoundError("Document has not been generated yet.")

    pkg_dir = safe_package_dir(pkg.id).resolve()
    resolved = Path(raw_path).resolve()
    if not resolved.is_relative_to(pkg_dir) or not resolved.exists():
        raise PermissionError("Requested download path failed safety validation.")
    return resolved
