"""Парный протокол FBKO-Doubles. Составы в стыках определяем по посеву и исходам матчей."""

from django.core.exceptions import ValidationError

from .models import StageCode
from .protocol_scores import (
    DivisionResults, PLAYER_HEADER, PLAYOFFS, Side, by_division, decide, empty, final_places, integer,
    qualification, read_player, read_sheets, rolloff,
)

# Номера строк заголовков в шаблоне. В каждом матче четыре строки для игр.
HEADERS = {StageCode.QUARTERFINAL: 83, StageCode.SEMIFINAL: 102, StageCode.BRONZE: 113, StageCode.FINAL: 120}


def _read_sheet(rows):
    if len(rows) < 125 or rows[4][:10] != ['Пара', *PLAYER_HEADER]:
        raise ValidationError('Используйте шаблон парных соревнований FBKO-Doubles.xlsx.')
    size = rows[1][4]
    if size not in (4, 8, '4', '8'):
        raise ValidationError('E2 — выберите 4 или 8 пар для стыков.')
    size = int(size)
    pairs = []
    for number, start in enumerate(range(6, 78, 3), 1):
        partners = rows[start-1:start+1]
        if all(empty(v) for row in partners for v in row[1:10]):
            continue
        if any(all(empty(v) for v in row[1:10]) for row in partners):
            raise ValidationError(f'Пара № {number} — заполните обоих игроков в строках {start} и {start+1}.')
        pairs.append([number, [read_player(row, start+i) for i, row in enumerate(partners)]])
    if not pairs:
        raise ValidationError('Заполните квалификацию хотя бы для одной пары.')

    stages = {}
    for code, header in HEADERS.items():
        title, count = PLAYOFFS[code]
        if rows[header-1][0] != title or rows[header][4:8] != ['Квал.', 'Игра', 'Сумма', 'Ролл-офф']:
            raise ValidationError(f'Строка {header} — проверьте расположение этапа «{title}» в парном шаблоне.')
        start = header + 2
        block = rows[start-1:start-1+4*count]
        if all(empty(row[j]) for row in block for j in (5, 7)):
            continue
        if code == StageCode.QUARTERFINAL and size == 4:
            raise ValidationError('Для 4 пар очистите четвертьфиналы или выберите 8 пар в E2.')
        stages[code] = []
        for i in range(0, len(block), 2):
            r = start + i
            if not empty(block[i+1][7]):
                raise ValidationError(f'H{r+1} — внесите ролл-офф пары в H{r}.')
            scores = [integer(block[i+j][5], f'{title}, F{r+j}') for j in range(2)]
            stages[code].append([scores, rolloff(block[i][7], f'{title}, H{r}')])
    return {'pairs': pairs, 'size': size, 'stages': stages}


def read_doubles(workbook, sheet_names):
    return read_sheets(workbook, sheet_names, _read_sheet)


def _calculate(code, data):
    entries = qualification(code, data['pairs'])
    raw, size = data['stages'], data['size']
    stages = {}
    if not raw:
        return DivisionResults(code, entries, stages)
    if len(entries) < size:
        raise ValidationError(f'Для выбранной сетки нужно минимум {size} пар в квалификации.')
    if size == 8 and StageCode.QUARTERFINAL not in raw:
        raise ValidationError('Для 8 пар заполните четвертьфиналы.')
    if not {StageCode.SEMIFINAL, StageCode.BRONZE, StageCode.FINAL} <= raw.keys():
        raise ValidationError('Для стыков заполните оба полуфинала, матч за третье место и финал.')

    def play(stage, participants):
        sides = [Side(entry, scores, throws) for entry, (scores, throws) in zip(participants, raw[stage], strict=True)]
        matches = list(zip(sides[::2], sides[1::2], strict=True))
        for i, (left, right) in enumerate(matches, 1):
            decide(left, right, f'{stage.label}, матч № {i}')
        stages[stage] = matches
        return ([s.entry for s in sides if s.won], [s.entry for s in sides if not s.won])

    top = entries[:4]
    if size == 8:
        top, _ = play(StageCode.QUARTERFINAL, [entries[n-1] for n in (1, 8, 2, 7, 3, 6, 4, 5)])
    winners, losers = play(StageCode.SEMIFINAL, [top[0], top[3], top[1], top[2]])
    # По шаблону первыми за бронзу играют проигравшие второго полуфинала.
    play(StageCode.BRONZE, losers[::-1])
    play(StageCode.FINAL, winners)
    final_places(entries, stages)
    return DivisionResults(code, entries, stages)


def calculate_doubles(data):
    return list(by_division(lambda code: _calculate(code, data[code])).values())
