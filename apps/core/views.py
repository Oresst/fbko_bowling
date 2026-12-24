from calendar import Calendar as MonthCalendar
from collections import defaultdict
from itertools import groupby

from django.core.paginator import Paginator
from django.db.models import Prefetch
from django.db.models.functions import Coalesce
from django.http import Http404, QueryDict
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.utils.cache import add_never_cache_headers

from . import content, protocols
from .documents import catalog
from .news import news_blocks
from .results import demo_results, result_articles, tournament_results
from .models import Calendar, News, Photo, Year
from .protocol_data import ARCHIVE_GAMES, ATHLETES

STATISTICS_PAGE_SIZE = 15


def _can_view_drafts(user):
    return user.is_active and user.is_staff


def _visible_news(user):
    items = News.objects.all()

    if not _can_view_drafts(user):
        items = items.filter(is_published=True)

    return items.annotate(display_date=Coalesce('published_at', 'created_at'))


def _render_news(request, template, context):
    response = render(request, template, context)
    if _can_view_drafts(request.user):
        add_never_cache_headers(response)
    return response


def _news_cards(items):
    return items.select_related('category', 'cover_template').prefetch_related(
        Prefetch('photos', queryset=Photo.objects.filter(is_cover=True)),
    ).defer('content').order_by('-display_date', '-pk')


def _events(period, today):
    events = Calendar.objects.order_by('starts_on', 'pk')
    if period == 'upcoming':
        return events.filter(ends_on__gte=today)
    if period == 'past':
        return events.filter(ends_on__lt=today).reverse()
    return events


def home(request):
    categories = {'all': 'Все', 'tournaments': 'Турниры'}
    category = request.GET.get('category')

    news = _visible_news(request.user)
    if category == 'tournaments':
        news = news.filter(tournament__isnull=False)
    else:
        category = 'all'

    news = list(_news_cards(news)[:5])

    return _render_news(request, 'core/home.html', {
        'categories': categories,
        'category': category,
        'featured': news[0] if news else None,
        'feed': news[1:5],
        'season': Year.current(),
        'events': _events('upcoming', timezone.localdate())[:3],
        'documents': content.DOCUMENT_LINKS,
    })


def calendar(request):
    today = timezone.localdate()
    periods = {'upcoming': 'Предстоящие', 'past': 'Прошедшие', 'all': 'Все'}
    period = request.GET.get('period')
    if period not in periods:
        period = 'upcoming'
    events = _events(period, today).select_related('regulation')
    years = [str(d.year) for d in Calendar.objects.dates('starts_on', 'year', order='DESC')]
    year = request.GET.get('year')
    filters = QueryDict(mutable=True)
    if year in years:
        filters['year'] = year
        events = events.filter(starts_on__year=year)
    if period != 'upcoming':
        filters['period'] = period

    months = []
    for month, group in groupby(events, key=lambda event: event.starts_on.replace(day=1)):
        items = list(group)
        months.append({
            'date': month,
            'weeks': MonthCalendar().monthdayscalendar(month.year, month.month),
            'days': {event.starts_on.day for event in items},
            'events': items,
        })
    return render(request, 'core/calendar.html', {
        'months': months,
        'years': years,
        'periods': periods,
        'period': period,
        'filters': filters,
        'today': today,
        'has_events': bool(years),
    })


def archive(request):
    visible = _visible_news(request.user)
    categories = {'all': 'Все'}
    categories.update({
        str(pk): name for pk, name in visible.order_by('category__name')
        .values_list('category_id', 'category__name').distinct()
    })
    category = request.GET.get('category', 'all')
    if category not in categories:
        category = 'all'
    news = _news_cards(visible)
    years = [str(day.year) for day in visible.datetimes('display_date', 'year', order='DESC')]
    year = request.GET.get('year', '')
    filters = QueryDict(mutable=True)
    if year in years:
        filters['year'] = year
        news = news.filter(display_date__year=year)
    if category != 'all':
        filters['category'] = category
        news = news.filter(category_id=category)

    paginator = Paginator(news, 6)
    page = paginator.get_page(request.GET.get('page'))
    return _render_news(request, 'core/archive.html', {
        'categories': categories,
        'category': category,
        'years': years,
        'filters': filters,
        'page_obj': page,
        'page_numbers': paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1),
    })


def article(request, pk):
    items = _visible_news(request.user).select_related(
        'category', 'cover_template', 'tournament__protocol', 'tournament__year',
    )
    item = get_object_or_404(items, pk=pk)
    filters = request.GET.copy()
    filters.pop('division', None)
    context = {
        'item': item, 'is_draft': not item.is_published,
        'blocks': news_blocks(item.content or ''), 'attachments': item.documents.order_by('title'),
        'photos': item.photos.filter(is_cover=False),
        'parent': 'Все новости', 'parent_url': reverse('core:archive', query=filters),
    }
    if item.tournament_id:
        context.update(tournament_results(item.tournament, request.GET.get('division')))
    if not item.is_published:
        context['parent'] = 'Новости в панели'
        context['parent_url'] = reverse('panel:news', query={'status': 'draft'})
    elif item.tournament_id and request.GET.get('from') == 'results':
        year = request.GET.get('year')
        context['parent'] = 'Результаты'
        context['parent_url'] = reverse(
            'core:results', query={'year': year} if year else None, fragment=f'tournament-{item.tournament_id}',
        )
    return _render_news(request, 'core/detail.html', context)


def report(request, slug):
    event = next((row for row in demo_results() if row['slug'] == slug), None)
    if not event:
        raise Http404
    year = request.GET.get('year')
    context = {
        'event': event, 'item': {**event, 'protocol_title': event['title'], 'category': event['format']},
        'parent': 'Результаты',
        'parent_url': reverse('core:results', query={'year': year} if year else None, fragment=slug),
    }
    template = 'core/detail.html'
    if slug in protocols.REPORTS:
        division = request.GET.get('division')
        if division not in protocols.DIVISIONS:
            division = 'men'
        data = protocols.REPORTS[slug](division)
        context.update(division=division, divisions=protocols.DIVISIONS,
                       division_name=protocols.DIVISIONS[division], report=data)
        template = data['template']
    elif slug in content.RESULTS:
        context['standings'] = _standings(slug)
    return render(request, template, context)


def documents(request):
    tab = request.GET.get('tab', 'all')
    if tab not in content.DOCUMENT_TABS:
        tab = 'all'
    groups = []
    records = catalog()
    for key, label in content.DOCUMENT_TABS.items():
        if key == 'all' or tab not in ('all', key):
            continue
        files = [doc for doc in records if doc['group'] == key]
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
    events = sorted(result_articles(), key=lambda event: event['date'], reverse=True)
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
    for event in demo_results():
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
                'core:report', args=[event['slug']],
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
