import re
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import content, fives
from .testing import NewsFixture
from .models import Calendar, CalendarKind, Category, Document, DocumentType, Gender, News, Sportsman, TournamentType, Year


class HomePageTests(NewsFixture):
    def test_home_page(self):
        self.assertEqual(reverse('core:home'), '/')
        response = self.client.get('/')
        self.assertTemplateUsed(response, 'core/home.html')
        self.assertTemplateUsed(response, 'base.html')
        self.assertContains(response, 'Федерация боулинга Калужской области')
        self.assertContains(response, 'Новости федерации')
        self.assertContains(response, 'mailto:fbko40@mail.ru', count=2)
        self.assertContains(response, '24 ноября 2026')
        self.assertEqual(response.context['featured'], self.items[0])
        article_url = reverse('core:article', args=[self.items[0].pk])
        self.assertContains(response, f'href="{article_url}"', count=1)
        self.assertContains(response, f'<a class="button" href="{article_url}">Читать новость</a>', html=True)
        self.assertEqual(response.context['feed'], self.items[1:5])
        for item in self.items[:5]:
            self.assertContains(response, item.title)
        for item in content.DOCUMENT_LINKS:
            self.assertContains(response, item['title'])

    def test_static_assets(self):
        response = self.client.get(reverse('core:home'))
        self.assertIsNotNone(finders.find('images/lane-arrows.svg'))
        for asset in ['css/site.css', 'js/site.js', 'images/ball.svg']:
            with self.subTest(asset=asset):
                self.assertIsNotNone(finders.find(asset))
                self.assertContains(response, static(asset))

    @override_settings(CSS_VERSION='42')
    def test_versioned_stylesheets(self):
        for path in ['/', '/news/', '/calendar/', '/documents/', '/results/', '/statistics/',
                     f'/news/{self.items[0].pk}/']:
            with self.subTest(path=path):
                html = self.client.get(path).content.decode()
                urls = re.findall(r'<link rel="stylesheet" href="([^"]+)">', html)
                self.assertIn('/static/css/site.css?vesion=42', urls)
                self.assertTrue(all(url.endswith('.css?vesion=42') for url in urls))

    def test_home_tabs(self):
        for query in ['', '?category=unknown', f'?category={self.sport.pk}', '?category=tournaments']:
            with self.subTest(query=query):
                response = self.client.get('/' + query)
                nav = response.content.decode().split('aria-label="Тип новости">')[1].split('</nav>')[0]
                self.assertEqual(re.findall(r'<a [^>]+>([^<]+)</a>', nav), ['Все', 'Новости', 'Турниры'])
                self.assertEqual(nav.count('aria-current="page"'), 1)
                if query == '?category=tournaments':
                    self.assertIn('aria-current="page">Турниры', nav)
                    self.assertContains(response, 'Новостей о турнирах пока нет.')
                    self.assertIsNone(response.context['featured'])
                else:
                    self.assertIn('aria-current="page">Все', nav)
                    self.assertEqual(response.context['featured'], self.items[0])

    def test_articles(self):
        for item in self.items:
            self.assertContains(self.client.get(reverse('core:article', args=[item.pk])), item.title)
        self.assertEqual(self.client.get('/news/missing/').status_code, 404)
        self.assertEqual(self.client.get('/news/99999/').status_code, 404)

    def test_contacts(self):
        response = self.client.get(reverse('core:contacts'))
        self.assertNotContains(response, 'href="tel:')
        self.assertContains(response, 'data-copy="+79036850540"')
        self.assertContains(response, 'data-copy="fbko40@mail.ru"')
        self.assertContains(response, static('js/contacts.js'))
        self.assertContains(response, '+7 (903) 685-05-40')
        self.assertContains(response, 'href="mailto:fbko40@mail.ru"', count=2)
        self.assertContains(response, '<strong>fbko40@mail.ru</strong>')

    @override_settings(JS_VERSION='42')
    def test_navigation(self):
        homepage = self.client.get('/')
        self.assertContains(homepage, 'src="/static/js/site.js?vesion=42"')
        self.assertContains(homepage, 'src="/static/js/theme.js?vesion=42"', count=1)
        menu = homepage.content.decode().split('<nav id="navigation"', 1)[1].split('</nav>', 1)[0]
        federation, links = menu.split('</details>')
        self.assertIn('>О федерации</summary>', federation)
        self.assertEqual(re.findall(r'href="([^"]+)"', federation), ['/about/', '/documents/', '/contacts/'])
        self.assertEqual(re.findall(r'href="([^"]+)"', links), ['/news/', '/calendar/', '/results/', '/statistics/'])
        for name in ['about', 'news_list', 'calendar', 'documents', 'results', 'statistics', 'contacts']:
            with self.subTest(name=name):
                url = reverse(f'core:{name}')
                self.assertContains(homepage, f'href="{url}"')
                self.assertEqual(self.client.get(url).status_code, 200)
        self.assertNotContains(homepage, '>Сборная</a>')
        self.assertContains(homepage, 'href="/privacy/"')

    def test_cookie_notice_and_policy(self):
        for path in ['/', '/panel/login/', reverse('core:privacy')]:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertContains(response, 'href="/privacy/#cookies"', count=1)
                self.assertContains(response, static('js/cookie-notice.js'), count=1)
                self.assertContains(response, 'href="/privacy/"')
                self.assertNotIn('fbko_notice', response.cookies)
        policy = self.client.get(reverse('core:privacy'))
        self.assertContains(policy, 'id="cookies"')
        for key in ['fbko_notice', 'csrftoken', 'sessionid', 'messages', 'fbko-theme']:
            self.assertContains(policy, f'<code>{key}</code>')
        self.assertNotContains(policy, 'пока не опубликован')

    def test_footer_year_uses_highest_season_even_on_filtered_pages(self):
        self.assertFalse(Year.objects.exists())
        self.assertContains(self.client.get('/'), f'© ФБКО, {timezone.localdate().year}')
        for year in [2031, 2025]:
            Year.objects.create(year=year, **self.audit)
        for path in ['/', '/news/?year=2025', '/privacy/']:
            self.assertContains(self.client.get(path), '© ФБКО, 2031')


class NewsDetailTests(NewsFixture):
    def test_staff_drafts_in_feed_and_archive_filters(self):
        category = Category.objects.create(name='Для проверки', **self.audit)
        self.draft.category = category
        self.draft.save()
        News.objects.filter(pk=self.draft.pk).update(
            created_at=self.items[0].published_at.replace(year=2028),
        )
        for path in ['/', '/news/']:
            page = self.client.get(path, {'year': 2028, 'category': category.pk})
            self.assertNotContains(page, self.draft.title)
            self.assertNotContains(page, category.name)
            self.assertNotContains(page, 'value="2028"')
        self.client.force_login(self.editor)
        page = self.client.get('/news/', {'year': 2028, 'category': category.pk})
        self.assertEqual(list(page.context['page_obj']), [self.draft])
        self.assertContains(page, 'value="2028" selected')
        self.assertContains(page, 'Не опубликована')
        News.objects.filter(pk=self.draft.pk).update(created_at=self.items[1].published_at)
        home = self.client.get('/')
        self.assertEqual(home.context['featured'], self.items[0])
        self.assertContains(home, 'Не опубликована', count=1)
        self.assertContains(home, self.draft.title)

    def test_markdown_and_attached_documents(self):
        item = self.items[0]
        item.content = '## Перед турниром\n- дату и место соревнований\n\n1. Выберите год проведения турнира.'
        item.save()
        year = Year.objects.create(year=2026, **self.audit)
        for key in ('one', 'two'):
            item.documents.add(Document.objects.create(
                title=key, year=year, document_type=DocumentType.NEWS, object_key=key + '.pdf',
                original_name=key + '.pdf', size=500, **self.audit,
            ))
        response = self.client.get(f'/news/{item.pk}/')
        self.assertContains(response, '<h2>Перед турниром</h2>')
        self.assertContains(response, '<ul>')
        self.assertContains(response, '<li>дату и место соревнований</li>')
        self.assertContains(response, '<ol>')
        self.assertContains(response, '<li>Выберите год проведения турнира.</li>')
        html = response.content.decode()
        self.assertLess(html.index('</ol>', html.index('class="news-body"')), html.index('<h2>Документы</h2>'))
        self.assertContains(response, 'class="file"', count=2)
        for document in item.documents.all():
            self.assertContains(response, f'href="{document.url}"')

    def test_no_documents_without_attachments(self):
        response = self.client.get(f'/news/{self.items[0].pk}/')
        self.assertNotContains(response, '<h2>Документы</h2>')
        self.assertNotContains(response, 'class="file-group"')
        self.assertContains(response, '<h2>Встреча</h2>')

    def test_plain_text_is_escaped_and_paragraphs_are_separate(self):
        item = self.items[0]
        item.content = '# Встреча\nПервая\nстрока\n\n<script>текст</script>\n* <b>пункт</b>'
        item.save()
        response = self.client.get(f'/news/{item.pk}/')
        self.assertContains(response, '<h2>Встреча</h2>')
        self.assertContains(response, '<p>Первая строка</p>')
        self.assertContains(response, '<p>&lt;script&gt;текст&lt;/script&gt;</p>')
        self.assertContains(response, '<li>&lt;b&gt;пункт&lt;/b&gt;</li>')


class DocumentTests(TestCase):
    def test_home_links(self):
        response = self.client.get('/')
        self.assertNotContains(response, 'Разряды')
        for url in ['/documents/', '/documents/?tab=general', '/documents/?tab=rules', '/results/']:
            self.assertContains(response, f'href="{url}"')

    def test_empty_document_tabs(self):
        for tab in content.DOCUMENT_TABS:
            with self.subTest(tab=tab):
                response = self.client.get('/documents/', {'tab': tab})
                self.assertEqual(response.context['tab'], tab)
                self.assertContains(response, 'В этом разделе пока нет документов.')
                self.assertNotContains(response, 'class="file"')
        self.assertEqual(self.client.get('/documents/?tab=unknown').context['tab'], 'all')

    def test_public_catalog_uses_database_and_excludes_news_files(self):
        user = get_user_model().objects.create_user('writer')
        audit = {'created_by': user, 'updated_by': user}
        year = Year.objects.create(year=2026, **audit)
        for kind in DocumentType:
            doc = Document.objects.create(
                year=year, document_type=kind, title=f'Файл {kind}', size=500,
                original_name=f'{kind}.pdf', object_key=f'{kind}/2026/example.pdf', **audit,
            )
            self.assertFalse(doc.show_in_documents)
        for tab in ['all', 'rules', 'general']:
            self.assertNotContains(self.client.get('/documents/', {'tab': tab}), 'class="file"')
        Document.objects.update(show_in_documents=True)
        for tab, expected in [('all', ['regulation', 'federation']), ('rules', ['regulation']),
                              ('general', ['federation']), ('ranks', [])]:
            with self.subTest(tab=tab):
                response = self.client.get('/documents/', {'tab': tab})
                self.assertContains(response, 'class="file"', count=len(expected))
                for doc in Document.objects.all():
                    if doc.document_type in expected:
                        self.assertContains(response, doc.title)
                        self.assertContains(response, f'href="{doc.url}"')
                    else:
                        self.assertNotContains(response, doc.url)


class FivesTests(SimpleTestCase):
    def setUp(self):
        self.rosters = [
            [Sportsman(pk=n*5+i+1, gender=Gender.FEMALE) for i in range(5)]
            for n in range(3)
        ]
        self.tours = [
            [(1, 2, (940, 925), (935, 935))],
            [(1, 3, (960, 925), (900, 901))],
            [(2, 3, (921, 911), (889, 900))],
        ]

    def test_head_to_head_precedes_total_for_two_teams(self):
        tours = [
            [(1, 2, (150, 150), (151, 148))],
            [(1, 3, (100, 100), (200, 200))],
            [(2, 3, (195, 200), (194, 210))],
        ]
        rows = fives.qualify('women', self.rosters, tours)
        self.assertEqual([row.points for row in rows], [10, 4, 4])
        self.assertEqual([row.total for row in rows[1:]], [500, 694])

    def test_three_tied_teams_use_pins_without_fallback_rank(self):
        tours = [
            [(1, 2, (200, 200), (190, 190))],
            [(2, 3, (220, 220), (190, 190))],
            [(3, 1, (210, 210), (190, 190))],
        ]
        rows = fives.qualify('women', self.rosters, tours)
        self.assertEqual([row.total for row in rows], [820, 800, 780])
        tours[2] = [(3, 1, (200, 200), (190, 190))]
        with self.assertRaisesRegex(ValueError, 'Полное равенство'):
            fives.qualify('women', self.rosters, tours)

    def test_tied_head_to_head_and_pins_have_no_fallback_rank(self):
        with self.assertRaisesRegex(ValueError, 'Полное равенство'):
            fives.qualify('women', self.rosters[:2], [[(1, 2, (190, 210), (210, 190))]])

    def test_round_robin_and_ranking(self):
        rows = fives.qualify('women', self.rosters, self.tours)
        self.assertEqual([team.points for team in rows], [10, 8, 0])
        self.assertEqual(rows[0].average, Decimal('925.50'))
        for team in rows:
            self.assertEqual(len(team.players), 5)
            self.assertEqual(team.matches.count(None), 1)
            for index, match in enumerate(team.matches):
                if match:
                    other = match['opponent'].matches[index]
                    self.assertIs(other['opponent'], team)
                    self.assertEqual(match['points'] + other['points'], 6)
                    self.assertEqual(match['total'], sum(match['games']))

    def test_four_teams_and_finalists(self):
        teams = [fives.Team([], seed=i) for i in range(1, 5)]
        semis, final = fives.playoffs(
            teams, ((980, 960), (940, 949)), ((870, 880), (925, 901)),
            ((890, 970), (940, 925), ('X9X8X', '9X98X')),
        )
        self.assertEqual([[side['entry'].seed for side in m['sides']] for m in semis], [[1, 4], [2, 3]])
        self.assertEqual([side['entry'] for side in final['sides']], [m['winner'] for m in semis])
        self.assertEqual([side['pins'] for side in final['sides']], [47, 46])
        self.assertIs(final['winner'], teams[0])

    def test_rolloff_uses_five_throws_instead_of_two_game_total(self):
        a, b = fives.Team([]), fives.Team([])
        games = ((255, 170), (165, 171))
        match = fives.playoff(a, b, *games, ('9X980', 'Х999Х'))
        self.assertEqual([s['score'] for s in match['sides']], [1, 1])
        self.assertEqual([s['pins'] for s in match['sides']], [36, 47])
        self.assertIs(match['winner'], b)
        for throws in [None, ('Х999', 'X9999'), ('X999?', 'X9999'), ('XXXXX', 'XXXXX')]:
            with self.subTest(throws=throws), self.assertRaises(ValueError):
                fives.playoff(a, b, *games, throws)

    def test_tied_game_awards_one_point_and_preserves_pins(self):
        a, b = fives.Team([]), fives.Team([])
        match = fives.playoff(a, b, (915, 920), (915, 910), game_rolloffs=(([10], [9]), None))
        self.assertEqual([side['score'] for side in match['sides']], [2, 0])
        self.assertEqual(match['sides'][0]['games'], (915, 920))
        self.assertIs(match['winner'], a)
        self.assertFalse(match['rolloff'])
        match = fives.playoff(a, b, (915, 920), (900, 920), ('8', '9'), (None, ('9', 'X')))
        self.assertEqual([side['score'] for side in match['sides']], [1, 1])
        self.assertIs(match['winner'], b)

    def test_both_games_tied_and_match_rolloff(self):
        final = ((200, 190), (200, 190), ('X9', 'XX'), (('X', '9'), ('8', '9')))
        match = fives.playoff(fives.Team([]), fives.Team([]), *final)
        self.assertEqual([side['score'] for side in match['sides']], [1, 1])
        self.assertIs(match['winner'], match['sides'][1]['entry'])
        self.assertEqual([r['label'] for r in match['sides'][0]['rolloffs']], ['Игра 1', 'Игра 2', 'Матч'])

    def test_game_rolloff_required_only_for_tied_games(self):
        a, b = fives.Team([]), fives.Team([])
        for throws in [None, ('X', 'X'), ('X', '99'), ('9', 'X')]:
            with self.subTest(throws=throws), self.assertRaises(ValueError):
                # Победа второй команды в ролл-оффе первой игры требует решения матча при 1:1.
                fives.playoff(a, b, (200, 190), (200, 180), game_rolloffs=(throws, None))
        with self.assertRaises(ValueError):
            fives.playoff(a, b, (201, 190), (200, 180), game_rolloffs=(('X', '9'), None))

    def test_invalid_rosters_and_fixtures(self):
        rosters, tours = self.rosters, self.tours
        for invalid in [rosters[0][:4], rosters[1], [Sportsman(pk=50+i, gender=Gender.MALE) for i in range(5)]]:
            with self.assertRaises(ValueError):
                fives.qualify('women', [invalid, *rosters[1:]], tours)
        for invalid in [tours[:-1], tours + tours, [[(1, 2, (190,), (152, 163))], *tours[1:]]]:
            with self.assertRaises(ValueError):
                fives.qualify('women', rosters, invalid)


class BreadcrumbTests(NewsFixture):
    def test_breadcrumbs(self):
        for url in ['/news/', '/calendar/', '/documents/', '/results/', '/statistics/', '/about/', '/contacts/']:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertTemplateUsed(response, 'includes/breadcrumbs.html')
                self.assertContains(response, '<a href="/">Главная</a>')
                self.assertNotContains(response, '← На главную')
                self.assertContains(response, 'href="/privacy/"')
        for item in self.items:
            response = self.client.get(reverse('core:article', args=[item.pk]), {'year': item.date.year, 'page': 2})
            self.assertContains(response, f'<h1>{item.title}</h1>')
            crumbs = response.content.decode().split('<nav class="breadcrumbs"', 1)[1].split('</nav>', 1)[0]
            self.assertIn(f'href="/news/?year={item.date.year}&amp;page=2">Все новости</a>', crumbs)
            self.assertNotIn(item.title, crumbs)


class CalendarTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user = get_user_model().objects.create_user('calendar-editor')
        audit = {'created_by': user, 'updated_by': user}
        cls.events = []
        for day in [
            date(2027, 3, 21), date(2027, 3, 7), date(2027, 2, 14), date(2027, 1, 31), date(2027, 1, 17),
            date(2026, 12, 20), date(2026, 11, 22), date(2026, 9, 27),
        ]:
            year, _ = Year.objects.get_or_create(year=day.year, defaults=audit)
            doc = Document.objects.create(
                year=year, title=f'Регламент {day}', document_type=DocumentType.REGULATION,
                object_key=f'regulation/{day}.pdf', original_name='test.pdf', size=100, **audit,
            )
            cls.events.append(Calendar.objects.create(
                year=year, starts_on=day, ends_on=day, venue='Калуга', title=f'Турнир {day}',
                kind=CalendarKind.FBKO, tournament_type=TournamentType.SINGLES, regulation=doc, **audit,
            ))

    def setUp(self):
        self.url = reverse('core:calendar')
        clock = patch('apps.core.views.timezone.localdate', return_value=date(2027, 1, 17))
        self.today = clock.start()
        self.addCleanup(clock.stop)

    def test_three_closest_including_today(self):
        response = self.client.get('/')
        self.assertEqual([event.starts_on for event in response.context['events']], [
            date(2027, 1, 17), date(2027, 1, 31), date(2027, 2, 14),
        ])
        self.assertContains(response, '<article class="event">', count=3)
        self.assertContains(response, f'class="calendar-link arrow" href="{self.url}"')
        starts = response.content.decode().split('id="calendar">', 1)[1].split('</section>', 1)[0]
        self.assertEqual(starts.count('href='), 1)
        self.assertNotIn('Открыть регламент', starts)

    def test_home_filters_by_federation_before_limiting_starts(self):
        for event, kind in zip(self.events[2:5], [CalendarKind.NATIONAL, CalendarKind.ALL_RUSSIAN, '']):
            Calendar.objects.filter(pk=event.pk).update(kind=kind)
        homepage = self.client.get('/')
        self.assertEqual(list(homepage.context['events']), [self.events[1], self.events[0]])
        calendar = self.client.get(self.url)
        for event in self.events[2:5]:
            self.assertNotContains(homepage, event.title)
            self.assertContains(calendar, event.title)

        Calendar.objects.filter(kind=CalendarKind.FBKO).update(kind=CalendarKind.NATIONAL)
        homepage = self.client.get('/')
        self.assertContains(homepage, 'Ближайшие турниры ФБКО пока не запланированы')
        self.assertNotContains(homepage, '<article class="event">')

    def test_only_attached_regulations_are_linked(self):
        event = self.events[3]
        Calendar.objects.exclude(pk=event.pk).update(regulation=None)
        response = self.client.get(self.url)
        self.assertContains(response, self.events[4].title)
        self.assertContains(response, 'title="Открыть регламент (PDF)"', count=1)
        self.assertContains(response, event.regulation.url)
        self.assertNotContains(response, self.events[4].regulation.url)

    def test_event_pages_removed(self):
        self.assertEqual(self.client.get('/calendar/junior-championship/').status_code, 404)

    def test_fewer_than_three(self):
        for day, count in [(7, 2), (21, 1), (22, 0)]:
            with self.subTest(day=day):
                self.today.return_value = date(2027, 3, day)
                response = self.client.get('/')
                self.assertContains(response, '<article class="event">', count=count)
                if not count:
                    self.assertContains(response, 'Ближайшие турниры ФБКО пока не запланированы')
                    self.assertContains(response, f'href="{self.url}?period=all"')
                    self.assertContains(self.client.get(self.url, {'period': 'all'}), self.events[0].title)

    def test_no_events(self):
        Calendar.objects.all().delete()
        self.assertContains(self.client.get('/'), 'Ближайшие турниры ФБКО пока не запланированы')
        response = self.client.get(self.url)
        self.assertContains(response, 'Турниров пока нет')
        self.assertNotContains(response, 'name="year"')
        self.assertNotContains(response, 'class="month-nav"')
        self.assertNotContains(response, static('js/calendar.js'))

    def test_month_navigation_only_for_multiple_months(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'class="month-nav" hidden', count=1)
        self.assertContains(response, static('js/calendar.js'), count=1)
        self.assertContains(response, 'class="schedule-month"', count=3)
        Calendar.objects.filter(starts_on__month__in=[2, 3]).delete()
        response = self.client.get(self.url)
        self.assertContains(response, 'class="schedule-month"', count=1)
        self.assertNotContains(response, 'class="month-nav"')
        self.assertContains(response, static('js/calendar.js'), count=1)
        self.assertContains(response, 'aria-describedby="events-2027-01-17"')
        self.assertNotContains(response, 'aria-describedby="events-2027-01-18"')

    def test_months_and_marked_days(self):
        response = self.client.get(self.url)
        self.assertTemplateUsed(response, 'core/calendar.html')
        self.assertEqual([month['date'].month for month in response.context['months']], [1, 2, 3])
        self.assertContains(response, 'Сегодня · Турнир ФБКО · Личные')
        self.assertContains(response, 'aria-current="date"', count=1)
        self.assertContains(response, '<td aria-current="date" title="Турнир ФБКО — Турнир 2027-01-17"')
        self.assertContains(response, '<time datetime="2027-03-07" aria-label="Турниры 7 марта 2027">7</time>', html=True)
        self.assertNotContains(response, 'href="#')
        self.assertNotContains(response, self.events[5].title)

    def test_full_ranges_and_overlaps_including_same_kind(self):
        for event, start, end, kind in [
            (self.events[0], 4, 7, 'national'), (self.events[1], 5, 7, 'all_russian'),
            (self.events[2], 6, 8, 'fbko'), (self.events[3], 8, 8, 'fbko'),
        ]:
            Calendar.objects.filter(pk=event.pk).update(
                starts_on=date(2027, 3, start), ends_on=date(2027, 3, end), kind=kind,
            )
        response = self.client.get(self.url)
        march = response.context['months'][-1]
        marks = {day: mark for week in march['weeks'] for day, mark in week if mark}
        self.assertEqual(list(marks), [4, 5, 6, 7, 8])
        self.assertFalse(marks[4]['overlap'])
        self.assertEqual(marks[5]['kinds'], ['national', 'all_russian'])
        self.assertEqual(marks[6]['kinds'], ['national', 'all_russian', 'fbko'])
        self.assertEqual(marks[7]['kinds'], marks[6]['kinds'])
        self.assertEqual(marks[8]['kinds'], ['fbko'])
        self.assertTrue(marks[8]['overlap'])
        for event in self.events[:4]:
            self.assertIn(event.title, marks[7 if event != self.events[3] else 8]['titles'])
        self.assertContains(response, 'class="schedule-day overlap"', count=4)
        self.assertContains(response, 'class="day-colors" data-count="3"', count=2)
        html = response.content.decode()
        for day, indexes in [(4, [0]), (7, [0, 1, 2]), (8, [2, 3])]:
            with self.subTest(day=day):
                tooltip = html.split(f'id="events-2027-03-{day}"', 1)[1].split('</div>', 1)[0]
                self.assertIn('role="tooltip"', tooltip)
                self.assertEqual(tooltip.count('<li '), len(indexes))
                for index in indexes:
                    self.assertIn(self.events[index].title, tooltip)
        for kind in CalendarKind.values:
            self.assertContains(response, f'<span class="label" data-kind="{kind}">')
            self.assertContains(response, f'<span data-kind="{kind}"></span>')
        self.assertNotContains(response, 'schedule-legend')
        self.assertNotContains(response, 'Тип не указан')
        self.assertNotContains(response, 'Несколько турниров')

    def test_calendar_shows_true_dates_in_both_months(self):
        event = self.events[0]
        Calendar.objects.exclude(pk=event.pk).delete()
        Calendar.objects.update(starts_on=date(2027, 4, 29), ends_on=date(2027, 5, 8))
        self.today.return_value = date(2027, 5, 3)
        response = self.client.get(self.url)
        april, may = response.context['months']
        self.assertEqual(sorted(april['days']), [29, 30])
        self.assertEqual(sorted(may['days']), list(range(1, 9)))
        self.assertContains(response, '<time datetime="2027-04-29">29 апреля</time>', count=2)
        self.assertContains(response, '<time datetime="2027-05-08">8 мая</time>', count=2)
        self.assertNotContains(response, '<time datetime="2027-05-01">')
        self.assertContains(response, 'Продолжение ·', count=1)

    def test_continuation_across_year_and_filter(self):
        event = self.events[5]
        Calendar.objects.exclude(pk=event.pk).delete()
        Calendar.objects.update(starts_on=date(2026, 12, 31), ends_on=date(2027, 2, 1), kind='national')
        response = self.client.get(self.url)
        self.assertEqual(response.context['years'], ['2027', '2026'])
        self.assertEqual([len(m['days']) for m in response.context['months']], [1, 31, 1])
        response = self.client.get(self.url, {'year': 2027})
        self.assertEqual([m['date'].month for m in response.context['months']], [1, 2])
        self.assertNotContains(response, 'month-2026-12')
        self.assertContains(response, 'Продолжение', count=2)
        self.assertContains(response, '<time datetime="2026-12-31">31 декабря <span>2026</span></time>', count=2)
        self.assertContains(response, '<time datetime="2027-02-01">1 февраля <span>2027</span></time>', count=2)
        self.assertNotContains(response, 'Тип не указан')
        self.today.return_value = date(2027, 2, 2)
        past = self.client.get(self.url, {'period': 'past'})
        self.assertEqual([m['date'].month for m in past.context['months']], [2, 1, 12])

    def test_calendar_links_to_regulations_only_instead_of_event_pages(self):
        response = self.client.get(self.url, {'period': 'all'})
        self.assertContains(response, 'title="Открыть регламент (PDF)"', count=len(self.events))
        for event in self.events:
            with self.subTest(pk=event.pk):
                self.assertNotContains(response, f'href="/calendar/{event.pk}/')
                self.assertContains(response, f'href="{event.regulation.url}"', count=1)

    def test_event_without_regulation(self):
        Calendar.objects.update(regulation=None)
        response = self.client.get(self.url)
        self.assertContains(response, self.events[4].title)
        self.assertNotContains(response, 'Открыть регламент')
        self.assertNotContains(response, '.pdf')

    def test_calendar_archive(self):
        response = self.client.get(self.url, {'year': '2026', 'period': 'past'})
        self.assertEqual([month['date'].month for month in response.context['months']], [12, 11, 9])
        self.assertContains(response, 'value="2026" selected')
        self.assertContains(response, self.events[5].regulation.url)
        self.assertNotContains(response, self.events[4].title)

    def test_calendar_kind_filters_dates_tooltips_and_list(self):
        first, second, third = self.events[:3]
        for event, kind in zip((first, second, third), CalendarKind.values):
            Calendar.objects.filter(pk=event.pk).update(
                kind=kind, starts_on=date(2027, 3, 7), ends_on=date(2027, 3, 7),
            )
        for event, kind in zip((first, second, third), CalendarKind.values):
            with self.subTest(kind=kind):
                response = self.client.get(self.url, {'kind': kind})
                march = response.context['months'][-1]
                self.assertEqual(march['events'], [event])
                self.assertEqual(march['days'][7], [event])
                self.assertContains(response, f'data-kind="{kind}" aria-current="page"')
                self.assertContains(response, event.title)
                self.assertNotContains(response, 'class="schedule-day overlap"')
                for other in (first, second, third):
                    if other != event:
                        self.assertNotContains(response, other.title)

    def test_calendar_kind_with_period_and_year(self):
        Calendar.objects.filter(pk=self.events[5].pk).update(kind=CalendarKind.NATIONAL)
        query = {'year': 2026, 'period': 'past', 'kind': 'national'}
        response = self.client.get(self.url, query)
        self.assertEqual([m['date'].month for m in response.context['months']], [12])
        self.assertContains(response, 'name="kind" value="national"')
        self.assertContains(response, 'href="/calendar/?year=2026&amp;period=all&amp;kind=national"')
        self.assertContains(response, 'href="/calendar/?year=2026&amp;period=past">Все типы')
        empty = self.client.get(self.url, query | {'kind': 'all_russian'})
        self.assertContains(empty, 'За выбранный период нет турниров этого типа')
        self.assertContains(empty, 'href="/calendar/?year=2026&amp;period=past">Показать все типы')
        self.assertNotContains(empty, 'class="schedule-month"')

    def test_empty_period_and_invalid_filters(self):
        response = self.client.get(self.url, {'year': 2026})
        self.assertContains(response, 'Нет турниров за выбранный период')
        self.assertContains(response, 'href="/calendar/?period=all"')
        response = self.client.get(self.url, {'year': 'bad', 'period': 'bad', 'kind': 'bad'})
        self.assertEqual(response.context['period'], 'upcoming')
        self.assertNotIn('kind', response.context['filters'])
        self.assertContains(response, self.events[2].title)


class NewsListTests(NewsFixture):
    def setUp(self):
        self.url = reverse('core:news_list')

    def test_archive_pages(self):
        first = self.client.get(self.url)
        self.assertContains(first, '<h1>Все новости</h1>')
        self.assertEqual(first.context['years'], ['2026', '2025'])
        self.assertContains(first, 'class="news-card"', count=6)
        self.assertContains(first, 'rel="next"')
        self.assertNotContains(first, 'rel="prev"')
        items = []
        for number in first.context['page_obj'].paginator.page_range:
            response = self.client.get(self.url, {'page': number})
            for item in response.context['page_obj']:
                self.assertContains(response, item.title)
                self.assertContains(response, item.cover_url)
                items.append(item)
        self.assertEqual(items, self.items)
        self.assertNotContains(response, 'rel="next"')

    def test_year_survives_pagination_and_article(self):
        first = self.client.get(self.url, {'year': 2026})
        self.assertContains(first, 'value="2026" selected')
        self.assertContains(first, 'href="?year=2026&amp;page=2"')
        second = self.client.get(self.url, {'year': 2026, 'page': 2})
        self.assertContains(second, 'href="?year=2026&amp;page=1"')
        self.assertContains(second, 'href="/news/?year=2026&amp;category=tournaments"')
        for item in second.context['page_obj']:
            self.assertEqual(item.date.year, 2026)
            url = reverse('core:article', args=[item.pk])
            self.assertContains(second, f'href="{url}?year=2026&amp;page=2"')
            article = self.client.get(url, {'year': 2026, 'page': 2})
            self.assertContains(article, 'href="/news/?year=2026&amp;page=2"')

    def test_news_tabs_keep_year_and_ignore_old_category_ids(self):
        response = self.client.get(self.url, {'year': 2025, 'category': self.sport.pk})
        self.assertTemplateUsed(response, 'core/news_list.html')
        self.assertTemplateUsed(response, 'includes/news_tabs.html')
        self.assertEqual(list(response.context['page_obj']), self.items[16:])
        self.assertNotContains(response, 'name="category"')
        nav = response.content.decode().split('aria-label="Тип новости">')[1].split('</nav>')[0]
        self.assertEqual(re.findall(r'<a [^>]+>([^<]+)</a>', nav), ['Все', 'Новости', 'Турниры'])
        self.assertIn('aria-current="page">Все', nav)
        regular = self.client.get(self.url, {'year': 2026, 'category': 'news'})
        self.assertContains(regular, 'href="?year=2026&amp;category=news&amp;page=2"')
        self.assertContains(regular, 'href="/news/?year=2026&amp;category=tournaments"')
        filtered = self.client.get(self.url, {'year': 2025, 'category': 'tournaments'})
        self.assertContains(filtered, 'name="category" value="tournaments"')
        self.assertContains(filtered, 'aria-current="page">Турниры')
        self.assertContains(filtered, 'href="/news/?year=2025"')
        self.assertContains(filtered, 'Новостей о турнирах пока нет.')
        self.assertEqual(filtered.context['page_obj'].paginator.count, 0)

    def test_invalid_filters(self):
        response = self.client.get(self.url, {'year': 'none', 'category': 'unknown', 'page': 'bad'})
        self.assertEqual(response.context['page_obj'].number, 1)
        self.assertEqual(response.context['page_obj'].paginator.count, len(self.items))
        page = self.client.get(self.url, {'page': 999}).context['page_obj']
        self.assertFalse(page.has_next())
