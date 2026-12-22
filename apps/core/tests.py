from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.test import SimpleTestCase
from django.urls import reverse


class HomePageTests(SimpleTestCase):
    def test_home_page(self):
        self.assertEqual(reverse('core:home'), '/')
        response = self.client.get('/')
        self.assertTemplateUsed(response, 'core/home.html')
        self.assertTemplateUsed(response, 'base.html')
        self.assertContains(response, 'Федерация боулинга Калужской области')
        self.assertContains(response, 'Новости федерации')

    def test_static_assets(self):
        response = self.client.get(reverse('core:home'))
        for asset in ['css/site.css', 'images/ball.svg', 'images/trophy.svg']:
            with self.subTest(asset=asset):
                self.assertIsNotNone(finders.find(asset))
                self.assertContains(response, static(asset))
