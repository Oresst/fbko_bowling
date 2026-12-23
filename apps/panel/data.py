"""Демонстрационные записи панели. Импорт и метрики сервера не подключены."""

from datetime import date, timedelta

YEARS = (2027, 2026, 2025, 2024)

# Вымышленные записи за 30 дней. Файлов на диске нет.
BACKUPS = []
for offset in range(30):
    day = date(2026, 12, 23) - timedelta(days=offset)
    BACKUPS.append({
        'title': f'fbko_{day:%Y-%m-%d}.dump',
        'date': day,
        'size': (12680 - 57 * offset) * 1024,
    })

# Дата импорта, ключ турнира, опубликован ли этот вариант.
PROTOCOLS = [
    (date(2026, 12, 21), 'junior-new-year', False),
    (date(2026, 12, 20), 'junior-new-year', True),
    (date(2026, 11, 25), 'cup-first-stage', False),
    (date(2026, 11, 23), 'cup-first-stage', True),
    (date(2026, 11, 15), 'team-fives', True),
    (date(2026, 9, 27), 'autumn-pairs', True),
    (date(2025, 12, 21), 'winter-pairs', True),
]

RESOURCES = [
    {'name': 'Оперативная память', 'value': '5,2 ГБ', 'detail': 'свободно из 8 ГБ', 'used': 35},
    {'name': 'Диск', 'value': '72 ГБ', 'detail': 'свободно из 120 ГБ', 'used': 40},
    {'name': 'Процессор', 'value': '18 %', 'detail': 'загрузка 4 ядер', 'used': 18},
]
