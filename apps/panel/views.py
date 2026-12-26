import logging
import re
from datetime import timedelta
from itertools import groupby
from subprocess import SubprocessError

from asgiref.sync import sync_to_async
from django.contrib import messages
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.views import LoginView
from django.core.signing import Signer
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Value
from django.db.models.functions import Coalesce, Concat, ExtractYear, Lower, Replace
from django.http import FileResponse, Http404, HttpResponse, HttpResponseBadRequest, JsonResponse, QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dates import MONTHS
from django.utils.http import content_disposition_header
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST, require_safe
from minio.error import MinioException
from urllib3.exceptions import HTTPError

from apps.core import content
from apps.core.backups import BACKUP_LIMIT, BackupInProgress, create_backup, list_backups, open_backup
from apps.core.documents import catalog_entry
from apps.core.results import result_articles
from apps.core.protocol_import import confirm_import, preview_import, protocol_version, saved_divisions
from apps.core.protocol_pdf import results_pdf
from apps.core.models import Calendar, Document, DocumentType, News, NewsDocument, Protocol, Technical, Tournament, Year
from apps.core.news import news_blocks

from .forms import (
    CalendarForm, CategoryCreateForm, DocumentForm, HolidayFormSet, NewsForm, ProtocolCreateForm, TournamentCreateForm,
    YearCreateForm,
)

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
        'title', 'is_published', 'is_pinned', 'published_at', 'created_at', 'tournament_id', 'category__name',
        'created_by__first_name', 'created_by__last_name', 'created_by__username',
        'updated_by__first_name', 'updated_by__last_name', 'updated_by__username',
    ).order_by(Coalesce('published_at', 'created_at').desc(), '-pk')
    return [
        {'id': item.pk, 'title': item.title, 'published': item.is_published, 'pinned': item.is_pinned,
         'creator': _display_name(item.created_by), 'editor': _display_name(item.updated_by),
         'date': item.date, 'tag': item.category.name, 'tournament': item.tournament_id}
        for item in items
    ]


def _documents():
    labels = {**content.DOCUMENT_TABS, 'news': DocumentType.NEWS.label}
    documents = Document.objects.select_related('year', 'created_by', 'updated_by').only(
        'title', 'document_type', 'show_in_documents', 'object_key', 'size', 'created_at', 'year__year',
        'created_by__first_name', 'created_by__last_name', 'created_by__username',
        'updated_by__first_name', 'updated_by__last_name', 'updated_by__username',
    ).order_by('-created_at', '-pk')
    rows = []
    for doc in documents:
        row = catalog_entry(doc)
        row.update(group_title=labels[row['group']], show_in_documents=doc.show_in_documents,
                   creator=_display_name(doc.created_by),
                   editor=_display_name(doc.updated_by))
        rows.append(row)
    return rows


def _calendar():
    return [
        {'id': event.pk, 'date': event.starts_on, 'ends_on': event.ends_on,
         'title': event.title, 'venue': event.venue, 'kind': event.get_kind_display(),
         'format': event.format_label, 'regulation': event.regulation}
        for event in Calendar.objects.select_related('regulation').order_by('-starts_on', '-pk')
    ]


def _protocols():
    records = Protocol.objects.select_related('created_by', 'tournament').order_by('-created_at', '-pk')
    return [
        {
            'id': item.pk, 'title': str(item), 'format': item.get_tournament_type_display(),
            'date': timezone.localdate(item.created_at), 'creator': _display_name(item.created_by),
            'tournament': item.tournament, 'status': 'free' if not item.tournament_id else
            ('published' if item.tournament.is_published else 'draft'),
        }
        for item in records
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
    'results': ('Результаты', lambda: result_articles(include_drafts=True)),
    'technical': ('Технический', None),
}

PUBLICATION_LABELS = {
    'news': {'published': 'Опубликована', 'draft': 'Не опубликована'},
    'results': {'published': 'Опубликован', 'draft': 'Не опубликован'},
    'protocols': {'free': 'Свободен', 'published': 'Опубликован', 'draft': 'Не опубликован'},
}


def _normalize(text):
    return text.casefold().replace('ё', 'е')


def _status(row):
    return row.get('status') or ('published' if row['published'] else 'draft')


def _matches_search(row, publication, words):
    fields = [row.get(key, '') for key in (
        'title', 'protocol_title', 'tag', 'creator', 'editor', 'group_title', 'format', 'kind', 'city', 'venue',
    )]
    fields.append(row['date'].strftime('%d.%m.%Y'))
    if publication:
        fields.append(publication[_status(row)])
    if row.get('status') and row.get('tournament'):
        fields.append(row['tournament'].title)
    if row.get('pdf_url'):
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
            rows = [row for row in rows if _status(row) == status]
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
    if user.is_superuser or (user.pk and user.has_perm('core.change_holiday')):
        navigation['holidays'] = 'Праздники'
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
    try:
        rows = list_backups()
    except OSError:
        logger.exception('Ошибка чтения папки резервных копий')
        messages.error(request, 'Не удалось открыть папку резервных копий.')
        rows = []
    context['latest_backup'] = rows[0] if rows else None
    context['backup_limit'] = BACKUP_LIMIT
    context['backup_size'] = sum(row['size'] for row in rows)
    context.update(_list_context('backups', rows, request.GET))
    return render(request, 'panel/backups.html', context)


@never_cache
@staff_member_required(login_url='panel:login')
@require_POST
def backup_create(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    try:
        name = create_backup()
    except BackupInProgress:
        messages.info(request, 'Копия уже создаётся. Обновите страницу через минуту.')
    except (OSError, SubprocessError, ValueError):
        logger.exception('Ошибка резервного копирования PostgreSQL')
        messages.error(request, 'Не удалось создать копию. Проверьте свободное место и журнал приложения.')
    else:
        messages.success(request, f'Копия {name} создана и проверена.')
    return redirect('panel:backups')


@never_cache
@staff_member_required(login_url='panel:login')
@require_safe
def backup_download(request, filename):
    if not request.user.is_superuser:
        raise PermissionDenied
    try:
        file = open_backup(filename)
    except OSError as error:
        raise Http404 from error
    response = FileResponse(file, as_attachment=True, filename=filename, content_type='application/octet-stream')
    if hasattr(request, 'scope'):
        # ASGI иначе преобразует синхронный итератор FileResponse в список целиком.
        async def chunks():
            read = sync_to_async(file.read)
            while chunk := await read(128 * 1024):
                yield chunk

        response.streaming_content = chunks()
    return response


@never_cache
@staff_member_required(login_url='panel:login')
@require_http_methods(['GET', 'POST'])
def holidays(request):
    if not request.user.has_perm('core.change_holiday'):
        raise PermissionDenied
    formset = HolidayFormSet(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and formset.is_valid():
        with transaction.atomic():
            formset.save()
        messages.success(request, 'Настройки праздничного оформления сохранены.')
        return redirect('panel:holidays')
    return render(request, 'panel/holidays.html', {
        **_panel_context(request.user, 'holidays'), 'formset': formset,
    })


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
@require_safe
def document_library(request):
    documents = Document.objects.select_related('year').order_by('-year__year', '-created_at', '-pk')
    year = request.GET.get('year', '')
    month = request.GET.get('month', '')
    kind = request.GET.get('type')
    if year.isdecimal() and len(year) <= 4:
        documents = documents.filter(year__year=int(year))
    if month.isdecimal() and len(month) <= 2 and int(month) in MONTHS:
        documents = documents.filter(created_at__month=int(month))
    if kind in DocumentType.values:
        documents = documents.filter(document_type=kind)
    words = _normalize(request.GET.get('q', '')[:255]).split()
    if words:
        text = Concat('title', Value(' '), 'original_name')
        documents = documents.alias(search=Replace(Lower(text), Value('ё'), Value('е')))
        for word in words:
            documents = documents.filter(search__contains=word)
    page = Paginator(documents, PAGE_SIZE).get_page(request.GET.get('page'))
    return render(request, 'panel/document_library.html', {'page': page})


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
@transaction.atomic
def document_delete(request, pk):
    submitted = request.method == 'POST'
    item = get_object_or_404(Document.objects.select_for_update() if submitted else Document, pk=pk)
    news = list(item.news.only('title', 'created_at', 'is_published', 'published_at', 'updated_at')
                .order_by(Coalesce('published_at', 'created_at').desc(), '-pk'))
    events = list(item.events.only('title', 'starts_on', 'ends_on', 'updated_at').order_by('-starts_on', '-pk'))
    state = (item.pk, item.updated_at, item.object_key, [(row.pk, row.updated_at) for row in news],
             [(row.pk, row.updated_at) for row in events])
    confirmation = Signer(salt='panel.document_delete').signature(str(state))
    error = None
    if submitted:
        if request.POST.get('confirm') == confirmation:
            item.delete()
            messages.success(request, f'Документ «{item.title}» удалён.')
            return redirect('panel:documents')
        error = 'Документ или его связи изменились. Проверьте список и подтвердите удаление заново.'
    return render(request, 'panel/document_delete.html', {
        **_panel_context(request.user, 'documents'), 'title': 'Удаление документа', 'item': item,
        'news': news, 'events': events, 'confirmation': confirmation, 'error': error,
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
@transaction.atomic
def calendar_delete(request, pk):
    submitted = request.method == 'POST'
    event = get_object_or_404(Calendar.objects.select_for_update() if submitted else Calendar, pk=pk)
    state = (event.pk, event.updated_at, event.regulation_id)
    confirmation = Signer(salt='panel.calendar_delete').signature(str(state))
    error = None
    if submitted:
        if request.POST.get('confirm') == confirmation:
            event.delete()
            messages.success(request, f'Событие «{event.title}» удалено из календаря.')
            return redirect('panel:calendar')
        error = 'Событие изменилось. Проверьте данные и подтвердите удаление заново.'
    return render(request, 'panel/calendar_delete.html', {
        **_panel_context(request.user, 'calendar'), 'title': 'Удаление события',
        'item': event, 'confirmation': confirmation, 'error': error,
    })


@never_cache
@staff_member_required(login_url='panel:login')
@require_http_methods(['GET', 'POST'])
@transaction.atomic
def protocol_editor(request, pk=None):
    submitted = request.method == 'POST'
    items = Protocol.objects.select_related('tournament')
    if submitted and pk is not None:
        items = items.select_for_update(of=('self',))
    protocol = get_object_or_404(items, pk=pk) if pk is not None else None
    form = ProtocolCreateForm(request.POST if submitted else None, request.FILES or None, instance=protocol)
    version = protocol_version(protocol) if protocol else None
    context = {'form': form, 'protocol': protocol, 'version': version}
    if submitted:
        if protocol and request.POST.get('version', version) != version:
            form.add_error(None, 'Протокол или турнир изменился. Обновите страницу и проверьте данные.')
        if form.is_valid():
            title = form.cleaned_data['title']
            if protocol and not form.cleaned_data['file']:
                protocol.title = title
                protocol.save(update_fields=['title'])
                messages.success(request, 'Название протокола сохранено.')
                return redirect('panel:protocol_detail', pk=pk)
            try:
                context.update(preview_import(
                    form.results, title, request.user, tournament_type=form.cleaned_data['tournament_type'],
                    protocol=protocol,
                ))
            except ValidationError as error:
                form.add_error('file', error)
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return render(request, 'panel/protocol_check.html', context)
    return render(request, 'panel/protocol_create.html', {
        **_panel_context(request.user, 'protocols'), **context,
        'title': 'Редактирование протокола' if protocol else 'Создание протокола',
    })


@never_cache
@staff_member_required(login_url='panel:login')
@require_POST
def protocol_confirm(request):
    try:
        protocol = confirm_import(request.POST.get('token', ''), request.user, request.POST)
    except ValidationError as error:
        messages.error(request, ' '.join(error.messages))
    except IntegrityError:
        logger.exception('Ошибка сохранения протокола')
        messages.error(request, 'Не удалось сохранить протокол. Изменения отменены.')
    else:
        messages.success(request, f'Протокол «{protocol}» сохранён.')
        return redirect('panel:protocol_detail', pk=protocol.pk)
    pk = request.POST.get('protocol_id', '')
    if pk.isascii() and pk.isdigit() and len(pk) <= 18 and Protocol.objects.filter(pk=pk).exists():
        return redirect('panel:protocol_edit', pk=pk)
    return redirect('panel:protocol_create')


def _protocol_data(pk):
    protocol = get_object_or_404(Protocol.objects.select_related('created_by', 'tournament'), pk=pk)
    divisions = saved_divisions(protocol)
    ready = len(divisions) == 2 and all(group.entries for group in divisions)
    return protocol, divisions, ready


@never_cache
@staff_member_required(login_url='panel:login')
@require_safe
def protocol_detail(request, pk):
    protocol, divisions, ready = _protocol_data(pk)
    return render(request, 'panel/protocol_detail.html', {
        **_panel_context(request.user, 'protocols'), 'title': str(protocol), 'protocol': protocol,
        'creator': _display_name(protocol.created_by), 'divisions': divisions, 'can_export': ready,
    })


@never_cache
@staff_member_required(login_url='panel:login')
@require_http_methods(['GET', 'POST'])
@transaction.atomic
def protocol_delete(request, pk):
    submitted = request.method == 'POST'
    protocol = get_object_or_404(Protocol.objects.select_for_update() if submitted else Protocol, pk=pk)
    if protocol.tournament_id:
        messages.error(request, 'Удаление невозможно. Протокол уже привязан к турниру.')
        return redirect('panel:protocol_detail', pk=pk)

    confirmation = Signer(salt='panel.protocol_delete').signature(protocol_version(protocol))
    error = None
    if submitted:
        if request.POST.get('confirm') == confirmation:
            title = str(protocol)
            protocol.delete()
            messages.success(request, f'Протокол «{title}» удалён.')
            return redirect('panel:protocols')
        error = 'Проверьте данные протокола и подтвердите удаление заново.'
    return render(request, 'panel/protocol_delete.html', {
        **_panel_context(request.user, 'protocols'), 'title': 'Удаление протокола',
        'protocol': protocol, 'creator': _display_name(protocol.created_by),
        'confirmation': confirmation, 'error': error,
    })


def _protocol_pdf_filename(protocol):
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]+', '-', protocol.title.strip())
    title = re.sub(r'(?i)\.pdf$', '', title).strip(' .')
    # Оставляем место для расширения в пределах 255 байт имени файла.
    title = title.encode('utf-8')[:251].decode('utf-8', errors='ignore').rstrip(' .')
    return f'{title}.pdf' if title else f'FBKO-Protocol-{protocol.pk}.pdf'


@never_cache
@staff_member_required(login_url='panel:login')
@require_safe
def protocol_pdf(request, pk):
    protocol, divisions, ready = _protocol_data(pk)
    if not ready:
        raise Http404('Нет результатов для формирования PDF.')
    response = HttpResponse(results_pdf(protocol, divisions), content_type='application/pdf')
    response['Content-Disposition'] = content_disposition_header(True, _protocol_pdf_filename(protocol))
    return response


@never_cache
@staff_member_required(login_url='panel:login')
@require_http_methods(['GET', 'POST'])
def tournament_editor(request, pk=None):
    tournaments = Tournament.objects.select_related('protocol', 'year')
    instance = get_object_or_404(tournaments, pk=pk) if pk is not None else None
    form = TournamentCreateForm(
        request.POST if request.method == 'POST' else None, request.FILES or None,
        instance=instance, initial=None if instance else {'protocol': request.GET.get('protocol')},
    )
    if request.method == 'POST' and form.is_valid():
        try:
            item = form.save(request.user)
        except ValidationError as error:
            form.add_error(None, error.messages)
        except IntegrityError:
            logger.exception('Конфликт при сохранении турнира')
            action = 'сохранить' if instance else 'создать'
            form.add_error(None, f'Не удалось {action} турнир. Проверьте доступность протокола.')
        except (MinioException, HTTPError, OSError):
            logger.exception('Не удалось загрузить PDF турнира')
            form.add_error(None, 'Не удалось загрузить PDF. Повторите попытку.')
        else:
            if instance:
                messages.success(request, f'Изменения в турнире «{item.title}» сохранены.')
            else:
                messages.success(request, f'Турнир «{item.title}» создан. Для показа на сайте опубликуйте его.')
            return redirect('panel:results')
        if instance:
            instance.refresh_from_db()
    return render(request, 'panel/tournament_create.html', {
        **_panel_context(request.user, 'results'), 'form': form, 'item': instance,
        'title': 'Редактирование турнира' if instance else 'Создание турнира',
    })


@never_cache
@staff_member_required(login_url='panel:login')
@require_http_methods(['GET', 'POST'])
@transaction.atomic
def tournament_publication(request, pk):
    submitted = request.method == 'POST'
    item = get_object_or_404(Tournament.objects.select_for_update() if submitted else Tournament, pk=pk)
    news = News.objects.filter(tournament=item)
    article = (news.select_for_update() if submitted else news).first()
    state = (item.pk, item.updated_at, item.is_published, article and (article.pk, article.updated_at, article.is_published))
    confirmation = Signer(salt='panel.tournament_publication').signature(str(state))
    error = None
    if submitted:
        action = request.POST.get('action')
        if request.POST.get('confirm') != confirmation:
            error = 'Данные изменились. Проверьте турнир и связанную новость ещё раз.'
        elif item.is_published and action == 'unpublish':
            item.unpublish(request.user)
            messages.success(request, f'Турнир «{item.title}» снят с публикации.')
            return redirect('panel:results')
        elif not item.is_published and (action == 'publish' or (action == 'publish_all' and article)):
            try:
                item.publish(request.user, publish_news=action == 'publish_all')
            except ValidationError as exc:
                error = ' '.join(exc.messages)
            else:
                messages.success(request, f'Турнир «{item.title}» опубликован.')
                return redirect('panel:results')
        else:
            return HttpResponseBadRequest()
    return render(request, 'panel/tournament_publication.html', {
        **_panel_context(request.user, 'results'),
        'title': 'Снятие турнира с публикации' if item.is_published else 'Публикация турнира',
        'item': item, 'article': article, 'confirmation': confirmation, 'error': error,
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
        'selected_documents': (form.cleaned_data if form.is_bound else form.initial).get('documents', []),
        'document_years': Document.objects.order_by('-year__year').values_list('year__year', flat=True).distinct(),
        'document_types': DocumentType.choices, 'months': MONTHS,
    })


def _news_documents(item, *, lock):
    documents = item.documents.order_by('pk')
    if lock:
        # Сначала блокируем PDF, затем проверяем их использование в других записях.
        documents = documents.select_for_update(of=('self',))
    documents = list(documents)
    ids = [doc.pk for doc in documents]
    shared = set(NewsDocument.objects.filter(document_id__in=ids).exclude(news=item)
                 .values_list('document_id', flat=True))
    shared.update(Calendar.objects.filter(regulation_id__in=ids).values_list('regulation_id', flat=True))
    return [doc for doc in documents if doc.pk not in shared], [doc for doc in documents if doc.pk in shared]


@never_cache
@staff_member_required(login_url='panel:login')
@require_http_methods(['GET', 'POST'])
@transaction.atomic
def news_delete(request, pk):
    submitted = request.method == 'POST'
    item = get_object_or_404(News.objects.select_for_update() if submitted else News, pk=pk)
    exclusive, shared = _news_documents(item, lock=submitted)
    photos = list(item.photos.order_by('-is_cover', 'sort_order', 'pk'))
    # Не распространяем старое подтверждение на изменившиеся вложения.
    state = (item.pk, item.updated_at, [(photo.pk, photo.updated_at) for photo in photos],
             [(doc.pk, doc.updated_at) for doc in exclusive], [doc.pk for doc in shared])
    confirmation = Signer(salt='panel.news_delete').signature(str(state))
    error = None
    if submitted:
        choice = request.POST.get('documents')
        if request.POST.get('confirm') != confirmation:
            error = 'Новость или её вложения изменились. Проверьте список и подтвердите удаление заново.'
        elif exclusive and choice not in ('keep', 'delete'):
            error = 'Выберите, что сделать с документами этой новости.'
        else:
            item.delete()
            deleted = 0
            if exclusive and choice == 'delete':
                deleted, _ = Document.objects.filter(
                    pk__in=[doc.pk for doc in exclusive], news__isnull=True, events__isnull=True,
                ).delete()
            message = 'Новость удалена.'
            if deleted:
                message += f' Удалено документов — {deleted}.'
            messages.success(request, message)
            return redirect('panel:news')
    return render(request, 'panel/news_delete.html', {
        **_panel_context(request.user, 'news'), 'title': 'Удаление новости', 'item': item,
        'exclusive': exclusive, 'shared': shared, 'photos': photos,
        'confirmation': confirmation, 'error': error,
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
def news_pin(request, pk):
    action = request.POST.get('action')
    if action not in ('pin', 'unpin'):
        return HttpResponseBadRequest()
    back = reverse('panel:news', query=request.GET)
    item = get_object_or_404(News.objects.select_for_update(), pk=pk)
    if not item.is_published:
        messages.error(request, 'Закрепить можно только опубликованную новость.')
        return redirect(back)
    if action == 'unpin':
        if item.is_pinned:
            item.set_pinned(False, request.user)
            messages.success(request, 'Закрепление снято. Главная новость снова выбирается по дате.')
        return redirect(back)
    if item.is_pinned:
        return redirect(back)

    current = News.objects.select_for_update().filter(is_pinned=True).first()
    if current:
        state = (current.pk, current.updated_at, item.pk, item.updated_at)
        confirmation = Signer(salt='panel.news_pin').signature(str(state))
        if request.POST.get('confirm') != confirmation:
            return render(request, 'panel/news_pin.html', {
                **_panel_context(request.user, 'news'), 'title': 'Заменить главную новость?',
                'current': current, 'item': item, 'confirmation': confirmation, 'back': back,
                'changed': 'confirm' in request.POST,
            })
    elif 'confirm' in request.POST:
        messages.warning(request, 'Закрепление уже снято. Выберите главную новость заново.')
        return redirect(back)

    try:
        with transaction.atomic():
            if current:
                current.set_pinned(False, request.user)
            item.set_pinned(True, request.user)
    except IntegrityError as exc:
        # Два сотрудника могли одновременно выбрать первую главную новость.
        if exc.__cause__.diag.constraint_name != 'news_single_pin':
            raise
        messages.warning(request, 'Главная новость уже изменилась. Повторите выбор для подтверждения замены.')
    else:
        messages.success(request, f'«{item.title}» закреплена на главной странице.')
    return redirect(back)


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
