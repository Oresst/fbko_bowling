from calendar import Calendar
from itertools import groupby

from django.core.paginator import Paginator
from django.http import Http404, QueryDict
from django.shortcuts import render
from django.utils import timezone

from . import content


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
        'documents': content.DOCUMENTS,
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


def detail(request, slug, kind):
    items = content.NEWS if kind == 'news' else content.EVENTS
    item = next((item for item in items if item['slug'] == slug), None)
    if item is None:
        raise Http404

    context = {'item': item, 'kind': kind}
    if kind == 'event':
        filters = QueryDict(mutable=True)
        if request.GET.get('year') == str(item['date'].year):
            filters['year'] = request.GET['year']
        if request.GET.get('period') == 'all':
            filters['period'] = 'all'
        elif item['date'] < timezone.localdate():
            filters['period'] = 'past'
        context['calendar_filters'] = filters
    return render(request, 'core/detail.html', context)
