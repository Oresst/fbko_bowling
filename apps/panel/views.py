import logging
from collections import Counter
from itertools import groupby

from django.contrib import messages
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models.functions import Coalesce
from django.http import HttpResponseBadRequest, JsonResponse, QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST, require_safe
from minio.error import MinioException
from urllib3.exceptions import HTTPError

from apps.core import content
from apps.core.results import result_articles
from apps.core.models import News
from apps.core.news import news_blocks

from . import data
from .forms import CategoryCreateForm, NewsCreateForm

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


def _news():
    return [
        {'id': item.pk, 'title': item.title, 'published': item.is_published,
         'date': item.date, 'tag': item.category.name, 'tournament': item.tournament_id}
        for item in News.objects.select_related('category').defer('content', 'summary').order_by(
            Coalesce('published_at', 'created_at').desc(), '-pk',
        )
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
        for year in sorted(set(data.YEARS) | counts['news'].keys(), reverse=True)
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


@never_cache
@staff_member_required(login_url='panel:login')
@require_http_methods(['GET', 'POST'])
def news_create(request):
    form = NewsCreateForm(request.POST, request.FILES) if request.method == 'POST' else NewsCreateForm()
    if request.method == 'POST' and form.is_valid():
        try:
            item = form.save(request.user)
        except ValidationError as error:
            form.add_error(None, error)
        except IntegrityError:
            logger.exception('Конфликт при создании новости')
            form.add_error(None, 'Не удалось сохранить новость. Проверьте рубрику и доступность турнира.')
        except (MinioException, HTTPError, OSError):
            logger.exception('Не удалось загрузить вложения')
            form.add_error(None, 'Не удалось загрузить файлы. Проверьте вложения и повторите попытку.')
        else:
            messages.success(request, 'Новость опубликована.' if item.is_published else 'Черновик сохранён.')
            return redirect('panel:news')
    return render(request, 'panel/news_create.html', {
        **_panel_context(request.user, 'news'), 'title': 'Создание новости', 'form': form,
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
