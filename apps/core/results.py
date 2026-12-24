"""Результаты турниров и таблицы из подтверждённых протоколов."""

from collections import Counter

from django.urls import reverse

from .models import DivisionCode, StageCode, Tournament, TournamentType
from .protocol_import import saved_divisions

DIVISIONS = dict(DivisionCode.choices)


def result_articles(*, include_drafts=False):
    events = Tournament.objects.select_related('protocol', 'news').order_by('-starts_on', '-pk')
    if not include_drafts:
        events = events.filter(is_published=True)
    for event in events:
        protocol = getattr(event, 'protocol', None)
        article = getattr(event, 'news', None)
        published = article and article.is_published
        yield {
            'id': event.pk, 'protocol_id': protocol.pk if protocol else None,
            'published': event.is_published, 'ends_on': event.ends_on,
            'protocol_title': str(protocol) if include_drafts and protocol else None,
            'slug': f'tournament-{event.pk}', 'title': event.title, 'date': event.starts_on,
            'city': event.venue, 'format': event.format_label,
            'pdf_url': event.pdf_url, 'has_news': bool(published),
            'url': reverse('core:article', args=[article.pk]) if published else event.pdf_url,
        }


def _singles_report(protocol, division):
    groups = {group.code: group for group in saved_divisions(protocol)}
    group = groups.get(division)
    if not group or not group.players:
        return {}

    entries = {}
    for seed, player in enumerate(group.players, 1):
        entries[player.number] = {
            'seed': seed, 'total': player.total, 'average': player.average,
            'players': [{
                'pk': player.sportsman_id, 'name': f'{player.name.last_name} {player.name.first_name}',
                'grade': player.grade.label, 'games': player.games,
            }],
        }

    def fixture(match):
        sides = []
        for side in match:
            entry = entries[side.player.number]
            sides.append({
                'entry': entry, 'players': [(entry['players'][0], side.pins)],
                'score': side.pins, 'throws': side.throws,
            })
        winner = next(side for side in match if side.won)
        return {'sides': sides, 'winner': entries[winner.player.number]}

    rounds = []
    next_seeds = []
    # В Excel порядок матчей произвольный. Соединяем победителей с их следующим матчем.
    for code in (StageCode.FINAL, StageCode.SEMIFINAL, StageCode.QUARTERFINAL):
        if not group.stages.get(code):
            continue
        matches = [fixture(match) for match in group.stages[code]]
        if next_seeds:
            by_seed = {match['winner']['seed']: match for match in matches}
            matches = [by_seed[seed] for seed in next_seeds]
        next_seeds = [side['entry']['seed'] for match in matches for side in match['sides']]
        rounds.insert(0, (code.label, matches))
    bronze = group.stages.get(StageCode.BRONZE)
    return {
        'rows': list(entries.values()), 'rounds': rounds, 'cutoff': len(next_seeds),
        'final': rounds[-1][1][0] if rounds else None, 'bronze': fixture(bronze[0]) if bronze else None,
        'no_playoffs': [key for key in DIVISIONS if key not in groups or not groups[key].stages],
    }


def tournament_results(tournament, division):
    """Таблицы связанного протокола по реальным составам и результатам."""
    if not hasattr(tournament, 'protocol'):
        return {}
    if division not in DIVISIONS:
        division = DivisionCode.MEN
    if tournament.protocol.tournament_type == TournamentType.SINGLES:
        report = _singles_report(tournament.protocol, division)
        if report:
            return {
                'division': division, 'division_name': DIVISIONS[division], 'divisions': DIVISIONS,
                'report': report,
            }
    group = tournament.protocol.divisions.get(div=division)
    names = {}
    for member in group.members.select_related('sportsman').order_by('slot'):
        names.setdefault(member.result_no, []).append(member.sportsman)
    stages = {stage.code: stage for stage in group.stages.prefetch_related(
        'results__games', 'results__team_rounds',
    )}
    tables = []
    for code in (StageCode.QUALIFICATION, StageCode.QUARTERFINAL, StageCode.SEMIFINAL, StageCode.BRONZE, StageCode.FINAL):
        if code not in stages:
            continue
        rows = []
        for result in stages[code].results.all():
            games = {}
            for game in result.games.all():
                games[game.game_no] = games.get(game.game_no, 0) + game.pins
            rounds = sorted(result.team_rounds.all(), key=lambda row: row.round_no)
            series = [games[n] for n in sorted(games)] or [pins for r in rounds for pins in (r.pins_1, r.pins_2)]
            rows.append({
                'result': result, 'names': names.get(result.result_no), 'games': series,
                'rounds': rounds, 'points': sum(r.points or 0 for r in rounds) if rounds else None,
            })
        if code == StageCode.QUALIFICATION:
            points = {row['result'].result_no: row['points'] for row in rows}
            counts = Counter(points.values())

            def ranking(row):
                score = row['points']
                total = row['result'].official_total
                if score is None:
                    return total, row['games'][::-1]
                direct = 0
                if counts[score] == 2:
                    direct = next((r.points for r in row['rounds'] if points.get(r.opponent_no) == score), 0)
                return score, direct, total

            rows.sort(key=ranking, reverse=True)
        else:
            rows.sort(key=lambda row: (row['result'].match_no, row['result'].side))
        if rows:
            tables.append({'label': code.label, 'rows': rows, 'qualification': code == StageCode.QUALIFICATION})
    return {'division': division, 'divisions': DIVISIONS, 'tables': tables}
