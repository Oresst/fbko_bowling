from datetime import date
from io import BytesIO, StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from apps.core.models import (
    Category, CoverTemplate, Division, DivisionCode, Document, DocumentType, News,
    Protocol, Stage, StageCode, StageResult, Tournament, TournamentType, Year,
)


def image(name='Фото.png'):
    data = BytesIO()
    Image.new('RGB', (754, 500)).save(data, 'PNG')
    return SimpleUploadedFile(name, data.getvalue(), content_type='image/png')


class NewsCreateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user('writer', is_staff=True)
        cls.audit = {'created_by': cls.user, 'updated_by': cls.user}
        cls.category = Category.objects.create(name='Объявления', **cls.audit)
        cls.template = CoverTemplate.objects.create(name='Кубок', object_key='cup.webp', **cls.audit)
        cls.url = reverse('panel:news_create')
        cls.data = {
            'title': 'Заголовок', 'category': cls.category.pk, 'summary': 'Карточка',
            'content': '## Подзаголовок', 'cover_template': cls.template.pk, 'action': 'draft',
        }

    def setUp(self):
        self.client.force_login(self.user)

    def test_initial_form_and_empty_public_lists(self):
        page = self.client.get(self.url)
        self.assertNotContains(page, 'Новость не сохранена')
        self.assertContains(page, 'Как оформить текст в Markdown')
        self.assertContains(page, self.template.url)
        self.assertContains(page, 'Готовые обложки')
        self.assertContains(page, 'Своё фото')
        self.assertContains(page, f'<option value="{self.category.pk}">Объявления</option>', html=True)
        self.assertContains(page, reverse('panel:category_create'))
        self.assertContains(self.client.get('/panel/news/'), self.url)
        for path in ['/', '/news/']:
            self.assertContains(self.client.get(path), 'Публикаций пока нет.')

    def test_staff_required_for_all_actions(self):
        self.client.force_login(get_user_model().objects.create_user('ordinary'))
        for url in [self.url, '/panel/categories/create/', '/panel/news/preview/', '/panel/news/1/publication/']:
            response = self.client.post(url, self.data)
            self.assertRedirects(response, f'/panel/login/?next={url}', fetch_redirect_response=False)
        self.assertFalse(News.objects.exists())

    def test_create_category_and_select_in_news(self):
        url = reverse('panel:category_create')
        self.assertEqual(self.client.get(url).status_code, 405)
        for name in ['   ', 'А' * 101]:
            self.assertEqual(self.client.post(url, {'name': name}).status_code, 400)
        response = self.client.post(url, {'name': '  Детский   спорт '})
        self.assertEqual(response.status_code, 201)
        category = Category.objects.get(name='Детский спорт')
        self.assertEqual(category.created_by, self.user)
        self.assertEqual(response.json(), {'id': category.pk, 'name': category.name})
        existing = self.client.post(url, {'name': 'детский спорт'})
        self.assertEqual(existing.status_code, 200)
        self.assertEqual(existing.json(), response.json())
        self.assertEqual(Category.objects.count(), 2)
        self.assertFalse(News.objects.exists())
        self.assertRedirects(self.client.post(self.url, self.data | {'category': category.pk}), '/panel/news/')
        self.assertEqual(News.objects.get().category, category)

    @patch('apps.core.storage._client')
    def test_seed_covers_is_repeatable(self, client):
        for _ in range(2):
            call_command('seed_covers', username=self.user.username, stdout=StringIO())
        covers = CoverTemplate.objects.exclude(pk=self.template.pk)
        self.assertEqual(covers.count(), 6)
        self.assertEqual(client().put_object.call_count, 12)
        page = self.client.get(self.url)
        for cover in covers:
            self.assertContains(page, cover.url)

    def test_preview_escapes_text(self):
        response = self.client.post('/panel/news/preview/', {'content': '## Текст\n- Пункт\n1. <script>'})
        self.assertContains(response, '<h2>Текст</h2>')
        self.assertContains(response, '<li>Пункт</li>')
        self.assertContains(response, '<li>&lt;script&gt;</li>')
        self.assertFalse(News.objects.exists())

    def test_template_draft_publish_and_unpublish(self):
        self.assertRedirects(self.client.post(self.url, self.data), '/panel/news/')
        item = News.objects.get()
        self.assertFalse(item.is_published)
        self.assertEqual(item.created_by, self.user)
        self.assertEqual(item.cover_template, self.template)
        self.assertEqual(item.category, self.category)
        self.assertContains(self.client.get(f'/news/{item.pk}/'), 'Не опубликована')
        url = reverse('panel:news_publication', args=[item.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url, {'action': 'publish'})
        self.assertContains(self.client.get('/'), self.template.url)
        self.assertContains(self.client.get('/news/'), item.title)
        self.assertNotContains(self.client.get(f'/news/{item.pk}/'), item.summary)
        self.client.post(url, {'action': 'unpublish'})
        self.assertContains(self.client.get('/news/'), 'Не опубликована')
        self.client.logout()
        self.assertNotContains(self.client.get('/news/'), item.title)
        item.refresh_from_db()
        self.assertIsNone(item.published_at)

    def test_creator_and_last_editor_in_panel(self):
        self.client.post(self.url, self.data)
        item = News.objects.get()
        editor = get_user_model().objects.create_user(
            'publisher', first_name='Анна', last_name='Петрова', is_staff=True,
        )
        self.client.force_login(editor)
        self.client.post(reverse('panel:news_publication', args=[item.pk]), {'action': 'publish'})
        page = self.client.get('/panel/news/', {'q': 'writer Петрова'})
        self.assertContains(page, '<td data-label="Создатель">writer</td>', html=True)
        self.assertContains(page, '<td data-label="Редактор">Анна Петрова</td>', html=True)
        self.assertNotContains(self.client.get('/panel/news/', {'q': 'Иванов'}), item.title)

    def test_invalid_input_leaves_no_records(self):
        for fields in [
            {'category': ' '}, {'category': 'Новая'}, {'category': 0},
            {'cover_template': ''}, {'cover': image()}, {'content': '  '},
            {'pdfs': SimpleUploadedFile('fake.pdf', b'bad')}, {'crops': '{"0":[0,0,20]}'},
            {'cover_template': '', 'cover': SimpleUploadedFile('fake.jpg', b'bad')},
        ]:
            with self.subTest(fields=fields):
                response = self.client.post(self.url, self.data | fields)
                self.assertContains(response, 'Новость не сохранена')
        self.assertFalse(News.objects.exists())
        self.assertEqual(Category.objects.count(), 1)

    @patch('apps.core.storage._client')
    def test_upload_and_reuse_attachments(self, client):
        data = self.data | {
            'cover_template': '', 'cover': image(), 'gallery': [image('1.png'), image('2.png')],
            'crops': '{"0":[0.5,1,1]}', 'action': 'publish',
            'pdfs': [SimpleUploadedFile('Заявка.pdf', b'%PDF-1.6'), SimpleUploadedFile('Памятка.pdf', b'%PDF-1.7')],
        }
        self.assertRedirects(self.client.post(self.url, data), '/panel/news/')
        item = News.objects.get()
        self.assertTrue(item.is_published)
        self.assertEqual(client().put_object.call_count, 8)
        cover = item.photos.get(is_cover=True)
        self.assertEqual((cover.crop_y, cover.crop_height), (114, 386))
        self.assertContains(self.client.get('/'), cover.cropped_url)
        article = self.client.get(f'/news/{item.pk}/')
        self.assertNotContains(article, cover.cropped_url)
        for photo in item.photos.filter(is_cover=False):
            self.assertContains(article, photo.cropped_url)
            self.assertContains(article, photo.url)
        self.assertEqual(item.documents.filter(document_type=DocumentType.NEWS).count(), 2)
        doc = Document.objects.first()
        self.assertContains(article, doc.url)
        self.client.post(self.url, self.data | {'documents': [doc.pk]})
        self.assertEqual(doc.news.count(), 2)
        self.assertEqual(Category.objects.count(), 1)

    @patch('apps.core.storage._client')
    def test_failed_upload_rolls_back_news_and_removes_new_files(self, client):
        client().put_object.side_effect = [None, None, OSError('upload failed')]
        with self.assertLogs('apps.panel.views', level='ERROR'):
            response = self.client.post(self.url, self.data | {
                'cover_template': '', 'cover': image(), 'gallery': image(),
            })
        self.assertContains(response, 'Не удалось загрузить файлы')
        self.assertEqual(client().remove_object.call_count, 2)
        self.assertFalse(News.objects.exists())
        self.assertEqual(Category.objects.count(), 1)

    def test_tournament_publication_and_results(self):
        year = Year.objects.create(year=2026, **self.audit)
        protocol = Protocol.objects.create(created_by=self.user, tournament_type=TournamentType.SINGLES)
        for code in DivisionCode:
            group = Division.objects.create(protocol=protocol, div=code)
            stage = Stage.objects.create(division=group, code=StageCode.QUALIFICATION)
            StageResult.objects.create(stage=stage, result_no=1, official_total=1111, final_place=1)
        event = Tournament.create_with_protocol(
            protocol_id=protocol.pk, title='Соревнования', year=year, starts_on=date(2026, 9, 1),
            ends_on=date(2026, 9, 1), venue='Калуга', pdf_object_key='protocol/2026/test.pdf',
            pdf_original_name='test.pdf', pdf_size=123, **self.audit,
        )
        data = self.data | {'action': 'publish', 'content': '', 'tournament': event.pk}
        self.assertRedirects(self.client.post(self.url, data), '/panel/news/')
        item = News.objects.get()
        event.refresh_from_db()
        self.assertTrue(event.is_published)
        edit = reverse('panel:news_edit', args=[item.pk])
        self.assertEqual(self.client.get(edit).context['form']['tournament'].value(), event.pk)
        self.assertRedirects(self.client.post(edit, data | {'action': 'save'}), '/panel/news/')
        self.assertEqual(News.objects.get().tournament, event)
        self.client.post(self.url, self.data | {'title': 'Обычная новость', 'action': 'publish'})
        for path in ['/', '/news/']:
            regular = self.client.get(path, {'category': 'news'})
            self.assertContains(regular, 'aria-current="page">Новости')
            self.assertContains(regular, 'Обычная новость')
            self.assertNotContains(regular, item.title)
        tab = '/?category=tournaments'
        page = self.client.get(tab)
        self.assertEqual(page.context['featured'], item)
        self.assertNotContains(page, 'Обычная новость')
        self.assertContains(page, 'href="/news/?category=tournaments"')
        listing = self.client.get('/news/', {'category': 'tournaments', 'year': item.date.year})
        self.assertEqual(list(listing.context['page_obj']), [item])
        self.assertContains(listing, f'href="/news/{item.pk}/?year={item.date.year}&amp;category=tournaments"')
        response = self.client.get(f'/news/{item.pk}/', {'category': 'tournaments'})
        self.assertContains(response, 'href="/news/?category=tournaments"')
        self.assertContains(response, event.pdf_url)
        self.assertContains(response, item.summary)
        self.assertContains(response, '1111')
        self.assertContains(self.client.get('/results/'), f'/news/{item.pk}/?from=results')
        self.assertContains(self.client.post(self.url, data), 'Новость не сохранена')
        self.client.post(f'/panel/news/{item.pk}/publication/', {'action': 'unpublish'})
        self.assertContains(self.client.get(tab), 'Не опубликована')
        self.client.logout()
        self.assertNotContains(self.client.get(tab), item.title)
        result = self.client.get('/results/')
        self.assertNotContains(result, f'/news/{item.pk}/')
        self.assertContains(result, event.pdf_url)
