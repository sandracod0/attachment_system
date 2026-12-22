from django.urls import path

from . import views

app_name = "placements"

urlpatterns = [
    path("", views.PlacementListView.as_view(), name="list"),
    path("mine/", views.my_placement, name="mine"),
    path("students/", views.StudentListView.as_view(), name="students"),
    path("<int:pk>/", views.placement_detail, name="detail"),
    path("<int:pk>/allocate/", views.allocate, name="allocate"),
    path("<int:pk>/update/", views.update, name="update"),
    path("<int:pk>/supervision/", views.supervision_add, name="supervision_add"),
    path("supervision/", views.supervision_log, name="supervision_log"),
]
