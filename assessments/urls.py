from django.urls import path

from . import views

app_name = "assessments"

urlpatterns = [
    path("placement/<int:placement_pk>/", views.assess, name="assess"),
    path("criteria/", views.criteria_list, name="criteria"),
    path("criteria/new/", views.criterion_form, name="criterion_create"),
    path("criteria/<int:pk>/edit/", views.criterion_form, name="criterion_edit"),
    path("criteria/<int:pk>/toggle/", views.criterion_toggle, name="criterion_toggle"),
]
