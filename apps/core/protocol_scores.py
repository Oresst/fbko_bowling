"""Общие правила личных и парных соревнований."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import ValidationError

from .models import DivisionCode, Gender, Grade, StageCode
from .sportsman_matching import SportsmanName

PLAYOFFS = {
    StageCode.QUARTERFINAL: ('1/4 финала', 4),
    StageCode.SEMIFINAL: ('1/2 финала', 2),
    StageCode.BRONZE: ('Матч за 3-е место', 1),
    StageCode.FINAL: ('Финал', 1),
}
GRADES = {grade.label.casefold(): grade for grade in Grade}
PLAYER_HEADER = ['Фамилия', 'Имя', 'Разряд', *(f'Игра {n}' for n in range(1, 7))]


@dataclass
class Player:
    name: SportsmanName
    grade: Grade
    games: list[int]
    sportsman_id: int | None = None

    @property
    def total(self):
        return sum(self.games)


@dataclass
class Entry:
    number: int  # Номер состава в исходном протоколе, не место в квалификации.
    players: list[Player]
    place: int | None = None

    @property
    def games(self):
        return [sum(scores) for scores in zip(*(p.games for p in self.players), strict=True)]

    @property
    def total(self):
        return sum(p.total for p in self.players)

    @property
    def average(self):
        return (Decimal(self.total) / (6 * len(self.players))).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)

    @property
    def ranking_key(self):
        return self.total, self.games[::-1]


@dataclass
class Side:
    entry: Entry
    scores: list[int]  # Игры спортсменов в порядке их позиций в составе.
    rolof: list[int] | None
    won: bool = False

    @property
    def pins(self):
        return sum(self.scores)

    @property
    def games(self):
        return zip(self.entry.players, self.scores, strict=True)

    @property
    def throws(self):
        return ' '.join('X' if n == 10 else str(n) for n in self.rolof or [])


@dataclass
class DivisionResults:
    code: DivisionCode
    entries: list[Entry]  # В порядке квалификации.
    stages: dict[StageCode, list[tuple[Side, Side]]]

    @property
    def doubles(self):
        return bool(self.entries) and len(self.entries[0].players) == 2


def by_division(func):
    result = {}
    for code in DivisionCode:
        try:
            result[code] = func(code)
        except ValidationError as error:
            raise ValidationError(f'{code.label} · {error.messages[0]}') from error
    return result


def read_sheets(workbook, sheet_names, read_sheet):
    if sorted(sheet_names) != sorted(DivisionCode.labels):
        raise ValidationError('Для протокола нужны ровно два листа «Мужчины» и «Женщины».')

    def read(code):
        sheet = workbook.get_sheet_by_name(code.label)
        if not sheet.end:
            raise ValidationError('Лист пуст. Заполните квалификацию.')
        if sheet.end[0] >= 10000 or sheet.end[1] >= 100:
            raise ValidationError('Проверьте размеры листа и используйте шаблон протокола.')
        return read_sheet(sheet.to_python(skip_empty_area=False))

    return by_division(read)


def text(value):
    return ' '.join(value.split()) if isinstance(value, str) else ''


def empty(value):
    return value is None or isinstance(value, str) and not value.strip()


def integer(value, location, low=0, high=300):
    if isinstance(value, str) and value.strip().isdecimal() and len(value.strip()) <= 3:
        value = int(value)
    if type(value) not in (float, int) or not low <= value <= high or int(value) != value:
        raise ValidationError(f'{location} — укажите целое число от {low} до {high}.')
    return int(value)


def rolloff(value, location):
    if empty(value):
        return None
    if not isinstance(value, str):
        return [integer(value, location, 0, 10)]
    throws = []
    for token in value.upper().split():
        if token in ('X', 'Х', '10'):
            throws.append(10)
        elif token in '0123456789' and len(token) == 1:
            throws.append(int(token))
        else:
            raise ValidationError(f'{location} — укажите броски через пробел, например X 9 8.')
    return throws


def decide(left, right, location):
    if left.pins != right.pins:
        if left.rolof or right.rolof:
            raise ValidationError(f'{location} — при разном счёте уберите ролл-офф.')
        left.won = left.pins > right.pins
    else:
        if not left.rolof or not right.rolof or len(left.rolof) != len(right.rolof):
            raise ValidationError(f'{location} — при ничьей нужен ролл-офф с одинаковым числом бросков.')
        if sum(left.rolof) == sum(right.rolof):
            raise ValidationError(f'{location} — суммы ролл-оффа равны. Добавьте броски до определения победителя.')
        left.won = sum(left.rolof) > sum(right.rolof)
    right.won = not left.won


def read_player(row, number):
    last, first = text(row[1]), text(row[2])
    if not last or not first or max(len(last), len(first)) > 100:
        raise ValidationError(f'Строка {number} — укажите фамилию и имя длиной до 100 символов каждое.')
    grade = Grade.NONE if empty(row[3]) else GRADES.get(text(row[3]).casefold())
    if grade is None:
        raise ValidationError(f'D{number} — выберите разряд из списка.')
    games = [integer(row[j], f'{chr(65+j)}{number}') for j in range(4, 10)]
    return [number, last, first, grade, games]


def qualification(code, lineups):
    gender = Gender.MALE if code == DivisionCode.MEN else Gender.FEMALE
    entries = []
    names, scores = {}, {}
    for number, lineup in lineups:
        players = []
        for row, last, first, grade, games in lineup:
            name = SportsmanName(first, last, gender)
            key = name.key()
            if key in names:
                raise ValidationError(f'Строки {names[key]} и {row} — повторяется спортсмен {last} {first}.')
            names[key] = row
            players.append(Player(name, Grade(grade), games))
        entry = Entry(number, players)
        games = tuple(entry.games)
        if games in scores:
            raise ValidationError(f'Строки {scores[games]} и {lineup[0][0]} — совпали результаты всех шести игр.')
        scores[games] = lineup[0][0]
        entries.append(entry)
    entries.sort(key=lambda e: e.ranking_key, reverse=True)
    for seed, entry in enumerate(entries, 1):
        entry.place = seed
    return entries


def final_places(entries, stages):
    if StageCode.QUARTERFINAL in stages:
        lost = {s.entry.number for match in stages[StageCode.QUARTERFINAL] for s in match if not s.won}
        for place, entry in enumerate((e for e in entries if e.number in lost), 5):
            entry.place = place
    for stage, first in [(StageCode.BRONZE, 3), (StageCode.FINAL, 1)]:
        if stage in stages:
            for side in stages[stage][0]:
                side.entry.place = first if side.won else first + 1
