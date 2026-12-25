"""Печатный протокол соревнований из подтверждённых результатов."""

from pathlib import Path

from fpdf import FPDF, FontFace

from .models import Grade, StageCode

INK = (15, 35, 48)
MUTED = (72, 93, 105)
ORANGE = (255, 90, 43)
STRIPE = (239, 244, 246)
HEAD = FontFace(emphasis='B', size_pt=8, color=(255, 255, 255), fill_color=INK)
HIGHLIGHT = FontFace(emphasis='B', color=(155, 48, 15), fill_color=(255, 236, 225))


def _fonts():
    # В Docker шрифты устанавливаются вместе с образом. При локальном запуске на macOS есть Arial.
    for folder, normal, bold in (
        ('/usr/share/fonts/truetype/dejavu', 'DejaVuSans.ttf', 'DejaVuSans-Bold.ttf'),
        ('/System/Library/Fonts/Supplemental', 'Arial.ttf', 'Arial Bold.ttf'),
        ('C:/Windows/Fonts', 'arial.ttf', 'arialbd.ttf'),
    ):
        paths = Path(folder) / normal, Path(folder) / bold
        if all(path.is_file() for path in paths):
            return paths
    raise FileNotFoundError('Для генерации протокола установите шрифты DejaVu Sans.')


def _player_name(player):
    return f'{player.name.last_name} {player.name.first_name}'


class _ProtocolPDF(FPDF):
    def __init__(self, protocol):
        tournament = protocol.tournament
        self.doubles = protocol.team_size == 2
        super().__init__(format='A4')
        normal, bold = _fonts()
        self.add_font('FBKO', '', normal)
        self.add_font('FBKO', 'B', bold)
        self.set_margins(12, 10, 12)
        self.set_auto_page_break(True, margin=16)
        self.set_author('Федерация боулинга Калужской области')
        # Название протокола задаёт имя файла. В самом PDF выводим название турнира.
        default = 'Протокол парных соревнований' if self.doubles else 'Протокол личных соревнований'
        self.set_title(tournament.title if tournament else default)
        self.event_info = ''
        if tournament:
            dates = tournament.starts_on.strftime('%d.%m.%Y')
            if tournament.starts_on != tournament.ends_on:
                dates += tournament.ends_on.strftime(' – %d.%m.%Y')
            self.event_info = f'{dates}  ·  {tournament.venue}'

    def header(self):
        self.set_fill_color(*ORANGE)
        self.circle(16, 14, 4, style='F')
        self.set_fill_color(*INK)
        for x, y in ((15, 12.6), (16.7, 12.3), (16, 14)):
            self.circle(x, y, .55, style='F')
        self.set_text_color(*INK)
        self.set_font('FBKO', 'B', 10)
        self.set_x(22)
        self.cell(19, 8, 'ФБКО')
        self.set_font('FBKO', '', 9)
        self.cell(90, 8, 'Парные соревнования' if self.doubles else 'Личные соревнования')
        self.set_font('FBKO', 'B', 11)
        self.cell(0, 8, self.division, align='R')
        self.ln(10)
        self.set_font('FBKO', 'B', 16)
        self.multi_cell(0, 7, self.title, align='L', new_x='LMARGIN')
        if self.event_info:
            self.set_font('FBKO', '', 9)
            self.multi_cell(0, 5, self.event_info, align='L', new_x='LMARGIN')
        self.ln(3)

    def footer(self):
        self.set_y(-13)
        self.set_draw_color(198, 211, 217)
        self.line(self.l_margin, self.y, self.w - self.r_margin, self.y)
        self.set_text_color(*MUTED)
        self.set_font('FBKO', '', 8)
        self.cell(140, 8, self.author)
        self.cell(0, 8, f'{self.page_no()} / {{nb}}', align='R')

    def _section(self, title, note):
        self.set_font('FBKO', 'B', 11)
        self.cell(65, 9, title)
        self.set_font('FBKO', '', 8)
        self.set_text_color(*MUTED)
        self.cell(0, 9, note, align='R', new_x='LMARGIN', new_y='NEXT')
        self.set_text_color(*INK)
        self.set_font('FBKO', '', 9)

    def _grid(self, widths, *, compact=False):
        return self.table(
            col_widths=widths, headings_style=HEAD, line_height=3.7 if compact else 4.2,
            padding=(.45, .6) if compact else (.9, .8),
            text_align='CENTER', borders_layout='NONE',
        )

    def _qualification(self, entries):
        self._section('Квалификация', '№ — место в квалификации     ·     Итог — место в турнире')
        if self.doubles:
            self.set_font('FBKO', '', 8)
            widths = (8, 43, 22, 9, 9, 9, 9, 9, 9, 14, 15, 17, 12)
            totals = ('Лично', 'Пара', 'Сред.', 'Итог')
        else:
            widths = (10, 49, 23, 10, 10, 10, 10, 10, 10, 15, 17, 12)
            totals = ('Сумма', 'Сред.', 'Итог')
        with self._grid(widths, compact=self.doubles) as table:
            table.row(('№', 'Спортсмен', 'Разряд', '1', '2', '3', '4', '5', '6', *totals))
            for seed, entry in enumerate(entries, 1):
                size = len(entry.players)
                style = FontFace(fill_color=STRIPE) if seed % 2 == 0 else None
                for index, player in enumerate(entry.players):
                    row = table.row(style=style)
                    if not index:
                        row.cell(str(seed), rowspan=size)
                    row.cell(_player_name(player), align='L')
                    row.cell(player.grade.label if player.grade != Grade.NONE else '—')
                    for game in player.games:
                        row.cell(str(game))
                    if self.doubles:
                        row.cell(str(player.total))
                    if not index:
                        row.cell(str(entry.total), rowspan=size, style=FontFace(emphasis='B'))
                        row.cell(str(entry.average).replace('.', ','), rowspan=size)
                        row.cell(str(entry.place), rowspan=size, style=HIGHLIGHT if entry.place in (1, 2, 3) else None)

    def _playoffs(self, stages):
        # Для пар держим все этапы на одной странице, когда это возможно.
        if self.will_page_break(24 + 24 * sum(map(len, stages.values())) if self.doubles else 36):
            self.add_page()
        self.ln(4)
        self._section('Стыковые матчи', 'X — страйк     ·     Броски ролл-оффа не входят в сумму игр')
        if self.doubles:
            widths = (29, 12, 51, 13, 16, 37, 28)
            scores = ('Игра', 'Пара')
        else:
            widths = (34, 12, 55, 15, 42, 28)
            scores = ('Игра',)
        with self._grid(widths) as table:
            table.row(('Этап', 'Матч', 'Спортсмен', *scores, 'Ролл-офф', 'Исход'))
            for stage, matches in stages.items():
                label = 'За 3-е место' if stage == StageCode.BRONZE else stage.label
                for number, pair in enumerate(matches, 1):
                    size = len(pair[0].scores)
                    style = FontFace(fill_color=STRIPE) if len(table.rows) % (4 * size) == 1 else None
                    for index, side in enumerate(pair):
                        for slot, (player, score) in enumerate(side.games):
                            row = table.row(style=style)
                            if index == slot == 0:
                                row.cell(label, rowspan=2 * size)
                                row.cell(str(number), rowspan=2 * size)
                            row.cell(_player_name(player), align='L')
                            row.cell(str(score))
                            if slot == 0:
                                if self.doubles:
                                    row.cell(str(side.pins), rowspan=size, style=FontFace(emphasis='B'))
                                row.cell(side.throws or '—', rowspan=size)
                                row.cell('Победа' if side.won else 'Поражение', rowspan=size,
                                         style=HIGHLIGHT if side.won else None)

    def add_division(self, group):
        self.division = group.code.label
        self.add_page()
        self._qualification(group.entries)
        if group.stages:
            self._playoffs(group.stages)


def results_pdf(protocol, divisions):
    pdf = _ProtocolPDF(protocol)
    for group in divisions:
        pdf.add_division(group)
    return bytes(pdf.output())
