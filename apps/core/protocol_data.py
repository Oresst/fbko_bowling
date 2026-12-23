"""Спортсмены и результаты демонстрационных турниров ФБКО."""

from typing import NamedTuple


class Athlete(NamedTuple):
    name: str
    grade: str
    city: str
    division: str


ATHLETES = {
    'aleksandr-belov': Athlete('Александр Белов', 'КМС', 'Обнинск', 'men'),
    'aleksey-lugov': Athlete('Алексей Лугов', 'КМС', 'Калуга', 'men'),
    'aleksey-orlov': Athlete('Алексей Орлов', 'КМС', 'Калуга', 'men'),
    'alisa-melnikova': Athlete('Алиса Мельникова', '', '', 'women'),
    'andrey-leskov': Athlete('Андрей Лесков', 'I', 'Обнинск', 'men'),
    'anna-belova': Athlete('Анна Белова', 'КМС', 'Обнинск', 'women'),
    'anton-ryabinin': Athlete('Антон Рябинин', 'КМС', 'Обнинск', 'men'),
    'arina-olkhova': Athlete('Арина Ольхова', 'I', 'Малоярославец', 'women'),
    'arseniy-dubov': Athlete('Арсений Дубов', 'КМС', 'Обнинск', 'men'),
    'arseniy-olkhov': Athlete('Арсений Ольхов', 'I', 'Малоярославец', 'men'),
    'artur-lisov': Athlete('Артур Лисов', 'II', 'Малоярославец', 'men'),
    'artyom-klenov': Athlete('Артём Кленов', 'II', 'Калуга', 'men'),
    'artyom-zimov': Athlete('Артём Зимов', 'КМС', 'Обнинск', 'men'),
    'boris-maltsev': Athlete('Борис Мальцев', 'III', 'Калуга', 'men'),
    'boris-prudov': Athlete('Борис Прудов', 'II', 'Малоярославец', 'men'),
    'daniil-venev': Athlete('Даниил Венев', 'КМС', 'Калуга', 'men'),
    'danil-gromov': Athlete('Данил Громов', 'I', 'Калуга', 'men'),
    'darya-klenova': Athlete('Дарья Кленова', 'II', 'Калуга', 'women'),
    'denis-vetrov': Athlete('Денис Ветров', 'I', 'Калуга', 'men'),
    'denis-yasnov': Athlete('Денис Яснов', 'III', 'Малоярославец', 'men'),
    'dmitriy-zhdanov': Athlete('Дмитрий Жданов', 'III', 'Малоярославец', 'men'),
    'egor-grach': Athlete('Егор Грач', 'КМС', 'Малоярославец', 'men'),
    'egor-nemov': Athlete('Егор Немов', 'II', 'Малоярославец', 'men'),
    'elena-sokolova': Athlete('Елена Соколова', 'КМС', 'Малоярославец', 'women'),
    'fyodor-nivin': Athlete('Фёдор Нивин', 'II', 'Малоярославец', 'men'),
    'georgiy-ryzhov': Athlete('Георгий Рыжов', 'III', 'Малоярославец', 'men'),
    'gleb-zorev': Athlete('Глеб Зорев', 'II', 'Малоярославец', 'men'),
    'igor-minin': Athlete('Игорь Минин', 'КМС', 'Калуга', 'men'),
    'ilya-polyantsev': Athlete('Илья Полянцев', 'II', 'Калуга', 'men'),
    'ilya-savin': Athlete('Илья Савин', 'КМС', 'Обнинск', 'men'),
    'inna-mishina': Athlete('Инна Мишина', 'I', 'Калуга', 'women'),
    'ivan-kruglov': Athlete('Иван Круглов', 'II', 'Калуга', 'men'),
    'ivan-svetlov': Athlete('Иван Светлов', 'КМС', 'Калуга', 'men'),
    'katerina-vetrova': Athlete('Катерина Ветрова', 'МС', 'Калуга', 'women'),
    'kirill-vetrov': Athlete('Кирилл Ветров', 'МС', 'Калуга', 'men'),
    'kirill-zorin': Athlete('Кирилл Зорин', '', '', 'men'),
    'lada-makeeva': Athlete('Лада Макеева', 'II', 'Обнинск', 'women'),
    'leonid-makeev': Athlete('Леонид Макеев', 'II', 'Обнинск', 'men'),
    'leonid-volzhin': Athlete('Леонид Волжин', 'II', 'Калуга', 'men'),
    'maksim-berestov': Athlete('Максим Берестов', 'I', 'Малоярославец', 'men'),
    'maksim-rechkin': Athlete('Максим Речкин', 'III', 'Обнинск', 'men'),
    'mariya-nosova': Athlete('Мария Носова', '', '', 'women'),
    'mariya-selina': Athlete('Мария Селина', 'II', 'Обнинск', 'women'),
    'matvey-demin': Athlete('Матвей Демин', 'I', 'Обнинск', 'men'),
    'matvey-sosnov': Athlete('Матвей Соснов', 'КМС', 'Обнинск', 'men'),
    'mikhail-klenov': Athlete('Михаил Кленов', 'II', 'Обнинск', 'men'),
    'mikhail-sokolov': Athlete('Михаил Соколов', 'КМС', 'Малоярославец', 'men'),
    'miron-rassvetov': Athlete('Мирон Рассветов', 'КМС', 'Малоярославец', 'men'),
    'nikita-shmelyov': Athlete('Никита Шмелёв', 'I', 'Калуга', 'men'),
    'nikita-tsvetkov': Athlete('Никита Цветков', 'I', 'Обнинск', 'men'),
    'nina-tsvetkova': Athlete('Нина Цветкова', 'I', 'Обнинск', 'women'),
    'oleg-mirnyy': Athlete('Олег Мирный', 'II', 'Малоярославец', 'men'),
    'oleg-zimin': Athlete('Олег Зимин', 'I', 'Обнинск', 'men'),
    'olga-zorina': Athlete('Ольга Зорина', 'III', 'Калуга', 'women'),
    'pavel-mezentsev': Athlete('Павел Мезенцев', 'КМС', 'Обнинск', 'men'),
    'pavel-safonov': Athlete('Павел Сафонов', 'I', 'Малоярославец', 'men'),
    'polina-prudova': Athlete('Полина Прудова', 'II', 'Малоярославец', 'women'),
    'pyotr-mishin': Athlete('Пётр Мишин', 'I', 'Калуга', 'men'),
    'roman-vlasov': Athlete('Роман Власов', 'МС', 'Калуга', 'men'),
    'ruslan-serov': Athlete('Руслан Серов', 'МС', 'Обнинск', 'men'),
    'ruslan-vostrov': Athlete('Руслан Востров', 'МС', 'Калуга', 'men'),
    'semyon-chernov': Athlete('Семён Чернов', 'II', 'Малоярославец', 'men'),
    'semyon-lunev': Athlete('Семён Лунев', 'КМС', 'Малоярославец', 'men'),
    'sergey-polevoy': Athlete('Сергей Полевой', 'I', 'Обнинск', 'men'),
    'sergey-selin': Athlete('Сергей Селин', 'II', 'Обнинск', 'men'),
    'sergey-voronov': Athlete('Сергей Воронов', 'II', 'Обнинск', 'men'),
    'stanislav-teplov': Athlete('Станислав Теплов', 'I', 'Обнинск', 'men'),
    'stepan-borov': Athlete('Степан Боров', 'КМС', 'Калуга', 'men'),
    'stepan-mokhov': Athlete('Степан Мохов', 'II', 'Обнинск', 'men'),
    'svetlana-luneva': Athlete('Светлана Лунева', 'КМС', 'Малоярославец', 'women'),
    'valeriy-brusov': Athlete('Валерий Брусов', 'I', 'Калуга', 'men'),
    'valeriya-brusova': Athlete('Валерия Брусова', 'I', 'Калуга', 'women'),
    'vasilisa-berestova': Athlete('Василиса Берестова', 'КМС', 'Малоярославец', 'women'),
    'vasiliy-berestov': Athlete('Василий Берестов', 'КМС', 'Малоярославец', 'men'),
    'vera-klimova': Athlete('Вера Климова', 'МС', 'Калуга', 'women'),
    'viktor-klimov': Athlete('Виктор Климов', 'МС', 'Калуга', 'men'),
    'viktor-ryabtsev': Athlete('Виктор Рябцев', 'I', 'Калуга', 'men'),
    'vladimir-zorin': Athlete('Владимир Зорин', 'III', 'Калуга', 'men'),
    'vladislav-ozerov': Athlete('Владислав Озеров', 'III', 'Калуга', 'men'),
    'yaroslav-grachev': Athlete('Ярослав Грачев', 'III', 'Обнинск', 'men'),
    'yaroslav-kalinin': Athlete('Ярослав Калинин', 'I', 'Калуга', 'men'),
    'zakhar-eltsov': Athlete('Захар Ельцов', 'I', 'Малоярославец', 'men'),
    'zhanna-gracheva': Athlete('Жанна Грачева', 'III', 'Обнинск', 'women'),
}

MEN_SINGLES = [
    ('roman-vlasov', (213, 169, 221, 179, 191, 199)),
    ('ilya-savin', (161, 210, 178, 213, 182, 186)),
    ('aleksey-orlov', (192, 157, 168, 191, 204, 183)),
    ('denis-vetrov', (179, 174, 170, 176, 205, 174)),
    ('anton-ryabinin', (126, 183, 213, 185, 173, 182)),
    ('maksim-berestov', (169, 195, 146, 193, 161, 194)),
    ('ivan-kruglov', (187, 160, 186, 181, 177, 166)),
    ('andrey-leskov', (181, 196, 172, 197, 162, 143)),
    ('gleb-zorev', (170, 181, 135, 232, 156, 170)),
    ('yaroslav-kalinin', (184, 138, 187, 204, 135, 194)),
    ('pavel-mezentsev', (157, 201, 191, 170, 141, 171)),
    ('egor-nemov', (170, 171, 166, 193, 182, 144)),
    ('boris-maltsev', (181, 191, 182, 142, 170, 157)),
    ('stepan-mokhov', (170, 175, 170, 145, 188, 168)),
    ('dmitriy-zhdanov', (166, 184, 160, 161, 142, 193)),
    ('ruslan-vostrov', (127, 167, 172, 177, 176, 173)),
    ('arseniy-dubov', (164, 166, 151, 194, 140, 175)),
    ('miron-rassvetov', (132, 186, 149, 171, 176, 175)),
    ('viktor-ryabtsev', (150, 149, 168, 180, 198, 139)),
    ('matvey-sosnov', (137, 171, 192, 175, 134, 171)),
    ('zakhar-eltsov', (164, 204, 129, 171, 147, 141)),
    ('leonid-volzhin', (140, 146, 122, 182, 188, 171)),
    ('stanislav-teplov', (134, 144, 180, 169, 155, 166)),
    ('semyon-chernov', (150, 153, 139, 168, 185, 135)),
    ('nikita-shmelyov', (212, 133, 164, 142, 132, 144)),
    ('artyom-zimov', (156, 142, 175, 124, 156, 170)),
    ('fyodor-nivin', (154, 136, 174, 154, 143, 143)),
    ('vladislav-ozerov', (136, 137, 144, 152, 102, 119)),
    ('mikhail-klenov', (127, 145, 126, 128, 123, 117)),
    ('georgiy-ryzhov', (154, 116, 123, 106, 135, 126)),
]

MEN_DOUBLES = [
    (
        ('viktor-klimov', (180, 231, 236, 182, 189, 191)),
        ('igor-minin', (153, 187, 173, 160, 200, 148)),
    ),
    (
        ('aleksandr-belov', (188, 170, 167, 168, 212, 180)),
        ('oleg-zimin', (176, 170, 164, 178, 211, 204)),
    ),
    (
        ('mikhail-sokolov', (191, 191, 218, 190, 159, 139)),
        ('pavel-safonov', (190, 150, 211, 183, 153, 178)),
    ),
    (
        ('artyom-klenov', (189, 201, 218, 191, 159, 192)),
        ('danil-gromov', (150, 181, 180, 161, 170, 158)),
    ),
    (
        ('sergey-selin', (196, 187, 192, 238, 159, 217)),
        ('matvey-demin', (129, 166, 144, 156, 174, 163)),
    ),
    (
        ('vasiliy-berestov', (159, 156, 162, 212, 180, 151)),
        ('artur-lisov', (168, 133, 250, 202, 170, 156)),
    ),
    (
        ('vladimir-zorin', (162, 184, 124, 181, 207, 223)),
        ('ilya-polyantsev', (126, 189, 176, 142, 182, 160)),
    ),
    (
        ('yaroslav-grachev', (142, 182, 171, 182, 179, 201)),
        ('ruslan-serov', (165, 138, 182, 142, 180, 187)),
    ),
    (
        ('semyon-lunev', (149, 162, 178, 159, 158, 191)),
        ('egor-grach', (194, 193, 166, 158, 143, 193)),
    ),
    (
        ('pyotr-mishin', (145, 168, 208, 195, 180, 187)),
        ('daniil-venev', (169, 181, 123, 162, 141, 181)),
    ),
    (
        ('nikita-tsvetkov', (109, 200, 138, 156, 135, 104)),
        ('sergey-voronov', (213, 180, 217, 236, 160, 160)),
    ),
    (
        ('arseniy-olkhov', (138, 183, 175, 146, 226, 150)),
        ('oleg-mirnyy', (150, 118, 168, 184, 152, 157)),
    ),
    (
        ('valeriy-brusov', (151, 161, 135, 190, 127, 178)),
        ('aleksey-lugov', (177, 196, 156, 156, 156, 157)),
    ),
    (
        ('leonid-makeev', (132, 156, 170, 144, 163, 201)),
        ('maksim-rechkin', (172, 157, 134, 142, 162, 159)),
    ),
    (
        ('boris-prudov', (145, 132, 161, 176, 143, 140)),
        ('denis-yasnov', (145, 166, 132, 159, 157, 161)),
    ),
    (
        ('kirill-vetrov', (126, 165, 160, 149, 136, 132)),
        ('ivan-svetlov', (161, 168, 160, 165, 130, 141)),
    ),
]

WOMEN_SINGLES = [
    ('vera-klimova', (182, 203, 195, 188, 219, 196)),
    ('anna-belova', (201, 188, 171, 209, 195, 193)),
    ('elena-sokolova', (197, 200, 187, 176, 183, 199)),
    ('darya-klenova', (209, 173, 180, 193, 177, 201)),
    ('mariya-selina', (189, 187, 192, 198, 159, 194)),
    ('vasilisa-berestova', (179, 196, 162, 202, 180, 187)),
    ('olga-zorina', (162, 184, 164, 181, 207, 183)),
    ('zhanna-gracheva', (142, 182, 181, 182, 179, 201)),
    ('svetlana-luneva', (159, 162, 178, 169, 158, 191)),
    ('inna-mishina', (145, 178, 188, 195, 170, 179)),
    ('nina-tsvetkova', (169, 200, 138, 156, 165, 174)),
    ('arina-olkhova', (138, 183, 175, 146, 196, 150)),
    ('valeriya-brusova', (151, 161, 135, 190, 157, 178)),
    ('lada-makeeva', (132, 156, 170, 144, 163, 191)),
    ('polina-prudova', (145, 152, 161, 176, 143, 140)),
    ('katerina-vetrova', (146, 165, 160, 149, 136, 132)),
]

WOMEN_DOUBLES = [
    (
        ('vera-klimova', (236, 182, 189, 191, 180, 231)),
        ('darya-klenova', (218, 191, 159, 192, 189, 201)),
    ),
    (
        ('anna-belova', (167, 168, 212, 180, 188, 170)),
        ('mariya-selina', (192, 238, 159, 217, 196, 187)),
    ),
    (
        ('elena-sokolova', (218, 190, 159, 139, 191, 191)),
        ('vasilisa-berestova', (162, 212, 180, 151, 159, 156)),
    ),
    (
        ('olga-zorina', (124, 181, 207, 223, 162, 184)),
        ('inna-mishina', (208, 195, 180, 187, 145, 168)),
    ),
    (
        ('zhanna-gracheva', (171, 182, 179, 201, 142, 182)),
        ('nina-tsvetkova', (138, 156, 135, 104, 109, 200)),
    ),
    (
        ('svetlana-luneva', (178, 159, 158, 191, 149, 162)),
        ('arina-olkhova', (175, 146, 226, 150, 138, 183)),
    ),
    (
        ('valeriya-brusova', (135, 190, 127, 178, 151, 161)),
        ('katerina-vetrova', (160, 149, 136, 132, 126, 165)),
    ),
    (
        ('lada-makeeva', (170, 144, 163, 201, 132, 156)),
        ('polina-prudova', (161, 176, 143, 140, 145, 132)),
    ),
]

# Личные результаты из архивного PDF. Указаны итоговое место, серия квалификации и стыковые матчи.
ARCHIVE_GAMES = {
    'regional-final-2024': {
        'maksim-berestov': (1, (229, 237, 234, 200, 231, 224), [('1/4 финала', 225), ('1/2 финала', 224), ('Финал', 215)]),
        'ilya-savin': (2, (233, 193, 237, 232, 174, 209), [('1/4 финала', 207), ('1/2 финала', 212), ('Финал', 209)]),
        'andrey-leskov': ('5–8', (221, 194, 200, 156, 233, 236), [('1/4 финала', 193)]),
        'ruslan-vostrov': (4, (190, 220, 184, 183, 231, 232), [('1/4 финала', 191), ('1/2 финала', 201), ('За 3-е место', 186)]),
        'denis-vetrov': ('5–8', (208, 234, 219, 168, 180, 210), [('1/4 финала', 187)]),
        'artyom-zimov': (3, (230, 146, 215, 227, 210, 189), [('1/4 финала', 195), ('1/2 финала', 196), ('За 3-е место', 197)]),
        'aleksey-orlov': ('5–8', (172, 222, 235, 204, 186, 194), [('1/4 финала', 192)]),
        'zakhar-eltsov': ('5–8', (200, 218, 174, 202, 208, 196), [('1/4 финала', 210)]),
        'boris-maltsev': (9, (194, 219, 155, 183, 224, 218), []),
        'sergey-polevoy': (10, (217, 154, 212, 164, 210, 230), []),
        'stanislav-teplov': (11, (176, 158, 213, 225, 234, 173), []),
        'anton-ryabinin': (12, (231, 183, 207, 150, 234, 167), []),
        'fyodor-nivin': (13, (235, 233, 222, 150, 156, 170), []),
        'stepan-borov': (14, (154, 217, 212, 218, 221, 144), []),
        'dmitriy-zhdanov': (15, (188, 204, 217, 221, 159, 174), []),
        'arseniy-dubov': (16, (200, 162, 228, 230, 157, 183), []),
        'roman-vlasov': (17, (201, 164, 234, 215, 179, 166), []),
        'egor-nemov': (18, (143, 174, 205, 181, 213, 231), []),
        'nikita-shmelyov': (19, (163, 206, 169, 181, 186, 237), []),
        'yaroslav-kalinin': (20, (182, 195, 194, 181, 213, 168), []),
        'vladislav-ozerov': (21, (148, 207, 157, 167, 222, 219), []),
        'mikhail-klenov': (22, (152, 205, 163, 171, 203, 215), []),
        'leonid-volzhin': (23, (225, 194, 166, 150, 179, 179), []),
        'semyon-chernov': (24, (208, 153, 204, 168, 166, 190), []),
        'georgiy-ryzhov': (25, (234, 162, 161, 152, 157, 220), []),
        'viktor-ryabtsev': (26, (141, 160, 197, 231, 171, 185), []),
        'pavel-mezentsev': (27, (193, 170, 167, 146, 236, 169), []),
        'miron-rassvetov': (28, (167, 215, 228, 149, 153, 163), []),
        'gleb-zorev': (29, (158, 182, 190, 183, 185, 166), []),
        'matvey-sosnov': (30, (170, 151, 166, 177, 171, 229), []),
        'ivan-kruglov': (31, (159, 209, 168, 193, 148, 185), []),
        'stepan-mokhov': (32, (170, 171, 200, 187, 158, 166), []),
    },
}

# Тур состоит из встреч (номер первой пятёрки, номер второй, игры первой, игры второй).
# В стыках порядок такой: 1–4, 2–3, финал. При ничьей добавляются две серии бросков.
FIVES = {
    'men': {
        'rosters': [
            ('roman-vlasov', 'ivan-kruglov', 'boris-maltsev', 'viktor-ryabtsev', 'nikita-shmelyov'),
            ('ilya-savin', 'andrey-leskov', 'stepan-mokhov', 'matvey-sosnov', 'artyom-zimov'),
            ('aleksey-orlov', 'gleb-zorev', 'dmitriy-zhdanov', 'zakhar-eltsov', 'fyodor-nivin'),
            ('denis-vetrov', 'yaroslav-kalinin', 'ruslan-vostrov', 'leonid-volzhin', 'vladislav-ozerov'),
            ('anton-ryabinin', 'pavel-mezentsev', 'arseniy-dubov', 'stanislav-teplov', 'mikhail-klenov'),
            ('maksim-berestov', 'egor-nemov', 'miron-rassvetov', 'semyon-chernov', 'georgiy-ryzhov'),
        ],
        'tours': [
            [(1, 6, (206, 191), (174, 180)), (2, 5, (191, 184), (191, 162)), (3, 4, (213, 176), (191, 198))],
            [(1, 5, (188, 201), (173, 194)), (6, 4, (162, 202), (189, 185)), (2, 3, (196, 171), (181, 207))],
            [(1, 4, (192, 189), (210, 195)), (5, 3, (197, 182), (179, 187)), (6, 2, (180, 161), (192, 178))],
            [(1, 3, (201, 188), (189, 211)), (4, 2, (173, 183), (185, 166)), (5, 6, (165, 171), (186, 183))],
            [(1, 2, (216, 179), (192, 186)), (3, 6, (199, 205), (152, 166)), (4, 5, (193, 172), (175, 198))],
        ],
        'playoffs': [
            ((206, 172), (180, 201), ('X98X9', '98X89')),
            ((198, 211), (177, 195)),
            ((191, 213), (208, 186), ('9X8XX', 'X99X8')),
        ],
    },
    'women': {
        'rosters': [
            ('vera-klimova', 'darya-klenova', 'olga-zorina', 'inna-mishina', 'valeriya-brusova'),
            ('anna-belova', 'mariya-selina', 'zhanna-gracheva', 'nina-tsvetkova', 'lada-makeeva'),
            ('elena-sokolova', 'vasilisa-berestova', 'svetlana-luneva', 'arina-olkhova', 'polina-prudova'),
        ],
        'tours': [
            [(1, 2, (197, 185), (179, 191))],
            [(2, 3, (182, 203), (181, 175))],
            [(3, 1, (172, 190), (187, 198))],
        ],
    },
}
