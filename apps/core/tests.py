from datetime import date
from unittest.mock import patch

from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.test import SimpleTestCase
from django.urls import reverse

from . import content


class HomePageTests(SimpleTestCase):
    def test_home_page(self):
        self.assertEqual(reverse('core:home'), '/')
        response = self.client.get('/')
        self.assertTemplateUsed(response, 'core/home.html')
        self.assertTemplateUsed(response, 'base.html')
        self.assertContains(response, 'Федерация боулинга Калужской области')
        self.assertContains(response, 'Новости федерации')
        self.assertContains(response, 'mailto:info@fbko.example', count=2)
        self.assertContains(response, '24 ноября 2026')
        self.assertEqual(response.context['featured'], content.NEWS[0])
        self.assertEqual(response.context['feed'], content.NEWS[1:5])
        for item in content.NEWS[:5] + content.DOCUMENTS:
            self.assertContains(response, item['title'])

    def test_static_assets(self):
        response = self.client.get(reverse('core:home'))
        for asset in ['css/site.css', 'js/site.js', 'images/ball.svg', 'images/trophy.svg']:
            with self.subTest(asset=asset):
                self.assertIsNotNone(finders.find(asset))
                self.assertContains(response, static(asset))

    def test_categories(self):
        self.assertEqual(list(content.CATEGORIES.values()), ['Все', 'Новости', 'Турниры'])
        for category in content.CATEGORIES:
            with self.subTest(category=category):
                response = self.client.get('/', {'category': category})
                self.assertContains(response, 'aria-current="page"', count=1)
                self.assertEqual(response.context['category'], category)
                self.assertIsNotNone(response.context['featured'])
                visible = [
                    item for item in content.NEWS
                    if category == 'all' or item['category'] == category
                ][:5]
                for item in content.NEWS:
                    if item in visible:
                        self.assertContains(response, item['title'])
                    else:
                        self.assertNotContains(response, item['title'])
        self.assertEqual(self.client.get('/?category=unknown').context['category'], 'all')

    def test_details(self):
        for route, items in [('article', content.NEWS), ('event', content.EVENTS)]:
            for item in items:
                with self.subTest(slug=item['slug']):
                    url = reverse(f'core:{route}', args=[item['slug']])
                    self.assertContains(self.client.get(url), item['title'])
            missing = reverse(f'core:{route}', args=['missing'])
            self.assertEqual(self.client.get(missing).status_code, 404)

    def test_navigation(self):
        homepage = self.client.get('/')
        for name in ['about', 'archive', 'calendar', 'documents', 'contacts', 'privacy']:
            with self.subTest(name=name):
                url = reverse(f'core:{name}')
                self.assertContains(homepage, f'href="{url}"')
                self.assertEqual(self.client.get(url).status_code, 200)
        documents = self.client.get(reverse('core:documents'))
        for group in content.DOCUMENTS:
            self.assertContains(documents, f'id="{group["slug"]}"')


class CalendarTests(SimpleTestCase):
    def setUp(self):
        self.url = reverse('core:calendar')
        clock = patch('apps.core.views.timezone.localdate', return_value=date(2027, 1, 17))
        self.today = clock.start()
        self.addCleanup(clock.stop)

    def test_three_closest_including_today(self):
        with patch.object(content, 'EVENTS', list(reversed(content.EVENTS))):
            response = self.client.get('/')
        self.assertEqual([event['date'] for event in response.context['events']], [
            date(2027, 1, 17), date(2027, 1, 31), date(2027, 2, 14),
        ])
        self.assertContains(response, 'class="event diagonal"', count=3)
        self.assertContains(response, f'class="calendar-link arrow" href="{self.url}"')

    def test_fewer_than_three(self):
        for day, count in [(7, 2), (21, 1), (22, 0)]:
            with self.subTest(day=day):
                self.today.return_value = date(2027, 3, day)
                response = self.client.get('/')
                self.assertContains(response, 'class="event diagonal"', count=count)
                if not count:
                    self.assertContains(response, 'Ближайшие турниры пока не запланированы')
                    self.assertContains(response, f'href="{self.url}?period=all"')
                    self.assertContains(self.client.get(self.url, {'period': 'all'}), 'Детская лига')

    @patch.object(content, 'EVENTS', [])
    def test_no_events(self):
        self.assertContains(self.client.get('/'), 'Ближайшие турниры пока не запланированы')
        response = self.client.get(self.url)
        self.assertContains(response, 'Турниров пока нет')
        self.assertNotContains(response, 'name="year"')

    def test_months_and_day_links(self):
        response = self.client.get(self.url)
        self.assertTemplateUsed(response, 'core/calendar.html')
        self.assertEqual([month['date'].month for month in response.context['months']], [1, 2, 3])
        self.assertContains(response, 'Сегодня · Личный зачёт')
        self.assertContains(response, 'href="#day-2027-03-7"')
        self.assertContains(response, 'id="day-2027-03-7"')
        self.assertNotContains(response, 'Новогодний турнир')

    def test_archive_and_return_from_event(self):
        response = self.client.get(self.url, {'year': '2026', 'period': 'past'})
        self.assertEqual([month['date'].month for month in response.context['months']], [12, 11, 9])
        self.assertContains(response, 'value="2026" selected')
        self.assertContains(response, 'href="/calendar/junior-new-year/?year=2026&amp;period=past"')
        detail = self.client.get('/calendar/junior-new-year/?year=2026&period=past')
        self.assertContains(detail, 'href="/calendar/?year=2026&amp;period=past#day-2026-12-20"')
        direct = self.client.get('/calendar/junior-new-year/')
        self.assertContains(direct, 'href="/calendar/?period=past#day-2026-12-20"')
        self.assertNotContains(response, 'Первенство области среди юниоров')

    def test_empty_period_and_invalid_filters(self):
        response = self.client.get(self.url, {'year': 2026})
        self.assertContains(response, 'Нет турниров за выбранный период')
        self.assertContains(response, 'href="/calendar/?period=all"')
        response = self.client.get(self.url, {'year': 'bad', 'period': 'bad'})
        self.assertEqual(response.context['period'], 'upcoming')
        self.assertContains(response, 'Кубок друзей')


class ArchiveTests(SimpleTestCase):
    def setUp(self):
        self.url = reverse('core:archive')

    def test_archive_pages(self):
        first = self.client.get(self.url)
        self.assertContains(first, '<h1>Все новости</h1>')
        self.assertEqual(first.context['years'], ['2026', '2025', '2024'])
        self.assertContains(first, 'class="news-card"', count=6)
        self.assertContains(first, 'rel="next"')
        self.assertNotContains(first, 'rel="prev"')
        items = []
        for number in first.context['page_obj'].paginator.page_range:
            response = self.client.get(self.url, {'page': number})
            for item in response.context['page_obj']:
                self.assertContains(response, item['title'])
                self.assertIsNotNone(finders.find(item['cover']))
                items.append(item)
        self.assertEqual(items, sorted(content.NEWS, key=lambda item: item['date'], reverse=True))
        self.assertNotContains(response, 'rel="next"')

    def test_year_survives_pagination_and_article(self):
        first = self.client.get(self.url, {'year': 2026})
        self.assertContains(first, 'value="2026" selected')
        self.assertContains(first, 'href="?year=2026&amp;page=2"')
        second = self.client.get(self.url, {'year': 2026, 'page': 2})
        self.assertContains(second, 'href="?year=2026&amp;page=1"')
        self.assertContains(second, 'href="/news/?year=2026&amp;category=news"')
        for item in second.context['page_obj']:
            self.assertEqual(item['date'].year, 2026)
            url = reverse('core:article', args=[item['slug']])
            self.assertContains(second, f'href="{url}?year=2026&amp;page=2"')
            article = self.client.get(url, {'year': 2026, 'page': 2})
            self.assertContains(article, 'href="/news/?year=2026&amp;page=2"')

    def test_year_and_category(self):
        response = self.client.get(self.url, {'year': 2025, 'category': 'tournaments'})
        self.assertContains(response, 'name="category" value="tournaments"')
        self.assertNotContains(response, 'class="pagination"')
        expected = [
            item for item in content.NEWS
            if item['date'].year == 2025 and item['category'] == 'tournaments'
        ]
        self.assertEqual(response.context['page_obj'].object_list, expected)

    def test_invalid_filters(self):
        response = self.client.get(self.url, {'year': 'none', 'category': 'unknown', 'page': 'bad'})
        self.assertEqual(response.context['page_obj'].number, 1)
        self.assertEqual(response.context['page_obj'].paginator.count, len(content.NEWS))
        page = self.client.get(self.url, {'page': 999}).context['page_obj']
        self.assertFalse(page.has_next())
