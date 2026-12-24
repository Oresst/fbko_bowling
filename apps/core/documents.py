"""Документы для публичной библиотеки и панели."""

from django.utils import timezone

from .models import Document, DocumentType


def catalog(*, include_news=False):
    groups = {DocumentType.REGULATION: 'rules', DocumentType.FEDERATION: 'general'}
    if include_news:
        groups[DocumentType.NEWS] = 'news'
    files = Document.objects.filter(document_type__in=groups).select_related('year').order_by('-created_at')
    return [
        {'id': doc.pk, 'title': doc.title, 'group': groups[doc.document_type], 'url': doc.url,
         'size': doc.size, 'year': doc.year.year, 'date': timezone.localdate(doc.created_at)}
        for doc in files
    ]
