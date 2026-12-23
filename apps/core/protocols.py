"""Квалификация и стыковые матчи двух демонстрационных турниров."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from .protocol_data import DOUBLES, SINGLES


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


def singles():
    rows = _qualify((player,) for player in SINGLES)
    # Стыки по местам в квалификации. Соседние матчи образуют одну ветку сетки.
    quarters = [
        _match(rows[0], rows[7], (144,), (169,)),
        _match(rows[2], rows[5], (249,), (169,)),
        _match(rows[1], rows[6], (151,), (172,)),
        _match(rows[3], rows[4], (193,), (174,)),
    ]
    semis = [
        _match(quarters[0]['winner'], quarters[1]['winner'], (168,), (171,)),
        _match(quarters[2]['winner'], quarters[3]['winner'], (188,), (168,)),
    ]
    final = _match(semis[0]['winner'], semis[1]['winner'], (192,), (175,))
    bronze = _match(semis[0]['loser'], semis[1]['loser'], (165,), (193,))
    return {
        'template': 'core/results/singles.html',
        'rows': rows,
        'cutoff': 8,
        'rounds': [('1/4 финала', quarters), ('1/2 финала', semis), ('Финал', [final])],
        'bronze': bronze,
        'final': final,
    }


def doubles():
    rows = _qualify(DOUBLES)
    semis = [
        _match(rows[0], rows[3], (181, 161), (170, 168)),
        _match(rows[1], rows[2], (194, 183), (166, 178)),
    ]
    final = _match(semis[0]['winner'], semis[1]['winner'], (187, 180), (180, 191))
    return {
        'template': 'core/results/doubles.html',
        'rows': rows,
        'cutoff': 4,
        'rounds': [('1/2 финала', semis), ('Финал', [final])],
        'final': final,
    }


REPORTS = {'cup-first-stage': singles, 'autumn-pairs': doubles}
