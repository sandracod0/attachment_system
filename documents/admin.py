from django.contrib import admin

from .models import Document


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("original_name", "owner", "document_type", "status", "uploaded_at")
    list_filter = ("status", "document_type")
