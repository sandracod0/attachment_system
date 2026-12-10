from django.contrib import admin

from .models import Assessment, AssessmentCriterion, AssessmentScore


class ScoreInline(admin.TabularInline):
    model = AssessmentScore
    extra = 0


@admin.register(AssessmentCriterion)
class CriterionAdmin(admin.ModelAdmin):
    list_display = ("name", "assessor_type", "max_marks", "is_active")
    list_filter = ("assessor_type", "is_active")


@admin.register(Assessment)
class AssessmentAdmin(admin.ModelAdmin):
    list_display = ("placement", "assessor", "assessor_type", "total", "is_submitted")
    inlines = [ScoreInline]
