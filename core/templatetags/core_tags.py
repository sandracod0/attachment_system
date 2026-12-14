"""Small template helpers used by the shared templates."""

from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def query_replace(context, **kwargs):
    """
    Build a query string that keeps the current filters but changes one value.
    Used by pagination: {% query_replace page=2 %} -> "?q=smith&page=2"
    """
    query = context["request"].GET.copy()
    for key, value in kwargs.items():
        query[key] = value
    return "?" + query.urlencode()


@register.filter
def add_class(field, css):
    """Render a form field with an extra CSS class: {{ form.name|add_class:'x' }}"""
    existing = field.field.widget.attrs.get("class", "")
    return field.as_widget(attrs={"class": f"{existing} {css}".strip()})


# Colour of the status badge for each workflow status.
STATUS_BADGES = {
    "draft": "badge-soft-muted",
    "submitted": "badge-soft-info",
    "pending": "badge-soft-warning",
    "returned": "badge-soft-warning",
    "approved": "badge-soft-success",
    "verified": "badge-soft-success",
    "active": "badge-soft-success",
    "completed": "badge-soft-info",
    "rejected": "badge-soft-danger",
}


@register.inclusion_tag("partials/_status_badge.html")
def status_badge(obj, field="status"):
    """{% status_badge application %} -> a coloured pill showing the status label."""
    value = getattr(obj, field)
    label = getattr(obj, f"get_{field}_display")()
    return {"css": STATUS_BADGES.get(value, "badge-soft-muted"), "label": label}


@register.filter
def set_attrs(field, spec):
    """
    Render a form field with extra HTML attributes.
    {{ form.password|set_attrs:"aria-invalid=true;aria-describedby=login-error" }}
    """
    attrs = {}
    for pair in spec.split(";"):
        if "=" in pair:
            key, value = pair.split("=", 1)
            attrs[key.strip()] = value.strip()
    existing = field.field.widget.attrs.get("class", "")
    if "class" in attrs:
        attrs["class"] = f"{existing} {attrs['class']}".strip()
    return field.as_widget(attrs=attrs)


@register.simple_tag
def icon(name, size=20, css=""):
    """
    Inline a Lucide icon from the project's sprite (static/img/icons.svg).
    {% icon "bell" %} or {% icon "check" 16 "text-success" %}
    Icons are decorative (aria-hidden); the text next to them carries the meaning.
    """
    from django.templatetags.static import static
    from django.utils.html import format_html

    return format_html(
        '<svg class="icon {}" width="{}" height="{}" aria-hidden="true" focusable="false">'
        '<use href="{}#{}"></use></svg>',
        css, size, size, static("img/icons.svg"), name,
    )
