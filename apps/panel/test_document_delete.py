from datetime import date
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import Client
from django.urls import reverse

from apps.core.models import Calendar, Document, DocumentType, News, NewsDocument, Year
from apps.core.testing import NewsFixture

from .views import _documents


class DocumentDeleteTests(NewsFixture):
    def setUp(self):
        self.client.force_login(self.editor)
        self.year = Year.objects.create(year=2026, **self.audit)
        self.author = get_user_model().objects.create_user('writer', first_name='Анна', last_name='Петрова')
        self.doc = Document.objects.create(
            title='Положение Кубка', year=self.year, document_type=DocumentType.REGULATION,
            object_key='regulation/2026/cup.pdf', original_name='Кубок.pdf', size=1024,
            created_by=self.author, updated_by=self.editor,
        )
        self.url = reverse('panel:document_delete', args=[self.doc.pk])
        self.storage = self.enterContext(patch('apps.core.storage.remove'))

    def event(self, name):
        return Calendar.objects.create(
            title=name, year=self.year, regulation=self.doc, starts_on=date(2026, 3, 1),
            ends_on=date(2026, 3, 2), venue='Калуга', tournament_type='singles', **self.audit,
        )

    def test_author_editor_search_and_delete_links(self):
        with self.assertNumQueries(1):
            _documents()
        listing = self.client.get('/panel/documents/', {'q': 'Петрова editor'})
        self.assertContains(listing, '<td data-label="Создатель">Анна Петрова</td>', html=True)
        self.assertContains(listing, '<td data-label="Редактор">editor</td>', html=True)
        self.assertContains(listing, self.url)
        self.assertContains(self.client.get(reverse('panel:document_edit', args=[self.doc.pk])), self.url)
        self.assertNotContains(self.client.get('/documents/'), self.author.get_full_name())

    def test_only_confirmed_staff_post(self):
        page = self.client.get(self.url)
        self.assertContains(page, 'Документ не прикреплён')
        self.assertContains(page, self.doc.url)
        self.assertContains(self.client.post(self.url, {}), 'подтвердите удаление заново')
        data = {'confirm': page.context['confirmation']}
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.editor)
        self.assertEqual(csrf.post(self.url, data).status_code, 403)
        self.client.force_login(self.author)
        for response in [self.client.get(self.url), self.client.post(self.url, data)]:
            self.assertRedirects(response, f'/panel/login/?next={self.url}', fetch_redirect_response=False)
        self.assertTrue(Document.objects.filter(pk=self.doc.pk).exists())
        self.storage.assert_not_called()

    def test_lists_all_links_and_removes_only_document(self):
        self.draft.documents.add(self.doc)
        self.items[0].documents.add(self.doc)
        events = [self.event('Кубок региона'), self.event('Первенство')]
        page = self.client.get(self.url)
        for article in [self.draft, self.items[0]]:
            self.assertContains(page, article.title)
            self.assertContains(page, reverse('core:article', args=[article.pk]))
        self.assertContains(page, 'Не опубликована')
        for event in events:
            self.assertContains(page, event.title)
            self.assertContains(page, reverse('panel:calendar_edit', args=[event.pk]))
        self.assertContains(page, 'исчезнет ссылка на регламент')
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.url, {'confirm': page.context['confirmation']})
            self.storage.assert_not_called()
        self.assertRedirects(response, '/panel/documents/')
        self.assertFalse(Document.objects.filter(pk=self.doc.pk).exists())
        self.assertFalse(NewsDocument.objects.filter(document=self.doc).exists())
        self.assertEqual(News.objects.filter(pk__in=[self.draft.pk, self.items[0].pk]).count(), 2)
        self.assertEqual(Calendar.objects.filter(regulation=None).count(), 2)
        self.storage.assert_called_once_with(settings.MINIO_DOCUMENT_BUCKET, self.doc.object_key)
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_new_attachments_or_replacement_require_new_confirmation(self):
        page = self.client.get(self.url)
        for change in [
            lambda: self.draft.documents.add(self.doc),
            lambda: self.event('Новый турнир'),
            lambda: Document.objects.filter(pk=self.doc.pk).update(object_key='new.pdf'),
        ]:
            change()
            page = self.client.post(self.url, {'confirm': page.context['confirmation']})
            self.assertContains(page, 'подтвердите удаление заново')
        self.assertContains(page, 'Новый турнир')
        self.assertContains(page, self.draft.title)
        self.assertTrue(Document.objects.filter(pk=self.doc.pk).exists())
        self.storage.assert_not_called()

    def test_rollback_keeps_document_links_and_pdf(self):
        self.draft.documents.add(self.doc)
        event = self.event('Кубок города')
        token = self.client.get(self.url).context['confirmation']
        with self.captureOnCommitCallbacks(execute=True):
            with transaction.atomic():
                self.assertEqual(self.client.post(self.url, {'confirm': token}).status_code, 302)
                self.assertFalse(Document.objects.filter(pk=self.doc.pk).exists())
                transaction.set_rollback(True)
        event.refresh_from_db()
        self.assertEqual(event.regulation, self.doc)
        self.assertEqual(self.draft.documents.get(), self.doc)
        self.storage.assert_not_called()
