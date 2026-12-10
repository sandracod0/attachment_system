from django.urls import path

from . import views

app_name = "documents"

urlpatterns = [
    path("upload/application/<int:pk>/", views.upload_for_application, name="upload_application"),
    path("upload/placement/<int:pk>/", views.upload_for_placement, name="upload_placement"),
    path("<int:pk>/download/", views.download, name="download"),
    path("<int:pk>/delete/", views.delete, name="delete"),
    path("review/", views.DocumentReviewListView.as_view(), name="review_list"),
    path("<int:pk>/review/", views.review, name="review"),
]
