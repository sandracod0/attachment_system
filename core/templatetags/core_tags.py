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
    "under_verification": "badge-soft-info",
    "resubmission_required": "badge-soft-warning",
    "approved": "badge-soft-success",
    "verified": "badge-soft-success",
    "active": "badge-soft-success",
    "completed": "badge-soft-info",
    "rejected": "badge-soft-danger",
}


@register.inclusion_tag("partials/_status_badge.html")
def status_badge(obj, field="status"):
    """{% status_badge submission %} -> a coloured pill showing the status label."""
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
    from django.utils.html import format_html

    return format_html(
        '<svg class="icon {}" width="{}" height="{}" aria-hidden="true" focusable="false">'
        '<use href="{}#{}"></use></svg>',
        css, size, size, versioned_static_url("img/icons.svg"), name,
    )


# ---------------------------------------------------------------------------
# Cache-busting for our own CSS, JavaScript and icon files
# ---------------------------------------------------------------------------
_version_cache = {}


def versioned_static_url(path):
    """
    The normal static URL plus "?v=<time the file last changed>".

    Why: browsers keep a saved copy of style.css etc. If the file changes but
    its address does not, the browser may keep using the OLD copy, so a new
    page gets old styles (broken colours and icons). Adding the change time
    gives every new version of a file a new address, so browsers fetch it.
    In development the time is re-read on every request; in production it is
    read once and remembered.
    """
    from django.conf import settings
    from django.contrib.staticfiles import finders
    from django.templatetags.static import static

    if not settings.DEBUG and path in _version_cache:
        return _version_cache[path]
    found = finders.find(path)
    url = static(path)
    if found:
        import os
        url = f"{url}?v={int(os.path.getmtime(found))}"
    _version_cache[path] = url
    return url


@register.simple_tag
def static_v(path):
    """{% static_v 'css/style.css' %} -> /static/css/style.css?v=1765712345"""
    return versioned_static_url(path)


@register.filter
def simple_format(text):
    """
    Show plain text typed by a user with its line breaks kept and
    **double-star** text in bold.

    Safe by design: the WHOLE text is HTML-escaped first, so anything a user
    types (including <script>) is shown as text. Only our own <strong>, <p>
    and <br> tags are added afterwards.
    """
    import re

    from django.utils.html import escape
    from django.utils.safestring import mark_safe

    escaped = escape(text or "")
    bolded = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped, flags=re.S)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", bolded.replace("\r\n", "\n")) if p.strip()]
    return mark_safe("".join(f"<p>{p.replace(chr(10), '<br>')}</p>" for p in paragraphs))
