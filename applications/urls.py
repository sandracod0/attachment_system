from django.urls import path

from . import views

app_name = "applications"

urlpatterns = [
    # Student
    path("mine/", views.MyApplicationListView.as_view(), name="mine"),
    path("new/", views.application_form, name="create"),
    path("<int:pk>/", views.application_detail, name="detail"),
    path("<int:pk>/edit/", views.application_form, name="edit"),
    path("<int:pk>/submit/", views.application_submit, name="submit"),
    path("<int:pk>/delete/", views.application_delete, name="delete"),
    # Attachment coordinator
    path("review/", views.ApplicationReviewListView.as_view(), name="review_list"),
    path("review/<int:pk>/", views.application_review, name="review"),
]
