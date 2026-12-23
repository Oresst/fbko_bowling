from collections import Counter
from itertools import groupby

from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import QueryDict
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from apps.core import content
from apps.core.results import result_articles

from . import data

PAGE_SIZE = 15


class PanelLoginView(LoginView):
    template_name = 'panel/login.html'
    authentication_form = AdminAuthenticationForm
    next_page = 'panel:news'
    extra_context = {'title': 'Вход'}

    def get(self, request, *args, **kwargs):
        if request.user.is_active and request.user.is_staff:
            return redirect('panel:news')
        return super().get(request, *args, **kwargs)


def _news():
    return [
        *({**item, 'published': True} for item in content.NEWS),
        *({**item, 'published': False} for item in content.NEWS_DRAFTS),
    ]


def _documents():
    return [{**doc, 'group_title': content.DOCUMENT_TABS[doc['group']]} for doc in content.DOCUMENTS]


def _calendar():
    return content.EVENTS


def _protocols():
    events = {event['slug']: event for event in content.EVENTS}
    return [
        {'date': imported, 'event': events[key], 'published': published}
        for imported, key, published in data.PROTOCOLS
    ]


def _years():
    counts = {
        key: Counter(row['date'].year for row in records)
        for key, records in (
            ('news', _news()), ('documents', content.DOCUMENTS), ('calendar', content.EVENTS),
            ('protocols', _protocols()), ('results', result_articles()),
        )
    }
    return [
        {'year': year, **{key: count[year] for key, count in counts.items()}}
        for year in data.YEARS
    ]


SECTIONS = {
    'news': ('Новости', _news),
    'documents': ('Документы', _documents),
    'years': ('Годы', _years),
    'calendar': ('Календарь', _calendar),
    'protocols': ('Протоколы', _protocols),
    'results': ('Результаты', result_articles),
    'technical': ('Технический', None),
}

PUBLICATION_LABELS = {
    'news': {'published': 'Опубликована', 'draft': 'Не опубликована'},
    'protocols': {'published': 'Опубликован', 'draft': 'Не опубликован'},
}


def _normalize(text):
    return text.casefold().replace('ё', 'е')


def _matches_search(row, publication, words):
    item = row.get('event', row)
    fields = [item.get(key, '') for key in ('title', 'tag', 'group_title', 'format', 'city', 'venue')]
    fields.append(row['date'].strftime('%d.%m.%Y'))
    if 'event' in row:
        fields.append(item['date'].strftime('%d.%m.%Y'))
    if publication:
        fields.append(publication['published' if row['published'] else 'draft'])
    if row.get('protocol'):
        fields.append('PDF')
    text = _normalize(' '.join(filter(None, fields)))
    return all(word in text for word in words)


def _list_context(key, rows, params):
    filters = QueryDict(mutable=True)
    publication = PUBLICATION_LABELS.get(key)
    years = []
    if key != 'years':
        rows = sorted(rows, key=lambda row: row['date'], reverse=True)
        years = sorted({str(row['date'].year) for row in rows}, reverse=True)
        year = params.get('year')
        if year in years:
            filters['year'] = year
            rows = [row for row in rows if str(row['date'].year) == year]
        status = params.get('status')
        if publication and status in publication:
            filters['status'] = status
            rows = [row for row in rows if row['published'] == (status == 'published')]
        query = params.get('q', '').strip()
        if query:
            filters['q'] = query
            words = _normalize(query).split()
            rows = [row for row in rows if _matches_search(row, publication, words)]

    paginator = Paginator(rows, PAGE_SIZE)
    page = paginator.get_page(params.get('page'))
    groups = [(None, page.object_list)]
    if key != 'years':
        groups = [
            (month, list(items))
            for month, items in groupby(page, key=lambda row: row['date'].replace(day=1))
        ]
    return {
        'publication': publication, 'years': years, 'filters': filters,
        'rows': page.object_list, 'groups': groups, 'page_obj': page,
        'page_numbers': paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1),
    }


def _panel_context(user, key):
    navigation = {name: label for name, (label, _) in SECTIONS.items()}
    if user.is_superuser:
        navigation['backups'] = 'Резервные копии'
    return {
        'section': key,
        'title': navigation[key],
        'admin_name': user.get_full_name() or user.get_username(),
        'navigation': navigation.items(),
    }


@require_safe
@never_cache
@staff_member_required(login_url='panel:login')
def section(request, key):
    context = _panel_context(request.user, key)
    if key == 'technical':
        context['resources'] = data.RESOURCES
    else:
        _, get_rows = SECTIONS[key]
        context.update(_list_context(key, get_rows(), request.GET))
        if key == 'years':
            context['columns'] = [title for name, (title, rows) in SECTIONS.items() if rows and name != 'years']
    return render(request, f'panel/{key}.html', context)


@require_safe
@never_cache
@staff_member_required(login_url='panel:login')
def backups(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    context = _panel_context(request.user, 'backups')
    context.update(_list_context('backups', data.BACKUPS, request.GET))
    return render(request, 'panel/backups.html', context)
