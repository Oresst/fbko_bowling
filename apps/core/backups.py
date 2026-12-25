"""Резервные копии PostgreSQL для панели и планировщика."""

import fcntl
import os
import re
import stat
import subprocess
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from django.conf import settings
from django.db import connection
from django.utils import timezone


BACKUP_LIMIT = 7
FILENAME = re.compile(r'fbko_\d{4}-\d{2}-\d{2}(?:_\d{2}-\d{2}-\d{2}(?:_\d{6})?)?\.dump', re.ASCII)


class BackupInProgress(Exception):
    pass


def create_backup():
    """Публикуем файл только после успешной выгрузки и чтения всего архива."""
    folder = settings.BACKUP_DIR
    folder.mkdir(mode=0o700, exist_ok=True)
    db = connection.settings_dict
    if db['ENGINE'] != 'django.db.backends.postgresql':
        raise ValueError('Для резервного копирования требуется PostgreSQL.')
    env = {
        **os.environ, 'PGHOST': db['HOST'], 'PGPORT': str(db['PORT']),
        'PGUSER': db['USER'], 'PGPASSWORD': db['PASSWORD'], 'PGDATABASE': db['NAME'],
        'PGCONNECT_TIMEOUT': '10',
    }
    with (folder / '.backup.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise BackupInProgress from exc

        with TemporaryDirectory(dir=folder) as work:
            name = f'fbko_{timezone.localtime():%Y-%m-%d_%H-%M-%S_%f}.dump'
            path = folder / name
            temp = Path(work) / name
            with temp.open('xb') as output:
                os.fchmod(output.fileno(), 0o600)
                subprocess.run(
                    ['pg_dump', '--no-password', '--format=custom'],
                    stdout=output, env=env, check=True, timeout=600,
                )
            subprocess.run(
                ['pg_restore', '--file', os.devnull, str(temp)], check=True, timeout=600,
            )
            temp.rename(path)

        # Под той же блокировкой оставляем новый архив и шесть предыдущих.
        previous = [row for row in list_backups() if row['title'] != name]
        for row in previous[BACKUP_LIMIT - 1:]:
            (folder / row['title']).unlink(missing_ok=True)
        return name


def list_backups():
    folder = settings.BACKUP_DIR
    if not folder.exists():
        return []
    rows = []
    for path in folder.iterdir():
        if not FILENAME.fullmatch(path.name):
            continue
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISREG(info.st_mode) and info.st_size:
            created = datetime.fromtimestamp(info.st_mtime, timezone.get_current_timezone())
            rows.append({
                'title': path.name, 'date': created.date(), 'created_at': created, 'size': info.st_size,
            })
    # Общий список панели группирует по дате. Сохраняем порядок внутри каждого дня.
    return sorted(rows, key=lambda row: (row['created_at'], row['title']), reverse=True)


def open_backup(name):
    if not FILENAME.fullmatch(name):
        raise FileNotFoundError
    # Не следуем по ссылкам, даже если файл подменили после открытия списка.
    fd = os.open(settings.BACKUP_DIR / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not info.st_size:
            raise FileNotFoundError
        return os.fdopen(fd, 'rb')
    except Exception:
        os.close(fd)
        raise
