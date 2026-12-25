from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import ExcelTemplate

SINGLES_TEMPLATE = Path(__file__).parent / 'migrations/data/FBKO-Singles.xlsx'


class ExcelTemplateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.admin = users.create_user('admin', is_staff=True, is_superuser=True)
        cls.reader = users.create_user('reader')
        cls.staff = users.create_user('staff', is_staff=True)
        cls.staff.user_permissions.add(*Permission.objects.filter(content_type__model='exceltemplate'))
        cls.book = ExcelTemplate.objects.get(original_name='FBKO-Singles.xlsx')
        cls.tab = reverse('core:documents', query={'tab': 'templates'})

    def test_only_superuser_can_see_or_download_templates(self):
        for user in [None, self.reader, self.staff]:
            with self.subTest(user=user):
                if user:
                    self.client.force_login(user)
                page = self.client.get('/documents/')
                self.assertNotContains(page, self.tab)
                self.assertNotContains(page, self.book.title)
                for url in [self.tab, self.book.url]:
                    self.assertEqual(self.client.get(url).status_code, 403)
                    self.assertEqual(self.client.head(url).status_code, 403)

    def test_panel_has_no_template_management(self):
        self.client.force_login(self.admin)
        for url in ['/panel/documents/', '/panel/protocols/create/', '/panel/documents/library/']:
            page = self.client.get(url)
            self.assertNotContains(page, self.tab)
            self.assertNotContains(page, '/panel/documents/templates/')
            self.assertNotContains(page, self.book.original_name)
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

    def test_templates_are_read_only_even_for_superuser(self):
        self.client.force_login(self.admin)
        page = self.client.get(self.tab)
        self.assertNotContains(page, 'Загрузить шаблон')
        self.assertNotContains(page, 'type="file"')
        self.assertContains(page, 'Скачать')
        for url in (self.tab, self.book.url):
            upload = SimpleUploadedFile('Кубок.xlsx', SINGLES_TEMPLATE.read_bytes())
            response = self.client.post(url, {'title': 'Кубок', 'file': upload})
            self.assertEqual(response.status_code, 405)
            self.assertEqual(response['Allow'], 'GET, HEAD')
        self.assertEqual(ExcelTemplate.objects.get().original_name, self.book.original_name)
