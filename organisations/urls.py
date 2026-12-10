from django.urls import path

from . import views

app_name = "organisations"

urlpatterns = [
    path("", views.OrganisationListView.as_view(), name="list"),
    path("new/", views.organisation_form, name="create"),
    path("<int:pk>/edit/", views.organisation_form, name="edit"),
    path("<int:pk>/delete/", views.organisation_delete, name="delete"),
]
