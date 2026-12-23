"""Квалификация и стыковые матчи демонстрационных турниров."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from .fives import fives
from .protocol_data import ATHLETES, MEN_DOUBLES, MEN_SINGLES, WOMEN_DOUBLES, WOMEN_SINGLES

DIVISIONS = {'men': 'Мужчины', 'women': 'Женщины'}


def average_score(total, game_count):
    if not game_count:
        return None
    return (Decimal(total) / game_count).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Player:
    slug: str
    name: str
    grade: str
    city: str
    division: str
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
        return average_score(self.total, games)


def _qualify(groups):
    rankings = {}
    for group in groups:
        entry = Entry(tuple(Player(slug, *ATHLETES[slug], games) for slug, games in group))
        games = zip(*(player.games for player in entry.players), strict=True)
        totals = tuple(sum(game) for game in games)
        key = (sum(totals), totals[::-1])
        if key in rankings:
            raise ValueError('Квалификация. Полное совпадение результатов всех шести игр.')
        rankings[key] = entry
    entries = [rankings[key] for key in sorted(rankings, reverse=True)]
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


REPORTS = {'cup-first-stage': singles, 'autumn-pairs': doubles, 'team-fives': fives}


def _final_place(report, entry):
    if entry.seed > report['cutoff']:
        return entry.seed
    for match, place in ((report['final'], 1), (report.get('bronze'), 3)):
        if match:
            if entry is match['winner']:
                return place
            if entry is match['loser']:
                return place + 1
    # Без дополнительных матчей известен только диапазон мест выбывших.
    for _, matches in report['rounds']:
        if any(entry is match['loser'] for match in matches):
            return f'{len(matches) + 1}–{2 * len(matches)}'


def player_results(report):
    """Место и личные игры каждого спортсмена, включая участников пар."""
    if report.get('team_only'):
        return {}
    results = {}
    for row in report['rows']:
        place = _final_place(report, row)
        for player in row.players:
            results[player.slug] = place, list(numbered_games(player.games))

    # Финал уже включён в rounds.
    rounds = list(report['rounds'])
    if report.get('bronze'):
        rounds.append(('За 3-е место', [report['bronze']]))
    for title, matches in rounds:
        for match in matches:
            for side in match['sides']:
                for player, score in side['players']:
                    _, games = results[player.slug]
                    games.append((title, score))
    return results


def numbered_games(scores):
    for number, score in enumerate(scores, 1):
        yield f'Игра {number}', score
