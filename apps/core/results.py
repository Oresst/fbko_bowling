"""Демонстрационные протоколы календаря и опубликованные турниры."""

from collections import Counter
from datetime import date

from django.urls import reverse

from . import content, protocols
from .models import StageCode, Tournament


def demo_results():
    for event in content.EVENTS:
        key = event['slug']
        if key in protocols.REPORTS or key in content.RESULTS:
            yield {**event, 'protocol': f'protocols/{key}.pdf', 'has_table': True}
    for key, title, day, city, kind in [
        ('summer-league', 'Летняя клубная лига', date(2025, 8, 23), 'Калуга', 'Командный зачёт'),
        ('regional-final-2024', 'Финал Кубка области', date(2024, 12, 8), 'Калуга', 'Личный зачёт'),
        ('student-league', 'Студенческий турнир', date(2024, 5, 19), 'Обнинск', 'Командный зачёт'),
    ]:
        yield {
            'slug': key, 'title': title, 'date': day, 'city': city, 'format': kind,
            'protocol': f'protocols/{key}.pdf', 'has_table': False,
        }


def result_articles():
    for event in demo_results():
        yield {**event, 'url': reverse('core:report', args=[event['slug']])}
    for event in Tournament.objects.filter(is_published=True).select_related('protocol', 'news'):
        article = getattr(event, 'news', None)
        published = article and article.is_published
        yield {
            'slug': f'tournament-{event.pk}', 'title': event.title, 'date': event.starts_on,
            'city': event.venue, 'format': event.protocol.get_tournament_type_display(),
            'pdf_url': event.pdf_url, 'has_table': bool(published),
            'url': reverse('core:article', args=[article.pk]) if published else event.pdf_url,
        }


def tournament_results(tournament, division):
    """Таблицы связанного протокола по реальным составам и результатам."""
    if division not in protocols.DIVISIONS:
        division = 'men'
    group = tournament.protocol.divisions.get(div=division)
    names = {}
    for member in group.members.select_related('sportsman').order_by('slot'):
        names.setdefault(member.result_no, []).append(str(member.sportsman))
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
    return {'division': division, 'divisions': protocols.DIVISIONS, 'tables': tables}
