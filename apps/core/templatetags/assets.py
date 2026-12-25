import json
from urllib.parse import urlencode

from django import template
from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.templatetags.static import static
from django.utils.html import format_html

from apps.core.models import Holiday, Year

register = template.Library()


@register.simple_tag
def current_season():
    return Year.current()


@register.simple_tag
def new_year_active():
    return Holiday.objects.filter(code=Holiday.NEW_YEAR, is_active=True).exists()


@register.filter
def json_attr(value):
    # Экранирование кавычек и HTML в атрибуте оставляем шаблонизатору Django.
    return json.dumps(value, cls=DjangoJSONEncoder, ensure_ascii=False, separators=(',', ':'))


@register.simple_tag
def stylesheet(path):
    query = urlencode({'vesion': settings.CSS_VERSION})
    return format_html('<link rel="stylesheet" href="{}?{}">', static(path), query)


@register.simple_tag
def script(path):
    query = urlencode({'vesion': settings.JS_VERSION})
    return format_html('<script src="{}?{}"></script>', static(path), query)
