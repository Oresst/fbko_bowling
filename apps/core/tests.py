from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.test import SimpleTestCase
from django.urls import reverse

from . import content


class HomePageTests(SimpleTestCase):
    def test_home_page(self):
        self.assertEqual(reverse('core:home'), '/')
        response = self.client.get('/')
        self.assertTemplateUsed(response, 'core/home.html')
        self.assertTemplateUsed(response, 'base.html')
        self.assertContains(response, 'Федерация боулинга Калужской области')
        self.assertContains(response, 'Новости федерации')
        self.assertContains(response, 'mailto:info@fbko.example', count=2)
        self.assertContains(response, '24 ноября 2026')
        self.assertEqual(response.context['featured'], content.NEWS[0])
        self.assertEqual(response.context['feed'], content.NEWS[1:5])
        for item in content.NEWS + content.EVENTS + content.DOCUMENTS:
            self.assertContains(response, item['title'])

    def test_static_assets(self):
        response = self.client.get(reverse('core:home'))
        for asset in ['css/site.css', 'js/site.js', 'images/ball.svg', 'images/trophy.svg']:
            with self.subTest(asset=asset):
                self.assertIsNotNone(finders.find(asset))
                self.assertContains(response, static(asset))

    def test_categories(self):
        for category in content.CATEGORIES:
            with self.subTest(category=category):
                response = self.client.get('/', {'category': category})
                self.assertContains(response, 'aria-current="page"', count=1)
                self.assertEqual(response.context['category'], category)
                for item in content.NEWS:
                    if category == 'all' or item['category'] == category:
                        self.assertContains(response, item['title'])
                    else:
                        self.assertNotContains(response, item['title'])
        self.assertEqual(self.client.get('/?category=unknown').context['category'], 'all')

    def test_details(self):
        for route, items in [('article', content.NEWS), ('event', content.EVENTS)]:
            for item in items:
                with self.subTest(slug=item['slug']):
                    url = reverse(f'core:{route}', args=[item['slug']])
                    self.assertContains(self.client.get(url), item['title'])
            missing = reverse(f'core:{route}', args=['missing'])
            self.assertEqual(self.client.get(missing).status_code, 404)

    def test_navigation(self):
        homepage = self.client.get('/')
        for name in ['about', 'archive', 'documents', 'contacts', 'privacy']:
            with self.subTest(name=name):
                url = reverse(f'core:{name}')
                self.assertContains(homepage, f'href="{url}"')
                self.assertEqual(self.client.get(url).status_code, 200)
        documents = self.client.get(reverse('core:documents'))
        for group in content.DOCUMENTS:
            self.assertContains(documents, f'id="{group["slug"]}"')
