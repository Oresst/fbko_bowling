"""Личная статистика только по играм из опубликованных турниров."""

from decimal import Decimal, ROUND_HALF_UP
from itertools import groupby

from django.db.models import Count, F, Max, Min, Sum
from django.urls import reverse

from .models import Game, Grade, StageCode, TournamentType
from .models.results import STAGE_LEVEL


def _average(total, count):
    return (Decimal(total) / count).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)


def published_games():
    return Game.objects.filter(
        member__division__protocol__tournament__is_published=True,
    ).exclude(member__division__protocol__tournament_type=TournamentType.FIVES)


def seasons(games):
    years = games.order_by('-member__division__protocol__tournament__year__year').values_list(
        'member__division__protocol__tournament__year__year', flat=True,
    ).distinct()
    return [str(year) for year in years]


def standings(year, division=None):
    if not year:
        return []
    games = published_games().filter(member__division__protocol__tournament__year__year=year)
    if division:
        games = games.filter(member__division__div=division)
    rows = games.values(
        division=F('member__division__div'),
        athlete_id=F('member__sportsman_id'), first_name=F('member__sportsman__first_name'),
        last_name=F('member__sportsman__last_name'), grade=F('member__sportsman__grade'),
    ).annotate(
        total=Sum('pins'), game_count=Count('id'), tournament_count=Count('member_id', distinct=True),
        best=Max('pins'), worst=Min('pins'),
    ).order_by('-total', 'first_name', 'last_name', 'athlete_id')
    for row in rows:
        row['average'] = _average(row['total'], row['game_count'])
        row['grade'] = Grade(row['grade']).label if row['grade'] else ''
    return rows


def athlete_season(games, year):
    games = games.filter(member__division__protocol__tournament__year__year=year).select_related(
        'member__division__protocol__tournament__news', 'stage_result__stage',
    ).order_by('-member__division__protocol__tournament__starts_on', '-member_id')
    tournaments = []
    scores = []
    for _, group in groupby(games, key=lambda game: game.member_id):
        series = sorted(group, key=lambda game: (STAGE_LEVEL[game.stage_result.stage.code], game.game_no))
        division = series[0].member.division
        event = division.protocol.tournament
        news = getattr(event, 'news', None)
        url = event.pdf_url
        if news and news.is_published:
            url = reverse('core:article', args=[news.pk], query={'division': division.div})
        details = []
        for game in series:
            stage = StageCode(game.stage_result.stage.code)
            label = f'Игра {game.game_no}' if stage == StageCode.QUALIFICATION else stage.label
            details.append((label, game.pins))
        points = [game.pins for game in series]
        scores.extend(points)
        tournaments.append({
            'title': event.title, 'city': event.venue, 'date': event.starts_on, 'url': url,
            'format': division.protocol.get_tournament_type_display(), 'games': details,
            'place': series[-1].stage_result.final_place, 'best': max(points),
            'total': sum(points), 'average': _average(sum(points), len(points)),
        })
    return {
        'tournaments': tournaments, 'total': sum(scores), 'game_count': len(scores),
        'average': _average(sum(scores), len(scores)), 'best': max(scores), 'worst': min(scores),
    }
