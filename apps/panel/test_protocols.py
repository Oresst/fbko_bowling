from datetime import date
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from apps.core.models import (
    Division, Game, Gender, Grade, Member, Outcome, Protocol, Sportsman, Stage, StageCode, StageResult,
    Tournament, TournamentType, Year,
)


SINGLES_TEMPLATE = Path(__file__).resolve().parents[1] / 'core/migrations/data/FBKO-Singles.xlsx'


def workbook(changes=None, *, playoffs=True, women=True):
    """Заполняем только поля ввода в поставляемом шаблоне. Формулы не пересчитываем."""
    data = {}
    for row, (last, first) in enumerate([
        ('Громов', 'Илья'), ('Котов', 'Антон'), ('Орлов', 'Денис'), ('Смирнов', 'Михаил'),
    ], 6):
        for col, value in zip('BCDEFGHIJ', [last, first, 'КМС', 200, 200, 200, 200, 200, 198 + row]):
            data[f'{col}{row}'] = value
    if playoffs:
        for row, seed, score, rolof in [
            (42, 1, 220, 'X X 9'), (43, 4, 220, 'Х 10 8'), (44, 2, 181, None), (45, 3, 188, None),
            (49, 4, 199, None), (50, 2, 203, None), (54, 1, 190, None), (55, 3, 204, None),
        ]:
            data.update({f'E{row}': seed, f'F{row}': score, f'G{row}': rolof})
    data.update(changes or {})
    female = dict(zip('BCEFGHIJ', ['Соколова', 'Анна', 0, 150, 202, 210, 220, 300])) if women else {}
    sheets = {'xl/worksheets/sheet1.xml': data,
              'xl/worksheets/sheet2.xml': {f'{col}6': v for col, v in female.items()}}
    buf = BytesIO()
    with ZipFile(SINGLES_TEMPLATE) as source, ZipFile(buf, 'w') as out:
        for path in source.namelist():
            xml = source.read(path)
            if path in sheets:
                root = ET.fromstring(xml)
                for cell in root.findall('.//{*}c'):
                    key = cell.attrib['r']
                    if key not in sheets[path] or sheets[path][key] is None:
                        continue
                    value = sheets[path][key]
                    cell.set('t', 'str' if isinstance(value, str) else 'n')
                    ET.SubElement(cell, '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}v').text = str(value)
                xml = ET.tostring(root)
            out.writestr(path, xml)
    return SimpleUploadedFile('Кубок.XLSX', buf.getvalue())


class ProtocolCreateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = get_user_model().objects.create_user('staff', is_staff=True)
        cls.url = reverse('panel:protocol_create')
        cls.data = {'title': 'Кубок области · I этап', 'tournament_type': 'singles'}

    def setUp(self):
        self.client.force_login(self.staff)

    def test_staff_only(self):
        self.client.force_login(get_user_model().objects.create_user('reader'))
        for response in [self.client.get(self.url), self.client.post(self.url, self.data | {'file': workbook()})]:
            self.assertRedirects(response, f'/panel/login/?next={self.url}', fetch_redirect_response=False)

    def test_form(self):
        self.assertContains(self.client.get(reverse('panel:protocols')), self.url)
        page = self.client.get(self.url)
        self.assertContains(page, 'станет именем PDF-файла при скачивании')
        self.assertContains(page, 'enctype="multipart/form-data"')
        self.assertContains(page, 'accept=".xlsx,.xls"')
        self.assertNotContains(page, 'Проверьте данные протокола')
        self.assertContains(page, '<option value="singles" selected>Личные</option>', html=True)
        for kind in (TournamentType.DOUBLES, TournamentType.TRIPLES, TournamentType.FIVES):
            self.assertNotContains(page, f'<option value="{kind}"')

    def test_singles_template(self):
        self.assertNotContains(self.client.get(self.url), 'FBKO-Singles.xlsx')
        with SINGLES_TEMPLATE.open('rb') as template:
            response = self.client.post(self.url, self.data | {'file': template})
        self.assertContains(response, 'Заполните квалификацию')
        self.assertNotContains(response, 'Подтвердить импорт')

    @patch('apps.core.storage._client')
    def test_only_singles_available_for_import(self, storage):
        for kind in (TournamentType.DOUBLES, TournamentType.TRIPLES, TournamentType.FIVES):
            page = self.client.post(self.url, self.data | {'tournament_type': kind, 'file': workbook()},
                                    HTTP_X_REQUESTED_WITH='XMLHttpRequest')
            self.assertContains(page, 'Пока доступны только личные соревнования.')
            self.assertNotIn('token', page.context)
        self.assertFalse(Protocol.objects.exists())
        storage.assert_not_called()

    def test_invalid_input(self):
        for change in [{'title': '  '}, {'tournament_type': 'unknown'}, {'file': ''},
                       {'file': SimpleUploadedFile('Кубок.pdf', b'%PDF-1.7')},
                       {'file': SimpleUploadedFile('Кубок.xls', b'not excel')},
                       {'file': SimpleUploadedFile('Кубок.xlsx', b'PK fake')}]:
            with self.subTest(field=next(iter(change))):
                page = self.client.post(self.url, self.data | {'file': workbook()} | change)
                self.assertIn(next(iter(change)), page.context['form'].errors)
                self.assertNotContains(page, 'Книга Excel открыта')
        self.assertFalse(Protocol.objects.exists())

    def preview(self, *args, **kwargs):
        return self.client.post(self.url, self.data | {'file': workbook(*args, **kwargs)},
                                HTTP_X_REQUESTED_WITH='XMLHttpRequest')

    def confirm(self, token, **decisions):
        return self.client.post(reverse('panel:protocol_confirm'), {'token': token, **decisions}, follow=True)

    def prepare_edit(self):
        detail = self.confirm(self.preview().context['token'])
        protocol = Protocol.objects.get()
        self.edit = reverse('panel:protocol_edit', args=[protocol.pk])
        self.assertContains(detail, self.edit)
        self.assertContains(self.client.get(reverse('panel:protocols')), self.edit)
        page = self.client.get(self.edit)
        self.assertContains(page, 'Редактирование протокола')
        self.assertContains(page, f'value="{protocol.title}"')
        self.assertFalse(page.context['form'].fields['file'].required)
        self.edit_data = self.data | {'version': page.context['version']}
        return protocol

    def test_staff_can_rename_without_reimporting(self):
        protocol = self.prepare_edit()
        original_games = list(Game.objects.order_by('pk').values_list('pk', flat=True))
        data = self.edit_data | {'title': 'Кубок Федерации'}
        response = self.client.post(self.edit, data)
        self.assertRedirects(response, reverse('panel:protocol_detail', args=[protocol.pk]))
        self.assertEqual(Protocol.objects.get().title, data['title'])
        self.assertEqual(list(Game.objects.order_by('pk').values_list('pk', flat=True)), original_games)
        self.assertContains(self.client.post(self.edit, self.edit_data), 'Протокол или турнир изменился')
        self.client.force_login(get_user_model().objects.create_user('reader'))
        for response in (self.client.get(self.edit), self.client.post(self.edit, self.data)):
            self.assertRedirects(response, f'/panel/login/?next={self.edit}', fetch_redirect_response=False)
        self.assertEqual(Protocol.objects.get().title, data['title'])

    def test_type_change_requires_new_supported_workbook(self):
        protocol = Protocol.objects.create(title='Парный', created_by=self.staff, tournament_type=TournamentType.DOUBLES)
        for code in ('men', 'women'):
            Division.objects.create(protocol=protocol, div=code)
        edit = reverse('panel:protocol_edit', args=[protocol.pk])
        self.assertContains(self.client.get(edit), 'value="doubles" selected')
        self.assertContains(self.client.post(edit, self.data), 'При смене типа турнира приложите новый файл Excel')
        unsupported = self.client.post(edit, self.data | {'tournament_type': 'doubles', 'file': workbook()})
        self.assertIn('file', unsupported.context['form'].errors)
        self.assertNotIn('token', unsupported.context)
        review = self.client.post(edit, self.data | {'file': workbook()})
        self.assertContains(review, 'Подтвердить замену')
        self.assertEqual(Protocol.objects.get().tournament_type, TournamentType.DOUBLES)
        self.confirm(review.context['token'])
        self.assertEqual(Protocol.objects.get().tournament_type, TournamentType.SINGLES)
        self.assertEqual(Game.objects.count(), 38)
        self.assertContains(self.client.post(edit, self.data | {'tournament_type': 'triples'}),
                            'При смене типа турнира приложите новый файл Excel')

    def test_published_reimport_keeps_tournament_pdf_and_athletes(self):
        protocol = self.prepare_edit()
        audit = {'created_by': self.staff, 'updated_by': self.staff}
        event = Tournament.create_with_protocol(
            protocol_id=protocol.pk, title='Кубок', year=Year.objects.create(year=2028, **audit),
            starts_on=date(2028, 1, 2), ends_on=date(2028, 1, 2), venue='Калуга',
            pdf_object_key='protocol/2028/test.pdf', pdf_original_name='test.pdf', pdf_size=32, **audit,
        )
        event.publish(self.staff, publish_news=False)
        self.assertContains(self.client.get(reverse('panel:protocols')), self.edit)
        version = self.client.get(self.edit).context['version']
        preview = self.client.post(self.edit, self.data | {
            'version': version, 'title': 'Новые итоги', 'file': workbook({'E6': 120}, playoffs=False),
        }, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertContains(preview, 'Подтвердить замену')
        self.assertContains(preview, 'в статистике спортсменов')
        self.assertContains(preview, 'PDF турнира останется прежним')
        self.assertEqual(Game.objects.count(), 38)
        self.assertEqual(Protocol.objects.get().title, protocol.title)
        token = preview.context['token']
        response = self.confirm(token)
        self.assertContains(response, 'Новые итоги')
        saved = Protocol.objects.get()
        self.assertEqual(saved.pk, protocol.pk)
        self.assertEqual(saved.tournament_id, event.pk)
        self.assertEqual(saved.tournament.pdf_url, event.pdf_url)
        self.assertEqual(saved.tournament.published_at, event.published_at)
        self.assertEqual(Sportsman.objects.count(), 5)
        self.assertEqual(Game.objects.count(), 30)
        self.assertTrue(Game.objects.filter(pins=120).exists())
        self.assertContains(self.confirm(token, protocol_id=protocol.pk), 'Протокол или турнир изменился')
        self.assertEqual(Game.objects.count(), 30)

    def test_failed_replacement_keeps_both_divisions_and_blocks_stale_preview(self):
        protocol = self.prepare_edit()
        old_ids = list(protocol.divisions.values_list('pk', flat=True))
        invalid = self.client.post(self.edit, self.edit_data | {'file': workbook(women=False)})
        self.assertNotIn('token', invalid.context)
        preview = self.client.post(self.edit, self.edit_data | {'file': workbook(playoffs=False)})
        token = preview.context['token']
        with patch.object(StageResult, 'set_final_places', side_effect=[None, IntegrityError]), \
                self.assertLogs('apps.panel.views', level='ERROR'):
            self.assertContains(self.confirm(token, protocol_id=protocol.pk), 'Изменения отменены')
        self.assertEqual(list(protocol.divisions.values_list('pk', flat=True)), old_ids)
        self.client.post(self.edit, self.edit_data | {'title': 'Другое название'})
        self.assertContains(self.confirm(token), 'Протокол или турнир изменился')
        self.assertEqual(Protocol.objects.get().title, 'Другое название')
        self.assertEqual(Game.objects.count(), 38)

    def test_division_tabs_on_preview_and_detail(self):
        preview = self.preview()
        for page in (preview, self.confirm(preview.context['token'])):
            self.assertContains(page, 'role="tablist"', count=1)
            self.assertContains(page, 'role="tab"', count=2)
            for code in ('men', 'women'):
                self.assertContains(page, f'aria-controls="division-{code}"')
                self.assertContains(page, f'id="division-{code}"')

    def test_create_tournament_after_reviewing_imported_results(self):
        preview = self.preview()
        self.assertNotContains(preview, 'Создать турнир')
        detail = self.confirm(preview.context['token'])
        protocol = Protocol.objects.available().get()
        url = reverse('panel:tournament_create', query={'protocol': protocol.pk})
        button = f'<a class="panel-action" href="{url}">Создать турнир</a>'
        self.assertContains(detail, button, count=2, html=True)
        html = detail.content.decode()
        self.assertGreater(html.rindex(button), html.rindex('</table>'))
        self.assertContains(self.client.get(url), f'value="{protocol.pk}" selected')

    def test_delete_free_protocol_requires_confirmation_and_preserves_other_results(self):
        detail = self.confirm(self.preview().context['token'])
        protocol = Protocol.objects.get()
        url = reverse('panel:protocol_delete', args=[protocol.pk])
        listing = reverse('panel:protocols')
        self.assertContains(detail, url)
        self.assertContains(self.client.get(listing), url)
        page = self.client.get(url)
        self.assertContains(page, protocol.title)
        self.assertContains(page, 'Удалить навсегда')
        self.assertContains(self.client.post(url), 'подтвердите удаление заново')
        self.assertEqual(Game.objects.count(), 38)

        self.confirm(self.preview().context['token'])
        other = Protocol.objects.exclude(pk=protocol.pk).get()
        self.assertEqual(Game.objects.count(), 76)
        data = {'confirm': page.context['confirmation']}
        other_url = reverse('panel:protocol_delete', args=[other.pk])
        self.assertContains(self.client.post(other_url, data), 'подтвердите удаление заново')
        self.assertRedirects(self.client.post(url, data), listing)
        self.assertEqual(Protocol.objects.get(), other)
        self.assertEqual(Sportsman.objects.count(), 5)
        self.assertEqual(Game.objects.count(), 38)
        self.assertEqual(Member.objects.count(), 5)
        self.assertFalse(Division.objects.exclude(protocol=other).exists())
        self.assertFalse(Stage.objects.exclude(division__protocol=other).exists())
        self.assertFalse(StageResult.objects.exclude(stage__division__protocol=other).exists())
        self.assertEqual(self.client.post(url, data).status_code, 404)

    def test_delete_protocol_is_staff_only(self):
        self.confirm(self.preview().context['token'])
        url = reverse('panel:protocol_delete', args=[Protocol.objects.get().pk])
        data = {'confirm': self.client.get(url).context['confirmation']}
        self.client.force_login(get_user_model().objects.create_user('reader'))
        for response in (self.client.get(url), self.client.post(url, data)):
            self.assertRedirects(response, f'/panel/login/?next={url}', fetch_redirect_response=False)
        self.assertTrue(Protocol.objects.exists())

    @patch('apps.core.storage._client')
    def test_download_results_pdf_is_staff_only_and_does_not_store_a_copy(self, storage):
        detail = self.confirm(self.preview().context['token'])
        protocol = Protocol.objects.get()
        url = reverse('panel:protocol_pdf', args=[protocol.pk])
        self.assertContains(detail, f'href="{url}"')
        self.assertContains(detail, 'Сгенерировать PDF')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertEqual(response['Content-Disposition'], f"attachment; filename*=utf-8''{quote(protocol.title)}.pdf")
        self.assertIn('no-store', response['Cache-Control'])
        self.assertTrue(response.content.startswith(b'%PDF-'))
        self.assertTrue(response.content.rstrip().endswith(b'%%EOF'))
        self.assertEqual(response.content.count(b'/Type /Page\n'), 2)
        self.assertNotIn(protocol.title.encode('utf-16-be'), response.content)
        self.assertTrue(Protocol.objects.available().filter(pk=protocol.pk).exists())
        storage.assert_not_called()
        self.assertEqual(self.client.post(url).status_code, 405)
        self.client.force_login(get_user_model().objects.create_user('reader'))
        self.assertRedirects(self.client.get(url), f'/panel/login/?next={url}', fetch_redirect_response=False)

    @patch('apps.panel.views.results_pdf', return_value=b'%PDF-')
    def test_pdf_filename_handles_special_characters_and_missing_titles(self, generate):
        self.confirm(self.preview().context['token'])
        protocol = Protocol.objects.get()
        url = reverse('panel:protocol_pdf', args=[protocol.pk])
        for title, filename in [
            ('Cup 2025/26: finals.PDF', 'Cup 2025-26- finals.pdf'),
            ('', f'FBKO-Protocol-{protocol.pk}.pdf'),
        ]:
            with self.subTest(title=title):
                protocol.title = title
                protocol.save(update_fields=['title'])
                response = self.client.get(url)
                self.assertEqual(response['Content-Disposition'], f'attachment; filename="{filename}"')

    def test_no_pdf_for_empty_protocol(self):
        protocol = Protocol.objects.create(created_by=self.staff, tournament_type=TournamentType.SINGLES)
        for code in ('men', 'women'):
            Division.objects.create(protocol=protocol, div=code)
        self.assertNotContains(self.client.get(reverse('panel:protocol_detail', args=[protocol.pk])), 'Сгенерировать PDF')
        self.assertEqual(self.client.get(reverse('panel:protocol_pdf', args=[protocol.pk])).status_code, 404)

    def test_preview_confirm_and_repeated_post(self):
        page = self.preview()
        self.assertContains(page, 'Новые спортсмены (5)')
        self.assertContains(page, 'Смирнов Михаил')
        self.assertContains(page, 'X X 9')
        self.assertNotContains(page, 'Кубок.XLSX')
        self.assertFalse(Protocol.objects.exists())
        self.assertFalse(Sportsman.objects.exists())
        token = page.context['token']
        detail = self.confirm(token)
        self.assertContains(detail, 'X X 9')
        self.assertContains(detail, 'Соколова Анна')
        self.confirm(token)
        protocol = Protocol.objects.available().get()
        self.assertEqual(protocol.title, self.data['title'])
        self.assertEqual(protocol.created_by, self.staff)
        self.assertEqual(Sportsman.objects.count(), 5)
        self.assertEqual(Member.objects.count(), 5)
        self.assertEqual(Game.objects.count(), 38)
        men = Division.objects.get(div='men')
        self.assertEqual(list(StageResult.final_standings(men).values_list('result_no', flat=True)), [2, 4, 3, 1])
        semi = StageResult.objects.get(stage__code=StageCode.SEMIFINAL, result_no=4)
        self.assertEqual((semi.official_total, semi.rolof, semi.outcome, semi.final_place),
                         (220, [10, 10, 9], Outcome.WON, None))
        self.assertEqual(semi.games.get().pins, 220)
        self.assertEqual(StageResult.objects.get(stage__division__div='women').final_place, 1)
        self.assertEqual(Sportsman.objects.get(gender=Gender.FEMALE).grade, Grade.NONE)

    def test_only_qualification_tie_by_fifth_game_and_grade(self):
        existing = Sportsman.objects.create(first_name='ИЛЬЯ', last_name='Громов', gender=Gender.MALE, grade=Grade.MS)
        page = self.preview({'J6': 205, 'I6': 201, 'E6': 199, 'D7': 'I'}, playoffs=False)
        self.assertContains(page, 'Новые спортсмены (4)')
        self.confirm(page.context['token'])
        men = Division.objects.get(div='men')
        self.assertEqual(list(StageResult.final_standings(men).values_list('result_no', flat=True)), [4, 3, 1, 2])
        existing.refresh_from_db()
        self.assertEqual(existing.grade, Grade.MS)
        self.assertEqual(existing.memberships.get().grade, Grade.KMS)
        self.confirm(self.preview().context['token'])
        self.assertEqual(Sportsman.objects.count(), 5)
        self.assertEqual(Sportsman.objects.get(last_name='Котов').grade, Grade.KMS)

    def test_invalid_input_prevents_confirmation(self):
        for changes, error in [
            ({'F6': None}, 'F6'), ({'E7': 301}, 'E7'), ({'H6': 180.5}, 'H6'), ({'D6': 'ЗМС'}, 'D6'),
            ({'C7': ' Илья ', 'B7': 'ГРОМОВ'}, 'повторяется'),
            ({'J6': 205}, 'совпали результаты'), ({'E54': 4}, 'Финал'),
            ({'G42': 'X X 8'}, 'суммы ролл-оффа равны'), ({'G42': 'X'}, 'одинаковым числом'),
            ({'G42': '11 9 X'}, 'G42'), ({'G49': '8'}, 'уберите ролл-офф'),
            ({'E49': None, 'F49': None, 'E50': None, 'F50': None}, 'матч за третье место'),
        ]:
            with self.subTest(changes=changes):
                page = self.preview(changes)
                self.assertContains(page, error)
                self.assertNotContains(page, 'Подтвердить импорт')
        self.assertContains(self.preview(women=False), 'Женщины · Заполните квалификацию')
        self.assertFalse(Protocol.objects.exists())

    def test_reviews_require_decision(self):
        Sportsman.objects.create(first_name='Илья', last_name='Громов', gender=Gender.MALE)
        page = self.preview({'B6': 'Громво'})
        self.assertContains(page, 'Похожие имена')
        token = page.context['token']
        self.assertContains(self.confirm(token), 'Проверьте все похожие имена')
        self.assertContains(self.confirm(token, review_0='typo'), 'Исправьте опечатку')
        self.assertFalse(Protocol.objects.exists())
        self.confirm(token, review_0='new')
        self.assertEqual(Sportsman.objects.count(), 6)

    def test_token_protection_and_stale_preview(self):
        token = self.preview().context['token']
        self.assertContains(self.confirm(token + 'a'), 'устарел')
        self.client.force_login(get_user_model().objects.create_user('other', is_staff=True))
        self.assertContains(self.confirm(token), 'под своей учётной записью')
        self.client.force_login(self.staff)
        Sportsman.objects.create(first_name='Илья', last_name='Громов', gender=Gender.MALE)
        self.assertContains(self.confirm(token), 'Справочник спортсменов изменился')
        self.assertFalse(Protocol.objects.exists())

    def test_rollback_after_first_division(self):
        token = self.preview().context['token']
        with patch.object(StageResult, 'set_final_places', side_effect=[None, IntegrityError]), \
                self.assertLogs('apps.panel.views', level='ERROR'):
            self.assertContains(self.confirm(token), 'Изменения отменены')
        for model in (Protocol, Division, Member, StageResult, Game, Sportsman):
            self.assertFalse(model.objects.exists())

    def test_quarterfinals_and_places_by_qualification(self):
        data = {}
        for row, (last, first) in enumerate([
            ('Буров', 'Николай'), ('Васильев', 'Степан'), ('Лыткин', 'Олег'), ('Никитин', 'Роман'),
        ], 10):
            values = [last, first, 'I', 200, 200, 200, 200, 200, 190 - row]
            data.update({f'{col}{row}': v for col, v in zip('BCDEFGHIJ', values, strict=True)})
        for row, seed in enumerate([1, 8, 2, 7, 3, 6, 4, 5], 31):
            data[f'E{row}'] = seed
            data[f'F{row}'] = 210 if seed <= 4 else 170
        self.assertContains(self.preview(data | {'E42': 8}), '1/2 финала, матч № 1')
        self.confirm(self.preview(data).context['token'])
        places = StageResult.objects.filter(stage__code=StageCode.QUARTERFINAL).order_by('result_no')
        self.assertEqual(list(places.values_list('final_place', flat=True)), [None]*4 + [5, 6, 7, 8])
        self.assertEqual(Game.objects.count(), 70)
