from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from python_calamine import CalamineWorkbook

from .models import ExcelTemplate

TEMPLATE_DIR = Path(__file__).parent / 'migrations/data'
SINGLES_TEMPLATE = TEMPLATE_DIR / '0011/FBKO-Singles.xlsx'
DOUBLES_TEMPLATE = TEMPLATE_DIR / 'FBKO-Doubles.xlsx'


class ExcelTemplateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.admin = users.create_user('admin', is_staff=True, is_superuser=True)
        cls.reader = users.create_user('reader')
        cls.staff = users.create_user('staff', is_staff=True)
        cls.staff.user_permissions.add(*Permission.objects.filter(content_type__model='exceltemplate'))
        cls.book = ExcelTemplate.objects.get(original_name='FBKO-Singles.xlsx')
        cls.doubles = ExcelTemplate.objects.get(original_name=DOUBLES_TEMPLATE.name)
        cls.tab = reverse('core:documents', query={'tab': 'templates'})

    def test_only_superuser_can_see_or_download_templates(self):
        for user in [None, self.reader, self.staff]:
            with self.subTest(user=user):
                if user:
                    self.client.force_login(user)
                page = self.client.get('/documents/')
                self.assertNotContains(page, self.tab)
                self.assertNotContains(page, self.book.title)
                for url in [self.tab, self.book.url, self.doubles.url]:
                    self.assertEqual(self.client.get(url).status_code, 403)
                    self.assertEqual(self.client.head(url).status_code, 403)

    def test_panel_has_no_template_management(self):
        self.client.force_login(self.admin)
        for url in ['/panel/documents/', '/panel/protocols/create/', '/panel/documents/library/']:
            page = self.client.get(url)
            self.assertNotContains(page, self.tab)
            self.assertNotContains(page, '/panel/documents/templates/')
            self.assertNotContains(page, self.book.original_name)
            self.assertNotContains(page, self.doubles.original_name)
        for suffix in ['', 'create/', '1/edit/', '1/delete/']:
            self.assertEqual(self.client.get('/panel/documents/templates/' + suffix).status_code, 404)

    def test_singles_book_is_private_and_downloadable(self):
        self.client.force_login(self.admin)
        self.assertContains(self.client.get('/documents/'), self.tab)
        page = self.client.get(self.tab)
        self.assertContains(page, self.book.title)
        self.assertContains(page, self.book.url)
        self.assertContains(page, self.book.original_name)
        self.assertIn('no-store', page['Cache-Control'])
        response = self.client.get(self.book.url)
        self.assertEqual(response['Content-Disposition'], 'attachment; filename="FBKO-Singles.xlsx"')
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(b''.join(response.streaming_content), SINGLES_TEMPLATE.read_bytes())
        self.admin.is_superuser = False
        self.admin.save()
        self.assertEqual(self.client.get(self.book.url).status_code, 403)

    def test_singles_qualification_has_30_rows_per_division(self):
        with ZipFile(BytesIO(self.book.data)) as archive:
            for index in (1, 2):
                sheet = ElementTree.fromstring(archive.read(f'xl/worksheets/sheet{index}.xml'))
                ranges = {rule.get('sqref') for rule in sheet.findall('.//{*}dataValidation')}
                self.assertIn('D6:D35', ranges)
                self.assertIn('E6:J35', ranges)
                formulas = {cell.get('r'): cell.findtext('{*}f') for cell in sheet.findall('.//{*}c')}
                for row in range(6, 36):
                    self.assertIn('$K$6:$K$35', formulas[f'A{row}'])
                    self.assertIn(f'SUM(E{row}:J{row})', formulas[f'K{row}'])
                    self.assertIn(f'K{row}/6', formulas[f'L{row}'])
                for start in (46, 57, 64, 69):
                    self.assertIn('$A$6:$A$35', formulas[f'B{start}'])

    def test_doubles_download_and_independent_brackets(self):
        self.client.force_login(self.admin)
        page = self.client.get(self.tab)
        self.assertContains(page, self.doubles.title)
        self.assertContains(page, self.doubles.url)
        response = self.client.get(self.doubles.url)
        self.assertEqual(response['Content-Disposition'], 'attachment; filename="FBKO-Doubles.xlsx"')
        data = b''.join(response.streaming_content)
        self.assertEqual(data, DOUBLES_TEMPLATE.read_bytes())
        with CalamineWorkbook.from_filelike(BytesIO(data)) as book, ZipFile(BytesIO(data)) as archive:
            self.assertEqual(book.sheet_names, ['Мужчины', 'Женщины'])
            for index, size in enumerate([8, 4], start=1):
                rows = book.get_sheet_by_index(index - 1).to_python(skip_empty_area=False)
                self.assertEqual(rows[1][4], size)
                self.assertEqual(rows[4][1:10], ['Фамилия', 'Имя', 'Разряд', *(f'Игра {i}' for i in range(1, 7))])
                self.assertEqual([rows[i-1][0] for i in (83, 102, 113, 120)],
                                 ['1/4 финала', '1/2 финала', 'Матч за 3-е место', 'Финал'])
                sheet = ElementTree.fromstring(archive.read(f'xl/worksheets/sheet{index}.xml'))
                selector = sheet.find('.//{*}dataValidation[@sqref="E2"]')
                self.assertEqual(selector.get('type'), 'list')
                self.assertEqual(selector.findtext('{*}formula1'), '"4,8"')
                for row in range(6, 78, 3):
                    for player in [row, row + 1]:
                        self.assertFalse(any(rows[player-1][1:10]))
                for row in [*range(85, 101), *range(104, 112), *range(115, 119), *range(122, 126)]:
                    self.assertEqual(rows[row-1][5], '')
                    self.assertEqual(rows[row-1][7], '')

    def test_templates_are_read_only_even_for_superuser(self):
        self.client.force_login(self.admin)
        page = self.client.get(self.tab)
        self.assertNotContains(page, 'Загрузить шаблон')
        self.assertNotContains(page, 'type="file"')
        self.assertContains(page, 'Скачать')
        for url in (self.tab, self.book.url, self.doubles.url):
            upload = SimpleUploadedFile('Кубок.xlsx', SINGLES_TEMPLATE.read_bytes())
            response = self.client.post(url, {'title': 'Кубок', 'file': upload})
            self.assertEqual(response.status_code, 405)
            self.assertEqual(response['Allow'], 'GET, HEAD')
        self.assertCountEqual(ExcelTemplate.objects.values_list('original_name', flat=True),
                              [self.book.original_name, self.doubles.original_name])
