import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

from . import content, fives, protocols
from .protocol_data import FIVES


class HomePageTests(SimpleTestCase):
    def test_home_page(self):
        self.assertEqual(reverse('core:home'), '/')
        response = self.client.get('/')
        self.assertTemplateUsed(response, 'core/home.html')
        self.assertTemplateUsed(response, 'base.html')
        self.assertContains(response, 'Федерация боулинга Калужской области')
        self.assertContains(response, 'Новости федерации')
        self.assertContains(response, 'mailto:fbko40@mail.ru', count=2)
        self.assertContains(response, '24 ноября 2026')
        self.assertEqual(response.context['featured'], content.NEWS[0])
        self.assertEqual(response.context['feed'], content.NEWS[1:5])
        for item in content.NEWS[:5] + content.DOCUMENT_LINKS:
            self.assertContains(response, item['title'])

    def test_static_assets(self):
        response = self.client.get(reverse('core:home'))
        self.assertIsNotNone(finders.find('images/lane-arrows.svg'))
        for asset in ['css/site.css', 'js/site.js', 'images/ball.svg', 'images/trophy.svg']:
            with self.subTest(asset=asset):
                self.assertIsNotNone(finders.find(asset))
                self.assertContains(response, static(asset))

    @override_settings(CSS_VERSION='42')
    def test_versioned_stylesheets(self):
        for path in ['/', '/news/', '/calendar/', '/documents/', '/results/', '/statistics/',
                     '/news/cup-first-stage/', '/news/team-fives/', '/news/junior-league/',
                     '/news/competition-documents/', '/athletes/anna-belova/']:
            with self.subTest(path=path):
                html = self.client.get(path).content.decode()
                urls = re.findall(r'<link rel="stylesheet" href="([^"]+)">', html)
                self.assertIn('/static/css/site.css?vesion=42', urls)
                self.assertTrue(all(url.endswith('.css?vesion=42') for url in urls))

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

    def test_articles(self):
        for item in content.NEWS:
            with self.subTest(slug=item['slug']):
                url = reverse('core:article', args=[item['slug']])
                self.assertContains(self.client.get(url), item['title'])
        missing = reverse('core:article', args=['missing'])
        self.assertEqual(self.client.get(missing).status_code, 404)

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
        for name in ['about', 'archive', 'calendar', 'documents', 'results', 'statistics', 'contacts']:
            with self.subTest(name=name):
                url = reverse(f'core:{name}')
                self.assertContains(homepage, f'href="{url}"')
                self.assertEqual(self.client.get(url).status_code, 200)
        self.assertNotContains(homepage, '>Сборная</a>')
        self.assertNotContains(homepage, 'href="/privacy/"')
        self.assertEqual(self.client.get(reverse('core:privacy')).status_code, 200)


class NewsDetailTests(SimpleTestCase):
    def test_markdown_and_attached_documents(self):
        response = self.client.get('/news/competition-documents/')
        self.assertContains(response, '<h2>Перед турниром</h2>')
        self.assertContains(response, '<ul>')
        self.assertContains(response, '<li>дату и место соревнований</li>')
        self.assertContains(response, '<ol>')
        self.assertContains(response, '<li>Выберите год проведения турнира.</li>')
        html = response.content.decode()
        self.assertLess(html.index('</ol>', html.index('class="news-body"')), html.index('<h2>Документы</h2>'))
        self.assertContains(response, 'class="file"', count=2)
        for slug in ['team-fives', 'cup-first-stage']:
            self.assertContains(response, f'href="/static/documents/{slug}.pdf" download')

    def test_no_documents_without_attachments(self):
        response = self.client.get('/news/junior-team/')
        self.assertNotContains(response, '<h2>Документы</h2>')
        self.assertNotContains(response, 'class="file-group"')
        self.assertContains(response, '<h2>Как подать заявку</h2>')

    def test_plain_text_is_escaped_and_paragraphs_are_separate(self):
        item = next(item for item in content.NEWS if item['slug'] == 'open-practice')
        with patch.dict(item, body='# Встреча\nПервая\nстрока\n\n<script>текст</script>\n* <b>пункт</b>'):
            response = self.client.get('/news/open-practice/')
        self.assertContains(response, '<h2>Встреча</h2>')
        self.assertContains(response, '<p>Первая строка</p>')
        self.assertContains(response, '<p>&lt;script&gt;текст&lt;/script&gt;</p>')
        self.assertContains(response, '<li>&lt;b&gt;пункт&lt;/b&gt;</li>')


class DocumentTests(SimpleTestCase):
    def test_home_links(self):
        response = self.client.get('/')
        self.assertNotContains(response, 'Разряды')
        for url in ['/documents/', '/documents/?tab=general', '/documents/?tab=rules', '/results/']:
            self.assertContains(response, f'href="{url}"')

    def test_document_tabs_and_downloads(self):
        general = self.client.get('/documents/?tab=general')
        self.assertContains(general, 'aria-current="page">Документы федерации</a>')
        self.assertContains(general, '<h2>Документы федерации</h2>')
        for tab in content.DOCUMENT_TABS:
            with self.subTest(tab=tab):
                response = self.client.get('/documents/', {'tab': tab})
                self.assertEqual(response.context['tab'], tab)
                for doc in content.DOCUMENTS:
                    path = f'documents/{doc["file"]}.pdf'
                    if tab in ('all', doc['group']):
                        self.assertContains(response, doc['title'])
                        self.assertContains(response, static(path))
                        self.assertIsNotNone(finders.find(path))
                    else:
                        self.assertNotContains(response, doc['title'])
        self.assertEqual(self.client.get('/documents/?tab=unknown').context['tab'], 'all')


class ResultTests(SimpleTestCase):
    def test_results_link_to_news_without_loading_standings(self):
        with patch('apps.core.views._standings') as standings:
            response = self.client.get('/results/?year=2026')
            standings.assert_not_called()
        self.assertNotContains(response, '<table')
        self.assertNotContains(response, 'Алексей Орлов')
        self.assertContains(response, '/news/doubles-final/?from=results&amp;year=2026#results')
        self.assertContains(response, '/news/junior-league/?from=results&amp;year=2026#results')
        self.assertContains(response, 'Кубок Калужской области. Первый этап')
        self.assertNotContains(response, 'Новогодний турнир семейных пар')

    def test_results_list_all_protocols_by_date(self):
        response = self.client.get('/results/')
        tournaments = response.context['tournaments']
        files = [item['protocol'] for item in content.NEWS if item.get('protocol')]
        self.assertCountEqual([event['protocol'] for event in tournaments], files)
        dates = [event['date'] for event in tournaments]
        self.assertEqual(dates, sorted(dates, reverse=True))
        self.assertEqual(response.context['years'], ['2026', '2025', '2024'])
        for path in files:
            with self.subTest(path=path):
                self.assertContains(response, f'href="{static(path)}" target="_blank" rel="noopener"', count=1)
                self.assertContains(response, f'href="{static(path)}" download', count=1)

    def test_results_group_tournaments_by_year_and_month(self):
        events = [
            {**event, 'date': date(2026, 12, 5)} if event['slug'] == 'cup-first-stage' else event
            for event in content.EVENTS
        ]
        with patch.object(content, 'EVENTS', events):
            response = self.client.get('/results/')
        self.assertContains(response, 'id="month-2026-12"', count=1)
        self.assertContains(response, 'id="month-2025-12"', count=1)
        december = response.content.decode().split('id="month-2026-12"')[1].split('</section>')[0]
        self.assertEqual(re.findall(r'<li class="result-row" id="([^"]+)"', december),
                         ['junior-new-year', 'cup-first-stage'])

    def test_archive_protocols_keep_year_and_return_to_list(self):
        response = self.client.get('/results/?year=2024')
        self.assertContains(response, 'value="2024" selected')
        self.assertEqual([row['slug'] for row in response.context['tournaments']],
                         ['regional-final-2024', 'student-league'])
        self.assertNotContains(response, 'protocols/summer-league.pdf')
        for slug in ['regional-final-2024', 'student-league']:
            with self.subTest(slug=slug):
                self.assertContains(response, f'href="/news/{slug}/?from=results&amp;year=2024"')
                article = self.client.get(f'/news/{slug}/?from=results&year=2024')
                self.assertContains(article, f'href="/results/?year=2024#{slug}"')
                self.assertNotContains(article, '<table')

    def test_results_with_tables_link_to_report(self):
        response = self.client.get('/results/')
        events = [event for event in response.context['tournaments'] if event['has_table']]
        self.assertCountEqual(
            [event['slug'] for event in events],
            [*content.RESULTS, *protocols.REPORTS],
        )
        for event in events:
            with self.subTest(slug=event['slug']):
                article_url = reverse('core:article', args=[event['article_slug']])
                self.assertContains(response, f'href="{article_url}?from=results#results"')
                article = self.client.get(article_url, {'from': 'results'})
                self.assertContains(article, '<table', count=1)
                self.assertContains(article, f'href="/results/#{event["slug"]}"')
                if event['slug'] in content.RESULTS:
                    self.assertContains(article, article.context['standings'][0]['name'])
                else:
                    self.assertContains(article, 'id="playoffs"')
        self.assertNotContains(self.client.get('/news/junior-team/'), '<table')

    def test_article_results(self):
        response = self.client.get('/news/cup-first-stage/?from=results&year=2026')
        self.assertContains(response, 'href="/results/?year=2026#cup-first-stage"')
        self.assertContains(response, 'Алексей Орлов')
        self.assertTemplateUsed(response, 'core/results/singles.html')
        self.assertContains(response, '<td class="total">1095</td>')
        self.assertContains(response, 'Матч за 3-е место')
        self.assertContains(response, '182,5')

    def test_divisions_preserve_stage_and_origin(self):
        for slug, count in [('cup-first-stage', 16), ('doubles-final', 8)]:
            with self.subTest(slug=slug):
                path = f'/news/{slug}/'
                response = self.client.get(path, {'year': '2026', 'division': 'women'})
                self.assertEqual(len(response.context['report']['rows']), count)
                self.assertContains(response, 'Финал · Женщины')
                self.assertContains(response, 'href="/news/?year=2026"')
                for stage in ['qualification', 'playoffs']:
                    self.assertContains(response, f'href="?year=2026&amp;division=men#{stage}"')
                    self.assertContains(response, f'href="?year=2026&amp;division=women#{stage}" aria-current="page"')
                fallback = self.client.get(path, {'division': 'unknown'})
                self.assertEqual(fallback.context['division'], 'men')
                self.assertContains(fallback, 'Финал · Мужчины')

    def test_tournament_photos(self):
        for slug in ['cup-first-stage', 'doubles-final', 'team-fives']:
            with self.subTest(slug=slug):
                response = self.client.get(f'/news/{slug}/')
                self.assertContains(response, 'href="#photos">Фотографии')
                photos = response.context['item']['photos']
                self.assertTrue(photos)
                for path, description in photos:
                    self.assertIsNotNone(finders.find(path))
                    self.assertContains(response, f'href="{static(path)}"')
                    self.assertContains(response, f'alt="{description}"')
        with patch.dict(content.NEWS[0], {'photos': []}):
            self.assertContains(self.client.get('/news/cup-first-stage/'), 'Фотографии турнира ещё не опубликованы.')

    def test_protocol_downloads(self):
        for item in content.NEWS:
            with self.subTest(slug=item['slug']):
                response = self.client.get(reverse('core:article', args=[item['slug']]))
                self.assertContains(response, '>Все новости</a>', count=1)
                self.assertNotContains(response, 'Скачать CSV')
                if item['category'] == 'tournaments':
                    self.assertContains(response, f'{item["protocol_title"]} {item["date"].year} · Протокол турнира')
                    self.assertContains(response, 'Результаты всех этапов · PDF', count=1)
                    self.assertContains(response, f'href="{static(item["protocol"])}" target="_blank" rel="noopener"')
                    self.assertContains(response, f'href="{static(item["protocol"])}" download')
                    self.assertTrue(Path(finders.find(item['protocol'])).read_bytes().startswith(b'%PDF-'))
                else:
                    self.assertNotContains(response, 'Скачать протокол')
        self.assertEqual(self.client.get('/results/cup-first-stage.csv').status_code, 404)

    def test_doubles_report(self):
        response = self.client.get('/news/doubles-final/')
        self.assertTemplateUsed(response, 'core/results/doubles.html')
        self.assertContains(response, 'class="total" rowspan="2">2230</td>')
        self.assertContains(response, '185,8')
        self.assertNotContains(response, '1/4 финала')
        self.assertNotContains(response, 'Матч за 3-е место')
        self.assertContains(response, 'aria-label="Место в квалификации">2</span>')
        self.assertContains(response, 'class="pair-position"', count=17)

    def test_compact_scores(self):
        for slug, entries, games in [
            ('cup-first-stage', 30, 180),
            ('doubles-final', 16, 192),
            ('junior-league', 3, 9),
            ('winter-pairs', 3, 9),
        ]:
            with self.subTest(slug=slug):
                response = self.client.get(f'/news/{slug}/')
                self.assertTemplateUsed(response, 'includes/compact_scores.html')
                self.assertContains(response, static('js/compact-scores.js'))
                self.assertContains(response, static('css/compact-scores.css'))
                self.assertContains(response, '<summary>', count=entries)
                self.assertContains(response, '<dd>', count=games)
        self.assertNotContains(self.client.get('/news/junior-team/'), 'compact-scores')

    def test_compact_pair_has_one_summary_and_two_series(self):
        response = self.client.get('/news/doubles-final/')
        pair = response.content.decode().split('<summary>', 1)[1].split('</details>', 1)[0]
        summary, breakdown = pair.split('</summary>')
        self.assertIn('Виктор Климов', summary)
        self.assertIn('Игорь Минин', summary)
        self.assertIn('<strong>2230</strong>', summary)
        self.assertNotIn('Калуга', summary)
        self.assertIn('<b>1209</b>', breakdown)
        self.assertIn('<b>1021</b>', breakdown)
        self.assertEqual(breakdown.count('<dt>Игра 6</dt>'), 2)

    def test_qualification_compares_team_games_from_last_to_first(self):
        first = [('aleksey-orlov', (200,) * 6), ('aleksey-lugov', (200,) * 6)]
        second = [
            ('aleksandr-belov', (200, 200, 200, 200, 210, 190)),
            ('andrey-leskov', (200, 200, 200, 195, 195, 210)),
        ]
        rows = protocols._qualify([first, second])
        self.assertEqual(rows[0].total, rows[1].total)
        self.assertEqual(rows[0].players[0].slug, 'aleksandr-belov')

    def test_identical_six_games_have_no_fallback_rank(self):
        games = (210, 180, 170, 190, 200, 210)
        with self.assertRaisesRegex(ValueError, 'Полное совпадение'):
            protocols._qualify([[('aleksey-orlov', games)], [('aleksey-lugov', games)]])

    def test_qualification_and_progression(self):
        for build, division, size, count, cutoff, winner in [
            (protocols.singles, 'men', 1, 30, 8, 'Алексей Орлов'),
            (protocols.singles, 'women', 1, 16, 8, 'Анна Белова'),
            (protocols.doubles, 'men', 2, 16, 4, 'Александр Белов'),
            (protocols.doubles, 'women', 2, 8, 4, 'Вера Климова'),
        ]:
            with self.subTest(report=build.__name__, division=division):
                report = build(division)
                rows = report['rows']
                self.assertEqual(len(rows), count)
                self.assertEqual(report['cutoff'], cutoff)
                self.assertEqual(rows, sorted(rows, key=lambda row: row.total, reverse=True))
                for row in rows:
                    self.assertEqual(len(row.players), size)
                    self.assertTrue(all(len(player.games) == 6 for player in row.players))
                seeds = list(range(1, cutoff + 1))
                for title, matches in report['rounds']:
                    self.assertCountEqual(
                        [side['entry'].seed for match in matches for side in match['sides']], seeds, title,
                    )
                    for match in matches:
                        self.assertEqual(match['winner'], max(match['sides'], key=lambda side: side['score'])['entry'])
                    seeds = [match['winner'].seed for match in matches]
                self.assertEqual(len(seeds), 1)
                self.assertEqual(report['final']['winner'].players[0].name, winner)
                if size == 1:
                    self.assertCountEqual(
                        [side['entry'].seed for side in report['bronze']['sides']],
                        [match['loser'].seed for match in report['rounds'][1][1]],
                    )

    @patch.dict(content.RESULTS, {'junior-new-year': [('Участник', *([200] * 12))]})
    def test_long_series_in_article(self):
        article = self.client.get('/news/junior-league/')
        self.assertContains(article, 'aria-label="Игра 12"')
        self.assertContains(article, '<td>2400</td>')


class FivesTests(SimpleTestCase):
    def test_head_to_head_precedes_total_for_two_teams(self):
        tours = [
            [(1, 2, (150, 150), (151, 148))],
            [(1, 3, (100, 100), (200, 200))],
            [(2, 3, (195, 200), (194, 210))],
        ]
        rows = fives.qualify('women', FIVES['women']['rosters'], tours)
        self.assertEqual([row.points for row in rows], [10, 4, 4])
        self.assertEqual([row.total for row in rows[1:]], [500, 694])

    def test_three_tied_teams_use_pins_without_fallback_rank(self):
        tours = [
            [(1, 2, (200, 200), (190, 190))],
            [(2, 3, (220, 220), (190, 190))],
            [(3, 1, (210, 210), (190, 190))],
        ]
        rows = fives.qualify('women', FIVES['women']['rosters'], tours)
        self.assertEqual([row.total for row in rows], [820, 800, 780])
        tours[2] = [(3, 1, (200, 200), (190, 190))]
        with self.assertRaisesRegex(ValueError, 'Полное равенство'):
            fives.qualify('women', FIVES['women']['rosters'], tours)

    def test_tied_head_to_head_and_pins_have_no_fallback_rank(self):
        with self.assertRaisesRegex(ValueError, 'Полное равенство'):
            fives.qualify('women', FIVES['women']['rosters'][:2], [[(1, 2, (190, 210), (210, 190))]])

    def test_round_robin_and_ranking(self):
        report = fives.fives()
        rows = report['rows']
        self.assertEqual([team.points for team in rows], [19, 19, 18, 17, 9, 8])
        self.assertGreater(rows[0].total, rows[1].total)
        self.assertEqual(rows[0].average, Decimal('194.70'))
        self.assertEqual(protocols.player_results(report), {})
        for team in rows:
            self.assertEqual(len(team.players), 5)
            self.assertCountEqual([match['opponent'] for match in team.matches], set(rows) - {team})
            for index, match in enumerate(team.matches):
                other = match['opponent'].matches[index]
                self.assertIs(other['opponent'], team)
                self.assertEqual(match['points'] + other['points'], 6)
                self.assertEqual(match['total'], sum(match['games']))
        self.assertEqual({match['points'] for team in rows for match in team.matches}, set(range(7)))

    def test_four_teams_and_finalists(self):
        data = {
            'rosters': FIVES['men']['rosters'][:4],
            'tours': [[match for match in tour if max(match[:2]) <= 4] for tour in FIVES['men']['tours']],
            'playoffs': FIVES['men']['playoffs'],
        }
        with patch.dict(FIVES, men=data):
            report = fives.fives()
        semis = report['rounds'][0][1]
        self.assertEqual([[side['entry'].seed for side in m['sides']] for m in semis], [[1, 4], [2, 3]])
        self.assertEqual([side['entry'] for side in report['final']['sides']], [m['winner'] for m in semis])
        self.assertFalse(semis[1]['rolloff'])
        self.assertEqual([side['pins'] for side in report['final']['sides']], [47, 46])
        self.assertIs(report['champion'], report['final']['winner'])

    def test_rolloff_uses_five_throws_instead_of_two_game_total(self):
        a, b = fives.fives()['rows'][:2]
        games = ((255, 170), (165, 171))
        match = fives.playoff(a, b, *games, ('9X980', 'Х999Х'))
        self.assertEqual([s['score'] for s in match['sides']], [1, 1])
        self.assertEqual([s['pins'] for s in match['sides']], [36, 47])
        self.assertIs(match['winner'], b)
        for throws in [None, ('Х999', 'X9999'), ('X999?', 'X9999'), ('XXXXX', 'XXXXX')]:
            with self.subTest(throws=throws), self.assertRaises(ValueError):
                fives.playoff(a, b, *games, throws)

    def test_tied_game_awards_one_point_and_preserves_pins(self):
        a, b = fives.fives()['rows'][:2]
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
        data = {**FIVES['men'], 'playoffs': [*FIVES['men']['playoffs'][:2], final]}
        with patch.dict(FIVES, men=data):
            response = self.client.get('/news/team-fives/')
        match = response.context['report']['final']
        self.assertEqual([side['score'] for side in match['sides']], [1, 1])
        self.assertIs(match['winner'], match['sides'][1]['entry'])
        self.assertContains(response, 'Игра 1 · Ролл-офф', count=2)
        self.assertContains(response, 'Игра 2 · Ролл-офф', count=2)
        self.assertContains(response, 'Матч · Ролл-офф', count=4)

    def test_game_rolloff_required_only_for_tied_games(self):
        a, b = fives.fives()['rows'][:2]
        for throws in [None, ('X', 'X'), ('X', '99'), ('9', 'X')]:
            with self.subTest(throws=throws), self.assertRaises(ValueError):
                # Победа второй команды в ролл-оффе первой игры требует решения матча при 1:1.
                fives.playoff(a, b, (200, 190), (200, 180), game_rolloffs=(throws, None))
        with self.assertRaises(ValueError):
            fives.playoff(a, b, (201, 190), (200, 180), game_rolloffs=(('X', '9'), None))

    def test_invalid_rosters_and_fixtures(self):
        rosters, tours = FIVES['women']['rosters'], FIVES['women']['tours']
        for invalid in [rosters[0][:4], rosters[1], FIVES['men']['rosters'][0]]:
            with self.assertRaises(ValueError):
                fives.qualify('women', [invalid, *rosters[1:]], tours)
        for invalid in [tours[:-1], tours + tours, [[(1, 2, (190,), (152, 163))], *tours[1:]]]:
            with self.assertRaises(ValueError):
                fives.qualify('women', rosters, invalid)

    def test_three_teams_no_playoffs_or_extra_games(self):
        response = self.client.get('/news/team-fives/?division=women')
        report = response.context['report']
        self.assertEqual(report['rounds'], [])
        self.assertEqual([row.points for row in report['rows']], [10, 8, 0])
        self.assertEqual(report['champion'].average, Decimal('191.75'))
        self.assertContains(response, 'Пропуск', count=3)
        self.assertNotContains(response, '#playoffs')
        self.assertNotContains(response, 'id="playoffs"')
        self.assertNotContains(response, 'Финал')
        self.assertContains(response, 'href="/athletes/vera-klimova/?year=2026"')

    def test_playoff_page_and_switch_to_three_teams(self):
        response = self.client.get('/news/team-fives/?from=results&year=2026')
        self.assertTemplateUsed(response, 'core/results/fives.html')
        self.assertContains(response, 'href="?from=results&amp;year=2026&amp;division=women#qualification"', count=2)
        self.assertContains(response, 'class="five-match"', count=3)
        self.assertContains(response, 'class="rolloff"', count=4)
        self.assertContains(response, 'class="strike">X</b>')
        self.assertContains(response, 'href="/results/?year=2026#team-fives"')


class StatisticsTests(SimpleTestCase):
    def test_statistics_combine_personal_games_and_sort_by_total(self):
        response = self.client.get(reverse('core:statistics'), {'division': 'women'})
        self.assertEqual(response.context['years'], ['2026', '2024'])
        self.assertContains(response, 'value="2026" selected')
        self.assertContains(response, 'href="/athletes/anna-belova/?year=2026&amp;from=statistics"')
        self.assertNotContains(response, 'Семья Лариных')
        rows = response.context['page_obj'].paginator.object_list
        self.assertEqual(len(rows), len({row['slug'] for row in rows}))
        totals = [row['total'] for row in rows]
        self.assertEqual(totals, sorted(totals, reverse=True))
        anna = next(row for row in rows if row['slug'] == 'anna-belova')
        self.assertEqual((anna['tournament_count'], anna['game_count'], anna['total']), (2, 17, 3255))
        self.assertEqual((anna['best'], anna['worst'], anna['average']), (216, 167, Decimal('191.5')))
        self.assertNotContains(response, 'Алексей Орлов')

    def test_divisions_and_page_numbers(self):
        response = self.client.get('/statistics/')
        self.assertContains(response, 'aria-current="page">Мужчины</a>')
        self.assertContains(response, 'href="?year=2026&amp;division=men&amp;page=2"')
        self.assertContains(response, 'class="position"', count=15)
        self.assertNotContains(response, 'Анна Белова')
        men = response.context['page_obj'].paginator
        self.assertEqual((men.count, men.num_pages), (63, 5))
        second = self.client.get('/statistics/?year=2026&division=women&page=2')
        self.assertContains(second, '16–18 из 18')
        self.assertContains(second, '<td class="position">16</td>')
        self.assertContains(second, 'href="?year=2026&amp;division=men"')
        self.assertContains(second, 'name="division" value="women"')
        self.assertContains(second, 'Алиса Мельникова')
        self.assertNotContains(second, 'Кирилл Зорин')
        women = second.context['page_obj'].paginator
        for division, paginator in [('men', men), ('women', women)]:
            self.assertTrue(all(row['athlete'].division == division for row in paginator.object_list))
        profile = self.client.get('/athletes/alisa-melnikova/?year=2026&from=statistics')
        self.assertContains(profile, 'href="/statistics/?year=2026&amp;division=women&amp;page=2#alisa-melnikova"')

    def test_empty_division_keeps_year_and_tabs(self):
        response = self.client.get('/statistics/?year=2024&division=women')
        self.assertContains(response, 'В зачёте «Женщины» за 2024 год пока нет результатов.')
        self.assertContains(response, 'href="?year=2024&amp;division=men"')
        self.assertNotContains(response, 'class="pagination"')

    def test_archive_and_return_from_profile(self):
        response = self.client.get('/statistics/?year=2024')
        self.assertNotContains(response, 'Анна Белова')
        self.assertContains(response, 'href="/athletes/aleksey-orlov/?year=2024&amp;from=statistics"')
        row = next(row for row in response.context['page_obj'] if row['slug'] == 'aleksey-orlov')
        self.assertEqual((row['total'], row['game_count']), (1405, 7))
        profile = self.client.get('/athletes/aleksey-orlov/?year=2024&from=statistics')
        self.assertContains(profile, 'href="/statistics/?year=2024&amp;division=men&amp;page=1#aleksey-orlov"')
        self.assertContains(profile, 'name="from" value="statistics"')
        self.assertEqual(self.client.get('/statistics/?year=bad').context['filters']['year'], '2026')

    @patch.object(content, 'NEWS', [])
    def test_no_personal_results(self):
        response = self.client.get('/statistics/')
        self.assertContains(response, 'Статистика спортсменов пока не опубликована.')
        self.assertNotContains(response, '<select')


class AthleteTests(SimpleTestCase):
    def test_yearly_totals_include_personal_games_in_both_formats(self):
        response = self.client.get('/athletes/anna-belova/')
        self.assertContains(response, '<h1>Анна Белова</h1>')
        self.assertContains(response, 'Кандидат в мастера спорта (КМС)')
        self.assertContains(response, 'value="2026" selected')
        self.assertNotContains(response, 'Все годы')
        self.assertEqual(response.context['total'], 3255)
        self.assertEqual(response.context['game_count'], 17)
        self.assertEqual(response.context['average'], Decimal('191.5'))
        self.assertEqual(response.context['best'], 216)
        self.assertEqual(response.context['worst'], 167)
        self.assertContains(response, '191,5')
        singles, doubles = response.context['tournaments']
        self.assertEqual((singles['total'], doubles['total']), (1783, 1472))
        self.assertEqual((singles['place'], doubles['place']), (1, 2))
        self.assertContains(response, 'Средний <b>198,1</b>')
        self.assertContains(response, 'Средний <b>184,0</b>')
        self.assertContains(response, 'Место <b>2</b>')
        self.assertEqual(doubles['games'][-2:], [('1/2 финала', 201), ('Финал', 186)])
        self.assertContains(response, 'href="/news/doubles-final/?division=women#results"')
        self.assertContains(response, '<details class="athlete-event">', count=2)
        self.assertContains(response, 'class="personal-best"', count=2)
        for score in [216, 212]:
            self.assertContains(response, f'<dd>{score}<small>Лучшая игра</small>')

    def test_years_are_separate_and_default_to_latest_participation(self):
        url = reverse('core:athlete', args=['aleksey-orlov'])
        response = self.client.get(url)
        self.assertEqual(response.context['years'], ['2026', '2024'])
        self.assertEqual(response.context['total'], 1707)
        self.assertEqual(response.context['best'], 249)
        archive = self.client.get(url, {'year': 2024})
        self.assertContains(archive, 'value="2024" selected')
        self.assertContains(archive, 'href="/results/?year=2024"')
        self.assertContains(archive, 'href="/news/regional-final-2024/"')
        self.assertNotContains(archive, 'Первый этап')
        self.assertEqual(archive.context['total'], 1405)
        self.assertEqual(archive.context['game_count'], 7)
        self.assertEqual(archive.context['best'], 235)
        self.assertContains(archive, 'Место <b>5–8</b>')
        self.assertContains(archive, 'Средний <b>200,7</b>')
        self.assertEqual(self.client.get(url, {'year': 'bad'}).context['total'], 1707)
        self.assertEqual(self.client.get('/athletes/unknown/').status_code, 404)

    def test_bronze_is_counted_once(self):
        response = self.client.get('/athletes/denis-vetrov/')
        self.assertEqual(response.context['total'], 1632)
        self.assertEqual(response.context['game_count'], 9)
        self.assertContains(response, 'За 3-е место', count=1)
        self.assertContains(response, 'Место <b>3</b>')

    def test_places_follow_playoffs_and_preserve_unresolved_ranges(self):
        singles = protocols.singles()
        results = protocols.player_results(singles)
        self.assertEqual(results['andrey-leskov'][0], 4)
        self.assertEqual(results['roman-vlasov'][0], '5–8')
        ninth = singles['rows'][8].players[0]
        self.assertEqual(results[ninth.slug][0], 9)
        doubles = protocols.player_results(protocols.doubles())
        for slug in ('mikhail-sokolov', 'pavel-safonov'):
            self.assertEqual(doubles[slug][0], '3–4')

    def test_links_and_short_standings(self):
        for path, slug in [
            ('cup-first-stage/', 'aleksey-orlov'),
            ('doubles-final/?division=women', 'anna-belova'),
            ('junior-league/', 'alisa-melnikova'),
        ]:
            response = self.client.get('/news/' + path)
            self.assertGreaterEqual(response.content.count(f'/athletes/{slug}/?year=2026'.encode()), 2)
        self.assertNotContains(self.client.get('/news/winter-pairs/'), '/athletes/')
        junior = self.client.get('/athletes/alisa-melnikova/')
        self.assertContains(junior, 'Разряд не указан')
        self.assertEqual(junior.context['total'], 580)
        self.assertEqual(junior.context['game_count'], 3)
        self.assertContains(junior, 'Место <b>1</b>')
        self.assertContains(junior, 'Средний <b>193,3</b>')

    @patch.dict(content.RESULTS, {'junior-new-year': [('alisa-melnikova', 200, 150, 200)]})
    def test_equal_best_games_are_both_highlighted(self):
        response = self.client.get('/athletes/alisa-melnikova/')
        self.assertContains(response, '<dd>200<small>Лучшая игра</small>', count=2)


class BreadcrumbTests(SimpleTestCase):
    def test_breadcrumbs(self):
        for url in ['/news/', '/calendar/', '/documents/', '/results/', '/statistics/', '/about/', '/contacts/']:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertTemplateUsed(response, 'includes/breadcrumbs.html')
                self.assertContains(response, '<a href="/">Главная</a>')
                self.assertNotContains(response, '← На главную')
                self.assertNotContains(response, 'href="/privacy/"')
        article = self.client.get('/news/cup-first-stage/?category=tournaments&page=2')
        self.assertContains(article, '<a href="/news/?category=tournaments&amp;page=2">Все новости</a>')
        self.assertContains(article, 'id="results"')
        for item in content.NEWS:
            with self.subTest(slug=item['slug']):
                response = self.client.get(reverse('core:article', args=[item['slug']]))
                self.assertContains(response, f'<h1>{item["title"]}</h1>')
                crumbs = response.content.decode().split('<nav class="breadcrumbs"', 1)[1].split('</nav>', 1)[0]
                self.assertIn('>Все новости</a>', crumbs)
                self.assertNotIn(item['title'], crumbs)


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
        self.assertContains(response, '<article class="event">', count=3)
        self.assertContains(response, f'class="calendar-link arrow" href="{self.url}"')
        starts = response.content.decode().split('id="calendar">', 1)[1].split('</section>', 1)[0]
        self.assertEqual(starts.count('href='), 1)
        self.assertNotIn('Открыть регламент', starts)

    def test_only_attached_regulations_are_linked(self):
        documents = [doc for doc in content.DOCUMENTS if doc['file'] == 'regional-championship']
        with patch.object(content, 'DOCUMENTS', documents):
            response = self.client.get(self.url)
        self.assertContains(response, 'Первенство области среди юниоров')
        self.assertContains(response, 'title="Открыть регламент (PDF)"', count=1)
        self.assertContains(response, 'href="/static/documents/regional-championship.pdf"')
        self.assertNotContains(response, 'junior-championship.pdf')

    def test_event_pages_removed(self):
        self.assertEqual(self.client.get('/calendar/junior-championship/').status_code, 404)

    def test_fewer_than_three(self):
        for day, count in [(7, 2), (21, 1), (22, 0)]:
            with self.subTest(day=day):
                self.today.return_value = date(2027, 3, day)
                response = self.client.get('/')
                self.assertContains(response, '<article class="event">', count=count)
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

    def test_calendar_links_to_regulations_only_instead_of_event_pages(self):
        response = self.client.get(self.url, {'period': 'all'})
        self.assertContains(response, 'title="Открыть регламент (PDF)"', count=len(content.EVENTS))
        for event in content.EVENTS:
            with self.subTest(slug=event['slug']):
                self.assertNotContains(response, f'href="/calendar/{event["slug"]}/')
                pdf = static(f'documents/{event["slug"]}.pdf')
                self.assertContains(response, f'href="{pdf}"', count=1)

    @patch.object(content, 'DOCUMENTS', [])
    def test_event_without_regulation(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'Первенство области среди юниоров')
        self.assertNotContains(response, 'Открыть регламент')
        self.assertNotContains(response, '.pdf')

    def test_calendar_archive(self):
        response = self.client.get(self.url, {'year': '2026', 'period': 'past'})
        self.assertEqual([month['date'].month for month in response.context['months']], [12, 11, 9])
        self.assertContains(response, 'value="2026" selected')
        self.assertContains(response, 'href="/static/documents/junior-new-year.pdf"')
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
