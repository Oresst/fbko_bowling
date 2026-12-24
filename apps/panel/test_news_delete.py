from datetime import date
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import Client
from django.urls import reverse

from apps.core.models import (
    Calendar, CoverTemplate, Division, DivisionCode, Document, DocumentType, News, NewsDocument,
    Photo, Protocol, Tournament, TournamentType, Year,
)
from apps.core.testing import NewsFixture


class NewsDeleteTests(NewsFixture):
    def setUp(self):
        self.client.force_login(self.editor)
        self.item = self.items[0]
        self.url = reverse('panel:news_delete', args=[self.item.pk])
        self.year = Year.objects.create(year=2026, **self.audit)
        self.storage = self.enterContext(patch('apps.core.storage.remove'))

    def attach(self, name, kind=DocumentType.NEWS):
        doc = Document.objects.create(
            year=self.year, title=name, document_type=kind, object_key=f'{kind}/2026/{name}.pdf',
            original_name=f'{name}.pdf', size=128, **self.audit,
        )
        self.item.documents.add(doc)
        return doc

    def confirmation(self):
        return self.client.get(self.url).context['confirmation']

    def test_staff_only_csrf_and_confirmation(self):
        for url in ['/panel/news/', f'/panel/news/{self.item.pk}/edit/']:
            self.assertContains(self.client.get(url), self.url)
        token = self.confirmation()
        self.assertContains(self.client.post(self.url, {}), 'подтвердите удаление заново')
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.editor)
        self.assertEqual(csrf.post(self.url, {'confirm': token}).status_code, 403)
        self.client.force_login(get_user_model().objects.create_user('reader'))
        for response in [self.client.get(self.url), self.client.post(self.url, {'confirm': token})]:
            self.assertRedirects(response, f'/panel/login/?next={self.url}', fetch_redirect_response=False)
        self.assertTrue(News.objects.filter(pk=self.item.pk).exists())
        self.storage.assert_not_called()

    def test_explicit_choice_and_keep_document(self):
        doc = self.attach('Положение')
        self.assertNotContains(self.client.get(self.url), 'class="delete-photos"')
        token = self.confirmation()
        for choice in ('', 'wrong'):
            response = self.client.post(self.url, {'confirm': token, 'documents': choice})
            self.assertContains(response, 'Выберите, что сделать с документами')
            self.assertEqual(self.item.documents.get(), doc)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.url, {'confirm': token, 'documents': 'keep'})
        self.assertRedirects(response, '/panel/news/')
        self.assertFalse(News.objects.filter(pk=self.item.pk).exists())
        self.assertFalse(NewsDocument.objects.filter(news=self.item).exists())
        self.assertEqual(Document.objects.get(), doc)
        self.assertTrue(CoverTemplate.objects.filter(pk=self.cover.pk).exists())
        self.assertEqual(self.client.get(f'/news/{self.item.pk}/').status_code, 404)
        self.assertEqual(self.client.post(self.url, {'confirm': token}).status_code, 404)
        self.storage.assert_not_called()

    def test_only_exclusive_files_deleted_after_commit(self):
        local = self.attach('Программа', DocumentType.FEDERATION)
        shared = self.attach('Таблица')
        self.draft.documents.add(shared)
        regulation = self.attach('Регламент', DocumentType.REGULATION)
        event = Calendar.objects.create(
            title='Кубок', year=self.year, starts_on=date(2026, 1, 2), ends_on=date(2026, 1, 2),
            tournament_type=TournamentType.DOUBLES, venue='Калуга', regulation=regulation, **self.audit,
        )
        self.item.cover_template = None
        self.item.save()
        for key in ('gallery', 'cover'):
            Photo.objects.create(
                news=self.item, object_key=key, cropped_object_key=f'{key}-crop', original_name=f'{key}.jpg',
                size=100, width=800, height=500, crop_x=0, crop_y=0, crop_width=754, crop_height=386,
                is_cover=key == 'cover', **self.audit,
            )
        page = self.client.get(self.url)
        self.assertContains(page, 'Всего фотографий — 2, включая обложку')
        self.assertContains(page, '<small>Обложка</small>', count=1)
        self.assertEqual([p.original_name for p in page.context['photos']], ['cover.jpg', 'gallery.jpg'])
        for photo in self.item.photos.all():
            self.assertContains(page, f'src="{photo.cropped_url}"')
            self.assertContains(page, f'href="{photo.url}"')
            self.assertContains(page, photo.original_name)
        self.assertEqual(page.context['exclusive'], [local])
        self.assertEqual(page.context['shared'], [shared, regulation])
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.url, {'confirm': page.context['confirmation'], 'documents': 'delete'})
            self.storage.assert_not_called()
        self.assertRedirects(response, '/panel/news/')
        self.assertFalse(Photo.objects.filter(news=self.item).exists())
        self.assertFalse(Document.objects.filter(pk=local.pk).exists())
        self.assertEqual(self.draft.documents.get(), shared)
        event.refresh_from_db()
        self.assertEqual(event.regulation, regulation)
        self.assertCountEqual([call.args for call in self.storage.call_args_list], [
            (settings.MINIO_DOCUMENT_BUCKET, local.object_key),
            *((settings.MINIO_PHOTO_BUCKET, key) for key in ('cover', 'cover-crop', 'gallery', 'gallery-crop')),
        ])

    def test_recheck_after_shared_file_becomes_exclusive(self):
        doc = self.attach('Документ')
        self.draft.documents.add(doc)
        page = self.client.get(self.url)
        self.assertNotContains(page, 'name="documents"')
        self.draft.documents.remove(doc)
        response = self.client.post(self.url, {'confirm': page.context['confirmation'], 'documents': 'delete'})
        self.assertContains(response, 'подтвердите удаление заново')
        self.assertEqual(response.context['exclusive'], [doc])
        self.assertEqual(self.item.documents.get(), doc)
        self.storage.assert_not_called()

    def test_preserve_tournament_protocol_and_publication(self):
        protocol = Protocol.objects.create(created_by=self.editor, tournament_type=TournamentType.SINGLES)
        for code in DivisionCode:
            Division.objects.create(protocol=protocol, div=code)
        tournament = Tournament.create_with_protocol(
            protocol_id=protocol.pk, title='Финал', year=self.year, venue='Калуга', starts_on=date(2026, 3, 1),
            ends_on=date(2026, 3, 1), pdf_object_key='final.pdf', pdf_original_name='final.pdf', pdf_size=128,
            **self.audit,
        )
        self.item.tournament = tournament
        self.item.save()
        self.item.publish(self.editor)
        page = self.client.get(self.url)
        self.assertContains(page, 'Статус турнира не изменится')
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.url, {'confirm': page.context['confirmation']})
        self.assertRedirects(response, '/panel/news/')
        tournament.refresh_from_db()
        self.assertTrue(tournament.is_published)
        self.assertEqual(tournament.protocol, protocol)
        self.assertFalse(hasattr(tournament, 'news'))
        self.storage.assert_not_called()

    def test_rollback_leaves_records_and_storage_intact(self):
        doc = self.attach('Заявка')
        token = self.confirmation()
        with self.captureOnCommitCallbacks(execute=True):
            with transaction.atomic():
                response = self.client.post(self.url, {'confirm': token, 'documents': 'delete'})
                self.assertEqual(response.status_code, 302)
                self.assertFalse(Document.objects.filter(pk=doc.pk).exists())
                transaction.set_rollback(True)
        self.assertEqual(self.item.documents.get(), doc)
        self.storage.assert_not_called()
