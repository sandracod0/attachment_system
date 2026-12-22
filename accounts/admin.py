"""Django admin registration - a back-up tool for system administrators."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Department, IndustrySupervisorProfile, Programme, StudentProfile, User


@admin.register(User)
class AppUserAdmin(UserAdmin):
    list_display = ("username", "email", "first_name", "last_name", "role", "is_active")
    list_filter = ("role", "is_active")
    fieldsets = UserAdmin.fieldsets + (("Role", {"fields": ("role", "must_change_password")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Role", {"fields": ("email", "role")}),)


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("registration_number", "user", "programme", "year_of_study")
    list_select_related = ("user", "programme")
    search_fields = ("registration_number", "user__first_name", "user__last_name")


@admin.register(IndustrySupervisorProfile)
class IndustrySupervisorProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "organisation", "position")


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "code")
    search_fields = ("name", "code")


@admin.register(Programme)
class ProgrammeAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "department", "is_active")
    list_filter = ("department", "is_active")
    search_fields = ("name", "code")
