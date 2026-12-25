"""Печатный протокол личных соревнований из подтверждённых результатов."""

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
    def __init__(self, tournament):
        super().__init__(format='A4')
        normal, bold = _fonts()
        self.add_font('FBKO', '', normal)
        self.add_font('FBKO', 'B', bold)
        self.set_margins(12, 10, 12)
        self.set_auto_page_break(True, margin=16)
        self.set_author('Федерация боулинга Калужской области')
        # Название протокола задаёт имя файла. В самом PDF выводим название турнира.
        self.set_title(tournament.title if tournament else 'Протокол личных соревнований')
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
        self.cell(90, 8, 'Личные соревнования')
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

    def _grid(self, widths):
        return self.table(
            col_widths=widths, headings_style=HEAD, line_height=4.2, padding=(.9, .8),
            text_align='CENTER', borders_layout='NONE',
        )

    def _qualification(self, players):
        self._section('Квалификация', '№ — место в квалификации     ·     Итог — место в турнире')
        with self._grid((10, 49, 23, 10, 10, 10, 10, 10, 10, 15, 17, 12)) as table:
            table.row(('№', 'Спортсмен', 'Разряд', '1', '2', '3', '4', '5', '6', 'Сумма', 'Сред.', 'Итог'))
            for seed, player in enumerate(players, 1):
                row = table.row(style=FontFace(fill_color=STRIPE) if seed % 2 == 0 else None)
                row.cell(str(seed))
                row.cell(_player_name(player), align='L')
                row.cell(player.grade.label if player.grade != Grade.NONE else '—')
                for game in player.games:
                    row.cell(str(game))
                row.cell(str(player.total), style=FontFace(emphasis='B'))
                row.cell(str(player.average).replace('.', ','))
                row.cell(str(player.place), style=HIGHLIGHT if player.place in (1, 2, 3) else None)

    def _playoffs(self, stages):
        if self.will_page_break(36):
            self.add_page()
        self.ln(4)
        self._section('Стыковые матчи', 'X — страйк     ·     Броски ролл-оффа не входят в сумму игр')
        with self._grid((34, 12, 55, 15, 42, 28)) as table:
            table.row(('Этап', 'Матч', 'Спортсмен', 'Игра', 'Ролл-офф', 'Исход'))
            for stage, matches in stages.items():
                label = 'За 3-е место' if stage == StageCode.BRONZE else stage.label
                for number, pair in enumerate(matches, 1):
                    style = FontFace(fill_color=STRIPE) if len(table.rows) % 4 == 1 else None
                    for index, side in enumerate(pair):
                        row = table.row(style=style)
                        if index == 0:
                            row.cell(label, rowspan=2)
                            row.cell(str(number), rowspan=2)
                        row.cell(_player_name(side.player), align='L')
                        row.cell(str(side.pins))
                        row.cell(side.throws or '—')
                        row.cell('Победа' if side.won else 'Поражение', style=HIGHLIGHT if side.won else None)

    def add_division(self, group):
        self.division = group.code.label
        self.add_page()
        self._qualification(group.players)
        if group.stages:
            self._playoffs(group.stages)


def results_pdf(protocol, divisions):
    pdf = _ProtocolPDF(protocol.tournament)
    for group in divisions:
        pdf.add_division(group)
    return bytes(pdf.output())
