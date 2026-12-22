from django.core.paginator import Paginator
from django.http import Http404, QueryDict
from django.shortcuts import render

from . import content


def _news_by_category(request):
    category = request.GET.get('category', 'all')
    if category not in content.CATEGORIES:
        category = 'all'
    items = sorted(content.NEWS, key=lambda item: item['date'], reverse=True)
    if category != 'all':
        items = [item for item in items if item['category'] == category]
    return category, items


def home(request):
    category, news = _news_by_category(request)
    return render(request, 'core/home.html', {
        'categories': content.CATEGORIES,
        'category': category,
        'featured': news[0] if news else None,
        'feed': news[1:5],
        'season': content.SEASON,
        'events': content.EVENTS,
        'documents': content.DOCUMENTS,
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
    for item in items:
        if item['slug'] == slug:
            return render(request, 'core/detail.html', {'item': item, 'kind': kind})
    raise Http404
