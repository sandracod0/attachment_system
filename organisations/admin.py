from django.contrib import admin

from .models import Organisation


@admin.register(Organisation)
class OrganisationAdmin(admin.ModelAdmin):
    list_display = ("name", "county", "contact_person", "email", "phone")
    search_fields = ("name", "contact_person")
    list_filter = ("county",)
