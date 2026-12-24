from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.core.models import Division, DivisionCode, Protocol, Technical, TournamentType, Year
from apps.core.testing import NewsFixture

from . import data, views


@override_settings(DEBUG=True)
class PanelTests(NewsFixture):
    def setUp(self):
        staff = User(is_staff=True, username='staff', first_name='Анна', last_name='Петрова')
        self.enterContext(patch('django.contrib.auth.middleware.get_user', return_value=staff))

    def test_separate_read_only_sections(self):
        sections = ('news', 'documents', 'years', 'calendar', 'protocols', 'results', 'technical')
        self.assertRedirects(self.client.get('/panel/'), '/panel/news/')
        self.assertEqual(reverse('admin:index'), '/admin/')
        for key in sections:
            with self.subTest(key=key):
                url = reverse('panel:' + key)
                response = self.client.get(url)
                self.assertTemplateUsed(response, 'panel/base.html')
                self.assertTemplateUsed(response, 'includes/theme.html')
                self.assertContains(response, 'Анна Петрова')
                self.assertContains(response, '/static/js/theme.js?vesion=', count=1)
                self.assertContains(response, f'href="{url}" aria-current="page"')
                for target in sections:
                    self.assertContains(response, f'href="/panel/{target}/"')
                self.assertContains(response, 'method="post" action="/panel/logout/"', count=1)
                with self.assertLogs('django.request', level='WARNING'):
                    self.assertEqual(self.client.post(url).status_code, 405)
                expected = 200 if key in ('news', 'calendar', 'years', 'documents', 'protocols') else 404
                self.assertEqual(self.client.get(url + 'create/').status_code, expected)

    def test_panel_news_list_uses_site_records(self):
        news = views._news()
        response = self.client.get('/panel/news/')
        self.assertEqual(response.context['page_obj'].paginator.count, len(news))
        self.assertContains(response, news[0]['title'])
        filtered = self.client.get('/panel/news/?year=2026')
        self.assertEqual(filtered.context['page_obj'].paginator.count, sum(item['date'].year == 2026 for item in news))

    def test_empty_document_list(self):
        response = self.client.get('/panel/documents/')
        self.assertEqual(response.context['page_obj'].paginator.count, 0)
        self.assertContains(response, 'Записей не найдено')
        self.assertContains(response, reverse('panel:document_create'))
        self.assertNotContains(response, '/static/documents/')

    @override_settings(DEBUG=False)
    def test_staff_header_uses_profile_name_or_login(self):
        request = RequestFactory().get('/panel/news/')
        request.user = User(username='editor', is_staff=True, first_name='Анна', last_name='Петрова')
        response = views.section(request, 'news')
        self.assertContains(response, 'Анна Петрова')
        request.user.first_name = request.user.last_name = ''
        self.assertContains(views.section(request, 'news'), 'editor')

    def test_panel_pages_keep_filters_and_search_all_records(self):
        first = self.client.get('/panel/news/?status=published')
        self.assertContains(first, '<tr data-status="published">', count=15)
        self.assertContains(first, 'href="?status=published&amp;page=2"')
        second = self.client.get('/panel/news/?status=published&page=2')
        self.assertContains(second, 'href="?status=published&amp;page=1"')
        self.assertContains(second, '<tr data-status="published">', count=len(self.items) - 15)
        titles = [row['title'] for page in (first, second) for row in page.context['rows']]
        self.assertEqual(titles, [row.title for row in self.items])
        title = second.context['rows'][0]['title']
        found = self.client.get('/panel/news/', {'q': title, 'status': 'published'})
        self.assertContains(found, title)
        self.assertEqual(found.context['page_obj'].paginator.count, 1)
        self.assertNotContains(found, 'class="pagination"')
        self.assertNotContains(self.client.get('/panel/documents/'), 'class="pagination"')

    def test_news_status_and_private_drafts(self):
        response = self.client.get('/panel/news/')
        self.assertContains(response, '<option value="published">Опубликована</option>')
        self.assertContains(response, '<option value="draft">Не опубликована</option>')
        self.assertContains(response, '<span class="status">Опубликована</span>', count=15 - 1)
        self.assertContains(response, '<span class="status">Не опубликована</span>', count=1)
        draft = self.draft
        self.assertContains(response, draft.title)
        self.assertContains(response, f'href="/news/{draft.pk}/"')
        self.assertNotContains(response, draft.summary)
        for path in ['/', '/news/']:
            page = self.client.get(path)
            self.assertContains(page, draft.title)
            self.assertContains(page, 'Не опубликована', count=1)
            self.assertContains(page, draft.summary)
            self.assertIn('no-store', page['Cache-Control'])
        for year in (2025, 2026):
            Year.objects.create(year=year, **self.audit)
        years = self.client.get('/panel/years/').context['rows']
        self.assertEqual(sum(row['news'] for row in years), response.context['page_obj'].paginator.count)

    @override_settings(DEBUG=False)
    def test_staff_can_open_draft_from_panel(self):
        draft = self.draft
        url = reverse('core:article', args=[draft.pk])
        with patch('django.contrib.auth.middleware.get_user', return_value=User(is_staff=True)):
            panel = self.client.get('/panel/news/?status=draft')
            self.assertContains(panel, f'href="{url}"')
            response = self.client.get(url)
            self.assertTemplateUsed(response, 'core/detail.html')
            self.assertNotContains(response, draft.summary)
            self.assertContains(response, '<h2>Расписание занятий</h2>')
            self.assertContains(response, 'Не опубликована')
            self.assertContains(response, 'href="/panel/news/?status=draft"')
            self.assertIn('no-store', response['Cache-Control'])
            self.assertIn('private', response['Cache-Control'])
            self.assertContains(self.client.get('/news/'), draft.title)

    def test_protocol_list_and_published_results(self):
        protocol = Protocol.objects.create(title='Кубок', created_by=self.editor, tournament_type=TournamentType.SINGLES)
        for code in DivisionCode:
            Division.objects.create(protocol=protocol, div=code)
        response = self.client.get('/panel/protocols/')
        self.assertContains(response, '<span class="status">Свободен</span>')
        self.assertContains(response, reverse('panel:protocol_detail', args=[protocol.pk]))
        self.assertNotContains(self.client.get('/panel/protocols/?status=draft'), 'Кубок')
        self.assertContains(self.client.get('/panel/protocols/?status=free&q=кубок'), 'Кубок')
        self.assertContains(response, 'Дата импорта')
        self.assertNotContains(response, 'Файл Excel')
        self.assertNotContains(response, '.xlsx')
        self.assertTrue(all('filename' not in row for row in response.context['rows']))
        self.assertEqual(len(response.context['rows']), 1)
        results = self.client.get('/panel/results/')
        self.assertNotContains(results, '.xlsx')
        self.assertContains(results, 'href="/results/team-fives/#results"')
        self.assertCountEqual(results.context['rows'], self.client.get('/results/').context['tournaments'])

    def test_dated_lists_have_separate_months_in_reverse_order(self):
        for key in ('news', 'documents', 'calendar', 'protocols', 'results'):
            with self.subTest(key=key):
                response = self.client.get(f'/panel/{key}/')
                rows = response.context['rows']
                groups = response.context['groups']
                months = sorted({row['date'].replace(day=1) for row in rows}, reverse=True)
                self.assertEqual([month for month, _ in groups], months)
                self.assertEqual([row for _, items in groups for row in items], rows)
                for month, items in groups:
                    self.assertContains(response, f'id="month-{month:%Y-%m}"', count=1)
                    self.assertTrue(all(row['date'].replace(day=1) == month for row in items))
        filtered = self.client.get('/panel/results/?year=2026')
        self.assertContains(filtered, 'id="month-2026-12"')
        self.assertNotContains(filtered, 'id="month-2025-12"')
        self.assertNotContains(self.client.get('/panel/years/'), 'id="month-')

    def test_monitoring_before_first_measurement(self):
        response = self.client.get('/panel/technical/')
        self.assertContains(response, 'Показателей пока нет')
        self.assertNotContains(response, '<meter ')
        self.assertFalse(Technical.objects.exists())

    def test_monitoring_shows_last_sample_and_warns_when_stale(self):
        snapshot = Technical.objects.create(
            ram_total=8000, ram_available=3500, disk_total=10000, disk_free=2000,
            cpu_usage='12.75', cpu_cores=4, uptime=93720, database_size=1048576,
        )
        response = self.client.get('/panel/technical/')
        self.assertContains(response, 'каждые 5 минут')
        self.assertContains(response, '1 дн. 2 ч 2 мин')
        self.assertContains(response, 'Размер базы PostgreSQL')
        self.assertContains(response, '12,75 %')
        self.assertContains(response, '<meter ', count=3)
        for value in ('56.25', '80.0', '12.75'):
            self.assertContains(response, f'value="{value}"')
        self.assertNotContains(response, 'Данные устарели')
        old = snapshot.updated_at - timedelta(minutes=11)
        Technical.objects.update(updated_at=old)
        response = self.client.get('/panel/technical/')
        self.assertContains(response, 'Данные устарели')
        self.assertContains(response, timezone.localtime(old).strftime('%d.%m.%Y в %H:%M:%S'))
        self.assertContains(response, '12,75 %')
        self.assertEqual(Technical.objects.get().updated_at, old)

    def test_staff_footer_and_login_redirect(self):
        self.assertContains(self.client.get('/'), 'href="/panel/">Панель управления</a>')
        self.assertRedirects(self.client.get('/panel/login/'), '/panel/news/')


class YearCreateTests(NewsFixture):
    def setUp(self):
        self.client.force_login(self.editor)
        self.url = reverse('panel:year_create')
        self.index = reverse('panel:years')

    def test_only_saved_seasons_and_actual_counts(self):
        empty = self.client.get(self.index)
        self.assertContains(empty, self.url)
        self.assertEqual(empty.context['rows'], [])
        self.assertEqual(self.client.get(self.url).context['form']['year'].value(), timezone.localdate().year)
        self.assertRedirects(self.client.post(self.url, {'year': '2026'}), self.index)
        season = Year.objects.get()
        self.assertEqual(season.created_by, self.editor)
        self.assertEqual(season.updated_by, self.editor)
        page = self.client.get(self.index)
        self.assertContains(page, 'Текущий сезон', count=1)
        self.assertEqual(page.context['rows'], [
            {'year': 2026, 'current': True, 'news': 17, 'documents': 0, 'calendar': 0, 'protocols': 0, 'results': 0},
        ])

    def test_duplicate_invalid_year_and_staff_required(self):
        Year.objects.create(year=2027, **self.audit)
        for value in ['', '0000', '26', '20x7', '20270', '2027']:
            with self.subTest(value=value):
                page = self.client.post(self.url, {'year': value})
                self.assertIn('year', page.context['form'].errors)
        self.client.force_login(User.objects.create_user('reader'))
        for page in [self.client.get(self.url), self.client.post(self.url, {'year': '2030'})]:
            self.assertRedirects(page, f'/panel/login/?next={self.url}', fetch_redirect_response=False)
        self.assertEqual(Year.objects.count(), 1)

    def test_latest_year_is_current_and_pagination(self):
        Year.objects.bulk_create([Year(year=y, **self.audit) for y in range(2011, 2027)])
        self.assertRedirects(self.client.post(self.url, {'year': 2001}), self.index)
        first = self.client.get(self.index)
        self.assertEqual(len(first.context['rows']), 15)
        self.assertEqual(first.context['rows'][0]['year'], 2026)
        self.assertContains(first, 'Текущий сезон', count=1)
        second = self.client.get(self.index, {'page': 2})
        self.assertEqual([row['year'] for row in second.context['rows']], [2011, 2001])
        self.assertNotContains(second, 'Текущий сезон')


class BackupTests(TestCase):
    def setUp(self):
        self.admin = User(username='admin', is_superuser=True, is_staff=True)
        self.url = reverse('panel:backups')

    def test_backup_requires_superuser(self):
        self.assertRedirects(self.client.get(self.url), '/panel/login/?next=/panel/backups/')
        with patch('django.contrib.auth.middleware.get_user', return_value=User(is_staff=True)):
            self.assertNotContains(self.client.get('/panel/news/'), self.url)
            with self.assertLogs('django.request', level='WARNING'):
                self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_backup_tab_does_not_add_year_column(self):
        with patch('django.contrib.auth.middleware.get_user', return_value=self.admin):
            years = self.client.get('/panel/years/')
            self.assertContains(years, f'href="{self.url}"')
            self.assertContains(years, '<th scope="col">', count=6)

    def test_mock_backup_list_is_read_only(self):
        with patch('django.contrib.auth.middleware.get_user', return_value=self.admin):
            response = self.client.get(self.url)
            self.assertContains(response, 'Демонстрационные данные')
            self.assertContains(response, 'fbko_2026-12-23.dump')
            self.assertContains(response, '23.12.2026')
            self.assertContains(response, 'data-label="Размер"', count=15)
            self.assertNotContains(response, 'Скачать')
            self.assertNotContains(response, 'action="/panel/backups/"')
            with self.assertLogs('django.request', level='WARNING'):
                self.assertEqual(self.client.post(self.url).status_code, 405)

    def test_mock_backups_grouping_pagination_and_search(self):
        with patch('django.contrib.auth.middleware.get_user', return_value=self.admin):
            second = self.client.get(self.url, {'page': 2})
            self.assertContains(second, 'month-2026-12')
            self.assertContains(second, 'month-2026-11')
            self.assertContains(second, data.BACKUPS[-1]['title'])
            filtered = self.client.get(self.url, {'q': data.BACKUPS[-1]['title']})
            self.assertEqual(filtered.context['rows'], [data.BACKUPS[-1]])


class PanelAccessTests(NewsFixture):
    def test_draft_url_requires_active_staff_even_in_debug(self):
        draft = self.draft
        url = reverse('core:article', args=[draft.pk])
        for debug in (True, False):
            with self.settings(DEBUG=debug), self.assertLogs('django.request', level='WARNING'):
                self.assertEqual(self.client.get(url).status_code, 404)
                for user in (User(is_staff=False), User(is_staff=True, is_active=False)):
                    with patch('django.contrib.auth.middleware.get_user', return_value=user):
                        response = self.client.get(url, {'preview': '1'})
                        self.assertNotContains(response, draft.summary, status_code=404)
        published = self.client.get(f'/news/{self.items[0].pk}/')
        self.assertNotContains(published, 'Не опубликована')

    def test_anonymous_panel_redirect_including_filters(self):
        for debug in (True, False):
            with self.settings(DEBUG=debug):
                response = self.client.get('/panel/protocols/?status=draft&year=2026', follow=True)
                self.assertTemplateUsed(response, 'panel/login.html')
                self.assertContains(response, 'name="next" value="/panel/protocols/?status=draft&amp;year=2026"')
                self.assertContains(response, 'autocomplete="current-password"')
                self.assertNotContains(response, 'id="sections"')
        self.assertNotContains(self.client.get('/'), 'href="/panel/"')

    def test_no_access_or_footer_link_for_regular_users(self):
        with patch('django.contrib.auth.middleware.get_user', return_value=User(username='reader')):
            self.assertNotContains(self.client.get('/'), 'href="/panel/"')
            self.assertRedirects(self.client.get('/panel/news/'), '/panel/login/?next=/panel/news/')
            self.assertTemplateUsed(self.client.get('/panel/login/'), 'panel/login.html')

    def test_failed_login_and_unsafe_next(self):
        for user in (None, User(username='reader'), User(is_staff=True, is_active=False)):
            with patch('django.contrib.auth.forms.authenticate', return_value=user):
                response = self.client.post('/panel/login/', {
                    'username': 'reader', 'password': 'test-password', 'next': 'https://example.org/',
                })
                self.assertContains(response, 'role="alert"')
                self.assertNotContains(response, 'test-password')
                self.assertNotContains(response, 'https://example.org/')

    def test_staff_login_redirect(self):
        for target, expected in (
            ('/panel/news/?page=2', '/panel/news/?page=2'),
            ('/news/123/', '/news/123/'),
            ('https://example.org/', '/panel/news/'),
        ):
            with patch('django.contrib.auth.forms.authenticate', return_value=User(is_staff=True)), \
                    patch('django.contrib.auth.views.auth_login') as login:
                response = self.client.post('/panel/login/', {
                    'username': 'staff', 'password': 'test-password', 'next': target,
                })
                login.assert_called_once()
                self.assertRedirects(response, expected, fetch_redirect_response=False)

    def test_login_logout_require_csrf_and_logout_requires_post(self):
        client = Client(enforce_csrf_checks=True)
        with self.assertLogs('django.security.csrf', level='WARNING'):
            for url in ('/panel/login/', '/panel/logout/'):
                self.assertEqual(client.post(url).status_code, 403)
        with self.assertLogs('django.request', level='WARNING'):
            self.assertEqual(client.get('/panel/logout/').status_code, 405)
