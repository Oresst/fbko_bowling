from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from apps.core.models import Document, DocumentType, Year


def pdf():
    return SimpleUploadedFile('Исходное имя.PDF', b'%PDF-1.7', content_type='application/pdf')


class DocumentCreateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user('writer', is_staff=True)
        cls.audit = {'created_by': cls.user, 'updated_by': cls.user}
        cls.year = Year.objects.create(year=2031, **cls.audit)
        cls.url = reverse('panel:document_create')
        cls.index = reverse('panel:documents')
        cls.data = {'title': 'Порядок участия', 'year': cls.year.pk, 'document_type': DocumentType.FEDERATION}

    def setUp(self):
        self.client.force_login(self.user)

    def test_staff_required(self):
        self.client.force_login(get_user_model().objects.create_user('reader'))
        for response in [self.client.get(self.url), self.client.post(self.url, self.data | {'file': pdf()})]:
            self.assertRedirects(response, f'/panel/login/?next={self.url}', fetch_redirect_response=False)
        self.assertFalse(Document.objects.exists())

    def test_year_required_and_latest_preselected(self):
        self.assertContains(self.client.get(self.index), self.url)
        latest = Year.objects.create(year=2032, **self.audit)
        page = self.client.get(self.url)
        self.assertContains(page, f'<option value="{latest.pk}" selected>2032</option>', html=True)
        self.assertContains(page, 'Показывать в разделе «Документы»')
        self.assertIn('checked', str(page.context['form']['show_in_documents']))
        Year.objects.all().delete()
        page = self.client.get(self.url)
        self.assertContains(page, reverse('panel:year_create'))
        self.assertNotContains(page, 'id="id_file"')

    @patch('apps.core.storage._client')
    def test_upload_and_visibility(self, client):
        Year.objects.create(year=2032, **self.audit)
        for kind, tab in [(DocumentType.FEDERATION, 'general'), (DocumentType.REGULATION, 'rules'),
                          (DocumentType.NEWS, None)]:
            with self.subTest(kind=kind):
                title = f'Документ {kind}'
                response = self.client.post(self.url, self.data | {
                    'file': pdf(), 'document_type': kind, 'title': title, 'show_in_documents': 'on',
                })
                self.assertRedirects(response, self.index)
                doc = Document.objects.get(document_type=kind)
                self.assertEqual(doc.title, title)
                self.assertEqual(doc.show_in_documents, bool(tab))
                self.assertEqual(doc.year, self.year)
                self.assertEqual(doc.created_by, self.user)
                self.assertEqual(doc.updated_by, self.user)
                self.assertEqual(doc.original_name, 'Исходное имя.PDF')
                self.assertEqual(doc.size, 8)
                self.assertRegex(doc.object_key, rf'^{kind}/2031/[a-f0-9]{{32}}\.pdf$')
                self.assertContains(self.client.get(self.index, {'year': 2031}), doc.url)
                self.assertContains(self.client.get(reverse('panel:document_library')), title)
                if tab:
                    self.assertContains(self.client.get('/documents/', {'tab': tab}), doc.url)
                else:
                    self.assertNotContains(self.client.get('/documents/'), doc.url)
                if kind == DocumentType.REGULATION:
                    self.assertContains(self.client.get('/panel/calendar/create/'), title)
                else:
                    self.assertNotContains(self.client.get('/panel/calendar/create/'), title)
        self.assertEqual(client().put_object.call_count, 3)
        rows = self.client.get('/panel/years/').context['rows']
        self.assertEqual([row['documents'] for row in rows], [0, 3])

    @patch('apps.core.storage._client')
    def test_toggle_catalog_visibility_without_replacing_pdf(self, client):
        self.assertRedirects(self.client.post(self.url, self.data | {'file': pdf()}), self.index)
        doc = Document.objects.get()
        edit = reverse('panel:document_edit', args=[doc.pk])
        client.reset_mock()
        for visible in [False, True, False]:
            with self.subTest(visible=visible):
                data = self.data | ({'show_in_documents': 'on'} if visible else {})
                self.assertRedirects(self.client.post(edit, data), self.index)
                doc.refresh_from_db()
                self.assertEqual(doc.show_in_documents, visible)
                self.assertEqual(self.client.get(edit).context['form']['show_in_documents'].value(), visible)
                self.assertContains(self.client.get(self.index), doc.url)
                for url in ['/documents/', '/documents/?tab=general']:
                    self.assertContains(self.client.get(url), doc.url, count=int(visible))
        client.assert_not_called()

    @patch('apps.core.storage._client')
    def test_invalid_input_never_reaches_storage(self, client):
        for invalid in [{'title': ' '}, {'year': 0}, {'document_type': 'protocol'}, {'file': ''},
                        {'file': SimpleUploadedFile('bad.pdf', b'bad')},
                        {'file': SimpleUploadedFile('bad.txt', b'%PDF-1.7')}]:
            page = self.client.post(self.url, self.data | {'file': pdf()} | invalid)
            self.assertContains(page, 'Документ не сохранён')
        client.assert_not_called()
        self.assertFalse(Document.objects.exists())

    @patch('apps.core.storage._client')
    def test_storage_and_database_errors(self, client):
        client().put_object.side_effect = OSError
        with self.assertLogs('apps.panel.views'):
            page = self.client.post(self.url, self.data | {'file': pdf()})
        self.assertContains(page, 'Не удалось загрузить PDF')
        client().remove_object.assert_not_called()
        client().put_object.side_effect = None
        with patch.object(Document.objects, 'create', side_effect=IntegrityError), self.assertLogs('apps.panel.views'):
            page = self.client.post(self.url, self.data | {'file': pdf()})
        self.assertContains(page, 'Не удалось сохранить документ')
        client().remove_object.assert_called_once_with(*client().put_object.call_args.args[:2])
        self.assertFalse(Document.objects.exists())
