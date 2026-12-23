from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.core import storage
from apps.core.models import CoverTemplate


COVERS = {
    'trophy': 'Кубок',
    'lanes': 'Дорожки',
    'strike': 'Страйк',
    'calendar': 'Календарь',
    'documents': 'Документы',
    'winter': 'Зимний сезон',
}


class Command(BaseCommand):
    help = 'Загрузить в MinIO шесть готовых обложек с главной страницы.'

    def add_arguments(self, parser):
        parser.add_argument('--username', required=True, help='Логин сотрудника для авторства обложек')

    def handle(self, *args, **options):
        user = get_user_model().objects.filter(username=options['username'], is_staff=True, is_active=True).first()
        if not user:
            raise CommandError('Активный сотрудник с таким логином не найден.')
        created_count = 0
        for slug, name in COVERS.items():
            key = storage.upload_builtin_cover(slug)
            _, created = CoverTemplate.objects.get_or_create(
                object_key=key, defaults={'name': name, 'created_by': user, 'updated_by': user},
            )
            created_count += int(created)
        self.stdout.write(f'Загружено обложек: {len(COVERS)}. Новых записей: {created_count}.')
