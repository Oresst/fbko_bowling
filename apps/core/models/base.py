"""Общие поля, сезоны и показатели сервера."""

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.db.models.deletion import ProtectedError
from django.utils import timezone


class TournamentType(models.TextChoices):
    SINGLES = 'singles', 'Личные'
    DOUBLES = 'doubles', 'Пары'
    TRIPLES = 'triples', 'Тройки'
    FIVES = 'fives', 'Пятёрки'

    @property
    def team_size(self):
        return {self.SINGLES: 1, self.DOUBLES: 2, self.TRIPLES: 3, self.FIVES: 5}[self]


class Audited(models.Model):
    created_at = models.DateTimeField('Создано', auto_now_add=True)
    updated_at = models.DateTimeField('Изменено', auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, db_column='created_by',
        related_name='+', verbose_name='Автор',
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, db_column='updated_by',
        related_name='+', verbose_name='Последний редактор',
    )

    class Meta:
        abstract = True


class Publishable(Audited):
    is_published = models.BooleanField('Опубликовано', default=False)
    published_at = models.DateTimeField('Дата публикации', null=True, blank=True)

    class Meta:
        abstract = True
        constraints = [
            models.CheckConstraint(
                condition=Q(is_published=True, published_at__isnull=False)
                | Q(is_published=False, published_at__isnull=True),
                name='%(class)s_publication_date',
            ),
        ]

    def _set_published(self, published, user, *, extra_fields=()):
        if self.is_published == published:
            return
        self.is_published = published
        self.published_at = timezone.now() if published else None
        self.updated_by = user
        self.save(update_fields=['is_published', 'published_at', 'updated_by', 'updated_at', *extra_fields])


def prevent_deletion(sender, instance, **kwargs):
    raise ProtectedError('Удаление запрещено. Снимите запись с публикации.', [instance])


class Year(Audited):
    year = models.PositiveSmallIntegerField('Год', unique=True)

    class Meta:
        db_table = 'years'
        ordering = ['-year']
        verbose_name = 'год'
        verbose_name_plural = 'годы'
        constraints = [models.CheckConstraint(condition=Q(year__gt=0), name='year_positive')]

    @classmethod
    def current(cls):
        return cls.objects.first()

    def __str__(self):
        return str(self.year)


class Holiday(models.Model):
    NEW_YEAR = 'new_year'

    name = models.CharField('Название', max_length=100)
    code = models.SlugField('Код оформления', unique=True, help_text='Для новогоднего оформления используйте new_year.')
    is_active = models.BooleanField('Активен', default=False)

    class Meta:
        db_table = 'holidays'
        ordering = ['name']
        verbose_name = 'праздник'
        verbose_name_plural = 'праздники'

    def __str__(self):
        return self.name


class Technical(models.Model):
    id = models.BigIntegerField(primary_key=True, default=1, editable=False)
    ram_total = models.PositiveBigIntegerField('Всего ОЗУ, байт')
    ram_available = models.PositiveBigIntegerField('Доступно ОЗУ, байт')
    disk_total = models.PositiveBigIntegerField('Объём диска, байт')
    disk_free = models.PositiveBigIntegerField('Свободно на диске, байт')
    cpu_usage = models.DecimalField('Загрузка процессора, %', max_digits=5, decimal_places=2)
    cpu_cores = models.PositiveSmallIntegerField('Количество ядер')
    uptime = models.PositiveBigIntegerField('Время работы, с')
    database_size = models.PositiveBigIntegerField('Размер базы данных, байт')
    updated_at = models.DateTimeField('Последнее обновление', auto_now=True)

    class Meta:
        db_table = 'technical'
        verbose_name = 'состояние сервера'
        verbose_name_plural = 'состояние сервера'
        constraints = [
            models.CheckConstraint(condition=Q(id=1), name='technical_singleton'),
            models.CheckConstraint(condition=Q(cpu_usage__range=(0, 100), cpu_cores__gt=0), name='technical_cpu'),
            models.CheckConstraint(
                condition=Q(ram_available__lte=F('ram_total'), disk_free__lte=F('disk_total')),
                name='technical_capacity',
            ),
        ]
