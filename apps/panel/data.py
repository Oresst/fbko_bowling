"""Демонстрационные записи панели. Резервное копирование пока не подключено."""

from datetime import date, timedelta

# Вымышленные записи за 30 дней. Файлов на диске нет.
BACKUPS = []
for offset in range(30):
    day = date(2026, 12, 23) - timedelta(days=offset)
    BACKUPS.append({
        'title': f'fbko_{day:%Y-%m-%d}.dump',
        'date': day,
        'size': (12680 - 57 * offset) * 1024,
    })
