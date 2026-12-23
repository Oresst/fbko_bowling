"""Командный протокол пятёрок. Одна игра даёт один результат на весь состав."""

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
    if len(games) != 2 or any(type(score) is not int or not 0 <= score <= 300 for score in games):
        raise ValueError('Нужны две командные игры от 0 до 300 очков.')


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
    rows = sorted(teams.values(), key=lambda team: (team.points, team.total), reverse=True)
    for seed, team in enumerate(rows, 1):
        team.seed = seed
    return rows


def _throws(marks):
    marks = marks.upper().replace('Х', 'X')
    if len(marks) != 5 or any(mark not in '0123456789X' for mark in marks):
        raise ValueError('Ролл-офф состоит из пяти бросков, каждый обозначается цифрой или X.')
    return marks, sum(10 if mark == 'X' else int(mark) for mark in marks)


def playoff(left, right, left_games, right_games, rolloff=None):
    sides = []
    for team, games, against in ((left, left_games, right_games), (right, right_games, left_games)):
        _check_games(games)
        wins = sum(a > b for a, b in zip(games, against))
        sides.append({'entry': team, 'games': games, 'score': wins})
    if sides[0]['score'] == sides[1]['score']:
        if not rolloff or len(rolloff) != 2:
            raise ValueError('При равном счёте нужен ролл-офф обеих пятёрок.')
        for side, marks in zip(sides, rolloff):
            side['throws'], side['pins'] = _throws(marks)
        if sides[0]['pins'] == sides[1]['pins']:
            raise ValueError('Ролл-офф не определил победителя.')
        winner = max(sides, key=lambda side: side['pins'])
    else:
        if rolloff:
            raise ValueError('Ролл-офф нужен только при равном счёте.')
        winner = max(sides, key=lambda side: side['score'])
    return {'sides': sides, 'winner': winner['entry'], 'rolloff': bool(rolloff)}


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
