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
            'title': event.title, 'date': event.starts_on,
            'city': event.venue,
            'pdf_url': event.pdf_url, 'has_news': bool(published),
            'url': reverse('core:article', args=[article.pk]) if published else event.pdf_url,
        }


def _report(group):
    entries = {}
    for seed, entry in enumerate(group.entries, 1):
        entries[entry.number] = {
            'seed': seed, 'total': entry.total, 'average': entry.average,
            'players': [{
                'pk': p.sportsman_id, 'name': f'{p.name.last_name} {p.name.first_name}',
                'grade': p.grade.label, 'games': p.games, 'total': p.total,
            } for p in entry.players],
        }

    def fixture(match):
        sides = []
        for side in match:
            entry = entries[side.entry.number]
            sides.append({
                'entry': entry, 'players': list(zip(entry['players'], side.scores, strict=True)),
                'score': side.pins, 'throws': side.throws,
            })
        winner = next(side for side in match if side.won)
        return {'sides': sides, 'winner': entries[winner.entry.number]}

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
    }


def _athlete_url(tournament, pk):
    if tournament.is_published:
        return reverse('core:athlete', args=[pk], query={'year': tournament.year})


def _report_data(tournament, report):
    # В матчах достаточно номера посева. Данные спортсмена передаём один раз.
    def match_data(match):
        return [{
            'seed': side['entry']['seed'], 'score': side['score'], 'throws': side['throws'],
            'won': side['entry'] == match['winner'], 'scores': [score for _, score in side['players']],
        } for side in match['sides']]

    rows = []
    for entry in report['rows']:
        players = [{
            'name': player['name'], 'grade': player['grade'], 'games': player['games'],
            'total': player['total'], 'url': _athlete_url(tournament, player['pk']),
        } for player in entry['players']]
        row = {'seed': entry['seed'], 'total': entry['total'], 'average': entry['average']}
        if len(players) == 1:
            row.update(players[0])
        else:
            row['players'] = players
        rows.append(row)
    return {
        'rows': rows, 'cutoff': report['cutoff'],
        'rounds': [{'title': title, 'matches': [match_data(m) for m in matches]} for title, matches in report['rounds']],
        'bronze': match_data(report['bronze']) if report['bronze'] else None,
    }


def _report_context(tournament, division):
    reports = {group.code: _report(group) for group in saved_divisions(tournament.protocol)}
    if not all(key in reports for key in DIVISIONS) or not any(r['rows'] for r in reports.values()):
        return None
    no_playoffs = [key for key, report in reports.items() if not report['rounds']]
    return {
        'report': reports[division], 'no_playoffs': no_playoffs,
        'has_playoffs': len(no_playoffs) < len(reports),
        'division_data': {key: _report_data(tournament, report) for key, report in reports.items()},
    }


REPORTS = {
    TournamentType.SINGLES: ('core/results/singles.html', _report_context),
    TournamentType.DOUBLES: ('core/results/doubles.html', _report_context),
}


def tournament_results(tournament, division):
    """Выбираем шаблон и данные новости по протоколу связанного турнира."""
    protocol = getattr(tournament, 'protocol', None)
    if not protocol:
        return 'core/detail.html', {}
    if division not in DIVISIONS:
        division = DivisionCode.MEN
    context = {'division': division, 'division_name': DIVISIONS[division], 'divisions': DIVISIONS}
    if protocol.tournament_type in REPORTS:
        template, prepare = REPORTS[protocol.tournament_type]
        report = prepare(tournament, division)
        if report is not None:
            return template, {**context, **report}
    # Общие таблицы для остальных форматов и старых неполных протоколов.
    groups = protocol.divisions.prefetch_related(
        'members__sportsman', 'stages__results__games', 'stages__results__team_rounds',
    )
    tables = {group.div: _division_tables(tournament, group) for group in groups}
    return 'core/detail.html', {**context, 'tables': tables[division], 'division_data': tables}


def _division_tables(tournament, group):
    names = {}
    for member in sorted(group.members.all(), key=lambda m: m.slot):
        names.setdefault(member.result_no, []).append({
            'name': str(member.sportsman), 'url': _athlete_url(tournament, member.sportsman_id),
        })
    stages = {stage.code: stage for stage in group.stages.all()}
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
            for row in rows:
                result = row.pop('result')
                row.update(match_no=result.match_no, total=result.official_total, outcome=result.get_outcome_display(),
                           place=result.final_place, rolof=result.rolof)
                row['rounds'] = [{'rolof_1': r.rolof_1, 'rolof_2': r.rolof_2} for r in row['rounds']]
            tables.append({'label': code.label, 'rows': rows, 'qualification': code == StageCode.QUALIFICATION})
    return tables
