from calendar import Calendar
from collections import defaultdict
from itertools import groupby

from django.core.paginator import Paginator
from django.http import Http404, QueryDict
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone

from . import content, protocols
from .news import news_blocks
from .protocol_data import ARCHIVE_GAMES, ATHLETES

STATISTICS_PAGE_SIZE = 15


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
    if item['category'] == 'news':
        context['blocks'] = news_blocks(item['body'])
        if item.get('documents'):
            library = {doc['file']: doc for doc in content.DOCUMENTS}
            context['attachments'] = [library[key] for key in item['documents'] if key in library]
    if _has_results(event_slug):
        context['event'] = next(event for event in content.EVENTS if event['slug'] == event_slug)
    if event_slug in protocols.REPORTS:
        division = request.GET.get('division')
        if division not in protocols.DIVISIONS:
            division = 'men'
        report = protocols.REPORTS[event_slug](division)
        context['division'] = division
        context['divisions'] = protocols.DIVISIONS
        context['division_name'] = protocols.DIVISIONS[division]
        context['division_summary'] = item.get('division_summary', {}).get(division)
        template = report['template']
        context['report'] = report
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
        {
            'name': ATHLETES[key].name if key in ATHLETES else key,
            'slug': key if key in ATHLETES else None,
            'games': games,
            'total': sum(games),
        }
        for key, *games in content.RESULTS[slug]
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


def _individual_results():
    for event in _result_articles():
        key = event['slug']
        if key in protocols.REPORTS:
            for division in protocols.DIVISIONS:
                report = protocols.REPORTS[key](division)
                for slug, (place, games) in protocols.player_results(report).items():
                    yield event, slug, division, place, games
        elif key in content.RESULTS:
            for place, row in enumerate(_standings(key), 1):
                if row['slug'] and row['games']:
                    yield event, row['slug'], None, place, list(protocols.numbered_games(row['games']))
        else:
            for slug, (place, scores, matches) in ARCHIVE_GAMES.get(key, {}).items():
                yield event, slug, None, place, [*protocols.numbered_games(scores), *matches]


def _year_stats(tournaments):
    scores = [score for event in tournaments for _, score in event['games']]
    total = sum(scores)
    return {
        'tournament_count': len(tournaments),
        'total': total,
        'game_count': len(scores),
        'average': protocols.average_score(total, len(scores)),
        'best': max(scores, default=None),
        'worst': min(scores, default=None),
    }


def _selected_year(request, years):
    year = request.GET.get('year')
    if year in years:
        return year
    return years[0] if years else None


def _seasons():
    seasons = defaultdict(lambda: defaultdict(list))
    for event, slug, division, place, games in _individual_results():
        if games:
            seasons[str(event['date'].year)][slug].append({
                **event, 'division': division, 'place': place, 'games': games,
            })
    return seasons


def _statistics_rows(season, division):
    rows = [
        {'slug': slug, 'athlete': ATHLETES[slug], **_year_stats(tournaments)}
        for slug, tournaments in season.items() if ATHLETES[slug].division == division
    ]
    rows.sort(key=lambda row: (-row['total'], row['athlete'].name))
    return rows


def statistics(request):
    seasons = _seasons()
    years = sorted(seasons, reverse=True)
    year = _selected_year(request, years)
    division = request.GET.get('division')
    if division not in protocols.DIVISIONS:
        division = 'men'
    filters = QueryDict(mutable=True)
    if year:
        filters['year'] = year
    filters['division'] = division
    rows = _statistics_rows(seasons.get(year, {}), division)
    paginator = Paginator(rows, STATISTICS_PAGE_SIZE)
    page = paginator.get_page(request.GET.get('page'))
    return render(request, 'core/statistics.html', {
        'years': years,
        'filters': filters,
        'divisions': protocols.DIVISIONS,
        'division_name': protocols.DIVISIONS[division],
        'page_obj': page,
        'page_numbers': paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1),
    })


def _athlete_tournaments(events):
    for event in sorted(events, key=lambda event: event['date'], reverse=True):
        scores = [score for _, score in event['games']]
        total = sum(scores)
        yield {
            **event, 'best': max(scores), 'total': total,
            'average': protocols.average_score(total, len(scores)),
            'url': reverse(
                'core:article', args=[event['article_slug']],
                query={'division': event['division']} if event['division'] else None,
                fragment='results' if event['has_table'] else None,
            ),
        }


def athlete(request, slug):
    if slug not in ATHLETES:
        raise Http404
    seasons = _seasons()
    years = sorted((year for year, season in seasons.items() if slug in season), reverse=True)
    year = _selected_year(request, years)
    season = seasons.get(year, {})
    tournaments = list(_athlete_tournaments(season.get(slug, [])))
    from_statistics = request.GET.get('from') == 'statistics'
    parent = 'core:statistics' if from_statistics else 'core:results'
    parent_query = {'year': year} if year else {}
    filters = {'year': year}
    if from_statistics:
        filters['from'] = 'statistics'
        division = ATHLETES[slug].division
        parent_query['division'] = division
        # После смены года в профиле позиция в таблице может измениться.
        for index, row in enumerate(_statistics_rows(season, division)):
            if row['slug'] == slug:
                parent_query['page'] = index // STATISTICS_PAGE_SIZE + 1
                break
    return render(request, 'core/athlete.html', {
        'athlete': ATHLETES[slug],
        'years': years,
        'filters': filters,
        'tournaments': tournaments,
        **_year_stats(tournaments),
        'parent': 'Статистика' if from_statistics else 'Результаты',
        'parent_url': reverse(parent, query=parent_query, fragment=slug if from_statistics else None),
        'current': ATHLETES[slug].name,
    })
