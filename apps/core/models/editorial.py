"""Новости, документы, закрытые шаблоны Excel и календарь событий."""

from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import F, Q
from django.db.models.signals import post_delete, post_save, pre_delete
from django.dispatch import receiver
from django.urls import reverse
from django.utils import timezone

from ..storage import delete_after_commit, public_url
from .base import Audited, Publishable, TournamentType, Year, prevent_deletion


class Category(Audited):
    name = models.CharField('Название', max_length=100, unique=True)

    class Meta:
        db_table = 'categories'
        verbose_name = 'рубрика'
        verbose_name_plural = 'рубрики'

    def __str__(self):
        return self.name


class CoverTemplate(Audited):
    name = models.CharField('Название', max_length=100)
    object_key = models.CharField('Ключ MinIO', max_length=1024, unique=True)

    class Meta:
        db_table = 'cover_templates'
        verbose_name = 'готовая обложка'
        verbose_name_plural = 'готовые обложки'

    def __str__(self):
        return self.name

    @property
    def url(self):
        return public_url(settings.MINIO_COVER_BUCKET, self.object_key)


class ExcelTemplate(models.Model):
    """Закрытые книги хранятся отдельно от публичных PDF и их вложений."""

    title = models.CharField('Название', max_length=255)
    original_name = models.CharField('Имя файла', max_length=255)
    size = models.PositiveIntegerField('Размер, байт')
    data = models.BinaryField('Книга Excel')
    updated_at = models.DateTimeField('Изменено', auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name='+',
        db_column='updated_by', verbose_name='Последний редактор',
    )

    class Meta:
        db_table = 'excel_templates'
        ordering = ['-updated_at', '-pk']
        verbose_name = 'шаблон Excel'
        verbose_name_plural = 'шаблоны Excel'

    @property
    def extension(self):
        return Path(self.original_name).suffix[1:].upper()

    @property
    def url(self):
        return reverse('core:excel_template_download', args=[self.pk])

    def __str__(self):
        return self.title


class DocumentType(models.TextChoices):
    FEDERATION = 'federation', 'Документ федерации'
    REGULATION = 'regulation', 'Регламент'
    NEWS = 'news', 'Для новостей'


class Document(Audited):
    title = models.CharField('Название', max_length=255)
    document_type = models.CharField('Тип документа', max_length=30, choices=DocumentType)
    show_in_documents = models.BooleanField('Показывать в разделе «Документы»', default=False)
    year = models.ForeignKey(Year, on_delete=models.PROTECT, related_name='documents', verbose_name='Год')
    object_key = models.CharField('Ключ MinIO', max_length=1024, unique=True)
    original_name = models.CharField('Имя файла', max_length=255)
    size = models.PositiveBigIntegerField('Размер, байт')

    class Meta:
        db_table = 'documents'
        verbose_name = 'документ'
        verbose_name_plural = 'документы'
        constraints = [
            models.CheckConstraint(condition=Q(document_type__in=DocumentType.values), name='document_valid_type'),
            models.CheckConstraint(condition=Q(original_name__iendswith='.pdf', size__gt=0), name='document_pdf'),
        ]

    def clean(self):
        if self.pk and self.document_type != DocumentType.REGULATION and self.events.exists():
            raise ValidationError({'document_type': 'Документ используется как регламент в календаре.'})

    def __str__(self):
        return self.title

    @property
    def url(self):
        return public_url(settings.MINIO_DOCUMENT_BUCKET, self.object_key)


class News(Publishable):
    tournament = models.OneToOneField(
        'Tournament', on_delete=models.PROTECT, related_name='news', null=True, blank=True, verbose_name='Турнир',
    )
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='news', verbose_name='Рубрика')
    cover_template = models.ForeignKey(
        CoverTemplate, on_delete=models.PROTECT, related_name='news', null=True, blank=True,
        verbose_name='Готовая обложка',
    )
    title = models.CharField('Заголовок', max_length=255)
    summary = models.CharField('Краткое описание', max_length=500, blank=True, null=True)
    content = models.TextField('Текст в Markdown', blank=True, null=True)
    is_pinned = models.BooleanField('Закреплена на главной', default=False)
    documents = models.ManyToManyField(
        Document, through='NewsDocument', related_name='news', blank=True, verbose_name='Документы',
    )

    class Meta(Publishable.Meta):
        db_table = 'news'
        verbose_name = 'новость'
        verbose_name_plural = 'новости'
        constraints = [
            *Publishable.Meta.constraints,
            models.CheckConstraint(condition=Q(is_pinned=False) | Q(is_published=True), name='news_pin_published'),
            models.UniqueConstraint(fields=['is_pinned'], condition=Q(is_pinned=True), name='news_single_pin'),
            models.CheckConstraint(
                condition=Q(tournament__isnull=False) | Q(content__isnull=False, content__regex=r'\S'),
                name='news_content_or_tournament',
            ),
        ]

    @property
    def date(self):
        return timezone.localdate(self.published_at or self.created_at)

    @property
    def cover_url(self):
        if self.cover_template_id:
            return self.cover_template.url
        return next(photo.cropped_url for photo in self.photos.all() if photo.is_cover)

    def validate_cover(self):
        """Проверяется после сохранения всех фотографий внутри транзакции новости."""
        has_photo = bool(self.pk and self.photos.filter(is_cover=True).exists())
        if has_photo == bool(self.cover_template_id):
            raise ValidationError('Выберите ровно одну обложку из библиотеки или своих фотографий.')

    @transaction.atomic
    def publish(self, user):
        self.validate_cover()
        if self.tournament_id:
            self.tournament.publish(user, publish_news=False)
        self._set_published(True, user)

    def unpublish(self, user):
        self.is_pinned = False
        self._set_published(False, user, extra_fields=['is_pinned'])

    def set_pinned(self, pinned, user):
        self.is_pinned = pinned
        self.updated_by = user
        self.save(update_fields=['is_pinned', 'updated_by', 'updated_at'])

    def __str__(self):
        return self.title


@receiver(pre_delete, sender=News)
def protect_bulk_news_deletion(sender, instance, origin, **kwargs):
    # Удаляем только отдельную новость, для которой проверили вложения.
    if origin is not instance:
        prevent_deletion(sender, instance)


class Photo(Audited):
    news = models.ForeignKey(News, on_delete=models.CASCADE, related_name='photos', verbose_name='Новость')
    object_key = models.CharField('Ключ оригинала', max_length=1024, unique=True)
    cropped_object_key = models.CharField('Ключ обрезанной версии', max_length=1024, unique=True)
    original_name = models.CharField('Имя файла', max_length=255)
    size = models.PositiveBigIntegerField('Размер, байт')
    width = models.PositiveIntegerField('Ширина')
    height = models.PositiveIntegerField('Высота')
    crop_x = models.PositiveIntegerField('Левая граница')
    crop_y = models.PositiveIntegerField('Верхняя граница')
    crop_width = models.PositiveIntegerField('Ширина области')
    crop_height = models.PositiveIntegerField('Высота области')
    sort_order = models.PositiveIntegerField('Порядок', default=0)
    is_cover = models.BooleanField('Обложка', default=False)

    class Meta:
        db_table = 'photos'
        ordering = ['sort_order', 'pk']
        verbose_name = 'фотография'
        verbose_name_plural = 'фотографии'
        constraints = [
            models.UniqueConstraint(fields=['news'], condition=Q(is_cover=True), name='photo_one_cover'),
            models.CheckConstraint(
                condition=Q(crop_width__gt=0, crop_height__gt=0, width__gte=F('crop_x') + F('crop_width'),
                            height__gte=F('crop_y') + F('crop_height')),
                name='photo_crop_in_bounds',
            ),
            models.CheckConstraint(condition=~Q(object_key=F('cropped_object_key')), name='photo_distinct_keys'),
        ]

    def clean(self):
        if self.is_cover and self.news_id and self.news.cover_template_id:
            raise ValidationError({'is_cover': 'У новости уже выбрана готовая обложка.'})

    def __str__(self):
        return self.original_name

    @property
    def url(self):
        return public_url(settings.MINIO_PHOTO_BUCKET, self.object_key)

    @property
    def cropped_url(self):
        return public_url(settings.MINIO_PHOTO_BUCKET, self.cropped_object_key)


@receiver(post_delete, sender=Photo)
def remove_photo_files(sender, instance, **kwargs):
    delete_after_commit(settings.MINIO_PHOTO_BUCKET, instance.object_key, instance.cropped_object_key)


@receiver(post_delete, sender=Document)
def remove_document_file(sender, instance, **kwargs):
    delete_after_commit(settings.MINIO_DOCUMENT_BUCKET, instance.object_key)


@receiver(post_delete, sender=CoverTemplate)
def remove_cover_file(sender, instance, **kwargs):
    delete_after_commit(settings.MINIO_COVER_BUCKET, instance.object_key)


class NewsDocument(models.Model):
    news = models.ForeignKey(News, on_delete=models.CASCADE, verbose_name='Новость')
    document = models.ForeignKey(Document, on_delete=models.CASCADE, verbose_name='Документ')

    class Meta:
        db_table = 'news_documents'
        verbose_name = 'вложение новости'
        verbose_name_plural = 'вложения новостей'
        constraints = [models.UniqueConstraint(fields=['news', 'document'], name='news_document_unique')]


class CalendarKind(models.TextChoices):
    NATIONAL = 'national', 'ЧР и КР'
    ALL_RUSSIAN = 'all_russian', 'ВС'
    FBKO = 'fbko', 'Турнир ФБКО'


class Calendar(Audited):
    year = models.ForeignKey(Year, on_delete=models.PROTECT, related_name='events', verbose_name='Год')
    title = models.CharField('Соревнование', max_length=255)
    kind = models.CharField('Тип турнира', max_length=16, choices=CalendarKind, default='')
    tournament_type = models.CharField('Формат', max_length=50, choices=TournamentType, blank=True)
    starts_on = models.DateField('Дата начала')
    ends_on = models.DateField('Дата окончания')
    venue = models.CharField('Место проведения', max_length=255)
    regulation = models.ForeignKey(
        Document, on_delete=models.SET_NULL, null=True, blank=True, related_name='events',
        limit_choices_to={'document_type': DocumentType.REGULATION}, verbose_name='Регламент',
    )

    class Meta:
        db_table = 'calendar'
        verbose_name = 'событие календаря'
        verbose_name_plural = 'календарь'
        constraints = [
            models.CheckConstraint(condition=Q(ends_on__gte=F('starts_on')), name='calendar_dates'),
            models.CheckConstraint(condition=Q(kind__in=['', *CalendarKind.values]), name='calendar_valid_kind'),
            models.CheckConstraint(
                condition=Q(tournament_type__in=TournamentType.values)
                | Q(kind__in=[CalendarKind.NATIONAL, CalendarKind.ALL_RUSSIAN], tournament_type=''),
                name='calendar_valid_type',
            ),
        ]

    @property
    def format_label(self):
        # У записей до введения типов сохраняем прежний вывод до выбора типа.
        if self.kind and self.kind != CalendarKind.FBKO:
            return ''
        return self.get_tournament_type_display()

    def __str__(self):
        return self.title


@receiver(post_save, sender=Calendar)
def show_fbko_regulation(sender, instance, created, raw, **kwargs):
    if raw or not created or instance.kind != CalendarKind.FBKO or not instance.regulation_id:
        return
    regulation = instance.regulation
    if not regulation.show_in_documents:
        regulation.show_in_documents = True
        regulation.updated_by_id = instance.updated_by_id
        regulation.save(update_fields=['show_in_documents', 'updated_by', 'updated_at'])
