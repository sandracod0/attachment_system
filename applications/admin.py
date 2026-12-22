from django.contrib import admin

from .models import PlacementSubmission


@admin.register(PlacementSubmission)
class PlacementSubmissionAdmin(admin.ModelAdmin):
    list_display = ("student", "organisation_name", "status", "start_date", "submitted_at")
    list_filter = ("status",)
    search_fields = ("student__username", "organisation_name")
