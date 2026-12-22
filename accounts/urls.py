from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("password/change/", views.PasswordChangeView.as_view(), name="password_change"),
    path("password/reset/", views.PasswordResetView.as_view(), name="password_reset"),
    path("password/reset/sent/", views.PasswordResetDoneView.as_view(), name="password_reset_done"),
    path("password/reset/<uidb64>/<token>/", views.PasswordResetConfirmView.as_view(), name="password_reset_confirm"),
    path("password/reset/complete/", views.PasswordResetCompleteView.as_view(), name="password_reset_complete"),
    path("profile/", views.profile, name="profile"),
    path("profile/edit/", views.profile_edit, name="profile_edit"),
    # System administrator
    path("users/", views.UserListView.as_view(), name="user_list"),
    path("users/new/", views.user_create, name="user_create"),
    path("users/<int:pk>/edit/", views.user_edit, name="user_edit"),
    path("users/<int:pk>/toggle-active/", views.user_toggle_active, name="user_toggle_active"),
    path("users/<int:pk>/reset-password/", views.user_reset_password, name="user_reset_password"),
    path("users/import/", views.student_import, name="student_import"),
    path("users/import/template.csv", views.student_import_template, name="student_import_template"),
    # Attachment coordinator
    # Departments and programmes (system administrator)
    path("academics/", views.academics, name="academics"),
    path("academics/departments/new/", views.department_form, name="department_create"),
    path("academics/departments/<int:pk>/edit/", views.department_form, name="department_edit"),
    path("academics/programmes/new/", views.programme_form, name="programme_create"),
    path("academics/programmes/<int:pk>/edit/", views.programme_form, name="programme_edit"),
    path("academics/<str:kind>/<int:pk>/delete/", views.academic_delete, name="academic_delete"),
    path("accounts/new/", views.coordinator_account_create, name="coordinator_account_create"),
    path("industry-supervisors/", views.IndustrySupervisorListView.as_view(), name="industry_supervisor_list"),
    path("industry-supervisors/new/", views.industry_supervisor_create, name="industry_supervisor_create"),
]
