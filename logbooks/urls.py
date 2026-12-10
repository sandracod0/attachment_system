from django.urls import path

from . import views

app_name = "logbooks"

urlpatterns = [
    path("mine/", views.my_logbook, name="mine"),
    path("review/", views.review_queue, name="review_queue"),
    path("placement/<int:placement_pk>/", views.placement_logbook, name="placement"),
    path("placement/<int:placement_pk>/new/", views.entry_form, name="create"),
    path("entry/<int:pk>/", views.entry_detail, name="detail"),
    path("entry/<int:pk>/edit/", views.entry_form, name="edit"),
    path("entry/<int:pk>/submit/", views.entry_submit, name="submit"),
    path("entry/<int:pk>/review/", views.entry_review, name="review"),
    path("entry/<int:pk>/comment/", views.entry_comment, name="comment"),
]
