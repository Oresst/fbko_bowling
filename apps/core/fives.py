"""Командный протокол пятёрок. Одна игра даёт один результат на весь состав."""

from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from itertools import combinations

from .protocol_data import ATHLETES, FIVES


@dataclass(eq=False)
class Team:
    players: list
    matches: list = field(default_factory=list)
    points: int = 0
    total: int = 0
    seed: int = 0

    @property
    def average(self):
        games = 2 * sum(match is not None for match in self.matches)
        return (Decimal(self.total) / games).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def _check_games(games):
    if len(games) != 2 or any(type(score) is not int or not 0 <= score <= 1500 for score in games):
        raise ValueError('Нужны две командные игры от 0 до 1500 кеглей.')


def _record(team, opponent, games, against):
    total = sum(games)
    points = sum(2 if a > b else int(a == b)
                 for a, b in zip((*games, total), (*against, sum(against))))
    team.total += total
    team.points += points
    team.matches.append({'opponent': opponent, 'games': games, 'total': total, 'points': points})


def qualify(division, rosters, tours):
    """Номера составов в исходном протоколе начинаются с единицы."""
    teams = {}
    seen = set()
    for number, roster in enumerate(rosters, 1):
        if len(set(roster)) != 5 or len(roster) != 5 or seen.intersection(roster):
            raise ValueError('В каждой пятёрке должно быть пять разных игроков без замен между составами.')
        if any(ATHLETES[slug].division != division for slug in roster):
            raise ValueError('Игроки должны принадлежать к одному зачёту.')
        seen.update(roster)
        teams[number] = Team([{'slug': slug, 'name': ATHLETES[slug].name} for slug in roster])

    if len(teams) < 2:
        raise ValueError('Для кругового этапа нужны минимум две пятёрки.')
    remaining = set(combinations(teams, 2))
    for tour in tours:
        played = set()
        for a, b, left, right in tour:
            pair = tuple(sorted((a, b)))
            if pair not in remaining or played.intersection(pair):
                raise ValueError('Повторная встреча или неверная пара в туре.')
            _check_games(left)
            _check_games(right)
            _record(teams[a], teams[b], left, right)
            _record(teams[b], teams[a], right, left)
            remaining.remove(pair)
            played.update(pair)
        for number in teams.keys() - played:
            teams[number].matches.append(None)
    if remaining:
        raise ValueError('Не все пятёрки встретились друг с другом.')
    counts = Counter(team.points for team in teams.values())
    rankings = {}
    for team in teams.values():
        head_to_head = 0
        if counts[team.points] == 2:
            head_to_head = next(
                match['points'] for match in team.matches
                if match and match['opponent'].points == team.points
            )
        key = (team.points, head_to_head, team.total)
        if key in rankings:
            raise ValueError('Квалификация пятёрок. Полное равенство после всех критериев.')
        rankings[key] = team
    rows = [rankings[key] for key in sorted(rankings, reverse=True)]
    for seed, team in enumerate(rows, 1):
        team.seed = seed
    return rows


def _throws(marks):
    if isinstance(marks, (list, tuple)) and all(type(n) is int and 0 <= n <= 10 for n in marks):
        marks = ''.join('X' if n == 10 else str(n) for n in marks)
    if not isinstance(marks, str) or not marks:
        raise ValueError('Укажите броски ролл-оффа.')
    marks = marks.upper().replace('Х', 'X')
    if any(mark not in '0123456789X' for mark in marks):
        raise ValueError('Бросок обозначается цифрой или X.')
    return marks, sum(10 if mark == 'X' else int(mark) for mark in marks)


def _decide(sides, scores, rolloff, game_no=None):
    """Возвращает победителя одной игры или всего матча при счёте 1:1."""
    label = f'Игра {game_no}' if game_no else 'Матч'
    if scores[0] != scores[1]:
        if rolloff is not None:
            raise ValueError(f'{label}. Ролл-офф допустим только при ничьей.')
    else:
        if not isinstance(rolloff, (tuple, list)) or len(rolloff) != 2:
            raise ValueError(f'{label}. Нужен ролл-офф обеих пятёрок.')
        results = [_throws(marks) for marks in rolloff]
        if len(results[0][0]) != len(results[1][0]):
            raise ValueError(f'{label}. Число бросков команд должно совпадать.')
        scores = [pins for _, pins in results]
        if scores[0] == scores[1]:
            raise ValueError(f'{label}. Ролл-офф не определил победителя.')
        for side, (marks, pins) in zip(sides, results):
            side['rolloffs'].append({'label': label, 'throws': marks, 'pins': pins})
            if game_no is None:
                side.update(throws=marks, pins=pins)
    return sides[0] if scores[0] > scores[1] else sides[1]


def playoff(left, right, left_games, right_games, rolloff=None, game_rolloffs=(None, None)):
    _check_games(left_games)
    _check_games(right_games)
    if not isinstance(game_rolloffs, (tuple, list)) or len(game_rolloffs) != 2:
        raise ValueError('Укажите ролл-офф или None для каждой из двух игр.')
    sides = [
        {'entry': team, 'games': games, 'score': 0, 'rolloffs': []}
        for team, games in ((left, left_games), (right, right_games))
    ]
    for number, (a, b, throws) in enumerate(zip(left_games, right_games, game_rolloffs), 1):
        game_winner = _decide(sides, (a, b), throws, game_no=number)
        game_winner['score'] += 1
    winner = _decide(sides, [side['score'] for side in sides], rolloff)
    return {'sides': sides, 'winner': winner['entry'], 'rolloff': rolloff is not None}


def fives(division='men'):
    data = FIVES[division]
    rows = qualify(division, data['rosters'], data['tours'])
    report = {
        'template': 'core/results/fives.html', 'team_only': True, 'rows': rows,
        'rounds': [], 'cutoff': 0, 'champion': rows[0],
        'no_playoffs': [key for key, group in FIVES.items() if len(group['rosters']) < 4],
    }
    if len(rows) >= 4:
        first, second, decider = data['playoffs']
        semis = [playoff(rows[0], rows[3], *first), playoff(rows[1], rows[2], *second)]
        final = playoff(semis[0]['winner'], semis[1]['winner'], *decider)
        report.update(cutoff=4, rounds=[('1/2 финала', semis), ('Финал', [final])],
                      final=final, champion=final['winner'])
    return report
