"""Турниры, протоколы и участники обоих зачётов."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import F, Q
from django.db.models.functions import Lower
from django.db.models.signals import pre_delete
from django.utils import timezone

from ..storage import public_url
from .base import Publishable, TournamentType, Year, prevent_deletion


class Tournament(Publishable):
    year = models.ForeignKey(Year, on_delete=models.PROTECT, related_name='tournaments', verbose_name='Год')
    title = models.CharField('Название турнира', max_length=255)
    starts_on = models.DateField('Дата начала')
    ends_on = models.DateField('Дата окончания')
    venue = models.CharField('Место проведения', max_length=255)
    pdf_object_key = models.CharField('Ключ PDF в MinIO', max_length=1024, unique=True)
    pdf_original_name = models.CharField('Имя PDF', max_length=255)
    pdf_size = models.PositiveBigIntegerField('Размер PDF, байт')

    class Meta(Publishable.Meta):
        db_table = 'tournaments'
        verbose_name = 'турнир'
        verbose_name_plural = 'турниры'
        constraints = [
            *Publishable.Meta.constraints,
            models.CheckConstraint(condition=Q(ends_on__gte=F('starts_on')), name='tournament_dates'),
            models.CheckConstraint(
                condition=Q(pdf_original_name__iendswith='.pdf', pdf_size__gt=0) & ~Q(pdf_object_key=''),
                name='tournament_pdf',
            ),
        ]

    @property
    def pdf_url(self):
        return public_url(settings.MINIO_DOCUMENT_BUCKET, self.pdf_object_key)

    @classmethod
    def create_with_protocol(cls, *, protocol_id=None, **fields):
        tournament = cls(**fields)
        tournament.save_with_protocol(protocol_id)
        return tournament

    @transaction.atomic
    def save_with_protocol(self, protocol_id):
        current = None
        if self.pk:
            saved = Tournament.objects.select_for_update().get(pk=self.pk)
            if saved.updated_at != self.updated_at:
                raise ValidationError('Турнир изменился. Обновите страницу и проверьте данные.')
            current = Protocol.objects.select_for_update().filter(tournament=self).first()

        changed = protocol_id != (current.pk if current else None)
        if changed and protocol_id is not None:
            try:
                protocol = Protocol.objects.available().select_for_update().get(pk=protocol_id)
            except Protocol.DoesNotExist as exc:
                raise ValidationError('Протокол отсутствует или уже занят.') from exc
            protocol.validate_divisions()
        self.full_clean()
        self.save()
        if not changed:
            return
        if current:
            current.tournament = None
            current.save(update_fields=['tournament'])
            self.protocol = None
        if protocol_id is not None:
            protocol.tournament = self
            protocol.save(update_fields=['tournament'])

    @transaction.atomic
    def publish(self, user, *, publish_news):
        self.refresh_from_db(from_queryset=Tournament.objects.select_for_update())
        if publish_news and hasattr(self, 'news'):
            self.news.validate_cover()
            self.news._set_published(True, user)
        self._set_published(True, user)

    @transaction.atomic
    def unpublish(self, user):
        self.refresh_from_db(from_queryset=Tournament.objects.select_for_update())
        if hasattr(self, 'news'):
            self.news.unpublish(user)
        self._set_published(False, user)

    def __str__(self):
        return self.title


pre_delete.connect(prevent_deletion, sender=Tournament)


class ProtocolQuerySet(models.QuerySet):
    def available(self):
        return self.filter(tournament__isnull=True)


class Protocol(models.Model):
    title = models.CharField('Название в панели управления', max_length=255)
    import_id = models.UUIDField('Идентификатор подтверждения', null=True, unique=True, editable=False)

    tournament = models.OneToOneField(
        Tournament, on_delete=models.PROTECT, null=True, blank=True,
        related_name='protocol', verbose_name='Турнир',
    )
    tournament_type = models.CharField('Формат', max_length=50, choices=TournamentType)
    created_at = models.DateTimeField('Время подтверждения импорта', auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, db_column='created_by',
        related_name='+', verbose_name='Автор импорта',
    )

    objects = ProtocolQuerySet.as_manager()

    class Meta:
        db_table = 'protocols'
        verbose_name = 'протокол'
        verbose_name_plural = 'протоколы'
        constraints = [
            models.CheckConstraint(condition=Q(tournament_type__in=TournamentType.values), name='protocol_valid_type'),
        ]

    @property
    def team_size(self):
        return TournamentType(self.tournament_type).team_size

    def validate_divisions(self):
        if set(self.divisions.values_list('div', flat=True)) != set(DivisionCode.values):
            raise ValidationError('Протокол должен содержать мужской и женский зачёты.')

    def __str__(self):
        return self.title or f'№ {self.pk} · {self.get_tournament_type_display()}'


class DivisionCode(models.TextChoices):
    MEN = 'men', 'Мужчины'
    WOMEN = 'women', 'Женщины'


class Division(models.Model):
    protocol = models.ForeignKey(Protocol, on_delete=models.CASCADE, related_name='divisions', verbose_name='Протокол')
    div = models.CharField('Зачёт', max_length=20, choices=DivisionCode)

    class Meta:
        db_table = 'divisions'
        ordering = ['div']
        verbose_name = 'зачёт'
        verbose_name_plural = 'зачёты'
        constraints = [
            models.UniqueConstraint(fields=['protocol', 'div'], name='division_per_protocol'),
            models.CheckConstraint(condition=Q(div__in=DivisionCode.values), name='division_valid_code'),
        ]

    def __str__(self):
        return self.get_div_display()


class Gender(models.TextChoices):
    MALE = 'male', 'Мужской'
    FEMALE = 'female', 'Женский'


class Grade(models.IntegerChoices):
    NONE = 0, 'Без разряда'
    JUNIOR_III = 1, 'III юношеский'
    JUNIOR_II = 2, 'II юношеский'
    JUNIOR_I = 3, 'I юношеский'
    III = 4, 'III'
    II = 5, 'II'
    I = 6, 'I'
    KMS = 7, 'КМС'
    MS = 8, 'МС'
    MSMK = 9, 'МСМК'


class Sportsman(models.Model):
    first_name = models.CharField('Имя', max_length=100)
    last_name = models.CharField('Фамилия', max_length=100)
    gender = models.CharField('Пол', max_length=10, choices=Gender)
    grade = models.PositiveSmallIntegerField('Высший разряд', choices=Grade, default=Grade.NONE)
    created_at = models.DateTimeField('Создано', auto_now_add=True)
    updated_at = models.DateTimeField('Изменено', auto_now=True)

    class Meta:
        db_table = 'sportsmen'
        verbose_name = 'спортсмен'
        verbose_name_plural = 'спортсмены'
        constraints = [
            models.CheckConstraint(condition=Q(grade__in=Grade.values), name='sportsman_valid_grade'),
            models.CheckConstraint(condition=Q(gender__in=Gender.values), name='sportsman_valid_gender'),
        ]
        indexes = [
            models.Index(Lower('first_name'), Lower('last_name'), 'gender', name='sportsman_name_gender_ci'),
        ]

    @property
    def grade_title(self):
        return {
            Grade.NONE: 'Разряд не указан',
            Grade.JUNIOR_III: '3-й юношеский разряд',
            Grade.JUNIOR_II: '2-й юношеский разряд',
            Grade.JUNIOR_I: '1-й юношеский разряд',
            Grade.III: '3-й разряд',
            Grade.II: '2-й разряд',
            Grade.I: '1-й разряд',
            Grade.KMS: 'Кандидат в мастера спорта (КМС)',
            Grade.MS: 'Мастер спорта (МС)',
            Grade.MSMK: 'Мастер спорта международного класса (МСМК)',
        }[self.grade]

    def raise_grade(self, grade):
        """При подтверждении импорта повышаем разряд, не затирая более высокий."""
        grade = Grade(grade)
        Sportsman.objects.filter(pk=self.pk, grade__lt=grade).update(grade=grade, updated_at=timezone.now())
        self.refresh_from_db(fields=['grade', 'updated_at'])

    def __str__(self):
        return f'{self.first_name} {self.last_name}'


class Member(models.Model):
    division = models.ForeignKey(Division, on_delete=models.CASCADE, related_name='members', verbose_name='Зачёт')
    sportsman = models.ForeignKey(
        Sportsman, on_delete=models.PROTECT, related_name='memberships', verbose_name='Спортсмен',
    )
    result_no = models.PositiveIntegerField('Номер состава')
    slot = models.PositiveSmallIntegerField('Позиция в составе')
    grade = models.PositiveSmallIntegerField('Разряд из протокола', choices=Grade, default=Grade.NONE)

    class Meta:
        db_table = 'members'
        verbose_name = 'участник'
        verbose_name_plural = 'участники'
        constraints = [
            models.UniqueConstraint(fields=['division', 'result_no', 'slot'], name='member_slot_unique'),
            models.UniqueConstraint(fields=['division', 'sportsman'], name='member_per_division'),
            models.CheckConstraint(condition=Q(result_no__gt=0, slot__range=(1, 5)), name='member_number_slot'),
            models.CheckConstraint(condition=Q(grade__in=Grade.values), name='member_valid_grade'),
        ]

    def clean(self):
        if not self.division_id or not self.sportsman_id:
            return
        gender = Gender.MALE if self.division.div == DivisionCode.MEN else Gender.FEMALE
        if self.sportsman.gender != gender:
            raise ValidationError({'sportsman': 'Пол спортсмена не соответствует зачёту.'})
        if self.slot and self.slot > self.division.protocol.team_size:
            raise ValidationError({'slot': 'Позиция превышает размер команды.'})
        others = Member.objects.filter(division__protocol_id=self.division.protocol_id, sportsman_id=self.sportsman_id)
        if others.exclude(pk=self.pk).exists():
            raise ValidationError({'sportsman': 'Спортсмен уже включён в протокол.'})

    def __str__(self):
        return f'{self.sportsman} · № {self.result_no}'
