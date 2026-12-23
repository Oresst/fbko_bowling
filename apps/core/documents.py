"""Документы для публичной библиотеки и панели."""

from django.utils import timezone

from . import content
from .models import Document, DocumentType


def catalog():
    groups = {DocumentType.REGULATION: 'rules', DocumentType.FEDERATION: 'general'}
    files = Document.objects.filter(document_type__in=groups).order_by('-created_at')
    return [
        {'title': doc.title, 'group': groups[doc.document_type], 'url': doc.url,
         'size': doc.size, 'date': timezone.localdate(doc.created_at)}
        for doc in files
    ] + content.DOCUMENTS
