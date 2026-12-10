from django.contrib import admin

from .models import Placement, SupervisorAllocation


@admin.register(Placement)
class PlacementAdmin(admin.ModelAdmin):
    list_display = ("__str__", "start_date", "end_date", "status")
    list_filter = ("status",)


@admin.register(SupervisorAllocation)
class SupervisorAllocationAdmin(admin.ModelAdmin):
    list_display = ("placement", "academic_supervisor", "industry_supervisor", "is_active", "allocated_at")
    list_filter = ("is_active",)
