from django.urls import path

from . import views

app_name = "submissions"

urlpatterns = [
    # Student
    path("mine/", views.MySubmissionListView.as_view(), name="mine"),
    path("new/", views.submission_create, name="create"),
    path("<int:pk>/", views.submission_detail, name="detail"),
    path("<int:pk>/correct/", views.submission_edit, name="edit"),
    # Attachment coordinator: placement verification
    path("verify/", views.VerificationListView.as_view(), name="review_list"),
    path("verify/<int:pk>/", views.submission_review, name="review"),
    path("verify/<int:pk>/start/", views.submission_start, name="start"),
]
