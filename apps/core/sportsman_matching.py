"""Сверка имён для предпросмотра протокола. В базу ничего не записываем."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from unicodedata import normalize

from django.conf import settings
from django.core.exceptions import ValidationError

from .models import Gender, Sportsman


@dataclass(frozen=True)
class SportsmanName:
    first_name: str
    last_name: str
    gender: str

    def key(self):
        def clean(value):
            if not isinstance(value, str) or not value.strip():
                raise ValidationError('В протоколе нужны и имя, и фамилия спортсмена.')
            return normalize('NFC', ' '.join(value.split()).casefold())

        if self.gender not in Gender.values:
            raise ValidationError('Укажите пол спортсмена.')
        return self.gender, clean(self.first_name), clean(self.last_name)


@dataclass(frozen=True)
class Candidate:
    name: SportsmanName
    distance: int
    sportsman_id: int | None  # None означает другое написание в этом же Excel.


@dataclass
class SportsmenPreview:
    existing: dict[SportsmanName, int] = field(default_factory=dict)
    new: list[SportsmanName] = field(default_factory=list)
    review: dict[SportsmanName, list[Candidate]] = field(default_factory=dict)

    def confirmed_new(self, decisions: dict[SportsmanName, str]) -> list[SportsmanName]:
        """Проверяем решения администратора перед сохранением импорта."""
        if any(decisions.get(name) == 'typo' for name in self.review):
            raise ValidationError('Исправьте опечатку в Excel и загрузите протокол заново.')
        if any(decisions.get(name) != 'new' for name in self.review):
            raise ValidationError('Проверьте все похожие имена перед подтверждением импорта.')
        return [*self.new, *self.review]


def _distance(left: str, right: str, limit: int) -> int:
    """Число правок с перестановками соседних букв (OSA), максимум limit + 1."""
    if left == right:
        return 0
    if not limit or abs(len(left) - len(right)) > limit:
        return limit + 1

    before_previous = []
    previous = list(range(len(right) + 1))
    for i, a in enumerate(left, 1):
        current = [i]
        for j, b in enumerate(right, 1):
            cost = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (a != b))
            if i > 1 and j > 1 and a == right[j - 2] and left[i - 2] == b:
                cost = min(cost, before_previous[j - 2] + 1)
            current.append(cost)
        if min(current) > limit:
            return limit + 1
        before_previous, previous = previous, current
    return min(previous[-1], limit + 1)


def preview_sportsmen(rows: Iterable[SportsmanName]) -> SportsmenPreview:
    """Сверяем всех участников за один запрос. Повторные этапы не создают дубликатов."""
    preview = SportsmenPreview()
    incoming = {}
    for name in rows:
        incoming.setdefault(name.key(), name)
    if not incoming:
        return preview

    genders = {key[0] for key in incoming}
    registered = {}
    for pk, first, last, gender in Sportsman.objects.filter(gender__in=genders).values_list(
        'pk', 'first_name', 'last_name', 'gender',
    ):
        name = SportsmanName(first, last, gender)
        key = name.key()
        if key in registered and key in incoming:
            raise ValidationError(f'В справочнике несколько записей для {first} {last}. Проверьте данные.')
        registered[key] = (name, pk)

    # Сравниваем и с другими новыми участниками, независимо от порядка строк.
    pool = {key: (name, None) for key, name in incoming.items()}
    pool.update(registered)
    limit = settings.SPORTSMAN_NAME_MAX_EDITS
    distance = lru_cache(maxsize=8192)(_distance)
    for key, name in incoming.items():
        if key in registered:
            preview.existing[name] = registered[key][1]
            continue
        gender, first, last = key
        candidates = []
        for other, (candidate, pk) in pool.items():
            if other == key or other[0] != gender:
                continue
            if abs(len(first) - len(other[1])) + abs(len(last) - len(other[2])) > limit:
                continue
            edits = distance(first, other[1], limit)
            if edits > limit:
                continue
            edits += distance(last, other[2], limit - edits)
            if edits <= limit:
                candidates.append(Candidate(candidate, edits, pk))
        if candidates:
            preview.review[name] = sorted(candidates, key=lambda item: (item.distance, item.name.key()))
        else:
            preview.new.append(name)
    return preview
