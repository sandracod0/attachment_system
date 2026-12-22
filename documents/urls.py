from django.urls import path

from . import views

app_name = "documents"

urlpatterns = [
    path("upload/placement/<int:pk>/", views.upload_for_placement, name="upload_placement"),
    path("<int:pk>/download/", views.download, name="download"),
    path("<int:pk>/delete/", views.delete, name="delete"),
    # Introduction letters
    path("letter/", views.my_letter, name="my_letter"),
    path("letters/", views.LetterListView.as_view(), name="letter_list"),
    path("letters/issue/", views.letter_issue, name="letter_issue"),
    path("letters/<int:pk>/download/", views.letter_download, name="letter_download"),
    path("letters/<int:pk>/revoke/", views.letter_revoke, name="letter_revoke"),
    path("review/", views.DocumentReviewListView.as_view(), name="review_list"),
    path("<int:pk>/review/", views.review, name="review"),
]
