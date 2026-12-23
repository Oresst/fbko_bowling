"""Данные для тестов списков и фильтров в тестовой БД."""

from datetime import datetime

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from .models import Category, CoverTemplate, News


class NewsFixture(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.editor = get_user_model().objects.create_user(username='editor', is_staff=True)
        cls.audit = {'created_by': cls.editor, 'updated_by': cls.editor}
        cls.category = Category.objects.create(name='Объявления', **cls.audit)
        cls.sport = Category.objects.create(name='Спорт', **cls.audit)
        cls.cover = CoverTemplate.objects.create(name='Обложка', object_key='cover.jpg', **cls.audit)
        cls.items = []
        for i in range(18):
            day = timezone.make_aware(datetime(2026 if i < 16 else 2025, 11, 24 - i, 12))
            cls.items.append(News.objects.create(
                title=f'Публикация №{i:02}', category=cls.sport if i % 2 else cls.category,
                content='## Встреча', cover_template=cls.cover, is_published=True, published_at=day, **cls.audit,
            ))
        cls.draft = News.objects.create(
            title='Скрытый материал', category=cls.sport, content='## Расписание занятий',
            summary='Текст черновика', cover_template=cls.cover, **cls.audit,
        )
        News.objects.filter(pk=cls.draft.pk).update(created_at=timezone.make_aware(datetime(2026, 12, 21)))
