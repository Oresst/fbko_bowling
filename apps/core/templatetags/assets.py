from urllib.parse import urlencode

from django import template
from django.conf import settings
from django.templatetags.static import static
from django.utils.html import format_html

register = template.Library()


@register.simple_tag
def stylesheet(path):
    query = urlencode({'vesion': settings.CSS_VERSION})
    return format_html('<link rel="stylesheet" href="{}?{}">', static(path), query)
