from datetime import date
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import Client, TestCase
from django.urls import reverse

from apps.core.models import (
    Calendar, Category, CoverTemplate, Division, DivisionCode, News, Protocol, Tournament, TournamentType, Year,
)
from apps.panel.forms import TournamentCreateForm


def pdf():
    return SimpleUploadedFile('Итоги.pdf', b'%PDF-1.7', content_type='application/pdf')


class TournamentCreateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = get_user_model().objects.create_user('writer', is_staff=True)
        cls.create = reverse('panel:tournament_create')
        cls.results = reverse('panel:results')
        cls.protocol = Protocol.objects.create(
            title='Внутренний протокол', created_by=cls.staff, tournament_type=TournamentType.SINGLES,
        )
        for code in DivisionCode:
            Division.objects.create(protocol=cls.protocol, div=code)
        cls.data = {
            'title': 'Зимнее первенство', 'starts_on': '2029-03-01',
            'venue': 'Калуга, Клуб', 'protocol': cls.protocol.pk,
        }

    def setUp(self):
        self.client.force_login(self.staff)
        self.storage = self.enterContext(patch('apps.core.storage._client')).return_value

    def create_draft(self, **changes):
        response = self.client.post(self.create, self.data | {'pdf': pdf()} | changes)
        self.assertRedirects(response, self.results)
        item = Tournament.objects.get()
        self.publication = reverse('panel:tournament_publication', args=[item.pk])
        self.edit = reverse('panel:tournament_edit', args=[item.pk])
        return item

    def change_publication(self, action):
        token = self.client.get(self.publication).context['confirmation']
        self.assertRedirects(self.client.post(self.publication, {'action': action, 'confirm': token}), self.results)

    def test_staff_only(self):
        self.create_draft()
        self.assertEqual(self.client.get(reverse('panel:tournament_edit', args=[0])).status_code, 404)
        self.client.force_login(get_user_model().objects.create_user('ordinary'))
        for url in (self.create, self.edit, self.publication):
            for response in (self.client.get(url), self.client.post(url, {})):
                self.assertRedirects(response, '/panel/login/?next=' + url, fetch_redirect_response=False)

    def test_edit_draft_keeps_current_pdf_and_protocol(self):
        item = self.create_draft()
        self.assertContains(self.client.get(self.results), self.edit)
        page = self.client.get(self.edit)
        self.assertContains(page, 'Сохранить изменения')
        self.assertContains(page, item.pdf_url)
        self.assertContains(page, item.pdf_original_name)
        self.assertContains(page, f'value="{self.protocol.pk}" selected')
        self.assertContains(page, 'value="2029-03-01"')
        self.assertContains(page, 'Без протокола из Excel</option>')
        self.assertFalse(page.context['form'].fields['pdf'].required)
        editor = get_user_model().objects.create_user('editor', is_staff=True)
        self.client.force_login(editor)
        self.storage.reset_mock()
        changes = {'title': 'Весенний кубок', 'venue': 'Обнинск', 'ends_on': '2029-03-02',
                   'version': page.context['form']['version'].value()}
        self.assertRedirects(self.client.post(self.edit, self.data | changes), self.results)
        saved = Tournament.objects.get()
        self.assertEqual(saved.pk, item.pk)
        self.assertEqual(saved.title, changes['title'])
        self.assertEqual(saved.venue, changes['venue'])
        self.assertEqual(saved.ends_on, date(2029, 3, 2))
        self.assertEqual(saved.protocol, self.protocol)
        self.assertEqual(saved.pdf_object_key, item.pdf_object_key)
        self.assertEqual(saved.created_by, self.staff)
        self.assertEqual(saved.updated_by, editor)
        self.assertFalse(saved.is_published)
        self.assertFalse(self.storage.mock_calls)
        stale = self.client.post(self.edit, self.data | {'version': changes['version'], 'pdf': pdf()})
        self.assertContains(stale, 'Турнир изменился')
        self.assertEqual(Tournament.objects.get().title, changes['title'])
        self.storage.put_object.assert_not_called()

    def test_edit_published_tournament_replaces_only_pdf_and_keeps_news(self):
        item = self.create_draft()
        audit = {'created_by': self.staff, 'updated_by': self.staff}
        article = News.objects.create(
            title='Новость', tournament=item, category=Category.objects.create(name='Турниры', **audit),
            cover_template=CoverTemplate.objects.create(name='Обложка', object_key='cup.svg', **audit), **audit,
        )
        self.change_publication('publish_all')
        item.refresh_from_db()
        self.assertContains(self.client.get(self.edit), 'Изменения сразу появятся на сайте')
        data = {k: v for k, v in self.data.items() if k != 'protocol'}
        data['pdf'] = SimpleUploadedFile('Новые итоги.pdf', b'%PDF-1.7 new')
        with self.captureOnCommitCallbacks(execute=True):
            self.assertRedirects(self.client.post(self.edit, data), self.results)
            self.storage.remove_object.assert_not_called()
        saved = Tournament.objects.get()
        self.assertEqual(saved.published_at, item.published_at)
        self.assertTrue(saved.is_published)
        self.assertEqual(saved.protocol, self.protocol)
        self.assertEqual(saved.pdf_original_name, 'Новые итоги.pdf')
        self.assertEqual(saved.pdf_size, len(b'%PDF-1.7 new'))
        self.assertNotEqual(saved.pdf_url, item.pdf_url)
        self.assertTrue(News.objects.filter(pk=article.pk, tournament=saved, is_published=True).exists())
        self.assertContains(self.client.get('/results/'), saved.pdf_url)
        self.storage.remove_object.assert_called_once_with(settings.MINIO_DOCUMENT_BUCKET, item.pdf_object_key)

    def test_edit_pdf_only_year_and_attach_protocol(self):
        item = self.create_draft(protocol='')
        page = self.client.get(self.edit)
        self.assertNotContains(page, 'manual_type')
        data = self.data | {'protocol': '', 'starts_on': '2030-02-01'}
        with self.captureOnCommitCallbacks(execute=True):
            self.assertRedirects(self.client.post(self.edit, data), self.results)
        saved = Tournament.objects.get()
        self.assertEqual(saved.year.year, 2030)
        self.assertEqual(saved.starts_on, saved.ends_on)
        self.assertTrue(saved.pdf_object_key.startswith('protocol/2030/'))
        self.assertEqual(saved.pdf_original_name, item.pdf_original_name)
        self.storage.copy_object.assert_called_once()
        self.storage.remove_object.assert_called_once_with(settings.MINIO_DOCUMENT_BUCKET, item.pdf_object_key)
        self.assertRedirects(self.client.post(self.edit, data | {'protocol': self.protocol.pk}), self.results)
        saved.refresh_from_db()
        self.assertEqual(saved.protocol, self.protocol)

    def test_edit_replaces_draft_protocol_without_losing_old_results(self):
        item = self.create_draft()
        other = Protocol.objects.create(title='Новый', created_by=self.staff, tournament_type=TournamentType.DOUBLES)
        for code in DivisionCode:
            Division.objects.create(protocol=other, div=code)
        data = self.data | {'protocol': other.pk}
        self.assertRedirects(self.client.post(self.edit, data), self.results)
        self.assertEqual(Tournament.objects.get().protocol, other)
        self.assertEqual(Protocol.objects.available().get(), self.protocol)
        self.assertEqual(self.protocol.divisions.count(), 2)
        self.assertEqual(Tournament.objects.get().pdf_url, item.pdf_url)
        self.assertRedirects(self.client.post(self.edit, self.data | {'protocol': ''}), self.results)
        self.assertEqual(Protocol.objects.available().count(), 2)

    def test_edit_validation_and_rollback_preserve_old_pdf(self):
        item = self.create_draft()
        self.storage.reset_mock()
        for change in [{'pdf': SimpleUploadedFile('bad.pdf', b'bad')}, {'ends_on': '2029-01-01'}, {'protocol': 999}]:
            self.assertContains(self.client.post(self.edit, self.data | change), 'Изменения не сохранены')
        self.storage.put_object.assert_not_called()
        with patch.object(Tournament, 'save', side_effect=IntegrityError), self.assertLogs('apps.panel.views'):
            page = self.client.post(self.edit, self.data | {'pdf': pdf(), 'starts_on': '2031-01-01'})
        self.assertContains(page, item.pdf_url)
        self.assertEqual(Tournament.objects.get().pdf_url, item.pdf_url)
        self.assertFalse(Year.objects.filter(year=2031).exists())
        self.storage.remove_object.assert_called_once_with(*self.storage.put_object.call_args.args[:2])
        self.assertNotEqual(self.storage.put_object.call_args.args[1], item.pdf_object_key)

    def test_linking_protocol_blocks_deletion_even_with_earlier_confirmation(self):
        url = reverse('panel:protocol_delete', args=[self.protocol.pk])
        detail = reverse('panel:protocol_detail', args=[self.protocol.pk])
        data = {'confirm': self.client.get(url).context['confirmation']}
        item = self.create_draft()
        for action in (None, 'publish', 'unpublish'):
            if action:
                self.change_publication(action)
            self.assertNotContains(self.client.get(reverse('panel:protocols')), url)
            self.assertNotContains(self.client.get(detail), url)
            self.assertRedirects(self.client.get(url), detail)
            response = self.client.post(url, data, follow=True)
            self.assertContains(response, 'Протокол уже привязан к турниру.')
            self.assertEqual(Protocol.objects.get().tournament_id, item.pk)

    def test_create_from_free_protocol(self):
        detail = reverse('panel:protocol_detail', args=[self.protocol.pk])
        link = f'{self.create}?protocol={self.protocol.pk}'
        self.assertContains(self.client.get(detail), link)
        self.assertContains(self.client.get(self.results), self.create)
        page = self.client.get(link)
        self.assertContains(page, f'value="{self.protocol.pk}" selected')
        self.assertContains(page, 'Внутренний протокол · Личные')
        item = self.create_draft()
        self.assertFalse(item.is_published)
        self.assertEqual(item.created_by, self.staff)
        self.assertEqual(item.updated_by, self.staff)
        self.assertEqual(item.year.year, 2029)
        self.assertEqual(item.ends_on, item.starts_on)
        self.assertEqual(item.protocol, self.protocol)
        self.assertEqual(item.pdf_original_name, 'Итоги.pdf')
        self.assertEqual(item.pdf_size, pdf().size)
        self.assertTrue(item.pdf_object_key.startswith('protocol/2029/'))
        self.assertEqual(self.storage.put_object.call_args.args[:2],
                         (settings.MINIO_DOCUMENT_BUCKET, item.pdf_object_key))
        self.assertFalse(Calendar.objects.exists())
        self.assertFalse(Protocol.objects.available().exists())
        self.assertNotContains(self.client.get(detail), link)
        self.assertContains(self.client.get(self.create), 'Без протокола из Excel')
        self.assertNotContains(self.client.get(self.create), self.protocol.title)
        self.assertContains(self.client.get(reverse('panel:news_create')), item.title)
        self.assertNotContains(self.client.get('/results/'), item.title)
        draft = self.client.get(self.results, {'status': 'draft', 'year': 2029})
        self.assertContains(draft, item.title)
        self.assertContains(
            draft, f'<td data-label="Протокол"><a href="{detail}">{self.protocol.title}</a></td>', html=True,
        )
        self.assertNotContains(draft, item.pdf_url)
        self.assertContains(self.client.get(self.results, {'q': self.protocol.title}), item.title)
        self.assertContains(self.client.get(self.publication), item.pdf_url)
        self.assertContains(draft, self.publication)
        duplicate = self.client.post(self.create, self.data | {'pdf': pdf()})
        self.assertIn('protocol', duplicate.context['form'].errors)
        self.assertEqual(Tournament.objects.count(), 1)
        self.storage.put_object.assert_called_once()

    def test_pdf_only_publication_and_news_without_tables(self):
        self.protocol.delete()
        page = self.client.get(self.create)
        self.assertNotContains(page, 'fieldset class="editor-layout" disabled')
        self.assertContains(page, 'Без протокола из Excel')
        self.assertNotContains(page, 'manual_type')
        item = self.create_draft(protocol='')
        self.assertFalse(Protocol.objects.exists())
        self.assertContains(self.client.get(self.results), '<td data-label="Протокол">—</td>', html=True)
        self.assertNotContains(self.client.get('/results/'), item.title)
        self.change_publication('publish')
        visitor = Client()
        with self.assertNumQueries(3):  # Список турниров, праздничное оформление и год в подвале.
            page = visitor.get('/results/')
        self.assertContains(page, item.pdf_url, count=3)
        self.change_publication('unpublish')
        audit = {'created_by': self.staff, 'updated_by': self.staff}
        article = News.objects.create(
            title='Итоги турнира', tournament=item, category=Category.objects.create(name='Итоги', **audit),
            cover_template=CoverTemplate.objects.create(name='Кубок', object_key='cup.svg', **audit), **audit,
        )
        article.publish(self.staff)
        path = reverse('core:article', args=[article.pk])
        self.assertContains(visitor.get('/results/'), path + '?from=results"')
        detail = visitor.get(path)
        self.assertContains(detail, item.pdf_url, count=2)
        self.assertTemplateUsed(detail, 'core/detail.html')
        self.assertTemplateNotUsed(detail, 'core/results/database.html')
        self.assertNotContains(detail, 'standings.css')
        self.assertContains(visitor.get('/news/?category=tournaments'), article.title)
        self.assertNotContains(visitor.get('/news/?category=news'), article.title)
        self.assertNotContains(detail, 'division-links')
        self.assertNotContains(detail, '<table')
        self.assertContains(self.client.get('/statistics/'), 'Статистика спортсменов пока не опубликована')

    def test_pdf_remains_required_without_excel(self):
        data = {key: value for key, value in self.data.items() if key != 'protocol'}
        self.assertEqual(list(self.client.post(self.create, data).context['form'].errors), ['pdf'])
        self.storage.put_object.assert_not_called()
        self.assertRedirects(self.client.post(self.create, data | {'pdf': pdf()}), self.results)
        self.assertFalse(hasattr(Tournament.objects.get(), 'protocol'))
        self.assertTrue(Protocol.objects.available().exists())

    def test_validation_precedes_upload(self):
        for changes in [
            {'title': ''}, {'venue': ' '}, {'starts_on': ''}, {'ends_on': '2029-02-28'},
            {'pdf': None}, {'pdf': SimpleUploadedFile('bad.pdf', b'pdf')},
            {'pdf': SimpleUploadedFile('bad.txt', b'%PDF-1.7')}, {'protocol': 99999},
        ]:
            with self.subTest(changes=changes):
                data = self.data | {'pdf': pdf()} | changes
                response = self.client.post(self.create, {k: v for k, v in data.items() if v is not None})
                self.assertIn(next(iter(changes)), response.context['form'].errors)
        self.assertFalse(Tournament.objects.exists())
        self.assertFalse(Year.objects.exists())
        self.storage.put_object.assert_not_called()

    def test_stale_protocol_does_not_leave_pdf_or_extra_year(self):
        form = TournamentCreateForm(self.data | {'starts_on': '2030-01-01'}, {'pdf': pdf()})
        self.assertTrue(form.is_valid())
        self.create_draft()
        with self.assertRaisesMessage(ValidationError, 'Протокол отсутствует или уже занят'):
            form.save(self.staff)
        self.assertEqual(Tournament.objects.count(), 1)
        self.assertFalse(Year.objects.filter(year=2030).exists())
        self.storage.remove_object.assert_called_once_with(*self.storage.put_object.call_args.args[:2])

    def test_failed_upload_and_rollback(self):
        self.storage.put_object.side_effect = OSError
        with self.assertLogs('apps.panel.views'):
            response = self.client.post(self.create, self.data | {'pdf': pdf()})
        self.assertContains(response, 'Не удалось загрузить PDF')
        self.storage.put_object.side_effect = None
        with patch.object(Protocol, 'save', side_effect=IntegrityError), self.assertLogs('apps.panel.views'):
            response = self.client.post(self.create, self.data | {'pdf': pdf()})
        self.assertContains(response, 'Не удалось создать турнир')
        self.assertFalse(Tournament.objects.exists())
        self.assertFalse(Year.objects.exists())
        self.assertTrue(Protocol.objects.available().exists())
        self.storage.remove_object.assert_called_once_with(*self.storage.put_object.call_args.args[:2])

    def test_publication_and_withdrawal(self):
        item = self.create_draft(ends_on='2029-03-04')
        self.assertEqual(item.ends_on, date(2029, 3, 4))
        self.assertContains(self.client.get(self.publication), item.title)
        self.client.post(self.publication, {'action': 'publish'})
        self.assertNotContains(self.client.get('/results/'), item.title)
        self.change_publication('publish')
        page = self.client.get('/results/?year=2029')
        self.assertContains(page, item.title)
        self.assertContains(page, item.pdf_url)
        self.assertNotContains(page, self.protocol.title)
        self.assertContains(self.client.get(self.results + '?status=published'), item.title)
        self.change_publication('unpublish')
        self.assertNotContains(self.client.get('/results/'), item.title)
        self.assertEqual(Tournament.objects.get().protocol, self.protocol)

    def test_publication_with_news_requires_up_to_date_confirmation(self):
        item = self.create_draft()
        stale = self.client.get(self.publication).context['confirmation']
        audit = {'created_by': self.staff, 'updated_by': self.staff}
        article = News.objects.create(
            title='Итоги первенства', tournament=item, category=Category.objects.create(name='Турниры', **audit),
            cover_template=CoverTemplate.objects.create(name='Обложка', object_key='cover.svg', **audit), **audit,
        )
        response = self.client.post(self.publication, {'action': 'publish_all', 'confirm': stale})
        self.assertContains(response, 'Данные изменились')
        self.assertContains(response, article.title)
        self.assertFalse(Tournament.objects.get().is_published)
        self.change_publication('publish')
        self.assertFalse(News.objects.get().is_published)
        self.change_publication('unpublish')
        self.change_publication('publish_all')
        self.assertTrue(News.objects.get().is_published)
        self.assertContains(self.client.get(self.publication), 'тоже будет снята с публикации')
        self.change_publication('unpublish')
        self.assertFalse(News.objects.get().is_published)
