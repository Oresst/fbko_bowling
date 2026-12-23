"""Этапы, результаты и партии спортсменов или пятёрок."""

from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q

from .base import TournamentType
from .competitions import Division, Member


class StageCode(models.TextChoices):
    QUALIFICATION = 'qualification', 'Квалификация'
    QUARTERFINAL = 'quarterfinal', '1/4 финала'
    SEMIFINAL = 'semifinal', '1/2 финала'
    FINAL = 'final', 'Финал'
    BRONZE = 'bronze', 'Матч за третье место'


# Финал и матч за бронзу завершают разные ветки после полуфинала.
STAGE_LEVEL = {
    StageCode.QUALIFICATION: 1,
    StageCode.QUARTERFINAL: 2,
    StageCode.SEMIFINAL: 3,
    StageCode.FINAL: 4,
    StageCode.BRONZE: 4,
}


class Stage(models.Model):
    division = models.ForeignKey(Division, on_delete=models.CASCADE, related_name='stages', verbose_name='Зачёт')
    code = models.CharField('Этап', max_length=30, choices=StageCode)

    class Meta:
        db_table = 'stages'
        verbose_name = 'этап'
        verbose_name_plural = 'этапы'
        constraints = [
            models.UniqueConstraint(fields=['division', 'code'], name='stage_per_division'),
            models.CheckConstraint(condition=Q(code__in=StageCode.values), name='stage_valid_code'),
        ]

    def __str__(self):
        return self.get_code_display()


class Outcome(models.TextChoices):
    WON = 'won', 'Победа'
    LOST = 'lost', 'Поражение'


def validate_rolof(value):
    if not isinstance(value, list) or not value or any(type(pins) is not int or not 0 <= pins <= 10 for pins in value):
        raise ValidationError('Для ролл-оффа нужен непустой список целых чисел от 0 до 10.')


class StageResult(models.Model):
    stage = models.ForeignKey(Stage, on_delete=models.CASCADE, related_name='results', verbose_name='Этап')
    result_no = models.PositiveIntegerField('Номер состава')
    match_no = models.PositiveIntegerField('Номер матча', null=True, blank=True)
    side = models.PositiveSmallIntegerField('Сторона матча', null=True, blank=True)
    outcome = models.CharField('Исход', max_length=20, choices=Outcome, null=True, blank=True)
    official_total = models.PositiveIntegerField('Сумма кеглей без ролл-оффа')
    final_place = models.PositiveIntegerField('Итоговое место', null=True, blank=True)
    rolof = models.JSONField('Броски ролл-оффа', null=True, blank=True)

    class Meta:
        db_table = 'stage_results'
        verbose_name = 'результат этапа'
        verbose_name_plural = 'результаты этапов'
        constraints = [
            models.UniqueConstraint(fields=['stage', 'result_no'], name='stage_result_per_team'),
            models.UniqueConstraint(fields=['stage', 'match_no', 'side'], name='stage_result_match_side'),
            models.CheckConstraint(
                condition=Q(result_no__gt=0) & (Q(final_place__isnull=True) | Q(final_place__gt=0)),
                name='stage_result_numbers',
            ),
            models.CheckConstraint(
                condition=Q(match_no__isnull=True, side__isnull=True, outcome__isnull=True, rolof__isnull=True)
                | Q(match_no__isnull=False, match_no__gt=0, side__isnull=False, side__in=[1, 2],
                    outcome__isnull=False, outcome__in=Outcome.values),
                name='stage_result_match_fields',
            ),
        ]

    @classmethod
    @transaction.atomic
    def set_final_places(cls, division, places: dict[int, int]):
        """После загрузки всех этапов записать места по номерам составов одного зачёта."""
        results = list(
            cls.objects.filter(stage__division=division).select_related('stage')
            .select_for_update().order_by('pk')
        )
        highest = {}
        for result in results:
            previous = highest.get(result.result_no)
            level = STAGE_LEVEL[result.stage.code]
            if previous is None or level > STAGE_LEVEL[previous.stage.code]:
                highest[result.result_no] = result
            elif level == STAGE_LEVEL[previous.stage.code]:
                raise ValidationError(f'Состав № {result.result_no} указан и в финале, и в матче за бронзу.')

        if highest.keys() != places.keys() or set(places.values()) != set(range(1, len(highest) + 1)):
            raise ValidationError('Укажите для каждого состава зачёта отдельное итоговое место без пропусков.')

        changed = []
        for result in results:
            place = places[result.result_no] if result is highest[result.result_no] else None
            if result.final_place != place:
                result.final_place = place
                changed.append(result)
        cls.objects.bulk_update(changed, ['final_place'])

    @classmethod
    def final_standings(cls, division):
        return cls.objects.filter(stage__division=division, final_place__isnull=False).order_by('final_place')

    def clean(self):
        if self.rolof is not None:
            validate_rolof(self.rolof)
        if self.stage_id:
            if self.stage.code == StageCode.QUALIFICATION:
                if any(value is not None for value in (self.match_no, self.side, self.outcome, self.rolof)):
                    raise ValidationError('В квалификации нет стыковых матчей и ролл-оффа.')
            elif self.match_no is None or self.side is None or self.outcome is None:
                raise ValidationError('Укажите номер матча, сторону и исход стыковой встречи.')
            if self.final_place is not None:
                level = STAGE_LEVEL[self.stage.code]
                later = [code for code, rank in STAGE_LEVEL.items() if rank >= level]
                if StageResult.objects.filter(
                    stage__division_id=self.stage.division_id, result_no=self.result_no, stage__code__in=later,
                ).exclude(stage_id=self.stage_id).exists():
                    raise ValidationError({'final_place': 'Итоговое место указывают только на старшем этапе состава.'})


class Game(models.Model):
    stage_result = models.ForeignKey(
        StageResult, on_delete=models.CASCADE, related_name='games', verbose_name='Результат этапа',
    )
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name='games', verbose_name='Участник')
    game_no = models.PositiveSmallIntegerField('Номер игры')
    pins = models.PositiveSmallIntegerField('Сбитые кегли')

    class Meta:
        db_table = 'games'
        verbose_name = 'игра'
        verbose_name_plural = 'игры'
        constraints = [
            models.UniqueConstraint(fields=['stage_result', 'member', 'game_no'], name='game_per_player'),
            models.CheckConstraint(condition=Q(game_no__range=(1, 6), pins__lte=300), name='game_number_pins'),
        ]

    def clean(self):
        if not self.stage_result_id or not self.member_id:
            return
        result = self.stage_result
        stage = result.stage
        if stage.division.protocol.tournament_type == TournamentType.FIVES:
            raise ValidationError('Для пятёрок записываются только командные туры.')
        if self.member.division_id != stage.division_id or self.member.result_no != result.result_no:
            raise ValidationError({'member': 'Участник не входит в этот состав и зачёт.'})
        if stage.code != StageCode.QUALIFICATION and self.game_no != 1:
            raise ValidationError({'game_no': 'В стыковом матче у спортсмена одна игра.'})


class TeamRound(models.Model):
    stage_result = models.ForeignKey(
        StageResult, on_delete=models.CASCADE, related_name='team_rounds', verbose_name='Результат этапа',
    )
    round_no = models.PositiveSmallIntegerField('Номер тура')
    opponent_no = models.PositiveIntegerField('Номер соперника', null=True, blank=True)
    pins_1 = models.PositiveIntegerField('Кегли в первой игре')
    pins_2 = models.PositiveIntegerField('Кегли во второй игре')
    rolof_1 = models.JSONField('Ролл-офф за первую игру', null=True, blank=True)
    rolof_2 = models.JSONField('Ролл-офф за вторую игру', null=True, blank=True)
    points = models.PositiveSmallIntegerField('Турнирные очки', null=True, blank=True)
    is_bye = models.BooleanField('Тур без соперника', default=False)

    class Meta:
        db_table = 'team_rounds'
        verbose_name = 'тур пятёрок'
        verbose_name_plural = 'туры пятёрок'
        constraints = [
            models.UniqueConstraint(fields=['stage_result', 'round_no'], name='team_round_per_result'),
            models.CheckConstraint(
                condition=Q(points__isnull=True) | Q(rolof_1__isnull=True, rolof_2__isnull=True),
                name='team_round_rolloffs_only_in_playoffs',
            ),
            models.CheckConstraint(
                condition=Q(round_no__gt=0, pins_1__lte=1500, pins_2__lte=1500, points__lte=6),
                name='team_round_scores',
            ),
            models.CheckConstraint(
                condition=Q(is_bye=True, opponent_no__isnull=True, points__isnull=False, points=0)
                | Q(is_bye=False, opponent_no__isnull=False, opponent_no__gt=0),
                name='team_round_opponent',
            ),
        ]

    def clean(self):
        if not self.stage_result_id:
            return
        stage = self.stage_result.stage
        if stage.division.protocol.tournament_type != TournamentType.FIVES:
            raise ValidationError('Командные туры предусмотрены только для пятёрок.')
        if stage.code == StageCode.QUALIFICATION:
            if self.rolof_1 is not None or self.rolof_2 is not None:
                raise ValidationError('В квалификации пятёрок ничья не требует ролл-оффа.')
            if self.points is None:
                raise ValidationError({'points': 'Укажите очки за тур квалификации.'})
        elif self.points is not None or self.is_bye:
            raise ValidationError('В стыках обязателен соперник, поле турнирных очков остаётся пустым.')
        for field in ('rolof_1', 'rolof_2'):
            value = getattr(self, field)
            if value is not None:
                try:
                    validate_rolof(value)
                except ValidationError as exc:
                    raise ValidationError({field: exc}) from exc
        if self.opponent_no == self.stage_result.result_no:
            raise ValidationError({'opponent_no': 'Команда не может играть сама с собой.'})
