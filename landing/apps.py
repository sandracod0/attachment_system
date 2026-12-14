from django.apps import AppConfig


class LandingConfig(AppConfig):
    """The public landing (home) page. No models, no business logic."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "landing"
    verbose_name = "Landing page"
