import json
import re
from datetime import date
from decimal import Decimal
from html import unescape

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from .models import (
    Category, CoverTemplate, Division, DivisionCode, Document, DocumentType, Game, Gender, Grade, Member, News, Outcome, Protocol,
    Photo, Sportsman, Stage, StageCode, StageResult, Tournament, TournamentType, Year,
)
from .protocol_import import confirm_import, preview_import


def division_data(response):
    attribute = re.search(r'data-divisions="([^"]+)"', response.content.decode())
    return json.loads(unescape(attribute[1]))


class TournamentResultsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = get_user_model().objects.create_user('editor', is_staff=True)
        cls.audit = {'created_by': cls.staff, 'updated_by': cls.staff}
        cls.player = Sportsman.objects.create(first_name='Ирина', last_name='Котова', gender=Gender.FEMALE, grade=Grade.KMS)
        cls.profile = reverse('core:athlete', args=[cls.player.pk])

    def protocol(self, kind=TournamentType.SINGLES):
        protocol = Protocol.objects.create(created_by=self.staff, tournament_type=kind, title='Название для панели')
        for code in DivisionCode:
            group = Division.objects.create(protocol=protocol, div=code)
            Stage.objects.create(division=group, code=StageCode.QUALIFICATION)
        return protocol

    def play(self, protocol, scores, *, person=None, number=1, final=None):
        person = person or self.player
        code = DivisionCode.WOMEN if person.gender == Gender.FEMALE else DivisionCode.MEN
        division = protocol.divisions.get(div=code)
        member = Member.objects.create(division=division, sportsman=person, result_no=number, slot=1)
        result = StageResult.objects.create(
            stage=division.stages.get(code=StageCode.QUALIFICATION), result_no=number,
            official_total=sum(scores), final_place=number if final is None else None,
        )
        Game.objects.bulk_create([
            Game(member=member, stage_result=result, game_no=n, pins=score) for n, score in enumerate(scores, 1)
        ])
        if final is not None:
            result = StageResult.objects.create(
                stage=Stage.objects.create(division=division, code=StageCode.FINAL), result_no=number,
                match_no=1, side=1, outcome=Outcome.WON, rolof=[10, 9], official_total=final, final_place=1,
            )
            Game.objects.create(member=member, stage_result=result, game_no=1, pins=final)

    def tournament(self, day, *, protocol=None, published=True):
        protocol = protocol or self.protocol()
        year, _ = Year.objects.get_or_create(year=day.year, defaults=self.audit)
        item = Tournament.create_with_protocol(
            protocol_id=protocol.pk, year=year, title=f'Кубок {day}', starts_on=day, ends_on=day,
            venue='Калуга', pdf_object_key=f'protocol/{year}/{protocol.pk}.pdf',
            pdf_original_name='Итоги.pdf', pdf_size=500, **self.audit,
        )
        if published:
            item.publish(self.staff, publish_news=False)
        return item

    def test_empty_database_and_removed_demo_urls(self):
        self.assertContains(self.client.get('/results/'), 'Результаты соревнований пока не опубликованы.')
        self.assertContains(self.client.get('/statistics/'), 'Статистика спортсменов пока не опубликована.')
        self.assertEqual(self.client.get(self.profile).status_code, 404)
        self.assertEqual(self.client.get('/results/team-fives/').status_code, 404)
        self.assertIsNone(finders.find('protocols/team-fives.pdf'))
        self.assertIsNone(finders.find('protocols/FBKO-Singles.xlsx'))
        self.client.force_login(self.staff)
        for path in ('/panel/results/', '/panel/protocols/'):
            self.assertContains(self.client.get(path), 'Записей не найдено')

    def test_grouping_and_pdf_without_news(self):
        dates = [date(2028, 2, 1), date(2028, 1, 27), date(2028, 1, 2), date(2027, 12, 9)]
        events = [self.tournament(day) for day in dates]
        with self.assertNumQueries(3):  # Турниры с новостями, флаг праздника и год в подвале.
            page = self.client.get('/results/')
        self.assertEqual([row['date'] for row in page.context['tournaments']], dates)
        self.assertContains(page, 'id="month-2028-01"', count=1)
        self.assertContains(page, events[0].pdf_url, count=3)
        self.assertNotContains(page, 'Личные')
        self.assertNotContains(page, 'Название для панели')
        filtered = self.client.get('/results/?year=2027')
        self.assertContains(filtered, events[-1].title)
        self.assertNotContains(filtered, events[0].pdf_url)
        self.client.force_login(self.staff)
        panel = self.client.get('/panel/results/?year=2028&q=PDF')
        self.assertNotContains(panel, 'Личные')
        self.assertContains(panel, 'id="month-2028-01"', count=1)
        self.assertNotContains(panel, 'id="month-2027-12"')

    def test_publication_controls_visibility_in_results_and_statistics(self):
        protocol = self.protocol()
        self.play(protocol, [150, 190, 220, 200, 170, 240])
        self.assertEqual(self.client.get(self.profile).status_code, 404)
        event = self.tournament(date(2028, 5, 3), protocol=protocol, published=False)
        self.assertNotContains(self.client.get('/results/'), event.title)
        self.assertEqual(self.client.get(self.profile).status_code, 404)
        event.publish(self.staff, publish_news=False)
        self.assertContains(self.client.get(self.profile), event.pdf_url)
        event.unpublish(self.staff)
        self.assertNotContains(self.client.get('/results/'), event.pdf_url)
        self.assertContains(self.client.get('/statistics/'), 'Статистика спортсменов пока не опубликована.')
        self.assertEqual(self.client.get(self.profile).status_code, 404)

    def test_news_links_preserve_year_and_division(self):
        protocol = self.protocol()
        self.play(protocol, [200]*6)
        item = self.tournament(date(2025, 9, 8), protocol=protocol)
        article = News.objects.create(
            title='Обзор соревнований', tournament=item,
            category=Category.objects.create(name='Спорт', **self.audit),
            cover_template=CoverTemplate.objects.create(name='Обложка', object_key='ball.jpg', **self.audit),
            **self.audit,
        )
        path = reverse('core:article', args=[article.pk])
        self.assertNotContains(self.client.get('/results/'), path)
        article.publish(self.staff)
        results = self.client.get('/results/?year=2025')
        self.assertContains(results, f'{path}?from=results&amp;year=2025"')
        response = self.client.get(path, {'year': '2025', 'from': 'results', 'division': 'women'})
        self.assertTemplateUsed(response, 'core/results/singles.html')
        self.assertContains(response, 'Игра 6')
        self.assertContains(response, 'Средний')
        self.assertNotContains(response, 'aria-controls="playoffs"')
        self.assertNotContains(response, 'aria-controls="photos"')
        self.assertNotContains(response, 'class="scoreboard"')
        self.assertContains(response, 'href="/results/?year=2025"')
        self.assertContains(response, self.profile + '?year=2025')
        self.assertNotContains(response, item.pdf_url)
        self.assertContains(results, item.pdf_url, count=2)
        self.assertContains(response, '1200')
        self.assertContains(self.client.get(self.profile), path + '?division=women"')
        article.unpublish(self.staff)
        self.assertContains(self.client.get(self.profile), item.pdf_url)

    def test_doubles_news_includes_tournament_pdf_before_attachments(self):
        protocol = self.protocol(TournamentType.DOUBLES)
        self.play(protocol, [180]*6)
        division = protocol.divisions.get(div=DivisionCode.WOMEN)
        partner = Sportsman.objects.create(first_name='Елена', last_name='Орлова', gender=Gender.FEMALE)
        member = Member.objects.create(division=division, sportsman=partner, result_no=1, slot=2)
        result = StageResult.objects.get(stage__division=division)
        result.official_total += 1200
        result.save()
        Game.objects.bulk_create([
            Game(member=member, stage_result=result, game_no=n, pins=200) for n in range(1, 7)
        ])
        event = self.tournament(date(2026, 12, 25), protocol=protocol)
        article = News.objects.create(
            title='Кубок пар', tournament=event,
            category=Category.objects.create(name='Спорт', **self.audit),
            cover_template=CoverTemplate.objects.create(name='Обложка', object_key='cup.jpg', **self.audit),
            **self.audit,
        )
        article.publish(self.staff)
        path = reverse('core:article', args=[article.pk])
        page = self.client.get(path)
        self.assertTemplateUsed(page, 'core/results/doubles.html')
        self.assertContains(page, '<h2>Документы</h2>', count=1)
        self.assertContains(page, 'Итоговый протокол')
        self.assertContains(page, event.pdf_url, count=1)
        self.assertContains(page, 'css/documents.css')

        doc = Document.objects.create(
            title='Положение', document_type=DocumentType.NEWS, year=event.year,
            original_name='rules.pdf', object_key='news/2026/rules.pdf', size=1024, **self.audit,
        )
        article.documents.add(doc)
        page = self.client.get(path, {'division': 'women'})
        self.assertContains(page, '<h2>Документы</h2>', count=1)
        self.assertContains(page, event.pdf_url, count=1)
        self.assertContains(page, doc.url, count=1)
        self.assertLess(page.content.index(event.pdf_url.encode()), page.content.index(doc.url.encode()))

    def test_published_protocol_changes_switch_article_and_statistics(self):
        first, second = self.protocol(), self.protocol()
        self.play(first, [150]*6)
        self.play(second, [200]*6)
        event = self.tournament(date(2027, 3, 5), protocol=first)
        article = News.objects.create(
            title='Обзор кубка', content='Итоги соревнований', tournament=event,
            category=Category.objects.create(name='Спорт', **self.audit),
            cover_template=CoverTemplate.objects.create(name='Обложка', object_key='ball.jpg', **self.audit),
            **self.audit,
        )
        Photo.objects.create(
            news=article, object_key='photo.jpg', cropped_object_key='crop.jpg', original_name='photo.jpg',
            size=300, width=300, height=200, crop_x=50, crop_y=50, crop_width=150, crop_height=100, **self.audit,
        )
        article.publish(self.staff)
        path = reverse('core:article', args=[article.pk])
        edit = reverse('panel:tournament_edit', args=[event.pk])
        self.client.force_login(self.staff)
        data = {'title': event.title, 'venue': event.venue, 'starts_on': event.starts_on.isoformat()}
        self.assertContains(self.client.get(edit), 'Статистика спортсменов')
        self.assertContains(self.client.get(path, {'division': 'women'}), '900')
        for new_id, total in [(second.pk, 1200), ('', None), (first.pk, 900)]:
            previous = Tournament.objects.get().updated_at
            changes = data | {'protocol': new_id, 'version': previous.isoformat()}
            rejected = self.client.post(edit, changes)
            self.assertIn('confirm_protocol', rejected.context['form'].errors)
            self.assertEqual(Tournament.objects.get().updated_at, previous)
            self.assertRedirects(self.client.post(edit, changes | {'confirm_protocol': 'on'}), '/panel/results/')
            saved = Tournament.objects.get()
            self.assertEqual(saved.pdf_url, event.pdf_url)
            self.assertEqual(saved.published_at, event.published_at)
            self.assertTrue(saved.is_published)
            self.assertTrue(News.objects.filter(pk=article.pk, tournament=saved, is_published=True,
                                                published_at=article.published_at).exists())
            page = self.client.get(path, {'division': 'women'})
            self.assertContains(page, article.content)
            self.assertContains(page, 'crop.jpg')
            stats = self.client.get('/statistics/?division=women')
            if total:
                self.assertEqual(saved.protocol.pk, new_id)
                self.assertTemplateUsed(page, 'core/results/singles.html')
                self.assertEqual(page.context['report']['rows'][0]['total'], total)
                self.assertEqual(stats.context['page_obj'][0]['total'], total)
            else:
                self.assertEqual(Protocol.objects.available().count(), 2)
                self.assertTemplateUsed(page, 'core/detail.html')
                self.assertNotContains(page, 'id="results"')
                self.assertContains(page, event.pdf_url)
                self.assertContains(stats, 'Статистика спортсменов пока не опубликована')
                self.assertContains(self.client.get('/?category=tournaments'), article.title)
            self.assertEqual(Game.objects.count(), 12)

    def test_singles_news_uses_saved_bracket_and_division_specific_tabs(self):
        names = [
            'Громов Иван', 'Котов Антон', 'Орлов Денис', 'Смирнов Михаил',
            'Буров Николай', 'Васильев Степан', 'Лыткин Олег', 'Никитин Роман',
        ]
        men = [[n, *name.split(), Grade.KMS, [200]*5 + [210-n]] for n, name in enumerate(names, 1)]
        stages = {
            'quarterfinal': [[n, 215 if n <= 4 else 180, None] for n in [1, 8, 2, 7, 3, 6, 4, 5]],
            'semifinal': [[1, 220, [10, 9]], [4, 220, [10, 8]], [2, 181, None], [3, 188, None]],
            'bronze': [[4, 199, None], [2, 203, None]],
            'final': [[3, 204, None], [1, 190, None]],
        }
        preview = preview_import({
            'men': {'players': men, 'stages': stages},
            'women': {'players': [[1, 'Котова', 'Ирина', Grade.KMS, [180]*6]], 'stages': {}},
        }, 'Протокол для панели', self.staff)
        protocol = confirm_import(preview['token'], self.staff, {})
        event = self.tournament(date(2026, 6, 1), protocol=protocol, published=False)
        article = News.objects.create(
            title='Кубок области', tournament=event, content='## Обзор матчей',
            category=Category.objects.create(name='Спорт', **self.audit),
            cover_template=CoverTemplate.objects.create(name='Обложка', object_key='cup.jpg', **self.audit),
            **self.audit,
        )
        Photo.objects.create(
            news=article, object_key='photo.jpg', cropped_object_key='crop.jpg', original_name='photo.jpg',
            size=300, width=300, height=200, crop_x=0, crop_y=0, crop_width=300, crop_height=200, **self.audit,
        )
        path = reverse('core:article', args=[article.pk])
        self.client.force_login(self.staff)
        draft = self.client.get(path)
        self.assertContains(draft, 'Не опубликована')
        self.assertNotContains(draft, 'class="athlete-link"')
        for group in division_data(draft).values():
            self.assertTrue(all(row['url'] is None for row in group['rows']))
        article.publish(self.staff)
        self.client.logout()
        page = self.client.get(path)
        self.assertContains(page, 'Обзор матчей')
        self.assertContains(page, 'aria-controls="photos"')
        self.assertContains(page, 'aria-controls="playoffs"')
        self.assertContains(page, 'class="bracket"')
        article_html = page.content.decode().split('<main', 1)[1].split('</main>', 1)[0]
        self.assertNotRegex(article_html, r'href="[^"]*#')
        self.assertContains(page, 'href="?stage=playoffs"')
        self.assertContains(page, 'href="?stage=photos"')
        for stage in ('playoffs', 'photos'):
            selected = self.client.get(path, {'stage': stage})
            self.assertEqual(selected.context['active_stage'], stage)
            self.assertContains(selected, f'aria-controls="{stage}" aria-current="page"')
            self.assertContains(selected, '<aside class="scoreboard" aria-label="Результат финала">')
        self.assertEqual(self.client.get(path, {'division': 'women', 'stage': 'playoffs'}).context['active_stage'],
                         'qualification')
        self.assertContains(page, 'class="fixture"', count=7)
        self.assertNotContains(page, 'class="protocol-download"')
        self.assertContains(page, 'Матч за 3-е место')
        self.assertContains(page, 'Ролл-офф · X 9')
        self.assertContains(page, 'division=women"', count=2)
        self.assertNotContains(page, 'Протокол для панели')
        report = page.context['report']
        self.assertEqual(report['final']['winner']['seed'], 3)
        self.assertEqual([match['winner']['seed'] for match in report['rounds'][0][1]], [2, 3, 1, 4])
        women = self.client.get(path, {'division': 'women'})
        self.assertContains(women, 'Котова Ирина')
        self.assertNotContains(women, 'data-names="Громов Иван')
        self.assertContains(women, 'aria-controls="playoffs" hidden')
        data = division_data(women)
        self.assertEqual(data, division_data(page))
        self.assertEqual(data['women']['rows'][0]['games'], [180]*6)
        self.assertFalse(data['women']['rounds'])
        self.assertEqual(data['men']['cutoff'], 8)
        self.assertEqual(data['men']['rounds'][-1]['matches'][0][0]['seed'], 3)
        self.assertEqual(data['men']['rounds'][1]['matches'][1][0]['throws'], 'X 9')
        self.assertTrue(data['men']['bronze'][1]['won'])

    def test_team_news_embeds_both_divisions_and_escapes_names(self):
        protocol = self.protocol(TournamentType.DOUBLES)
        person = Sportsman.objects.create(first_name='Иван', last_name='А "<тест>" & Б', gender=Gender.MALE)
        self.play(protocol, [201]*6, person=person)
        self.play(protocol, [199]*6)
        article = News.objects.create(
            title='Парный турнир', tournament=self.tournament(date(2026, 9, 1), protocol=protocol),
            category=Category.objects.create(name='Спорт', **self.audit),
            cover_template=CoverTemplate.objects.create(name='Обложка', object_key='pairs.jpg', **self.audit),
            **self.audit,
        )
        article.publish(self.staff)
        response = self.client.get(reverse('core:article', args=[article.pk]), {'division': 'women'})
        self.assertNotContains(response, '<тест>')
        data = division_data(response)
        self.assertEqual(data['men'][0]['rows'][0]['names'][0]['name'], str(person))
        self.assertEqual(data['women'][0]['rows'][0]['games'], [199]*6)

    def test_statistics_count_personal_games_without_rolloffs_or_fives(self):
        singles, doubles = self.protocol(), self.protocol(TournamentType.DOUBLES)
        self.play(singles, [100, 220, 200, 140, 150, 160], final=220)
        self.play(doubles, [160]*6)
        self.tournament(date(2027, 2, 1), protocol=singles)
        self.tournament(date(2027, 6, 1), protocol=doubles)
        self.tournament(date(2028, 1, 1), protocol=self.protocol(TournamentType.FIVES))
        archive = self.protocol()
        self.play(archive, [180]*6)
        self.tournament(date(2026, 3, 2), protocol=archive)
        page = self.client.get('/statistics/?division=women')
        self.assertEqual(page.context['years'], ['2027', '2026'])
        self.assertContains(page, 'Ирина Котова')
        self.assertContains(page, 'КМС')
        row = page.context['page_obj'][0]
        self.assertEqual((row['game_count'], row['total'], row['tournament_count']), (13, 2150, 2))
        self.assertEqual((row['best'], row['worst'], row['average']), (220, 100, Decimal('165.4')))
        default = self.client.get('/statistics/')
        self.assertFalse(default.context['page_obj'])
        data = division_data(default)
        self.assertEqual(data, division_data(page))
        self.assertEqual(data['men'], [])
        self.assertEqual(data['women'][0]['total'], 2150)
        profile = self.client.get(self.profile)
        self.assertEqual(profile.context['total'], 2150)
        self.assertEqual(profile.context['tournaments'][1]['place'], 1)
        self.assertEqual(profile.context['tournaments'][1]['games'][-1], ('Финал', 220))
        self.assertEqual(self.client.get(self.profile, {'year': '2026'}).context['total'], 1080)

    def test_athlete_grade_badge(self):
        protocol = self.protocol()
        self.play(protocol, [180] * 6)
        self.tournament(date(2027, 6, 1), protocol=protocol)
        for grade, title in [
            (Grade.I, '1-й разряд'),
            (Grade.II, '2-й разряд'),
            (Grade.III, '3-й разряд'),
            (Grade.JUNIOR_I, '1-й юношеский разряд'),
            (Grade.KMS, 'Кандидат в мастера спорта (КМС)'),
            (Grade.MS, 'Мастер спорта (МС)'),
            (Grade.MSMK, 'Мастер спорта международного класса (МСМК)'),
            (Grade.NONE, 'Разряд не указан'),
        ]:
            with self.subTest(grade=grade):
                Sportsman.objects.filter(pk=self.player.pk).update(grade=grade)
                page = self.client.get(self.profile)
                self.assertContains(page, title)
                self.assertContains(page, 'class="athlete-grade has-grade"', count=int(bool(grade)))

    def test_pagination_and_profile_return(self):
        protocol = self.protocol()
        self.play(protocol, [100]*6)
        for n in range(2, 17):
            person = Sportsman.objects.create(first_name='Участница', last_name=str(n), gender=Gender.FEMALE)
            self.play(protocol, [100+n]*6, person=person, number=n)
        self.tournament(date(2029, 9, 8), protocol=protocol)
        page = self.client.get('/statistics/?year=2029&division=women')
        self.assertEqual(len(page.context['page_obj']), 15)
        self.assertEqual(page.context['page_obj'][0]['total'], 696)
        second = self.client.get('/statistics/?year=2029&division=women&page=2')
        self.assertEqual(len(division_data(page)['women']), 16)
        self.assertEqual(division_data(second), division_data(page))
        self.assertContains(second, self.profile + '?year=2029&amp;from=statistics')
        profile = self.client.get(self.profile, {'from': 'statistics'})
        self.assertContains(profile, 'href="/statistics/?year=2029&amp;division=women&amp;page=2"')
