from datetime import date
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase

from .models import (
    Calendar, Category, CoverTemplate, Division, DivisionCode, Document, DocumentType,
    Game, Gender, Grade, Member, News, NewsDocument, Outcome, Photo, Protocol,
    Sportsman, Stage, StageCode, StageResult, TeamRound, Technical, Tournament,
    TournamentType, Year,
)


class ModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.editor = get_user_model().objects.create_user(username='editor')
        cls.audit = {'created_by': cls.editor, 'updated_by': cls.editor}
        cls.year = Year.objects.create(year=2026, **cls.audit)
        cls.category = Category.objects.create(name='Соревнования', **cls.audit)
        cls.cover = CoverTemplate.objects.create(name='Кубок', object_key='covers/cup.jpg', **cls.audit)
        cls.event = {
            'year': cls.year, 'title': 'Кубок', 'venue': 'Калуга',
            'starts_on': date(2026, 9, 10), 'ends_on': date(2026, 9, 11), **cls.audit,
        }
        cls.tournament_fields = {
            **cls.event, 'pdf_object_key': 'cup.pdf', 'pdf_original_name': 'Кубок.PDF', 'pdf_size': 1024,
        }

    def protocol(self, kind=TournamentType.SINGLES):
        with transaction.atomic():
            protocol = Protocol.objects.create(created_by=self.editor, tournament_type=kind)
            for code in DivisionCode:
                Division.objects.create(protocol=protocol, div=code)
        return protocol

    def news(self, **fields):
        defaults = {'title': 'Кубок', 'category': self.category, 'cover_template': self.cover, 'content': 'Текст'}
        return News.objects.create(**self.audit, **(defaults | fields))

    def photo(self, news, key='1', **fields):
        defaults = dict(
            news=news, original_name='Фото.jpg', object_key=key, cropped_object_key=key+'-crop',
            size=2048, width=800, height=600, crop_x=50, crop_y=0, crop_width=750, crop_height=600,
            is_cover=True,
        )
        return Photo.objects.create(**self.audit, **(defaults | fields))

    def test_year_and_audit(self):
        latest = Year.objects.create(year=2028, **self.audit)
        self.assertEqual(Year.current(), latest)
        with self.assertRaises(ProtectedError):
            self.editor.delete()
        with self.assertRaises(ProtectedError):
            self.news().category.delete()

    def test_document_attachments_and_regulations(self):
        doc = Document.objects.create(
            year=self.year, title='Регламент', document_type=DocumentType.REGULATION,
            original_name='rules.pdf', object_key='docs/rules.pdf', size=2048, **self.audit,
        )
        news = self.news()
        news.documents.add(doc)
        other = self.news()
        other.documents.add(doc)
        self.assertEqual(doc.news.count(), 2)
        with self.assertRaises(IntegrityError), transaction.atomic():
            NewsDocument.objects.create(news=news, document=doc)
        event = Calendar.objects.create(
            **self.event, tournament_type=TournamentType.DOUBLES, regulation=doc,
        )
        doc.document_type = DocumentType.NEWS
        with self.assertRaises(ValidationError):
            doc.full_clean()
        with self.assertRaises(ProtectedError):
            self.year.delete()
        doc.delete()
        event.refresh_from_db()
        self.assertIsNone(event.regulation)
        self.assertFalse(news.documents.exists())
        self.assertTrue(News.objects.filter(pk=other.pk).exists())

    def test_news_content_and_deletion(self):
        for text in [None, '', '  ']:
            with self.assertRaises(IntegrityError), transaction.atomic():
                self.news(content=text)
        self.news()
        with self.assertRaises(ProtectedError), transaction.atomic():
            News.objects.all().delete()
        with self.assertRaises(ProtectedError):
            self.cover.delete()

    def test_pdf_names(self):
        doc = Document(
            year=self.year, title='Положение', document_type=DocumentType.NEWS,
            original_name='rules.xlsx', object_key='rules', size=2048, **self.audit,
        )
        with self.assertRaises(ValidationError):
            doc.full_clean()
        doc.original_name = 'Положение.PDF'
        doc.full_clean()
        protocol = self.protocol()
        with self.assertRaises(ValidationError):
            Tournament.create_with_protocol(
                protocol_id=protocol.pk, **(self.tournament_fields | {'pdf_original_name': 'Результаты.xlsx'}),
            )
        self.assertTrue(Protocol.objects.available().filter(pk=protocol.pk).exists())
        self.assertFalse(Tournament.objects.exists())

    def test_photo_crop_and_single_cover(self):
        news = self.news(cover_template=None)
        with self.assertRaises(ValidationError):
            news.validate_cover()
        photo = self.photo(news)
        news.validate_cover()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.photo(news, '2')
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.photo(news, '3', is_cover=False, crop_width=751)
        self.photo(news, '4', is_cover=False)
        news.cover_template = self.cover
        with self.assertRaises(ValidationError):
            news.validate_cover()
        news.save()
        photo.delete()
        news.validate_cover()

    @skipUnless(connection.vendor == 'postgresql', 'Отложенные ограничения PostgreSQL')
    def test_cover_checked_at_commit(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.news(cover_template=None)
            connection.check_constraints()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.photo(self.news())
            connection.check_constraints()
        news = self.news(cover_template=None)
        self.photo(news)
        connection.check_constraints()
        with self.assertRaises(IntegrityError), transaction.atomic():
            news.photos.all().delete()
            connection.check_constraints()

    def test_protocol_owns_format_and_attaches_once(self):
        for kind, size in zip(TournamentType, (1, 2, 3, 5), strict=True):
            protocol = self.protocol(kind)
            self.assertEqual(protocol.team_size, size)
        self.assertEqual(Protocol.objects.available().count(), 4)
        tournament = Tournament.create_with_protocol(protocol_id=protocol.pk, **self.tournament_fields)
        self.assertEqual(tournament.protocol.tournament_type, TournamentType.FIVES)
        self.assertFalse(Protocol.objects.available().filter(pk=protocol.pk).exists())
        with self.assertRaises(ValidationError):
            Tournament.create_with_protocol(protocol_id=protocol.pk, **self.tournament_fields)
        self.assertEqual(Tournament.objects.count(), 1)
        with self.assertRaises(ProtectedError):
            tournament.delete()

    @skipUnless(connection.vendor == 'postgresql', 'Отложенные ограничения PostgreSQL')
    def test_pdf_only_tournament(self):
        tournament = Tournament.create_with_protocol(**self.tournament_fields)
        connection.check_constraints()
        self.assertFalse(hasattr(tournament, 'protocol'))
        self.assertNotIn('manual_type', {field.name for field in Tournament._meta.fields})
        tournament.publish(self.editor, publish_news=False)
        self.assertTrue(tournament.is_published)

    @skipUnless(connection.vendor == 'postgresql', 'Отложенные ограничения PostgreSQL')
    def test_missing_division_and_deletion_blocked_but_unlink_allowed(self):
        protocol = self.protocol()
        with self.assertRaises(IntegrityError), transaction.atomic():
            protocol.divisions.filter(div=DivisionCode.WOMEN).delete()
            connection.check_constraints()
        tournament = Tournament.create_with_protocol(protocol_id=protocol.pk, **self.tournament_fields)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Protocol.objects.filter(pk=protocol.pk).delete()
            connection.check_constraints()
        tournament.save_with_protocol(None)
        connection.check_constraints()
        self.assertFalse(hasattr(tournament, 'protocol'))
        self.assertEqual(Protocol.objects.available().get(), protocol)

    @skipUnless(connection.vendor == 'postgresql', 'Отложенные ограничения PostgreSQL')
    def test_protocol_replacement_and_rollback(self):
        original = self.protocol()
        tournament = Tournament.create_with_protocol(protocol_id=original.pk, **self.tournament_fields)
        stage = Stage.objects.create(division=original.divisions.first(), code=StageCode.QUALIFICATION)
        result = StageResult.objects.create(stage=stage, result_no=1, official_total=1200)

        with self.assertRaises(IntegrityError), transaction.atomic():
            Protocol.objects.filter(pk=original.pk).delete()
            Protocol.objects.create(
                tournament=tournament, tournament_type=TournamentType.SINGLES, created_by=self.editor,
            )
            connection.check_constraints()  # В новом протоколе нет зачётов.
        self.assertEqual(Protocol.objects.get(tournament=tournament), original)
        self.assertTrue(StageResult.objects.filter(pk=result.pk).exists())

        with transaction.atomic():
            Protocol.objects.filter(pk=original.pk).delete()
            replacement = self.protocol()
            replacement.tournament = tournament
            replacement.save(update_fields=['tournament'])
            connection.check_constraints()
        self.assertEqual(Protocol.objects.get(tournament=tournament), replacement)
        self.assertFalse(StageResult.objects.filter(pk=result.pk).exists())

    def test_publication_rules(self):
        tournament = Tournament.create_with_protocol(protocol_id=self.protocol().pk, **self.tournament_fields)
        news = self.news(tournament=tournament, content=None)
        news.publish(self.editor)
        tournament.refresh_from_db()
        self.assertTrue(tournament.is_published)
        published_at = tournament.published_at
        news.unpublish(self.editor)
        tournament.refresh_from_db()
        self.assertTrue(tournament.is_published)
        self.assertEqual(tournament.published_at, published_at)
        self.assertIsNone(news.published_at)
        tournament.unpublish(self.editor)
        tournament.publish(self.editor, publish_news=False)
        news.refresh_from_db()
        self.assertFalse(news.is_published)
        tournament.publish(self.editor, publish_news=True)
        news.refresh_from_db()
        self.assertTrue(news.is_published)
        tournament.unpublish(self.editor)
        news.refresh_from_db()
        self.assertIsNone(news.published_at)
        self.assertFalse(news.is_published)

    def test_highest_grade_preserves_protocol_history(self):
        player = Sportsman.objects.create(first_name='Анна', last_name='Иванова', gender=Gender.FEMALE, grade=Grade.II)
        member = Member.objects.create(
            division=self.protocol().divisions.get(div=DivisionCode.WOMEN),
            sportsman=player, result_no=1, slot=1, grade=Grade.II,
        )
        player.raise_grade(Grade.KMS)
        self.assertEqual(player.grade, Grade.KMS)
        player.raise_grade(Grade.I)
        self.assertEqual(player.grade, Grade.KMS)
        member.refresh_from_db()
        self.assertEqual(member.grade, Grade.II)

    def test_members_games_and_cascade(self):
        protocol = self.protocol(TournamentType.DOUBLES)
        men, women = protocol.divisions.all()
        player = Sportsman.objects.create(first_name='Артём', last_name='Иванов', gender=Gender.MALE, grade=Grade.KMS)
        for division, slot in [(men, 3), (women, 1)]:
            with self.assertRaises(ValidationError):
                Member(division=division, sportsman=player, result_no=1, slot=slot).full_clean()
        member = Member.objects.create(division=men, sportsman=player, result_no=1, slot=1, grade=Grade.II)
        self.assertEqual(member.sportsman.grade, Grade.KMS)
        with self.assertRaises(ValidationError):
            Member(division=men, sportsman=player, result_no=2, slot=1).full_clean()
        stage = Stage.objects.create(division=men, code=StageCode.QUALIFICATION)
        result = StageResult.objects.create(stage=stage, result_no=1, official_total=1200)
        game = Game(stage_result=result, member=member, game_no=1, pins=300)
        game.full_clean()
        game.save()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Game.objects.filter(pk=game.pk).update(pins=301)
        with self.assertRaises(ProtectedError):
            player.delete()
        protocol.delete()
        self.assertTrue(Sportsman.objects.filter(pk=player.pk).exists())
        self.assertFalse(Game.objects.exists())
        self.assertFalse(Member.objects.exists())

    def test_places_are_stored_on_the_highest_stage_per_entry(self):
        men, women = self.protocol().divisions.all()
        # Номера записей намеренно не следуют порядку этапов.
        for code, entries in [
            (StageCode.FINAL, [2, 1]),
            (StageCode.BRONZE, [3, 4]),
            (StageCode.SEMIFINAL, [2, 3, 1, 4]),
            (StageCode.QUARTERFINAL, [1, 6, 2, 5, 3, 7, 4, 8]),
            (StageCode.QUALIFICATION, list(range(1, 10))),
        ]:
            stage = Stage.objects.create(division=men, code=code)
            for index, number in enumerate(entries):
                match = {} if code == StageCode.QUALIFICATION else {
                    'match_no': index // 2 + 1, 'side': index % 2 + 1,
                    'outcome': Outcome.LOST if index % 2 else Outcome.WON,
                }
                StageResult.objects.create(stage=stage, result_no=number, official_total=200, **match)
        qual = Stage.objects.create(division=women, code=StageCode.QUALIFICATION)
        StageResult.objects.create(stage=qual, result_no=1, official_total=1100)
        StageResult.set_final_places(women, {1: 1})
        StageResult.set_final_places(men, {2: 1, 1: 2, **{n: n for n in range(3, 10)}})
        self.assertEqual(list(StageResult.final_standings(men).values_list('result_no', 'stage__code')), [
            (2, 'final'), (1, 'final'), (3, 'bronze'), (4, 'bronze'),
            (5, 'quarterfinal'), (6, 'quarterfinal'), (7, 'quarterfinal'), (8, 'quarterfinal'),
            (9, 'qualification'),
        ])
        self.assertEqual(StageResult.final_standings(women).get().final_place, 1)

    def test_place_moves_from_qualification_when_playoffs_are_added(self):
        division = self.protocol().divisions.first()
        qual = Stage.objects.create(division=division, code=StageCode.QUALIFICATION)
        first = StageResult.objects.create(stage=qual, result_no=1, official_total=1100)
        StageResult.set_final_places(division, {1: 1})
        final = Stage.objects.create(division=division, code=StageCode.FINAL)
        last = StageResult.objects.create(
            stage=final, result_no=1, official_total=210, match_no=1, side=1, outcome=Outcome.WON,
        )
        first.refresh_from_db()
        self.assertEqual(first.final_place, 1)
        with self.assertRaises(ValidationError):
            first.full_clean()
        StageResult.set_final_places(division, {1: 1})
        first.refresh_from_db()
        self.assertIsNone(first.final_place)
        self.assertEqual(StageResult.final_standings(division).get(), last)

    def test_conflicting_final_stages_are_rejected(self):
        division = self.protocol().divisions.first()
        for code in (StageCode.FINAL, StageCode.BRONZE):
            stage = Stage.objects.create(division=division, code=code)
            StageResult.objects.create(
                stage=stage, result_no=1, official_total=200, match_no=1, side=1, outcome=Outcome.WON,
            )
        with self.assertRaisesMessage(ValidationError, 'и в финале, и в матче за бронзу'):
            StageResult.set_final_places(division, {1: 1})
        self.assertFalse(StageResult.final_standings(division).exists())

    def test_rolloff_and_team_round(self):
        division = self.protocol(TournamentType.FIVES).divisions.first()
        stage = Stage.objects.create(division=division, code=StageCode.FINAL)
        result = StageResult(
            stage=stage, result_no=1, match_no=1, side=1, outcome=Outcome.WON,
            official_total=1830, rolof=[10, 9, 8, 7, 10, 9],
        )
        result.full_clean()
        result.save()
        for value in ([], [11], [True], ['X'], [1.5], [-1], {}):
            result.rolof = value
            with self.assertRaises(ValidationError):
                result.full_clean()
        team_round = TeamRound(stage_result=result, round_no=1, opponent_no=2, pins_1=980, pins_2=850)
        team_round.full_clean()
        team_round.points = 6
        with self.assertRaises(ValidationError):
            team_round.full_clean()
        qual = Stage.objects.create(division=division, code=StageCode.QUALIFICATION)
        total = StageResult.objects.create(stage=qual, result_no=1, official_total=1830)
        bye = TeamRound(stage_result=total, round_no=1, pins_1=980, pins_2=850, is_bye=True, points=0)
        bye.full_clean()
        bye.save()
        with self.assertRaises(IntegrityError), transaction.atomic():
            TeamRound.objects.filter(pk=bye.pk).update(points=1)

    def test_game_rolloffs_stored_separately_from_match(self):
        division = self.protocol(TournamentType.FIVES).divisions.first()
        stage = Stage.objects.create(division=division, code=StageCode.FINAL)
        result = StageResult.objects.create(
            stage=stage, result_no=1, match_no=1, side=1, outcome=Outcome.WON,
            official_total=1840, rolof=[10, 9],
        )
        team_round = TeamRound(
            stage_result=result, round_no=1, opponent_no=2, pins_1=900, pins_2=940,
            rolof_1=[9], rolof_2=[10],
        )
        team_round.full_clean()
        team_round.save()
        team_round.refresh_from_db()
        self.assertEqual((team_round.rolof_1, team_round.rolof_2, team_round.stage_result.rolof), ([9], [10], [10, 9]))
        team_round.rolof_1 = [11]
        with self.assertRaises(ValidationError):
            team_round.full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            TeamRound.objects.filter(pk=team_round.pk).update(points=3)

    def test_technical_is_single_row(self):
        metrics = dict(
            ram_total=100, ram_available=40, disk_total=500, disk_free=80,
            cpu_usage=12, cpu_cores=4, uptime=86400, database_size=33,
        )
        row = Technical.objects.create(**metrics)
        self.assertEqual(row.pk, 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Technical.objects.create(id=2, **metrics)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Technical.objects.update(cpu_usage=101)
