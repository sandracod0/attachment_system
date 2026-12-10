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
