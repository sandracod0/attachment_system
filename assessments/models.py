"""
Assessment of a student's attachment.

- AssessmentCriterion: what is marked, out of how much, and by whom
  (academic or industry supervisor). Managed by the system administrator.
- Assessment: one per assessor per placement. Locked once submitted.
- AssessmentScore: the mark for one criterion within one assessment.
The total is always calculated from the scores (never typed in), so it
cannot disagree with them.
"""

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Sum

from core.models import TimeStampedModel


class AssessorType(models.TextChoices):
    ACADEMIC = "academic", "Academic supervisor"
    INDUSTRY = "industry", "Industry supervisor"


class AssessmentCriterion(models.Model):
    name = models.CharField(max_length=200)
    description = models.CharField(max_length=255, blank=True)
    max_marks = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    assessor_type = models.CharField(max_length=20, choices=AssessorType.choices)
    order = models.PositiveSmallIntegerField(default=0)
    # Criteria already used in assessments are deactivated, not deleted.
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["assessor_type", "order", "name"]
        verbose_name_plural = "assessment criteria"

    def __str__(self):
        return f"{self.name} (/{self.max_marks}, {self.get_assessor_type_display()})"


class Assessment(TimeStampedModel):
    placement = models.ForeignKey("placements.Placement", on_delete=models.PROTECT, related_name="assessments")
    assessor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="assessments_given")
    assessor_type = models.CharField(max_length=20, choices=AssessorType.choices)
    comments = models.TextField(blank=True)
    total = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    is_submitted = models.BooleanField(default=False)
    submitted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            # One assessment per assessor per placement.
            models.UniqueConstraint(fields=["placement", "assessor"], name="one_assessment_per_assessor"),
        ]

    def __str__(self):
        return f"{self.get_assessor_type_display()} assessment of {self.placement.student}"

    def calculate_total(self):
        return self.scores.aggregate(t=Sum("score"))["t"] or 0

    @property
    def max_total(self):
        return self.scores.aggregate(t=Sum("criterion__max_marks"))["t"] or 0


class AssessmentScore(models.Model):
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="scores")
    criterion = models.ForeignKey(AssessmentCriterion, on_delete=models.PROTECT, related_name="scores")
    score = models.DecimalField(max_digits=5, decimal_places=2, validators=[MinValueValidator(0)])

    class Meta:
        ordering = ["criterion__order"]
        constraints = [
            models.UniqueConstraint(fields=["assessment", "criterion"], name="one_score_per_criterion"),
        ]

    def __str__(self):
        return f"{self.criterion.name}: {self.score}/{self.criterion.max_marks}"
