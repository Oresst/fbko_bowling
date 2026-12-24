"""Личный протокол. Читаем только вводимые значения, не доверяем формулам Excel."""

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


@dataclass
class Player:
    number: int
    name: SportsmanName
    grade: Grade
    games: list[int]
    place: int = 0
    sportsman_id: int | None = None

    @property
    def total(self):
        return sum(self.games)

    @property
    def average(self):
        return (Decimal(self.total) / 6).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)


@dataclass
class Side:
    player: Player
    pins: int
    rolof: list[int] | None
    won: bool = False

    @property
    def throws(self):
        return ' '.join('X' if n == 10 else str(n) for n in self.rolof or [])


@dataclass
class SinglesDivision:
    code: DivisionCode
    players: list[Player]  # Порядок квалификации, начиная с первого места.
    stages: dict[StageCode, list[tuple[Side, Side]]]


def _text(value):
    return ' '.join(value.split()) if isinstance(value, str) else ''


def _empty(value):
    return value is None or isinstance(value, str) and not value.strip()


def _integer(value, location, low=0, high=300):
    if isinstance(value, str) and value.strip().isdecimal() and len(value.strip()) <= 3:
        value = int(value)
    if type(value) not in (float, int) or not low <= value <= high or int(value) != value:
        raise ValidationError(f'{location} — укажите целое число от {low} до {high}.')
    return int(value)


def _rolloff(value, location):
    if _empty(value):
        return None
    if not isinstance(value, str):
        return [_integer(value, location, 0, 10)]
    throws = []
    for token in value.upper().split():
        if token in ('X', 'Х', '10'):
            throws.append(10)
        elif token in '0123456789' and len(token) == 1:
            throws.append(int(token))
        else:
            raise ValidationError(f'{location} — укажите броски через пробел, например X 9 8.')
    return throws


def _read_sheet(sheet):
    # Ограничиваем размер прямоугольника до разворачивания его в списки Python.
    if not sheet.end:
        raise ValidationError('Лист пуст. Заполните квалификацию.')
    if sheet.end[0] >= 10000 or sheet.end[1] >= 100:
        raise ValidationError('Проверьте размеры листа и используйте шаблон личных соревнований.')
    rows = sheet.to_python(skip_empty_area=False)
    if not rows or len(rows[0]) < 10:
        raise ValidationError('Не найдены столбцы квалификации.')
    header = ['Фамилия', 'Имя', 'Разряд', *(f'Игра {n}' for n in range(1, 7))]
    starts = [i for i, row in enumerate(rows) if row[1:10] == header]
    if len(starts) != 1:
        raise ValidationError('Не найдена таблица квалификации. Проверьте заголовки столбцов B–J.')
    start = starts[0]
    markers = {title: code for code, (title, _) in PLAYOFFS.items()}
    sections = {}
    for i in range(start + 1, len(rows)):
        code = markers.get(_text(rows[i][0]))
        if code is not None:
            if code in sections or i + 1 >= len(rows) or rows[i+1][4:6] != ['Квал.', 'Игра']:
                raise ValidationError(f'Строка {i+1} — проверьте заголовок этапа «{code.label}».')
            sections[code] = i
    if list(sections) != list(PLAYOFFS):
        raise ValidationError('Сохраните все четыре блока стыков в порядке шаблона. Несыгранные этапы оставьте пустыми.')

    players = []
    for i in range(start + 1, sections[StageCode.QUARTERFINAL]):
        row = rows[i]
        if all(_empty(v) for v in row[1:10]):
            continue
        last, first = _text(row[1]), _text(row[2])
        if not last or not first or max(len(last), len(first)) > 100:
            raise ValidationError(f'Строка {i+1} — укажите фамилию и имя длиной до 100 символов каждое.')
        grade = Grade.NONE if _empty(row[3]) else GRADES.get(_text(row[3]).casefold())
        if grade is None:
            raise ValidationError(f'D{i+1} — выберите разряд из списка.')
        games = [_integer(row[j], f'{chr(65+j)}{i+1}') for j in range(4, 10)]
        players.append([i+1, last, first, grade, games])
    if not players:
        raise ValidationError('Заполните квалификацию хотя бы для одного спортсмена.')

    stages = {}
    for code, index in sections.items():
        start = index + 2
        stop = start + PLAYOFFS[code][1] * 2
        boundary = next((i for i in sections.values() if i > index), len(rows))
        if stop > boundary or any(not _empty(v) for row in rows[stop:boundary] for v in row[4:7]):
            raise ValidationError(f'{code.label} — проверьте количество строк стыковых матчей.')
        if all(_empty(v) for row in rows[start:stop] for v in row[4:7]):
            continue
        stages[code] = []
        for i in range(start, stop):
            location = f'{code.label}, матч № {(i-start)//2+1}'
            stages[code].append([
                _integer(rows[i][4], f'{location}, E{i+1}', 1, min(8, len(players))),
                _integer(rows[i][5], f'{location}, F{i+1}'),
                _rolloff(rows[i][6], f'{location}, G{i+1}'),
            ])
    return {'players': players, 'stages': stages}


def read_singles(workbook, sheet_names):
    if sorted(sheet_names) != sorted(DivisionCode.labels):
        raise ValidationError('Для личного протокола нужны ровно два листа «Мужчины» и «Женщины».')
    data = {}
    for code in DivisionCode:
        try:
            data[code] = _read_sheet(workbook.get_sheet_by_name(code.label))
        except ValidationError as error:
            raise ValidationError(f'{code.label} · {error.messages[0]}') from error
    return data


def _decide(left, right, location):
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


def _calculate(code, data):
    gender = Gender.MALE if code == DivisionCode.MEN else Gender.FEMALE
    players = []
    names, scores = {}, {}
    for number, (row, last, first, grade, games) in enumerate(data['players'], 1):
        name = SportsmanName(first, last, gender)
        key = name.key()
        if key in names:
            raise ValidationError(f'Строки {names[key]} и {row} — повторяется спортсмен {last} {first}.')
        names[key] = row
        if tuple(games) in scores:
            raise ValidationError(f'Строки {scores[tuple(games)]} и {row} — совпали результаты всех шести игр.')
        scores[tuple(games)] = row
        players.append(Player(number, name, Grade(grade), games))
    players.sort(key=lambda p: (p.total, p.games[::-1]), reverse=True)
    for seed, player in enumerate(players, 1):
        player.place = seed

    raw = data['stages']
    stages = {}
    if raw and not {StageCode.SEMIFINAL, StageCode.BRONZE, StageCode.FINAL} <= raw.keys():
        raise ValidationError('Для стыков заполните оба полуфинала, матч за третье место и финал.')
    qualified = set(range(1, 9 if StageCode.QUARTERFINAL in raw else 5))
    eliminated = set()
    for stage in PLAYOFFS:
        if stage not in raw:
            continue
        matches = []
        expected = eliminated if stage == StageCode.BRONZE else qualified
        seen, winners = set(), set()
        for i in range(0, len(raw[stage]), 2):
            location = f'{stage.label}, матч № {i//2+1}'
            pair = raw[stage][i:i+2]
            sides = []
            for seed, pins, throws in pair:
                if seed in seen or seed not in expected:
                    raise ValidationError(f'{location} — проверьте участника с местом {seed} в квалификации.')
                seen.add(seed)
                sides.append(Side(players[seed-1], pins, throws))
            left, right = sides
            _decide(left, right, location)
            winners.add(pair[0][0] if left.won else pair[1][0])
            matches.append((left, right))
        stages[stage] = matches
        if stage in (StageCode.QUARTERFINAL, StageCode.SEMIFINAL):
            eliminated = qualified - winners
            qualified = winners
            if stage == StageCode.QUARTERFINAL:
                for place, seed in enumerate(sorted(eliminated), 5):
                    players[seed-1].place = place
        else:
            first = 3 if stage == StageCode.BRONZE else 1
            for side in matches[0]:
                side.player.place = first if side.won else first + 1
    return SinglesDivision(code, players, stages)


def calculate_singles(data):
    divisions = []
    for code in DivisionCode:
        try:
            divisions.append(_calculate(code, data[code]))
        except ValidationError as error:
            raise ValidationError(f'{code.label} · {error.messages[0]}') from error
    return divisions
