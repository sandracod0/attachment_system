"""
Official introduction letters: the rules for issuing and revoking them, and
the PDF itself.

A letter is issued from the student's stored profile (name, registration
number, programme, department, year of study), so the student cannot type
or change what the university says about them. The PDF is rebuilt from the
stored letter on every download, so it always matches the database record.
"""

from datetime import timedelta
from io import BytesIO
from xml.sax.saxutils import escape

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.urls import reverse
from django.utils import timezone

from accounts.models import Role, StudentProfile, User
from core.audit import log_action
from core.models import SystemSettings
from notifications.services import notify

from .models import IntroductionLetter


class LetterError(Exception):
    pass


def letters_visible_to(user):
    """Students see their own letters; the attachment coordinator sees all of them."""
    qs = IntroductionLetter.objects.select_related("student", "issued_by", "revoked_by")
    if user.role == Role.STUDENT:
        return qs.filter(student=user)
    if user.role == Role.COORDINATOR:
        return qs
    return qs.none()


def current_letter(student):
    """The student's valid letter, or None."""
    for letter in IntroductionLetter.objects.filter(student=student, is_revoked=False):
        if letter.is_valid:
            return letter
    return None


@transaction.atomic
def issue_letter(student, *, by, request=None):
    """
    Issue an introduction letter for `student`. `by` is the student, or the
    coordinator issuing it on the student's behalf.

    If the student already has a valid letter, that letter is returned
    instead of creating a second one, so each student has one current
    reference number.
    """
    # Lock the student's row so two clicks at once cannot create two letters.
    User.objects.select_for_update().get(pk=student.pk)
    if student.role != Role.STUDENT or not student.is_active:
        raise LetterError("Introduction letters can only be issued to active students.")
    try:
        profile = StudentProfile.objects.select_related("programme__department").get(user=student)
    except StudentProfile.DoesNotExist:
        raise LetterError("This student has no student profile yet. Ask the system administrator.")
    if by.role == Role.STUDENT and by.pk != student.pk:
        raise LetterError("You can only generate your own letter.")

    from placements.models import Placement  # imported here to avoid a circular import
    if Placement.objects.filter(submission__student=student).exists():
        raise LetterError("This student already has a confirmed placement, so a new introduction letter is not needed.")

    existing = current_letter(student)
    if existing:
        return existing, False

    config = SystemSettings.load()
    today = timezone.localdate()
    letter = IntroductionLetter.objects.create(
        student=student,
        reference_number=f"pending-{student.pk}-{timezone.now().timestamp()}",
        student_name=student.get_full_name() or student.username,
        registration_number=profile.registration_number,
        programme_name=profile.programme.name,
        department_name=profile.programme.department.name,
        year_of_study=profile.year_of_study,
        academic_year=config.academic_year,
        valid_until=today + timedelta(days=config.letter_valid_days),
        issued_by=by,
    )
    # The database id makes the reference number unique: DAMS/IL/2026/00042
    letter.reference_number = f"{config.letter_reference_prefix}/IL/{today:%Y}/{letter.pk:05d}"
    letter.save(update_fields=["reference_number"])

    log_action(by, "LETTER_ISSUED", f"Introduction letter {letter.reference_number} for {letter.registration_number}", request)
    if by.pk != student.pk:
        notify(student, f"The attachment office issued your introduction letter ({letter.reference_number}).",
               reverse("documents:my_letter"))
    return letter, True


@transaction.atomic
def revoke_letter(letter, *, by, reason, request=None):
    if by.role != Role.COORDINATOR:
        raise LetterError("Only the attachment coordinator can revoke letters.")
    if not reason.strip():
        raise LetterError("Please give a reason. The student will see it.")
    letter = IntroductionLetter.objects.select_for_update().get(pk=letter.pk)
    if letter.is_revoked:
        raise LetterError("This letter has already been revoked.")
    letter.is_revoked = True
    letter.revoked_reason = reason.strip()[:255]
    letter.revoked_by = by
    letter.revoked_at = timezone.now()
    letter.save(update_fields=["is_revoked", "revoked_reason", "revoked_by", "revoked_at"])
    log_action(by, "LETTER_REVOKED", f"Introduction letter {letter.reference_number}", request)
    notify(letter.student, f"Your introduction letter {letter.reference_number} was revoked: {letter.revoked_reason}. "
           "You can generate a new one.", reverse("documents:my_letter"))
    return letter


def record_download(letter):
    IntroductionLetter.objects.filter(pk=letter.pk).update(download_count=F("download_count") + 1)


# ---------------------------------------------------------------------------
# The PDF
# ---------------------------------------------------------------------------
def _p(text):
    """Escape stored text before ReportLab reads it, because ReportLab
    treats < and & in a Paragraph as markup."""
    return escape(str(text))


def build_pdf(letter):
    """Return the letter as PDF bytes (A4)."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    config = SystemSettings.load()
    navy = colors.HexColor("#102A43")
    royal = colors.HexColor("#2563EB")
    grey = colors.HexColor("#52606D")

    base = ParagraphStyle("base", fontName="Helvetica", fontSize=11, leading=16, textColor=colors.HexColor("#1E293B"))
    body = ParagraphStyle("body", parent=base, alignment=TA_JUSTIFY, spaceAfter=9)
    styles = {
        "uni": ParagraphStyle("uni", parent=base, fontName="Helvetica-Bold", fontSize=17, leading=21,
                              alignment=TA_CENTER, textColor=navy),
        "office": ParagraphStyle("office", parent=base, fontName="Helvetica-Bold", fontSize=10.5,
                                 alignment=TA_CENTER, textColor=royal),
        "contact": ParagraphStyle("contact", parent=base, fontSize=9, leading=12, alignment=TA_CENTER, textColor=grey),
        "subject": ParagraphStyle("subject", parent=base, fontName="Helvetica-Bold", spaceBefore=4, spaceAfter=10),
        "small": ParagraphStyle("small", parent=base, fontSize=8, leading=11, textColor=grey),
    }

    contact_bits = [config.university_address, config.university_phone, config.university_email]
    issued = timezone.localtime(letter.issued_at)
    year_words = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth"}

    story = [
        Paragraph(_p(config.university_name.upper()), styles["uni"]),
        Spacer(1, 2),
        Paragraph(_p(config.letter_office), styles["office"]),
        Paragraph(_p(" · ".join(b for b in contact_bits if b)), styles["contact"]),
        Spacer(1, 5),
        HRFlowable(width="100%", thickness=1.4, color=navy, spaceBefore=2, spaceAfter=10),
    ]
    meta = Table(
        [[Paragraph(f"<b>Our ref:</b> {_p(letter.reference_number)}", base),
          Paragraph(f"<b>Date:</b> {issued:%d %B %Y}", ParagraphStyle("r", parent=base, alignment=2))]],
        colWidths=["60%", "40%"],
    )
    meta.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    story += [
        meta,
        Spacer(1, 12),
        Paragraph("TO WHOM IT MAY CONCERN", styles["subject"]),
        Paragraph(f"<u>RE: INDUSTRIAL ATTACHMENT – {_p(letter.student_name.upper())} "
                  f"({_p(letter.registration_number)})</u>", styles["subject"]),
        Paragraph(
            f"This is to confirm that <b>{_p(letter.student_name)}</b>, registration number "
            f"<b>{_p(letter.registration_number)}</b>, is a registered "
            f"{year_words.get(letter.year_of_study, f'year {letter.year_of_study}')}-year student of "
            f"{_p(config.university_name)}, pursuing <b>{_p(letter.programme_name)}</b> in the Department of "
            f"{_p(letter.department_name)}, in the {_p(letter.academic_year)} academic year.", body),
        Paragraph(
            "As part of the requirements of this programme, every student must undertake a period of "
            "industrial attachment in a relevant organisation. The attachment allows the student to apply "
            "the knowledge gained in class to real work and to gain practical experience under supervision.", body),
        Paragraph(
            "The purpose of this letter is to request your organisation to consider offering the above-named "
            "student an industrial attachment opportunity. During the attachment the University will assign an "
            "academic supervisor to follow the student's progress, and the student is expected to observe the "
            "rules and regulations of your organisation.", body),
        Paragraph(
            "If you are able to accept the student, kindly issue them with an acceptance letter stating the "
            "department and the attachment dates. Any assistance you give the student will be highly appreciated.", body),
        Spacer(1, 6),
        Paragraph("Yours faithfully,", base),
        Spacer(1, 30),
        HRFlowable(width=62 * mm, thickness=0.8, color=colors.HexColor("#1E293B"), hAlign="LEFT", spaceAfter=4),
        Paragraph(f"<b>{_p(config.letter_signatory_name)}</b>", base),
        Paragraph(_p(config.letter_signatory_title), base),
        Paragraph(_p(config.university_name), base),
        Spacer(1, 26),
        HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#CBD5E1"), spaceAfter=5),
        Paragraph(
            f"Reference {_p(letter.reference_number)} · valid until {letter.valid_until:%d %B %Y}. "
            f"Generated by {_p(settings.SITE_FULL_NAME)} on {issued:%d %B %Y at %H:%M}. "
            + (f"To confirm that this letter is genuine, contact {_p(config.university_email)} and quote the reference."
               if config.university_email else "Quote the reference number when contacting the University."),
            styles["small"]),
    ]

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=22 * mm, rightMargin=22 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
        title=f"Introduction letter {letter.reference_number}", author=config.university_name,
        subject="Industrial attachment introduction letter", creator=settings.SITE_FULL_NAME,
    )
    doc.build(story)
    return buffer.getvalue()
