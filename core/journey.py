"""
The student's attachment journey: seven steps from the introduction letter
to the final assessment, worked out from the records that already exist
(nothing extra is stored, so the tracker can never disagree with the data).

Each step has a state:
    done     - finished
    current  - what the student should do (or is waiting for) now
    failed   - needs attention (e.g. the submission was rejected)
    todo     - later
"""

from django.urls import reverse

from applications.models import PlacementSubmission, SubmissionStatus as S
from assessments.services import status_for as assessment_status_for
from documents.models import Document, DocumentType
from documents.letters import current_letter
from logbooks import services as logbook_services
from placements.models import PlacementStatus
from placements.services import placements_visible_to


def _step(number, title, text, state, url="", label=""):
    return {"number": number, "title": title, "text": text, "state": state, "url": url, "label": label}


def student_journey(student):
    letter = current_letter(student)
    any_letter = student.introduction_letters.filter(is_revoked=False).exists()
    submission = PlacementSubmission.objects.filter(student=student).order_by("-created_at").first()
    placement = placements_visible_to(student).order_by("-start_date").first()
    allocation = placement.active_allocation if placement else None
    sub_status = submission.status if submission else None
    rejected = sub_status == S.REJECTED

    letter_url = reverse("documents:my_letter")
    steps = []

    # 1. Generate the introduction letter
    if placement or any_letter:
        text = (f"Letter {letter.reference_number} is valid until {letter.valid_until:%d %b %Y}." if letter
                else "Your letter has been issued.")
        steps.append(_step(1, "Generate introduction letter", text, "done", letter_url, "View letter"))
    else:
        steps.append(_step(1, "Generate introduction letter",
                           "Download the official university letter that introduces you to organisations.",
                           "current", letter_url, "Generate letter"))

    # 2. Search for an attachment on your own
    if placement or (submission and not rejected):
        steps.append(_step(2, "Search for attachment independently",
                           f"You secured a place at {submission.organisation_name}." if submission else "Done.",
                           "done"))
    elif any_letter:
        steps.append(_step(2, "Search for attachment independently",
                           "Approach organisations of your choice with your letter. DAMS does not choose for you."
                           + (" Your last submission was rejected, so look for another placement." if rejected else ""),
                           "current"))
    else:
        steps.append(_step(2, "Search for attachment independently",
                           "Approach organisations of your choice with your introduction letter.", "todo"))

    # 3. Upload the acceptance letter
    create_url = reverse("submissions:create")
    if placement or sub_status in (S.SUBMITTED, S.UNDER_VERIFICATION, S.APPROVED):
        steps.append(_step(3, "Upload placement acceptance letter", "Your acceptance letter was uploaded.", "done",
                           reverse("submissions:detail", args=[submission.pk]) if submission else "", "View submission"))
    elif sub_status == S.RESUBMISSION_REQUIRED:
        steps.append(_step(3, "Upload placement acceptance letter",
                           f"Corrections needed: {submission.coordinator_comment}", "failed",
                           reverse("submissions:edit", args=[submission.pk]), "Correct and resubmit"))
    elif any_letter:
        steps.append(_step(3, "Upload placement acceptance letter",
                           "Once an organisation accepts you, upload its letter and the placement details.",
                           "current", create_url, "Upload acceptance letter"))
    else:
        steps.append(_step(3, "Upload placement acceptance letter",
                           "Upload the letter you receive from the organisation.", "todo"))

    # 4. University verification
    if placement or sub_status == S.APPROVED:
        steps.append(_step(4, "Await university verification", "The attachment office approved your placement.", "done"))
    elif sub_status in (S.SUBMITTED, S.UNDER_VERIFICATION):
        steps.append(_step(4, "Await university verification",
                           f"Status: {submission.get_status_display()}. You will be notified of the decision.",
                           "current", reverse("submissions:detail", args=[submission.pk]), "Track status"))
    elif rejected:
        steps.append(_step(4, "Await university verification",
                           f"Rejected: {submission.coordinator_comment}", "failed",
                           reverse("submissions:detail", args=[submission.pk]), "See the reason"))
    else:
        steps.append(_step(4, "Await university verification",
                           "The attachment office checks your acceptance letter.", "todo"))

    # 5. Begin attachment management (placement confirmed, supervisors assigned)
    if placement and allocation:
        steps.append(_step(5, "Begin attachment management",
                           f"Your academic supervisor is {allocation.academic_supervisor}.", "done",
                           reverse("placements:detail", args=[placement.pk]), "View placement"))
    elif placement:
        steps.append(_step(5, "Begin attachment management",
                           "Your placement is confirmed. The attachment office is assigning your supervisors.",
                           "current", reverse("placements:detail", args=[placement.pk]), "View placement"))
    else:
        steps.append(_step(5, "Begin attachment management",
                           "Your placement record and supervisors appear here after approval.", "todo"))

    # 6. Progress reports and logbooks
    if placement:
        progress = logbook_services.progress(placement)
        reports = Document.objects.filter(placement=placement, document_type=DocumentType.PROGRESS_REPORT).count()
        summary = (f"{progress['approved']} of {progress['total_weeks']} logbook weeks approved, "
                   f"{reports} progress report{'s' if reports != 1 else ''} uploaded.")
        finished = placement.status == PlacementStatus.COMPLETED or (
            progress["total_weeks"] and progress["approved"] >= progress["total_weeks"])
        if finished:
            steps.append(_step(6, "Submit progress reports and logbooks", summary, "done",
                               reverse("logbooks:placement", args=[placement.pk]), "Open logbook"))
        elif progress["missing"]:
            steps.append(_step(6, "Submit progress reports and logbooks",
                               summary + f" Overdue: week {', '.join(map(str, progress['missing']))}.", "failed",
                               reverse("logbooks:create", args=[placement.pk]), "Write logbook entry"))
        else:
            steps.append(_step(6, "Submit progress reports and logbooks", summary, "current",
                               reverse("logbooks:placement", args=[placement.pk]), "Open logbook"))
    else:
        steps.append(_step(6, "Submit progress reports and logbooks",
                           "Fill in your weekly logbook and upload progress reports during the attachment.", "todo"))

    # 7. Completion and assessment
    if placement:
        assessments = assessment_status_for(placement)
        assessed = all(v["state"] == "submitted" for v in assessments.values())
        if placement.status == PlacementStatus.COMPLETED and assessed:
            steps.append(_step(7, "Complete attachment and assessment",
                               "Your attachment is complete and both assessments are in.", "done",
                               reverse("placements:detail", args=[placement.pk]), "See results"))
        elif placement.status == PlacementStatus.COMPLETED or steps[5]["state"] == "done":
            steps.append(_step(7, "Complete attachment and assessment",
                               "Upload your final report. Your supervisors submit their assessments.", "current",
                               reverse("placements:detail", args=[placement.pk]), "Upload final report"))
        else:
            steps.append(_step(7, "Complete attachment and assessment",
                               f"Your attachment ends on {placement.end_date:%d %b %Y}.", "todo"))
    else:
        steps.append(_step(7, "Complete attachment and assessment",
                           "Submit your final report and receive your assessment results.", "todo"))

    done = sum(1 for s in steps if s["state"] == "done")
    next_step = next((s for s in steps if s["state"] in ("current", "failed")), None)
    return {"steps": steps, "done": done, "percent": round(done * 100 / len(steps)), "next": next_step}
