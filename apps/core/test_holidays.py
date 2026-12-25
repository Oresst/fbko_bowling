from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client, TestCase
from django.urls import reverse

from .models import Holiday


class HolidayTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.holiday = Holiday.objects.get(code=Holiday.NEW_YEAR)
        cls.admin = get_user_model().objects.create_user('admin', is_staff=True, is_superuser=True)
        cls.url = reverse('panel:holidays')

    def test_new_year_switch_only_affects_public_site(self):
        self.assertTrue(self.holiday.is_active)
        home = self.client.get('/')
        self.assertContains(home, 'С Новым годом!', count=1)
        self.assertContains(home, '<img src="/static/images/ball.svg"', count=2)
        self.assertContains(home, 'css/new-year.css', count=1)
        self.assertContains(home, 'class="snowfall"', count=1)
        self.assertNotContains(self.client.get('/panel/login/'), 'css/new-year.css')
        for path in ['/results/', '/news/', '/statistics/', '/calendar/', '/about/', '/contacts/']:
            page = self.client.get(path)
            self.assertContains(page, 'css/new-year.css', count=1)
            self.assertContains(page, 'class="snowfall"', count=1)
            self.assertNotContains(page, 'С Новым годом!')
        Holiday.objects.create(name='День города', code='city_day', is_active=True)
        Holiday.objects.filter(pk=self.holiday.pk).update(is_active=False)
        home = self.client.get('/')
        self.assertNotContains(home, 'С Новым годом!')
        self.assertContains(home, '<img src="/static/images/ball.svg"', count=2)
        self.assertNotContains(home, 'css/new-year.css')
        self.assertNotContains(home, 'class="snowfall"')
        self.assertNotContains(self.client.get('/results/'), 'css/new-year.css')
        self.holiday.delete()
        self.assertNotContains(self.client.get('/'), 'css/new-year.css')

    def test_panel_permissions_and_toggle(self):
        data = {'form-TOTAL_FORMS': 1, 'form-INITIAL_FORMS': 1, 'form-0-id': self.holiday.pk}
        staff = get_user_model().objects.create_user('staff', is_staff=True)
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.client.force_login(staff)
        self.assertNotContains(self.client.get('/panel/news/'), self.url)
        self.assertEqual(self.client.post(self.url, data).status_code, 403)
        staff.user_permissions.add(Permission.objects.get(content_type__app_label='core', codename='change_holiday'))
        self.assertContains(self.client.get('/panel/news/'), self.url)
        holidays = self.client.get(self.url)
        self.assertContains(holidays, 'Новый год')
        self.assertNotContains(holidays, 'class="snowfall"')
        self.assertRedirects(self.client.post(self.url, data), self.url)
        self.assertNotContains(Client().get('/'), 'css/new-year.css')
        self.assertRedirects(self.client.post(self.url, data | {'form-0-is_active': 'on'}), self.url)
        self.assertContains(Client().get('/'), 'С Новым годом!')

    def test_django_admin_checkbox(self):
        self.client.force_login(self.admin)
        url = reverse('admin:core_holiday_changelist')
        self.assertContains(self.client.get(url), 'name="form-0-is_active"')
        self.assertRedirects(self.client.post(url, {
            'form-TOTAL_FORMS': 1, 'form-INITIAL_FORMS': 1, 'form-0-id': self.holiday.pk, '_save': 'Сохранить',
        }), url)
        self.assertNotContains(self.client.get('/'), 'css/new-year.css')
