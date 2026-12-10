from django.contrib import admin

from .models import Feedback, LogbookEntry


class FeedbackInline(admin.TabularInline):
    model = Feedback
    extra = 0


@admin.register(LogbookEntry)
class LogbookEntryAdmin(admin.ModelAdmin):
    list_display = ("placement", "week_number", "status", "submitted_at")
    list_filter = ("status",)
    inlines = [FeedbackInline]
