from django.http import Http404
from django.shortcuts import render

from . import content


def home(request):
    category = request.GET.get('category', 'all')
    if category not in content.CATEGORIES:
        category = 'all'
    news = [
        item for item in content.NEWS
        if category in ('all', item['category'])
    ]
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
    return render(request, 'core/archive.html', {
        'news': content.NEWS,
    })


def detail(request, slug, kind):
    items = content.NEWS if kind == 'news' else content.EVENTS
    for item in items:
        if item['slug'] == slug:
            return render(request, 'core/detail.html', {'item': item, 'kind': kind})
    raise Http404
