import json
from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from apps.core.models import Calendar, Category, CoverTemplate, Document, DocumentType, News, Year

from .test_documents import pdf
from .test_news import image


class EditTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = get_user_model().objects.create_user('writer', is_staff=True)
        cls.editor = get_user_model().objects.create_user('editor', is_staff=True)
        audit = {'created_by': cls.author, 'updated_by': cls.author}
        year = Year.objects.create(year=2026, **audit)
        cls.doc = Document.objects.create(
            year=year, document_type=DocumentType.REGULATION, title='Регламент', original_name='old.pdf',
            object_key='regulation/2026/old.pdf', size=123, **audit,
        )
        cls.event = Calendar.objects.create(
            year=year, starts_on=date(2026, 3, 5), ends_on=date(2026, 3, 5), venue='Калуга',
            title='Кубок', tournament_type='singles', regulation=cls.doc, **audit,
        )
        cls.news = News.objects.create(
            title='Анонс', category=Category.objects.create(name='Объявления', **audit),
            cover_template=CoverTemplate.objects.create(name='Шары', object_key='balls.svg', **audit),
            content='## Анонс', summary='Начало сезона', **audit,
        )
        cls.news.documents.add(cls.doc)
        cls.news_url = reverse('panel:news_edit', args=[cls.news.pk])
        cls.doc_url = reverse('panel:document_edit', args=[cls.doc.pk])
        cls.event_url = reverse('panel:calendar_edit', args=[cls.event.pk])
        cls.doc_data = {'year': year.pk, 'document_type': 'regulation', 'title': 'Новый регламент'}
        cls.news_data = {
            'title': 'Новый анонс', 'category': cls.news.category_id, 'content': '## Текст', 'action': 'save',
        }

    def setUp(self):
        self.client.force_login(self.editor)

    def check_editor(self, item):
        item.refresh_from_db()
        self.assertEqual(item.created_by, self.author)
        self.assertEqual(item.updated_by, self.editor)
        self.assertEqual(type(item).objects.count(), 1)

    def test_staff_only_and_missing_records(self):
        for name in ['news', 'document', 'calendar']:
            url = reverse(f'panel:{name}_edit', args=[0])
            self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(get_user_model().objects.create_user('reader'))
        for url in [self.news_url, self.doc_url, self.event_url]:
            for response in [self.client.get(url), self.client.post(url, {})]:
                self.assertRedirects(response, f'/panel/login/?next={url}', fetch_redirect_response=False)

    def test_lists_and_initial_fields(self):
        for section, url, item in [
            ('news', self.news_url, self.news), ('documents', self.doc_url, self.doc),
            ('calendar', self.event_url, self.event),
        ]:
            listing = self.client.get(reverse('panel:' + section))
            self.assertContains(listing, url)
            self.assertContains(listing, 'class="row-actions"', count=1)
            for action in ('Редактировать', 'Удалить'):
                self.assertContains(listing, f'title="{action}" aria-label="{action} «{item.title}»"')
                self.assertNotContains(listing, f'>{action}</a>')
            page = self.client.get(url)
            self.assertContains(page, 'Сохранить изменения')
            self.assertFalse(page.context['form'].is_bound)
            self.assertEqual(page.context['form']['title'].value(), item.title)
        page = self.client.get(self.news_url)
        self.assertContains(page, f'name="cover_template" value="{self.news.cover_template_id}" checked')
        self.assertEqual(page.context['form']['documents'].value(), [self.doc.pk])
        self.assertEqual(self.client.get(self.event_url).context['form']['regulation'].value(), self.doc.pk)
        page = self.client.get(self.doc_url)
        self.assertContains(page, self.doc.url)
        self.assertContains(page, 'Связанных новостей — 1, событий календаря — 1')

    @patch('apps.core.storage._client')
    def test_news_status_template_and_documents(self, client):
        data = self.news_data | {'documents': [self.doc.pk], 'cover_template': self.news.cover_template_id}
        self.assertRedirects(self.client.post(self.news_url, data), '/panel/news/')
        self.check_editor(self.news)
        self.assertEqual(self.news.title, data['title'])
        self.assertFalse(self.news.is_published)
        self.assertEqual(self.news.documents.get(), self.doc)
        self.client.post(self.news_url, data | {'action': 'publish'})
        self.news.refresh_from_db()
        published = self.news.published_at
        self.assertIsNotNone(published)
        self.assertRedirects(self.client.post(self.news_url, self.news_data), '/panel/news/')
        self.news.refresh_from_db()
        self.assertEqual(self.news.published_at, published)
        self.assertTrue(self.news.is_published)
        self.assertFalse(self.news.documents.exists())
        self.assertEqual(Document.objects.get(), self.doc)
        self.assertEqual(self.news.cover_template, CoverTemplate.objects.get())
        client.assert_not_called()

    @patch('apps.core.storage._client')
    def test_edit_own_cover_and_gallery(self, client):
        template = self.news.cover_template_id
        response = self.client.post(self.news_url, self.news_data | {
            'cover': image(), 'gallery': [image('1.png'), image('2.png')],
        })
        self.assertRedirects(response, '/panel/news/')
        cover, first, second = self.news.photos.all()
        page = self.client.get(self.news_url)
        self.assertContains(page, cover.cropped_url)
        self.assertContains(page, second.cropped_url)
        self.assertContains(self.client.post(self.news_url, self.news_data | {'remove_photos': [cover.pk]}),
                            'Новость не сохранена')
        client().reset_mock()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertRedirects(self.client.post(self.news_url, self.news_data | {
                'remove_photos': [first.pk], 'gallery': [image('3.png')],
            }), '/panel/news/')
        self.assertEqual(self.news.photos.get(is_cover=True), cover)
        self.assertEqual(list(self.news.photos.filter(is_cover=False).values_list('original_name', flat=True)),
                         ['2.png', '3.png'])
        self.assertEqual(client().put_object.call_count, 2)
        self.assertEqual([c.args[1] for c in client().remove_object.call_args_list],
                         [first.object_key, first.cropped_object_key])
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(self.news_url, self.news_data | {'cover_template': template})
        self.assertFalse(self.news.photos.filter(is_cover=True).exists())
        self.assertEqual(client().remove_object.call_count, 4)

    @patch('apps.core.storage._client')
    def test_recrop_preserves_original_and_only_replaces_preview(self, client):
        self.client.post(self.news_url, self.news_data | {'cover': image()})
        cover = self.news.photos.get()
        original, cropped = cover.object_key, cover.cropped_object_key
        client().reset_mock()
        client().get_object.return_value.read.return_value = image().read()
        edits = {'crops': json.dumps({f'photo-{cover.pk}': [1, 0, 2]})}
        with self.captureOnCommitCallbacks(execute=True):
            self.assertRedirects(self.client.post(self.news_url, self.news_data | edits), '/panel/news/')
            client().remove_object.assert_not_called()
        cover.refresh_from_db()
        self.assertEqual(cover.object_key, original)
        self.assertNotEqual(cover.cropped_object_key, cropped)
        self.assertEqual((cover.crop_x, cover.crop_y, cover.crop_width), (377, 0, 377))
        client().put_object.assert_called_once()
        client().remove_object.assert_called_once()
        self.assertEqual(client().remove_object.call_args.args[1], cropped)

    @patch('apps.core.storage._client')
    def test_document_rename_type_guard_and_move(self, client):
        self.assertRedirects(self.client.post(self.doc_url, self.doc_data), '/panel/documents/')
        self.check_editor(self.doc)
        self.assertEqual(self.doc.title, self.doc_data['title'])
        response = self.client.post(self.doc_url, self.doc_data | {'document_type': 'news'})
        self.assertContains(response, 'Документ используется как регламент в календаре.')
        client.assert_not_called()
        year = Year.objects.create(year=2027, created_by=self.author, updated_by=self.author)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.doc_url, self.doc_data | {'year': year.pk})
            self.assertRedirects(response, '/panel/documents/')
            client().remove_object.assert_not_called()
        client().copy_object.assert_called_once()
        self.assertEqual(client().remove_object.call_args.args[1], self.doc.object_key)
        self.doc.refresh_from_db()
        self.assertTrue(self.doc.object_key.startswith('regulation/2027/'))
        self.assertEqual(self.doc.original_name, 'old.pdf')

    @patch('apps.core.storage._client')
    def test_pdf_replacement_and_rollback(self, client):
        old = self.doc.object_key
        with patch.object(Document, 'save', side_effect=IntegrityError), self.assertLogs('apps.panel.views'):
            response = self.client.post(self.doc_url, self.doc_data | {'file': pdf()})
        self.assertContains(response, 'Документ не сохранён')
        client().remove_object.assert_called_once_with(*client().put_object.call_args.args[:2])
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.object_key, old)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertRedirects(self.client.post(self.doc_url, self.doc_data | {'file': pdf()}), '/panel/documents/')
        self.assertEqual(client().remove_object.call_args.args[1], old)
        self.check_editor(self.doc)
        self.assertNotEqual(self.doc.object_key, old)
        self.assertEqual(self.news.documents.get().original_name, 'Исходное имя.PDF')
        self.event.refresh_from_db()
        self.assertEqual(self.event.regulation.url, self.doc.url)

    @patch('apps.core.storage._client')
    def test_calendar_changes_year_and_regulation(self, client):
        data = {'title': 'Кубок 2028', 'starts_on': '2028-03-15', 'venue': 'Обнинск',
                'tournament_type': 'doubles', 'kind': 'fbko'}
        self.assertRedirects(self.client.post(self.event_url, data | {'regulation': self.doc.pk}), '/panel/calendar/')
        self.check_editor(self.event)
        self.assertEqual(self.event.year.year, 2028)
        self.assertEqual(self.event.starts_on, self.event.ends_on)
        self.assertEqual(self.event.regulation, self.doc)
        self.client.post(self.event_url, data | {'regulation': ''})
        self.event.refresh_from_db()
        self.assertIsNone(self.event.regulation)
        client.assert_not_called()
        self.client.post(self.event_url, data | {'regulation_file': pdf()})
        self.event.refresh_from_db()
        self.assertEqual(self.event.regulation.created_by, self.editor)
        self.assertEqual(self.event.regulation.year, self.event.year)
        self.assertEqual(self.news.documents.get(), self.doc)
        self.assertEqual(Document.objects.count(), 2)
