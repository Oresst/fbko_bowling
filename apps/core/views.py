from calendar import Calendar as MonthCalendar, monthrange
from collections import defaultdict
from datetime import date, timedelta
from io import BytesIO

from django.core.paginator import Paginator
from django.db.models import Prefetch
from django.db.models.functions import Coalesce
from django.http import FileResponse, Http404, QueryDict
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from . import content
from .documents import catalog, require_template_access
from .news import news_blocks
from .results import DIVISIONS, result_articles, tournament_results
from .models import Calendar, CalendarKind, DivisionCode, ExcelTemplate, Gender, News, Photo, Sportsman, TournamentType
from .statistics import athlete_season, published_games, seasons, standings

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


def _news_cards(items, params, years=()):
    filters = QueryDict(mutable=True)
    year = params.get('year')
    if year in years:
        filters['year'] = year
        items = items.filter(display_date__year=year)

    category = params.get('category')
    if category in ('news', 'tournaments'):
        filters['category'] = category
        items = items.filter(tournament__isnull=category == 'news')

    cards = items.select_related('category', 'cover_template').prefetch_related(
        Prefetch('photos', queryset=Photo.objects.filter(is_cover=True)),
    ).defer('content').order_by('-display_date', '-pk')
    return cards, filters


def _events(period, today):
    events = Calendar.objects.order_by('starts_on', 'pk')

    if period == 'upcoming':
        return events.filter(ends_on__gte=today)

    if period == 'past':
        return events.filter(ends_on__lt=today).reverse()

    return events


def home(request):
    cards, filters = _news_cards(_visible_news(request.user), request.GET)
    news = list(cards.order_by('-is_pinned', '-display_date', '-pk')[:5])

    return _render_news(request, 'core/home.html', {
        'filters': filters,
        'featured': news[0] if news else None,
        'feed': news[1:5],
        'events': _events('upcoming', timezone.localdate()).filter(kind=CalendarKind.FBKO)[:3],
        'documents': content.DOCUMENT_LINKS,
    })


def _calendar_months(events, year, reverse):
    by_month = {}
    for event in events:
        start, end = event.starts_on, event.ends_on
        if year:
            start = max(start, date(year, 1, 1))
            end = min(end, date(year, 12, 31))
        month = start.replace(day=1)
        while month <= end:
            panel = by_month.setdefault(month, {'date': month, 'events': [], 'days': defaultdict(list)})
            panel['events'].append(event)
            last = month.replace(day=monthrange(month.year, month.month)[1])
            for day in range(max(start, month).day, min(end, last).day + 1):
                panel['days'][day].append(event)
            if last >= end:
                break
            month = last + timedelta(days=1)

    months = []
    for month, panel in sorted(by_month.items(), reverse=reverse):
        markers = {}
        for day, entries in panel['days'].items():
            markers[day] = {
                'events': entries,
                'kinds': list(dict.fromkeys(event.kind for event in entries)),
                'overlap': len(entries) > 1,
                'titles': ' · '.join(f'{event.get_kind_display() or "Без типа"} — {event.title}' for event in entries),
            }
        weeks = MonthCalendar().monthdayscalendar(month.year, month.month)
        panel['weeks'] = [[(day, markers.get(day)) for day in week] for week in weeks]
        months.append(panel)
    return months


def calendar(request):
    today = timezone.localdate()
    periods = {'upcoming': 'Предстоящие', 'past': 'Прошедшие', 'all': 'Все'}
    period = request.GET.get('period')

    if period not in periods:
        period = 'upcoming'

    events = _events(period, today).select_related('regulation')
    spans = Calendar.objects.values_list('starts_on__year', 'ends_on__year').distinct()
    years = sorted({str(y) for start, end in spans for y in range(start, end + 1)}, reverse=True)
    year = request.GET.get('year')

    filters = QueryDict(mutable=True)
    if year in years:
        filters['year'] = year
        events = events.filter(starts_on__year__lte=year, ends_on__year__gte=year)
    else:
        year = None

    if period != 'upcoming':
        filters['period'] = period

    kind = request.GET.get('kind')
    if kind in CalendarKind.values:
        filters['kind'] = kind
        events = events.filter(kind=kind)

    return render(request, 'core/calendar.html', {
        'months': _calendar_months(events, int(year) if year else None, period == 'past'),
        'years': years,
        'kinds': CalendarKind.choices,
        'periods': periods,
        'period': period,
        'filters': filters,
        'today': today,
        'has_events': bool(years),
    })


def news_list(request):
    visible = _visible_news(request.user)
    years = [str(day.year) for day in visible.datetimes('display_date', 'year', order='DESC')]
    news, filters = _news_cards(visible, request.GET, years)

    paginator = Paginator(news, 6)
    page = paginator.get_page(request.GET.get('page'))

    return _render_news(request, 'core/news_list.html', {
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
    filters.pop('stage', None)
    context = {
        'item': item, 'is_draft': not item.is_published,
        'blocks': news_blocks(item.content or ''), 'attachments': item.documents.order_by('title'),
        'photos': item.photos.filter(is_cover=False),
        'parent': 'Все новости', 'parent_url': reverse('core:news_list', query=filters),
    }
    template, results = tournament_results(item.tournament, request.GET.get('division'))
    context.update(results)
    if context.get('report'):
        tournament = item.tournament
        if tournament.protocol.tournament_type == TournamentType.DOUBLES:
            context['attachments'] = [
                {'title': 'Итоговый протокол', 'url': tournament.pdf_url, 'size': tournament.pdf_size},
                *context['attachments'].exclude(object_key=tournament.pdf_object_key),
            ]
        stage = request.GET.get('stage')
        if (stage == 'playoffs' and context['report']['rounds']) or (stage == 'photos' and context['photos']):
            context['active_stage'] = stage
        else:
            context['active_stage'] = 'qualification'
    if not item.is_published:
        context['parent'] = 'Новости в панели'
        context['parent_url'] = reverse('panel:news', query={'status': 'draft'})
    elif item.tournament_id and request.GET.get('from') == 'results':
        year = request.GET.get('year')
        context['parent'] = 'Результаты'
        context['parent_url'] = reverse('core:results', query={'year': year} if year else None)
    return _render_news(request, template, context)


@never_cache
@require_safe
def documents(request):
    tab = request.GET.get('tab', 'all')
    tabs = content.DOCUMENT_TABS.copy()
    if request.user.is_active and request.user.is_superuser:
        tabs['templates'] = 'Шаблоны'
    if tab == 'templates':
        require_template_access(request.user)
        return render(request, 'core/documents.html', {
            'tabs': tabs, 'tab': tab, 'templates': ExcelTemplate.objects.defer('data'),
        })
    if tab not in tabs:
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
        'tabs': tabs,
        'tab': tab,
        'groups': groups,
    })


@never_cache
@require_safe
def excel_template_download(request, pk):
    require_template_access(request.user)
    item = get_object_or_404(ExcelTemplate, pk=pk)
    return FileResponse(BytesIO(item.data), as_attachment=True, filename=item.original_name)


def results(request):
    events = list(result_articles())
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


def _selected_year(request, years):
    year = request.GET.get('year')
    if year in years:
        return year
    return years[0] if years else None


def statistics(request):
    years = seasons(published_games())
    year = _selected_year(request, years)
    division = request.GET.get('division')
    if division not in DIVISIONS:
        division = DivisionCode.MEN
    filters = QueryDict(mutable=True)
    if year:
        filters['year'] = year
    filters['division'] = division
    rows = {key: [] for key in DIVISIONS}
    for row in standings(year):
        row['url'] = reverse('core:athlete', args=[row['athlete_id']], query={'year': year, 'from': 'statistics'})
        rows[row.pop('division')].append(row)
    paginator = Paginator(rows[division], STATISTICS_PAGE_SIZE)
    page = paginator.get_page(request.GET.get('page'))
    return render(request, 'core/statistics.html', {
        'years': years,
        'filters': filters,
        'divisions': DIVISIONS,
        'division_name': DIVISIONS[division],
        'division_data': rows,
        'page_obj': page,
        'page_numbers': paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1),
    })


def athlete(request, pk):
    games = published_games().filter(member__sportsman_id=pk)
    years = seasons(games)
    if not years:
        raise Http404
    player = get_object_or_404(Sportsman, pk=pk)
    year = _selected_year(request, years)
    from_statistics = request.GET.get('from') == 'statistics'
    parent = 'core:statistics' if from_statistics else 'core:results'
    parent_query = {'year': year}
    filters = {'year': year}
    if from_statistics:
        filters['from'] = 'statistics'
        division = DivisionCode.MEN if player.gender == Gender.MALE else DivisionCode.WOMEN
        parent_query['division'] = division
        for index, row in enumerate(standings(year, division)):
            if row['athlete_id'] == pk:
                parent_query['page'] = index // STATISTICS_PAGE_SIZE + 1
                break
    return render(request, 'core/athlete.html', {
        'athlete': player, 'years': years, 'filters': filters,
        **athlete_season(games, year),
        'parent': 'Статистика' if from_statistics else 'Результаты',
        'parent_url': reverse(parent, query=parent_query),
        'current': str(player),
    })
