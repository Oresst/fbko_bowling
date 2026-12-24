"""Один замер ресурсов Linux и размера подключённой базы PostgreSQL."""

import shutil
import time
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from apps.core.models import Technical


def cpu_sample():
    lines = Path('/proc/stat').read_text().splitlines()
    # guest и guest_nice уже входят в user и nice. Ожидание ввода-вывода считаем простоем.
    times = [int(value) for value in lines[0].split()[1:9]]
    cores = sum(line.startswith('cpu') and line[3:4].isdigit() for line in lines)
    return sum(times), times[3] + times[4], cores


def measure():
    start_total, start_idle, _ = cpu_sample()
    time.sleep(1)
    total, idle, cores = cpu_sample()
    elapsed = total - start_total
    if elapsed <= 0 or not cores:
        raise CommandError('Не удалось измерить загрузку процессора.')
    busy = elapsed - (idle - start_idle)
    memory = {}
    for line in Path('/proc/meminfo').read_text().splitlines():
        name, _, value = line.partition(':')
        if name in ('MemTotal', 'MemAvailable'):
            memory[name] = int(value.split()[0]) * 1024
    disk = shutil.disk_usage('/')
    uptime = int(float(Path('/proc/uptime').read_text().split()[0]))
    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_database_size(current_database())')
        database_size, = cursor.fetchone()
    return {
        'ram_total': memory['MemTotal'], 'ram_available': memory['MemAvailable'],
        'disk_total': disk.total, 'disk_free': disk.free, 'uptime': uptime,
        'cpu_usage': round(100 * max(0, min(busy, elapsed)) / elapsed, 2),
        'cpu_cores': cores, 'database_size': database_size,
    }


class Command(BaseCommand):
    help = 'Обновить показатели сервера и размер базы данных в техническом разделе.'

    def handle(self, *args, **options):
        try:
            metrics = measure()
        except (OSError, KeyError, ValueError, IndexError) as error:
            raise CommandError(f'Не удалось прочитать показатели Linux: {error}') from error
        snapshot, _ = Technical.objects.update_or_create(pk=1, defaults=metrics)
        self.stdout.write(f'{snapshot.updated_at.isoformat()} Показатели сервера обновлены.')
