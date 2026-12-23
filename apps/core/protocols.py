"""Квалификация и стыковые матчи двух демонстрационных турниров."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from .protocol_data import MEN_DOUBLES, MEN_SINGLES, WOMEN_DOUBLES, WOMEN_SINGLES

DIVISIONS = {'men': 'Мужчины', 'women': 'Женщины'}


@dataclass(frozen=True)
class Player:
    name: str
    grade: str
    city: str
    games: tuple[int, ...]

    @property
    def total(self):
        return sum(self.games)


@dataclass
class Entry:
    players: tuple[Player, ...]
    seed: int = 0

    @property
    def total(self):
        return sum(player.total for player in self.players)

    @property
    def average(self):
        games = sum(len(player.games) for player in self.players)
        return (Decimal(self.total) / games).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)


def _qualify(groups):
    entries = [Entry(tuple(Player(*row) for row in group)) for group in groups]
    entries.sort(key=lambda entry: entry.total, reverse=True)
    for seed, entry in enumerate(entries, 1):
        entry.seed = seed
    return entries


def _match(left, right, left_scores, right_scores):
    sides = []
    for entry, scores in ((left, left_scores), (right, right_scores)):
        sides.append({
            'entry': entry,
            'players': list(zip(entry.players, scores, strict=True)),
            'score': sum(scores),
        })
    winner, loser = sorted(sides, key=lambda side: side['score'], reverse=True)
    return {'sides': sides, 'winner': winner['entry'], 'loser': loser['entry']}


def singles(division='men'):
    players, scores = {
        'men': (MEN_SINGLES, [
            (144, 169), (249, 169), (151, 172), (193, 174),
            (168, 171), (188, 168), (192, 175), (165, 193),
        ]),
        'women': (WOMEN_SINGLES, [
            (208, 175), (186, 192), (203, 169), (188, 181),
            (185, 183), (216, 189), (191, 207), (187, 176),
        ]),
    }[division]
    rows = _qualify((player,) for player in players)

    def play(left, right, score):
        return _match(left, right, (score[0],), (score[1],))

    # Порядок матчей в каждой ветке соответствует протоколу.
    quarters = [
        play(rows[0], rows[7], scores[0]),
        play(rows[2], rows[5], scores[1]),
        play(rows[1], rows[6], scores[2]),
        play(rows[3], rows[4], scores[3]),
    ]
    semis = [
        play(quarters[0]['winner'], quarters[1]['winner'], scores[4]),
        play(quarters[2]['winner'], quarters[3]['winner'], scores[5]),
    ]
    final = play(semis[0]['winner'], semis[1]['winner'], scores[6])
    bronze = play(semis[0]['loser'], semis[1]['loser'], scores[7])
    return {
        'template': 'core/results/singles.html',
        'rows': rows,
        'cutoff': 8,
        'rounds': [('1/4 финала', quarters), ('1/2 финала', semis), ('Финал', [final])],
        'bronze': bronze,
        'final': final,
    }


def doubles(division='men'):
    pairs, scores = {
        'men': (MEN_DOUBLES, [
            ((181, 161), (170, 168)), ((194, 183), (166, 178)), ((187, 180), (180, 191)),
        ]),
        'women': (WOMEN_DOUBLES, [
            ((192, 207), (184, 173)), ((201, 188), (198, 185)), ((204, 189), (186, 194)),
        ]),
    }[division]
    rows = _qualify(pairs)
    semis = [
        _match(rows[0], rows[3], *scores[0]),
        _match(rows[1], rows[2], *scores[1]),
    ]
    final = _match(semis[0]['winner'], semis[1]['winner'], *scores[2])
    return {
        'template': 'core/results/doubles.html',
        'rows': rows,
        'cutoff': 4,
        'rounds': [('1/2 финала', semis), ('Финал', [final])],
        'final': final,
    }


REPORTS = {'cup-first-stage': singles, 'autumn-pairs': doubles}
