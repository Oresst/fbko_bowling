from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import Client
from django.urls import reverse

from apps.core.models import News
from apps.core.testing import NewsFixture


class NewsPinTests(NewsFixture):
    def setUp(self):
        self.staff = get_user_model().objects.create_user('publisher', is_staff=True)
        self.client.force_login(self.staff)
        self.list_url = reverse('panel:news')

    def url(self, item):
        return reverse('panel:news_pin', args=[item.pk])

    def pin(self, item, **fields):
        return self.client.post(self.url(item), {'action': 'pin', **fields})

    def test_pin_old_news_preserves_feed_archive_filters_and_date(self):
        item = self.items[-1]
        query = '?year=2025&status=published'
        self.assertRedirects(self.client.post(self.url(item) + query, {'action': 'pin'}), self.list_url + query)
        self.assertContains(self.client.get(self.list_url + query), 'aria-pressed="true"', count=1)
        visitor = Client()
        for path in ('/', '/?category=news'):
            page = visitor.get(path)
            self.assertEqual(page.context['featured'], item)
            self.assertEqual(page.context['feed'], self.items[:4])
        self.assertIsNone(visitor.get('/?category=tournaments').context['featured'])
        self.assertEqual(visitor.get('/news/').context['page_obj'][0], self.items[0])
        saved = News.objects.get(is_pinned=True)
        self.assertEqual(saved.published_at, item.published_at)
        self.assertEqual(saved.updated_by, self.staff)
        self.assertEqual(saved.created_by, self.editor)
        self.assertRedirects(self.client.post(self.url(item), {'action': 'unpin'}), self.list_url)
        self.assertEqual(visitor.get('/').context['featured'], self.items[0])

    def test_replace_requires_confirmation_for_current_pair(self):
        old, new, other = self.items[:3]
        self.assertRedirects(self.pin(old), self.list_url)
        page = self.pin(new)
        self.assertContains(page, old.title)
        self.assertContains(page, new.title)
        self.assertContains(page, 'Заменить главную новость')
        self.assertContains(page, 'Отмена')
        self.assertEqual(News.objects.get(is_pinned=True), old)
        token = page.context['confirmation']
        self.assertContains(self.pin(other, confirm=token), 'Данные изменились')
        self.assertEqual(News.objects.get(is_pinned=True), old)
        stale = self.pin(other).context['confirmation']
        self.assertRedirects(self.pin(new, confirm=token), self.list_url)
        self.assertContains(self.pin(other, confirm=stale), 'Данные изменились')
        self.assertEqual(News.objects.get(is_pinned=True), new)
        old.refresh_from_db()
        self.assertTrue(old.is_published)
        self.assertEqual(old.updated_by, self.staff)

    def test_draft_and_unpublished_news_cannot_remain_pinned(self):
        item = self.items[2]
        self.assertNotContains(self.client.get(self.list_url), self.url(self.draft))
        self.assertRedirects(self.pin(self.draft), self.list_url)
        self.assertFalse(News.objects.filter(is_pinned=True).exists())
        self.pin(item)
        token = self.pin(self.items[1]).context['confirmation']
        url = reverse('panel:news_publication', args=[item.pk])
        self.client.post(url, {'action': 'unpublish'})
        self.pin(self.items[1], confirm=token)
        self.client.post(url, {'action': 'publish'})
        self.assertFalse(News.objects.filter(is_pinned=True).exists())

    def test_database_rejects_two_pins_or_a_pinned_draft(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            News.objects.filter(pk=self.draft.pk).update(is_pinned=True)
        with self.assertRaises(IntegrityError), transaction.atomic():
            News.objects.filter(is_published=True).update(is_pinned=True)

    def test_staff_post_only(self):
        item = self.items[0]
        self.assertEqual(self.client.get(self.url(item)).status_code, 405)
        self.assertEqual(self.client.post(self.url(item), {'action': 'bad'}).status_code, 400)
        self.client.force_login(get_user_model().objects.create_user('reader'))
        self.assertRedirects(self.pin(item), '/panel/login/?next=' + self.url(item), fetch_redirect_response=False)
        self.assertFalse(News.objects.filter(is_pinned=True).exists())
