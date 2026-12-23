from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings

from .models import Gender, Sportsman
from .sportsman_matching import SportsmanName, preview_sportsmen


class SportsmanMatchingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.player = Sportsman.objects.create(first_name='Максим', last_name='Панасенко', gender=Gender.MALE)

    def test_exact_name_takes_priority_and_repeated_stages_are_collapsed(self):
        Sportsman.objects.create(first_name='Максим', last_name='Панасенков', gender=Gender.MALE)
        exact = SportsmanName(' МАКСИМ ', 'панасенко', Gender.MALE)
        with self.assertNumQueries(1):
            preview = preview_sportsmen([exact, SportsmanName('Максим', 'Панасенко', Gender.MALE)])
        self.assertEqual(preview.existing, {exact: self.player.pk})
        self.assertEqual(preview.new, [])
        self.assertEqual(preview.review, {})

    def test_typo_candidates(self):
        for first, last, edits in [
            ('Максим', 'Пансенко', 1),
            ('Максим', 'Панасеннко', 1),
            ('Максим', 'Паносенко', 1),
            ('Максим', 'Панасенок', 1),
            ('Масим', 'Паносенко', 2),
            ('Масим', 'Паносеннко', 3),
        ]:
            with self.subTest(first=first, last=last):
                name = SportsmanName(first, last, Gender.MALE)
                preview = preview_sportsmen([name])
                self.assertFalse(preview.existing or preview.new)
                candidate, = preview.review[name]
                self.assertEqual((candidate.sportsman_id, candidate.distance), (self.player.pk, edits))

    def test_different_gender_and_distant_name_are_new(self):
        names = [
            SportsmanName('Максим', 'Панасенко', Gender.FEMALE),
            SportsmanName('Дмитрий', 'Панасенко', Gender.MALE),
        ]
        preview = preview_sportsmen(names * 3)
        self.assertEqual(preview.new, names)
        self.assertFalse(preview.review or preview.existing)

    def test_closest_candidates_first_and_no_automatic_merge(self):
        other = Sportsman.objects.create(first_name='Максим', last_name='Панасенков', gender=Gender.MALE)
        name = SportsmanName('Максим', 'Панасенковв', Gender.MALE)
        preview = preview_sportsmen([name])
        self.assertEqual([item.sportsman_id for item in preview.review[name]], [other.pk, self.player.pk])
        with self.assertRaisesMessage(ValidationError, 'Проверьте все похожие имена'):
            preview.confirmed_new({})
        with self.assertRaisesMessage(ValidationError, 'Исправьте опечатку в Excel'):
            preview.confirmed_new({name: 'typo'})
        self.assertEqual(preview.confirmed_new({name: 'new'}), [name])
        self.assertEqual(Sportsman.objects.count(), 2)

    def test_equal_distance_is_sorted_by_name(self):
        other = Sportsman.objects.create(first_name='Максим', last_name='Панасенк', gender=Gender.MALE)
        name = SportsmanName('Максим', 'Панасенкв', Gender.MALE)
        candidates = preview_sportsmen([name]).review[name]
        self.assertEqual([item.distance for item in candidates], [1, 1])
        self.assertEqual([item.sportsman_id for item in candidates], [other.pk, self.player.pk])

    def test_two_spellings_in_same_file(self):
        left = SportsmanName('Артём', 'Крылов', Gender.MALE)
        right = SportsmanName('Артем', 'Крылов', Gender.MALE)
        preview = preview_sportsmen([left, right, left])
        self.assertEqual(preview.review[left][0].name, right)
        self.assertEqual(preview.review[right][0].name, left)
        self.assertIsNone(preview.review[left][0].sportsman_id)
        self.assertEqual(preview.new, [])
        with self.assertRaises(ValidationError):
            preview.confirmed_new({left: 'new'})

    @override_settings(SPORTSMAN_NAME_MAX_EDITS=1)
    def test_threshold_is_shared_by_first_and_last_name(self):
        name = SportsmanName('Масим', 'Паносенко', Gender.MALE)
        self.assertEqual(preview_sportsmen([name]).new, [name])

    def test_ambiguous_exact_name_is_never_chosen_arbitrarily(self):
        Sportsman.objects.create(first_name='Максим', last_name='ПАНАСЕНКО', gender=Gender.MALE)
        with self.assertRaisesMessage(ValidationError, 'несколько записей'):
            preview_sportsmen([SportsmanName('Максим', 'Панасенко', Gender.MALE)])

    def test_invalid_input(self):
        with self.assertNumQueries(0):
            self.assertEqual(preview_sportsmen([]).new, [])
            with self.assertRaises(ValidationError):
                preview_sportsmen([SportsmanName('Максим', ' ', Gender.MALE)])
