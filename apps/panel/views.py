import logging
from datetime import timedelta
from itertools import groupby

from django.contrib import messages
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, F
from django.db.models.functions import Coalesce, ExtractYear
from django.http import HttpResponseBadRequest, JsonResponse, QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST, require_safe
from minio.error import MinioException
from urllib3.exceptions import HTTPError

from apps.core import content
from apps.core.documents import catalog
from apps.core.results import demo_results, result_articles
from apps.core.models import Calendar, Document, DocumentType, News, Protocol, Technical, Tournament, Year
from apps.core.news import news_blocks

from . import data
from .forms import CalendarForm, CategoryCreateForm, DocumentForm, NewsForm, YearCreateForm

logger = logging.getLogger(__name__)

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


def _display_name(user):
    return user.get_full_name() or user.get_username()


def _news():
    items = News.objects.select_related('category', 'created_by', 'updated_by').only(
        'title', 'is_published', 'published_at', 'created_at', 'tournament_id', 'category__name',
        'created_by__first_name', 'created_by__last_name', 'created_by__username',
        'updated_by__first_name', 'updated_by__last_name', 'updated_by__username',
    ).order_by(Coalesce('published_at', 'created_at').desc(), '-pk')
    return [
        {'id': item.pk, 'title': item.title, 'published': item.is_published,
         'creator': _display_name(item.created_by), 'editor': _display_name(item.updated_by),
         'date': item.date, 'tag': item.category.name, 'tournament': item.tournament_id}
        for item in items
    ]


def _documents():
    labels = {**content.DOCUMENT_TABS, 'news': DocumentType.NEWS.label}
    return [{**doc, 'group_title': labels[doc['group']]} for doc in catalog(include_news=True)]


def _calendar():
    return [
        {'id': event.pk, 'date': event.starts_on, 'ends_on': event.ends_on,
         'title': event.title, 'venue': event.venue,
         'format': event.get_tournament_type_display(), 'regulation': event.regulation}
        for event in Calendar.objects.select_related('regulation').order_by('-starts_on', '-pk')
    ]


def _protocols():
    events = {event['slug']: event for event in demo_results()}
    return [
        {'date': imported, 'event': events[key], 'published': published}
        for imported, key, published in data.PROTOCOLS
    ]


def _year_counts(records, season):
    return dict(records.order_by().values(season_number=season).annotate(total=Count('pk'))
                .values_list('season_number', 'total'))


def _years():
    years = list(Year.objects.values_list('year', flat=True))
    if not years:
        return []
    counts = {
        'news': _year_counts(News.objects.all(), ExtractYear(Coalesce('published_at', 'created_at'))),
        'documents': _year_counts(Document.objects.all(), F('year__year')),
        'calendar': _year_counts(Calendar.objects.all(), F('year__year')),
        'protocols': _year_counts(Protocol.objects.all(), ExtractYear('created_at')),
        'results': _year_counts(Tournament.objects.filter(is_published=True), F('year__year')),
    }
    return [
        {'year': year, 'current': year == years[0], **{key: count.get(year, 0) for key, count in counts.items()}}
        for year in years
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
    fields = [item.get(key, '') for key in ('title', 'tag', 'creator', 'editor', 'group_title', 'format', 'city', 'venue')]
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
        years = sorted({str(row.get('year', row['date'].year)) for row in rows}, reverse=True)
        year = params.get('year')
        if year in years:
            filters['year'] = year
            rows = [row for row in rows if str(row.get('year', row['date'].year)) == year]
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


def _technical_context():
    snapshot = Technical.objects.filter(pk=1).first()
    if not snapshot:
        return {}

    def used(total, free):
        return round(100 * (total - free) / total, 2) if total else 0

    days, remainder = divmod(snapshot.uptime, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes = remainder // 60
    return {
        'snapshot': snapshot,
        'stale': timezone.now() - snapshot.updated_at > timedelta(minutes=10),
        'ram_used': used(snapshot.ram_total, snapshot.ram_available),
        'disk_used': used(snapshot.disk_total, snapshot.disk_free),
        'uptime': (f'{days} дн. ' if days else '') + f'{hours} ч {minutes} мин',
    }


def _panel_context(user, key):
    navigation = {name: label for name, (label, _) in SECTIONS.items()}
    if user.is_superuser:
        navigation['backups'] = 'Резервные копии'
    return {
        'section': key,
        'title': navigation[key],
        'admin_name': _display_name(user),
        'navigation': navigation.items(),
    }


@require_safe
@never_cache
@staff_member_required(login_url='panel:login')
def section(request, key):
    context = _panel_context(request.user, key)
    if key == 'technical':
        context.update(_technical_context())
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


@never_cache
@staff_member_required(login_url='panel:login')
@require_http_methods(['GET', 'POST'])
def year_create(request):
    current = Year.current()
    initial = timezone.localdate().year
    if current and current.year >= initial:
        initial = current.year + 1 if current.year < 9999 else None
    form = YearCreateForm(request.POST if request.method == 'POST' else None, initial={'year': initial})
    if request.method == 'POST' and form.is_valid():
        season, created = form.save(request.user)
        if created:
            messages.success(request, f'Добавлен {season.year} год.')
            return redirect('panel:years')
        form.add_error('year', f'{season.year} год уже есть в списке.')
    return render(request, 'panel/year_create.html', {
        **_panel_context(request.user, 'years'), 'title': 'Создание года', 'form': form, 'current': current,
    })


@never_cache
@staff_member_required(login_url='panel:login')
@require_http_methods(['GET', 'POST'])
def document_editor(request, pk=None):
    instance = get_object_or_404(Document, pk=pk) if pk is not None else None
    current = Year.current()
    form = DocumentForm(
        request.POST if request.method == 'POST' else None, request.FILES or None, instance=instance,
        initial=None if instance else {'year': current},
    )
    if request.method == 'POST' and form.is_valid():
        try:
            document = form.save(request.user)
        except IntegrityError:
            logger.exception('Конфликт при сохранении документа')
            form.add_error(None, 'Не удалось сохранить документ. Проверьте выбранный год.')
        except (MinioException, HTTPError, OSError):
            logger.exception('Не удалось загрузить документ')
            form.add_error(None, 'Не удалось загрузить PDF. Попробуйте ещё раз.')
        else:
            messages.success(request, 'Документ обновлён.' if instance else f'Документ «{document.title}» добавлен.')
            return redirect('panel:documents')
    return render(request, 'panel/document_create.html', {
        **_panel_context(request.user, 'documents'), 'form': form, 'item': instance,
        'title': 'Редактирование документа' if instance else 'Создание документа', 'current': current,
    })


@never_cache
@staff_member_required(login_url='panel:login')
@require_http_methods(['GET', 'POST'])
def calendar_editor(request, pk=None):
    instance = get_object_or_404(Calendar, pk=pk) if pk is not None else None
    form = CalendarForm(request.POST if request.method == 'POST' else None, request.FILES or None, instance=instance)
    if request.method == 'POST' and form.is_valid():
        try:
            event = form.save(request.user)
        except IntegrityError:
            logger.exception('Конфликт при сохранении события')
            form.add_error(None, 'Не удалось сохранить событие. Проверьте доступность регламента.')
        except (MinioException, HTTPError, OSError):
            logger.exception('Не удалось загрузить регламент')
            form.add_error(None, 'Не удалось загрузить регламент. Выберите PDF и повторите попытку.')
        else:
            messages.success(request, 'Событие обновлено.' if instance else f'«{event.title}» добавлено в календарь.')
            return redirect('panel:calendar')
    return render(request, 'panel/calendar_create.html', {
        **_panel_context(request.user, 'calendar'), 'form': form, 'item': instance,
        'title': 'Редактирование события' if instance else 'Создание события',
    })


@never_cache
@staff_member_required(login_url='panel:login')
@require_http_methods(['GET', 'POST'])
def news_editor(request, pk=None):
    instance = get_object_or_404(News, pk=pk) if pk is not None else None
    form = NewsForm(request.POST if request.method == 'POST' else None, request.FILES or None, instance=instance)
    if request.method == 'POST' and form.is_valid():
        try:
            item = form.save(request.user)
        except ValidationError as error:
            form.add_error(None, error)
        except IntegrityError:
            logger.exception('Конфликт при сохранении новости')
            form.add_error(None, 'Не удалось сохранить новость. Проверьте рубрику и доступность турнира.')
        except (MinioException, HTTPError, OSError):
            logger.exception('Не удалось загрузить вложения')
            form.add_error(None, 'Не удалось загрузить файлы. Проверьте вложения и повторите попытку.')
        else:
            if instance and form.cleaned_data['action'] == 'save':
                messages.success(request, 'Изменения сохранены.')
            else:
                messages.success(request, 'Новость опубликована.' if item.is_published else 'Черновик сохранён.')
            return redirect('panel:news')
    return render(request, 'panel/news_create.html', {
        **_panel_context(request.user, 'news'), 'form': form, 'item': instance,
        'title': 'Редактирование новости' if instance else 'Создание новости',
        'category_form': CategoryCreateForm(), 'covers': form.fields['cover_template'].queryset,
    })


@never_cache
@staff_member_required(login_url='panel:login')
@require_POST
def category_create(request):
    form = CategoryCreateForm(request.POST)
    if not form.is_valid():
        return JsonResponse({'error': form.errors['name'][0]}, status=400)
    category, created = form.save(request.user)
    return JsonResponse({'id': category.pk, 'name': category.name}, status=201 if created else 200)


@never_cache
@staff_member_required(login_url='panel:login')
@require_POST
def news_preview(request):
    return render(request, 'includes/news_body.html', {'blocks': news_blocks(request.POST.get('content', ''))})


@never_cache
@staff_member_required(login_url='panel:login')
@require_POST
@transaction.atomic
def news_publication(request, pk):
    item = get_object_or_404(News, pk=pk)
    if request.POST.get('action') == 'publish':
        item.publish(request.user)
        messages.success(request, 'Новость опубликована.')
    elif request.POST.get('action') == 'unpublish':
        item.unpublish(request.user)
        messages.success(request, 'Новость снята с публикации.')
    else:
        return HttpResponseBadRequest()
    return redirect('panel:news')
