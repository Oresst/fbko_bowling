"""Личный протокол. Читаем только вводимые значения, не доверяем формулам Excel."""

from django.core.exceptions import ValidationError

from .models import StageCode
from .protocol_scores import (
    DivisionResults, PLAYER_HEADER, PLAYOFFS, Side, by_division, decide, empty, final_places, integer,
    qualification, read_player, read_sheets, rolloff, text,
)


def _read_sheet(rows):
    if not rows or len(rows[0]) < 10:
        raise ValidationError('Не найдены столбцы квалификации.')
    if len(rows) >= 5 and rows[4][0] == 'Пара':
        raise ValidationError('Для парного шаблона выберите тип турнира «Пары».')
    starts = [i for i, row in enumerate(rows) if row[1:10] == PLAYER_HEADER]
    if len(starts) != 1:
        raise ValidationError('Не найдена таблица квалификации. Проверьте заголовки столбцов B–J.')
    start = starts[0]
    markers = {title: code for code, (title, _) in PLAYOFFS.items()}
    sections = {}
    for i in range(start + 1, len(rows)):
        code = markers.get(text(rows[i][0]))
        if code is not None:
            if code in sections or i + 1 >= len(rows) or rows[i+1][4:6] != ['Квал.', 'Игра']:
                raise ValidationError(f'Строка {i+1} — проверьте заголовок этапа «{code.label}».')
            sections[code] = i
    if list(sections) != list(PLAYOFFS):
        raise ValidationError('Сохраните все четыре блока стыков в порядке шаблона. Несыгранные этапы оставьте пустыми.')

    players = []
    for i in range(start + 1, sections[StageCode.QUARTERFINAL]):
        row = rows[i]
        if all(empty(v) for v in row[1:10]):
            continue
        players.append(read_player(row, i+1))
    if not players:
        raise ValidationError('Заполните квалификацию хотя бы для одного спортсмена.')

    stages = {}
    for code, index in sections.items():
        start = index + 2
        stop = start + PLAYOFFS[code][1] * 2
        boundary = next((i for i in sections.values() if i > index), len(rows))
        if stop > boundary or any(not empty(v) for row in rows[stop:boundary] for v in row[4:7]):
            raise ValidationError(f'{code.label} — проверьте количество строк стыковых матчей.')
        if all(empty(v) for row in rows[start:stop] for v in row[4:7]):
            continue
        stages[code] = []
        for i in range(start, stop):
            location = f'{code.label}, матч № {(i-start)//2+1}'
            stages[code].append([
                integer(rows[i][4], f'{location}, E{i+1}', 1, min(8, len(players))),
                integer(rows[i][5], f'{location}, F{i+1}'),
                rolloff(rows[i][6], f'{location}, G{i+1}'),
            ])
    return {'players': players, 'stages': stages}


def read_singles(workbook, sheet_names):
    return read_sheets(workbook, sheet_names, _read_sheet)


def _calculate(code, data):
    entries = qualification(code, ((n, [p]) for n, p in enumerate(data['players'], 1)))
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
                sides.append(Side(entries[seed-1], [pins], throws))
            left, right = sides
            decide(left, right, location)
            winners.add(pair[0][0] if left.won else pair[1][0])
            matches.append((left, right))
        stages[stage] = matches
        if stage in (StageCode.QUARTERFINAL, StageCode.SEMIFINAL):
            eliminated = qualified - winners
            qualified = winners
    final_places(entries, stages)
    return DivisionResults(code, entries, stages)


def calculate_singles(data):
    return list(by_division(lambda code: _calculate(code, data[code])).values())
