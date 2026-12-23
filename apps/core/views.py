from calendar import Calendar
from itertools import groupby

from django.core.paginator import Paginator
from django.http import Http404, QueryDict
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone

from . import content, protocols


def _news_by_category(request):
    category = request.GET.get('category', 'all')
    if category not in content.CATEGORIES:
        category = 'all'
    items = sorted(content.NEWS, key=lambda item: item['date'], reverse=True)
    if category != 'all':
        items = [item for item in items if item['category'] == category]
    return category, items


def _events(period, today):
    events = content.EVENTS
    if period == 'upcoming':
        events = [event for event in events if event['date'] >= today]
    elif period == 'past':
        events = [event for event in events if event['date'] < today]
    return sorted(events, key=lambda event: event['date'], reverse=period == 'past')


def home(request):
    category, news = _news_by_category(request)
    return render(request, 'core/home.html', {
        'categories': content.CATEGORIES,
        'category': category,
        'featured': news[0] if news else None,
        'feed': news[1:5],
        'season': content.SEASON,
        'events': _events('upcoming', timezone.localdate())[:3],
        'documents': content.DOCUMENT_LINKS,
    })


def calendar(request):
    today = timezone.localdate()
    periods = {'upcoming': 'Предстоящие', 'past': 'Прошедшие', 'all': 'Все'}
    period = request.GET.get('period')
    if period not in periods:
        period = 'upcoming'
    events = _events(period, today)
    years = sorted({str(item['date'].year) for item in content.EVENTS}, reverse=True)
    year = request.GET.get('year')
    filters = QueryDict(mutable=True)
    if year in years:
        filters['year'] = year
        events = [event for event in events if str(event['date'].year) == year]
    if period != 'upcoming':
        filters['period'] = period

    months = []
    for month, group in groupby(events, key=lambda event: event['date'].replace(day=1)):
        items = list(group)
        months.append({
            'date': month,
            'weeks': Calendar().monthdayscalendar(month.year, month.month),
            'days': {event['date'].day for event in items},
            'events': items,
        })
    return render(request, 'core/calendar.html', {
        'months': months,
        'regulations': {doc['file'] for doc in content.DOCUMENTS if doc['group'] == 'rules'},
        'years': years,
        'periods': periods,
        'period': period,
        'filters': filters,
        'today': today,
        'has_events': bool(content.EVENTS),
    })


def archive(request):
    category, news = _news_by_category(request)
    years = sorted({str(item['date'].year) for item in content.NEWS}, reverse=True)
    year = request.GET.get('year', '')
    filters = QueryDict(mutable=True)
    if year in years:
        filters['year'] = year
        news = [item for item in news if str(item['date'].year) == year]
    if category != 'all':
        filters['category'] = category

    paginator = Paginator(news, 6)
    page = paginator.get_page(request.GET.get('page'))
    return render(request, 'core/archive.html', {
        'categories': content.CATEGORIES,
        'category': category,
        'years': years,
        'filters': filters,
        'page_obj': page,
        'page_numbers': paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1),
    })


def _has_results(slug):
    return slug in protocols.REPORTS or bool(content.RESULTS.get(slug))


def _result_articles():
    events = {event['slug']: event for event in content.EVENTS}
    for item in content.NEWS:
        event_slug = item.get('event_slug')
        has_table = _has_results(event_slug)
        if not (item.get('protocol') or has_table):
            continue
        event = events.get(event_slug, {})
        yield {
            'slug': event_slug or item['slug'],
            'article_slug': item['slug'],
            'title': event.get('title') or item.get('protocol_title') or item['title'],
            'date': event.get('date', item['date']),
            'format': event.get('format') or item.get('format'),
            'city': event.get('city') or item.get('city'),
            'protocol': item.get('protocol'),
            'has_table': has_table,
        }


def article(request, slug):
    item = next((item for item in content.NEWS if item['slug'] == slug), None)
    if item is None:
        raise Http404

    archive_filters = request.GET.copy()
    archive_filters.pop('division', None)
    context = {
        'item': item,
        'current': None if item['category'] == 'tournaments' else item['title'],
        'parent': 'Все новости',
        'parent_url': reverse('core:archive', query=archive_filters),
    }
    event_slug = item.get('event_slug')
    template = 'core/detail.html'
    if event_slug in protocols.REPORTS:
        division = request.GET.get('division')
        if division not in protocols.DIVISIONS:
            division = 'men'
        report = protocols.REPORTS[event_slug](division)
        context['division'] = division
        context['divisions'] = protocols.DIVISIONS
        context['division_name'] = protocols.DIVISIONS[division]
        template = report['template']
        context['report'] = report
        context['event'] = next(event for event in content.EVENTS if event['slug'] == event_slug)
    elif content.RESULTS.get(event_slug):
        context['standings'] = _standings(event_slug)
    if request.GET.get('from') == 'results' and (item.get('protocol') or _has_results(event_slug)):
        context['parent'] = 'Результаты'
        year = request.GET.get('year')
        context['parent_url'] = reverse(
            'core:results', query={'year': year} if year else None, fragment=event_slug or slug,
        )
    return render(request, template, context)


def documents(request):
    tab = request.GET.get('tab', 'all')
    if tab not in content.DOCUMENT_TABS:
        tab = 'all'
    groups = []
    for key, label in content.DOCUMENT_TABS.items():
        if key == 'all' or tab not in ('all', key):
            continue
        files = [doc for doc in content.DOCUMENTS if doc['group'] == key]
        if files:
            groups.append({'title': label, 'files': files})
    return render(request, 'core/documents.html', {
        'tabs': content.DOCUMENT_TABS,
        'tab': tab,
        'groups': groups,
    })


def _standings(slug):
    rows = [
        {'name': name, 'games': games, 'total': sum(games)}
        for name, *games in content.RESULTS[slug]
    ]
    return sorted(rows, key=lambda row: row['total'], reverse=True)


def results(request):
    events = sorted(_result_articles(), key=lambda event: event['date'], reverse=True)
    years = sorted({str(event['date'].year) for event in events}, reverse=True)
    filters = QueryDict(mutable=True)
    year = request.GET.get('year')
    if year in years:
        filters['year'] = year
        events = [event for event in events if str(event['date'].year) == year]
    return render(request, 'core/results.html', {
        'years': years,
        'filters': filters,
        'tournaments': events,
    })
