from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("dashboard/student/", views.dashboard_student, name="dashboard_student"),
    path("dashboard/academic/", views.dashboard_academic, name="dashboard_academic"),
    path("dashboard/industry/", views.dashboard_industry, name="dashboard_industry"),
    path("dashboard/coordinator/", views.dashboard_coordinator, name="dashboard_coordinator"),
    path("dashboard/admin/", views.dashboard_admin, name="dashboard_admin"),
    path("settings/", views.system_settings, name="settings"),
    path("audit-log/", views.AuditLogListView.as_view(), name="audit_log"),
]
