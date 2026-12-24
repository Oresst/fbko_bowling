from datetime import datetime

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.models import Category, CoverTemplate, Document, DocumentType, News, Year


class DocumentLibraryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.url = reverse('panel:document_library')
        cls.editor = get_user_model().objects.create_user('editor', is_staff=True)
        audit = {'created_by': cls.editor, 'updated_by': cls.editor}
        year = Year.objects.create(year=2026, **audit)
        previous = Year.objects.create(year=2025, **audit)
        cls.category = Category.objects.create(name='Турнир', **audit)
        cls.cover = CoverTemplate.objects.create(name='Поле', object_key='cover.svg', **audit)
        cls.docs = Document.objects.bulk_create([
            Document(title=f'График {i:02}', original_name=f'schedule-{i}.pdf', document_type=DocumentType.NEWS,
                     year=year, object_key=f'news/2026/{i}.pdf', size=345, **audit)
            for i in range(16)
        ])
        cls.regulation = Document.objects.create(
            title='Регламент Кубка', document_type=DocumentType.REGULATION, year=previous,
            original_name='Отчёт.pdf', object_key='regulation/2025/file.pdf', size=1000, **audit,
        )
        february = timezone.make_aware(datetime(2026, 2, 28, 12))
        march = timezone.make_aware(datetime(2026, 3, 1, 0, 15))
        Document.objects.update(created_at=february)
        Document.objects.filter(pk__in=[cls.docs[0].pk, cls.regulation.pk]).update(created_at=march)

    def setUp(self):
        self.client.force_login(self.editor)

    def test_only_staff_and_read_only(self):
        self.assertEqual(self.client.post(self.url).status_code, 405)
        self.client.force_login(get_user_model().objects.create_user('visitor'))
        self.assertRedirects(self.client.get(self.url), f'/panel/login/?next={self.url}', fetch_redirect_response=False)

    def test_paginated_by_season_and_local_upload_month(self):
        first = self.client.get(self.url)
        self.assertContains(first, '1–15 из 17')
        self.assertContains(first, 'name="documents"', count=15)
        self.assertContains(first, 'Сезон 2026', count=1)
        self.assertContains(first, 'Март 2026', count=1)
        self.assertContains(first, 'Февраль 2026', count=1)
        self.assertContains(first, 'data-page="2"')
        self.assertNotContains(first, self.regulation.title)
        second = self.client.get(self.url, {'page': 2})
        self.assertContains(second, self.regulation.title)
        self.assertContains(second, self.regulation.url)
        self.assertContains(second, 'Сезон 2025')
        self.assertEqual(set(first.context['page']).intersection(second.context['page']), set())

    def test_combined_filters_and_search(self):
        params = {'q': 'кубка отчет.PDF', 'year': 2025, 'month': 3, 'type': 'regulation'}
        result = self.client.get(self.url, params)
        self.assertContains(result, self.regulation.title)
        self.assertContains(result, 'name="documents"', count=1)
        for change in [{'year': 2026}, {'month': 2}, {'type': 'news'}, {'q': 'не найдено'}]:
            self.assertContains(self.client.get(self.url, params | change), 'Документы не найдены')
        self.assertContains(self.client.get(self.url, {'year': 2026, 'month': 3}), self.docs[0].title)

    def test_only_attached_files_in_editor_and_selection_survives_invalid_form(self):
        url = reverse('panel:news_create')
        form = self.client.get(url)
        self.assertContains(form, 'Выбрать из загруженных')
        self.assertNotContains(form, 'name="documents"')
        self.assertNotContains(form, self.regulation.title)
        data = {
            'category': self.category.pk, 'cover_template': self.cover.pk, 'content': 'Текст',
            'documents': [self.docs[0].pk, self.regulation.pk], 'action': 'draft',
        }
        invalid = self.client.post(url, data)
        self.assertContains(invalid, 'Новость не сохранена')
        self.assertContains(invalid, self.regulation.title)
        self.assertContains(invalid, 'name="documents"', count=2)
        self.assertRedirects(self.client.post(url, data | {'title': 'Событие'}), reverse('panel:news'))
        news = News.objects.get()
        edit = self.client.get(reverse('panel:news_edit', args=[news.pk]))
        self.assertContains(edit, 'name="documents"', count=2)
        self.assertContains(edit, self.docs[0].title)
        self.assertContains(edit, self.regulation.title)
        self.assertNotContains(edit, self.docs[1].title)
