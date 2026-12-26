"""Документы для публичной библиотеки и панели."""

from django.core.exceptions import PermissionDenied
from django.utils import timezone

from .models import Document, DocumentType


GROUPS = {DocumentType.REGULATION: 'rules', DocumentType.FEDERATION: 'general', DocumentType.NEWS: 'news'}


def require_template_access(user):
    if not (user.is_active and user.is_superuser):
        raise PermissionDenied


def catalog_entry(doc):
    return {
        'id': doc.pk, 'title': doc.title, 'group': GROUPS[doc.document_type], 'url': doc.url,
        'size': doc.size, 'year': doc.year.year, 'date': timezone.localdate(doc.created_at),
    }


def catalog(*, include_news=False):
    files = Document.objects.filter(show_in_documents=True).select_related('year').order_by('-created_at')
    if not include_news:
        files = files.exclude(document_type=DocumentType.NEWS)
    return [catalog_entry(doc) for doc in files]
