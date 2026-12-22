import csv
from calendar import Calendar
from itertools import groupby

from django.core.paginator import Paginator
from django.http import Http404, HttpResponse, QueryDict
from django.shortcuts import render
from django.urls import reverse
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


def _result_articles():
    return {
        article['event_slug']: article['slug']
        for article in content.NEWS
        if article.get('event_slug') and content.RESULTS.get(article['event_slug'])
    }


def detail(request, slug, kind):
    items = content.NEWS if kind == 'news' else content.EVENTS
    item = next((item for item in items if item['slug'] == slug), None)
    if item is None:
        raise Http404

    context = {'item': item, 'kind': kind}
    if kind == 'event':
        context['result_article'] = _result_articles().get(slug)
        filters = QueryDict(mutable=True)
        if request.GET.get('year') == str(item['date'].year):
            filters['year'] = request.GET['year']
        if request.GET.get('period') == 'all':
            filters['period'] = 'all'
        elif item['date'] < timezone.localdate():
            filters['period'] = 'past'
        context['parent'] = 'Календарь турниров'
        context['parent_url'] = reverse(
            'core:calendar', query=filters, fragment=f"day-{item['date'].isoformat()[:7]}-{item['date'].day}",
        )
    else:
        context['parent'] = 'Все новости'
        context['parent_url'] = reverse('core:archive', query=request.GET)
        event_slug = item.get('event_slug')
        if content.RESULTS.get(event_slug):
            context['standings'] = _standings(event_slug)
            if request.GET.get('from') == 'results':
                context['parent'] = 'Результаты'
                year = request.GET.get('year')
                context['parent_url'] = reverse(
                    'core:results', query={'year': year} if year else None, fragment=event_slug,
                )
    return render(request, 'core/detail.html', context)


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
    articles = _result_articles()
    events = [event for event in content.EVENTS if event['slug'] in articles]
    years = sorted({str(event['date'].year) for event in events}, reverse=True)
    filters = QueryDict(mutable=True)
    year = request.GET.get('year')
    if year in years:
        filters['year'] = year
        events = [event for event in events if str(event['date'].year) == year]
    return render(request, 'core/results.html', {
        'years': years,
        'filters': filters,
        'tournaments': [
            {**event, 'article_slug': articles[event['slug']]}
            for event in sorted(events, key=lambda event: event['date'], reverse=True)
        ],
    })


def results_csv(request, slug):
    if not content.RESULTS.get(slug):
        raise Http404
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{slug}.csv"'
    response.write('\ufeff')
    writer = csv.writer(response, delimiter=';')
    rows = _standings(slug)
    games = [f'Игра {n}' for n in range(1, len(rows[0]['games']) + 1)]
    writer.writerow(['Место', 'Участники', *games, 'Сумма'])
    for place, row in enumerate(rows, 1):
        writer.writerow([place, row['name'], *row['games'], row['total']])
    return response
