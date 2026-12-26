from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from apps.core.models import Calendar, CalendarKind, Document, DocumentType, Tournament, TournamentType, Year


def pdf():
    return SimpleUploadedFile('Кубок.pdf', b'%PDF-1.7', content_type='application/pdf')


class CalendarCreateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = get_user_model().objects.create_user('writer', is_staff=True)
        cls.url = reverse('panel:calendar_create')
        cls.data = {
            'title': 'Кубок города', 'starts_on': '2029-03-01',
            'kind': CalendarKind.FBKO, 'tournament_type': TournamentType.DOUBLES, 'venue': 'Калуга, Клуб',
        }

    def setUp(self):
        self.client.force_login(self.staff)

    def test_staff_only(self):
        self.client.force_login(get_user_model().objects.create_user('ordinary'))
        for response in [self.client.get(self.url), self.client.post(self.url, self.data)]:
            self.assertRedirects(response, f'/panel/login/?next={self.url}', fetch_redirect_response=False)
        self.assertFalse(Calendar.objects.exists())

    def test_one_day_event_on_site_and_in_panel(self):
        self.assertContains(self.client.get('/panel/calendar/'), self.url)
        page = self.client.get(self.url)
        self.assertContains(page, 'При создании турнира ФБКО регламент автоматически появится в разделе «Документы».')
        for label in TournamentType.labels + CalendarKind.labels:
            self.assertContains(page, label)
        self.assertRedirects(self.client.post(self.url, self.data), '/panel/calendar/')
        event = Calendar.objects.get()
        self.assertEqual(event.kind, CalendarKind.FBKO)
        self.assertEqual(event.tournament_type, TournamentType.DOUBLES)
        self.assertEqual(event.year.year, 2029)
        self.assertEqual(event.starts_on, event.ends_on)
        self.assertEqual(event.created_by, self.staff)
        self.assertEqual(event.updated_by, self.staff)
        self.assertIsNone(event.regulation)
        self.assertFalse(Tournament.objects.exists())
        with patch('apps.core.views.timezone.localdate', return_value=date(2029, 3, 1)):
            for url in ['/', '/calendar/', '/panel/calendar/?year=2029&q=Калуга']:
                response = self.client.get(url)
                self.assertContains(response, event.title)
                self.assertContains(response, event.venue)
        years = self.client.get('/panel/years/').context['rows']
        self.assertEqual(next(row['calendar'] for row in years if row['year'] == 2029), 1)

    def test_non_fbko_events_need_no_format(self):
        data = self.data.copy()
        del data['tournament_type']
        for kind in (CalendarKind.NATIONAL, CalendarKind.ALL_RUSSIAN):
            with self.subTest(kind=kind):
                self.assertRedirects(self.client.post(self.url, data | {'kind': kind}), '/panel/calendar/')
                event = Calendar.objects.get(kind=kind)
                self.assertEqual(event.tournament_type, '')
                edit = self.client.get(reverse('panel:calendar_edit', args=[event.pk]))
                self.assertContains(edit, 'data-format-kind="fbko" hidden')
                self.assertTrue(edit.context['form'].fields['tournament_type'].disabled)
        page = self.client.get('/calendar/?period=all')
        self.assertNotContains(page, 'Личные')
        self.assertNotContains(page, 'Пары')
        self.assertNotContains(page, 'ВС ·')
        self.assertNotContains(page, 'ЧР и КР ·')

    def test_format_required_only_for_fbko_on_create_and_edit(self):
        data = self.data.copy()
        del data['tournament_type']
        invalid = self.client.post(self.url, data)
        self.assertIn('tournament_type', invalid.context['form'].errors)
        self.assertNotContains(invalid, 'data-format-kind="fbko" hidden')
        self.assertFalse(Calendar.objects.exists())
        self.client.post(self.url, data | {'kind': CalendarKind.ALL_RUSSIAN})
        event = Calendar.objects.get()
        url = reverse('panel:calendar_edit', args=[event.pk])
        invalid = self.client.post(url, data)
        self.assertIn('tournament_type', invalid.context['form'].errors)
        self.assertRedirects(self.client.post(url, self.data), '/panel/calendar/')
        event.refresh_from_db()
        self.assertEqual(event.tournament_type, TournamentType.DOUBLES)
        self.assertContains(self.client.get('/calendar/?period=all'), 'Турнир ФБКО · Пары')

    def test_changing_kind_clears_previous_format_and_search(self):
        self.client.post(self.url, self.data)
        event = Calendar.objects.get()
        url = reverse('panel:calendar_edit', args=[event.pk])
        self.assertContains(self.client.get(url), 'value="fbko" selected')
        self.assertRedirects(self.client.post(url, self.data | {'kind': CalendarKind.NATIONAL}), '/panel/calendar/')
        event.refresh_from_db()
        self.assertEqual(event.kind, CalendarKind.NATIONAL)
        self.assertEqual(event.tournament_type, '')
        self.assertContains(self.client.get('/panel/calendar/', {'q': 'ЧР'}), event.title)
        self.assertNotContains(self.client.get('/panel/calendar/', {'q': 'пары'}), event.title)
        self.assertNotContains(self.client.get('/panel/calendar/', {'q': 'ФБКО'}), event.title)

    @patch('apps.core.storage._client')
    def test_new_and_existing_regulation(self, client):
        data = self.data | {'ends_on': '2029-03-03', 'regulation_file': pdf()}
        self.assertRedirects(self.client.post(self.url, data), '/panel/calendar/')
        doc = Document.objects.get()
        self.assertEqual(doc.document_type, DocumentType.REGULATION)
        self.assertTrue(doc.show_in_documents)
        self.assertTrue(doc.object_key.startswith('regulation/2029/'))
        self.assertContains(self.client.get(self.url), 'Кубок · 2029')
        with patch('apps.core.views.timezone.localdate', return_value=date(2029, 3, 3)):
            response = self.client.get('/calendar/')
            self.assertContains(response, 'Идёт сейчас')
            self.assertContains(response, '01.03.2029 – 03.03.2029')
            self.assertNotContains(self.client.get('/calendar/?period=past'), doc.url)
        for url in ['/calendar/?period=all', '/documents/?tab=rules', '/panel/documents/', '/panel/calendar/']:
            self.assertContains(self.client.get(url), doc.url)
        second = self.data | {'regulation': doc.pk, 'title': 'Второй турнир'}
        self.assertRedirects(self.client.post(self.url, second), '/panel/calendar/')
        self.assertEqual(doc.events.count(), 2)
        self.assertEqual(Year.objects.count(), 1)
        self.assertEqual(client().put_object.call_count, 1)
        invalid = self.client.post(self.url, second | {'regulation_file': pdf()})
        self.assertIn('regulation_file', invalid.context['form'].errors)
        self.assertEqual(client().put_object.call_count, 1)

    @patch('apps.core.storage._client')
    def test_only_new_fbko_event_enables_regulation_visibility(self, client):
        national = self.data | {'kind': CalendarKind.NATIONAL, 'regulation_file': pdf()}
        self.assertRedirects(self.client.post(self.url, national), '/panel/calendar/')
        doc = Document.objects.get()
        self.assertFalse(doc.show_in_documents)
        self.assertNotContains(self.client.get('/documents/?tab=rules'), doc.url)
        self.assertContains(self.client.get('/calendar/?period=all'), doc.url)

        data = self.data | {'regulation': doc.pk}
        self.assertRedirects(self.client.post(self.url, data), '/panel/calendar/')
        doc.refresh_from_db()
        self.assertTrue(doc.show_in_documents)
        self.assertContains(self.client.get('/documents/?tab=rules'), doc.url, count=1)

        doc.show_in_documents = False
        doc.save()
        event = Calendar.objects.get(kind=CalendarKind.FBKO)
        edit = reverse('panel:calendar_edit', args=[event.pk])
        self.assertRedirects(self.client.post(edit, data | {'title': 'Новое название'}), '/panel/calendar/')
        doc.refresh_from_db()
        self.assertFalse(doc.show_in_documents)
        self.assertNotContains(self.client.get('/documents/'), doc.url)
        self.assertEqual(client().put_object.call_count, 1)

    @patch('apps.core.storage._client')
    def test_validate_before_saving(self, client):
        for fields in [
            {'ends_on': '2029-02-28'}, {'starts_on': ''}, {'tournament_type': 'unknown'},
            {'kind': ''}, {'kind': 'unknown'},
            {'venue': ' '}, {'regulation_file': SimpleUploadedFile('bad.pdf', b'bad')},
        ]:
            with self.subTest(fields=fields):
                response = self.client.post(self.url, self.data | {'regulation_file': pdf()} | fields)
                self.assertContains(response, 'Событие не сохранено')
        self.assertFalse(Calendar.objects.exists())
        self.assertFalse(Year.objects.exists())
        client.assert_not_called()

    def test_reject_other_document_types(self):
        audit = {'created_by': self.staff, 'updated_by': self.staff}
        doc = Document.objects.create(
            year=Year.objects.create(year=2029, **audit), document_type=DocumentType.NEWS,
            original_name='news.pdf', object_key='news/2029/one.pdf', title='К новости', size=45, **audit,
        )
        self.assertNotContains(self.client.get(self.url), doc.title)
        response = self.client.post(self.url, self.data | {'regulation': doc.pk})
        self.assertIn('regulation', response.context['form'].errors)
        self.assertFalse(Calendar.objects.exists())

    @patch('apps.core.storage._client')
    def test_storage_and_database_rollback(self, client):
        with patch.object(Calendar, 'save', side_effect=OSError), self.assertLogs('apps.panel.views'):
            response = self.client.post(self.url, self.data | {'regulation_file': pdf()})
        self.assertContains(response, 'Не удалось загрузить регламент')
        self.assertFalse(Document.objects.exists())
        self.assertFalse(Year.objects.exists())
        client().remove_object.assert_called_once_with(*client().put_object.call_args.args[:2])


class CalendarDeleteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = get_user_model().objects.create_user('writer', is_staff=True)
        audit = {'created_by': cls.staff, 'updated_by': cls.staff}
        year = Year.objects.create(year=2029, **audit)
        cls.doc = Document.objects.create(
            year=year, document_type=DocumentType.REGULATION, title='Общий регламент',
            object_key='regulation/2029/cup.pdf', original_name='cup.pdf', size=1000, **audit,
        )
        fields = {
            **audit, 'year': year, 'kind': CalendarKind.FBKO, 'tournament_type': TournamentType.DOUBLES,
            'starts_on': date(2029, 3, 1), 'ends_on': date(2029, 3, 2), 'venue': 'Калуга', 'regulation': cls.doc,
        }
        cls.event = Calendar.objects.create(title='Первый этап', **fields)
        cls.other = Calendar.objects.create(title='Второй этап', **fields)
        cls.url = reverse('panel:calendar_delete', args=[cls.event.pk])

    def setUp(self):
        self.client.force_login(self.staff)

    @patch('apps.core.views.timezone.localdate', return_value=date(2029, 3, 1))
    @patch('apps.core.storage.remove')
    def test_delete_event_keeps_regulation_and_other_events(self, remove, localdate):
        for url in ['/panel/calendar/', reverse('panel:calendar_edit', args=[self.event.pk])]:
            self.assertContains(self.client.get(url), self.url)
        page = self.client.get(self.url)
        for text in [self.event.title, '01.03.2029 – 02.03.2029', 'Пары', self.event.venue,
                     self.doc.title, self.doc.url, 'Регламент останется']:
            self.assertContains(page, text)
        for url in ['/', '/calendar/']:
            self.assertContains(self.client.get(url), self.event.title)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.url, {'confirm': page.context['confirmation']})
        self.assertRedirects(response, '/panel/calendar/')
        self.assertEqual(Calendar.objects.get(), self.other)
        self.assertEqual(self.other.regulation_id, Document.objects.get().pk)
        self.assertEqual(self.doc.events.get(), self.other)
        remove.assert_not_called()
        for url in ['/', '/calendar/']:
            self.assertNotContains(self.client.get(url), self.event.title)
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_changed_event_requires_new_confirmation(self):
        old = self.client.get(self.url).context['confirmation']
        self.event.ends_on = self.event.starts_on
        self.event.regulation = None
        self.event.save()
        response = self.client.post(self.url, {'confirm': old})
        self.assertContains(response, 'подтвердите удаление заново')
        self.assertNotContains(response, self.doc.url)
        self.assertContains(response, '01.03.2029', count=1)
        self.assertTrue(Calendar.objects.filter(pk=self.event.pk).exists())
        self.assertRedirects(self.client.post(self.url, {'confirm': response.context['confirmation']}), '/panel/calendar/')

    def test_staff_and_confirmation_required(self):
        token = self.client.get(self.url).context['confirmation']
        self.assertEqual(self.client.post(self.url, {}).status_code, 200)
        self.assertEqual(self.client.post(reverse('panel:calendar_delete', args=[self.other.pk]),
                                          {'confirm': token}).status_code, 200)
        self.client.force_login(get_user_model().objects.create_user('visitor'))
        for response in [self.client.get(self.url), self.client.post(self.url, {'confirm': token})]:
            self.assertRedirects(response, f'/panel/login/?next={self.url}', fetch_redirect_response=False)
        self.assertEqual(Calendar.objects.count(), 2)
