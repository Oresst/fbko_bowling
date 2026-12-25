import os
import subprocess
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.backups import BackupInProgress, create_backup, list_backups


class BackupPanelTests(TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory())) / 'backups'
        self.enterContext(self.settings(BACKUP_DIR=self.folder))
        self.admin = get_user_model().objects.create_user('admin', is_superuser=True, is_staff=True)
        self.client.force_login(self.admin)
        self.index = reverse('panel:backups')
        self.create = reverse('panel:backup_create')
        self.name = 'fbko_2026-12-25_12-30-00_000001.dump'
        self.download = reverse('panel:backup_download', args=[self.name])

    def test_empty_directory_and_failed_actions(self):
        response = self.client.get(self.index)
        self.assertContains(response, 'Копий пока нет')
        self.assertNotContains(response, 'Демонстрационные данные')
        self.assertContains(response, self.create)
        self.assertNotContains(response, 'Скачать')
        self.assertEqual(self.client.get(self.create).status_code, 405)
        self.assertEqual(self.client.get(self.download).status_code, 404)
        self.assertFalse(self.folder.exists())
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.admin)
        self.assertEqual(browser.post(self.create).status_code, 403)

    def test_create_and_download_limited_to_superusers(self):
        self.folder.mkdir()
        (self.folder / self.name).write_bytes(b'private')
        self.client.logout()
        self.assertEqual(self.client.get(self.download).status_code, 302)
        self.assertEqual(self.client.post(self.create).status_code, 302)
        self.client.force_login(get_user_model().objects.create_user('editor', is_staff=True))
        with patch('apps.panel.views.create_backup') as create:
            self.assertEqual(self.client.get(self.download).status_code, 403)
            self.assertEqual(self.client.post(self.create).status_code, 403)
            create.assert_not_called()

    def test_list_search_grouping_pagination_and_download(self):
        self.folder.mkdir()
        start = timezone.make_aware(datetime(2026, 12, 16, 20, 30))
        for offset in range(17):
            day = start - timedelta(days=offset)
            path = self.folder / f'fbko_{day:%Y-%m-%d}.dump'
            path.write_bytes(b'backup')
            os.utime(path, (day.timestamp(), day.timestamp()))
        second = self.client.get(self.index, {'page': 2})
        self.assertContains(second, 'month-2026-12')
        self.assertContains(second, 'month-2026-11')
        self.assertEqual(second.context['backup_size'], 17 * 6)
        self.assertEqual(second.context['latest_backup']['created_at'], start)
        filtered = self.client.get(self.index, {'q': '30.11.2026', 'year': 2026})
        self.assertEqual([row['title'] for row in filtered.context['rows']], [path.name])
        url = reverse('panel:backup_download', args=[path.name])
        self.assertContains(filtered, url)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(response['Content-Disposition'], f'attachment; filename="{path.name}"')
        self.assertEqual(b''.join(response.streaming_content), b'backup')

    async def test_asgi_download_is_streamed(self):
        self.folder.mkdir()
        content = b'A' * (256 * 1024 + 1)
        (self.folder / self.name).write_bytes(content)
        await self.async_client.aforce_login(self.admin)
        response = await self.async_client.get(self.download)
        self.assertTrue(response.is_async)
        chunks = [chunk async for chunk in response.streaming_content]
        self.assertGreater(len(chunks), 1)
        self.assertEqual(b''.join(chunks), content)

    def test_hidden_unfinished_and_linked_files_are_not_served(self):
        self.folder.mkdir()
        secret = self.folder.parent / 'secret'
        secret.write_bytes(b'private')
        (self.folder / self.name).symlink_to(secret)
        (self.folder / 'fbko_2026-12-22.dump').touch()
        (self.folder / 'fbko_2026-12-23.dump').mkdir()
        for name in ['.backup.lock', self.name + '.part', 'notes.txt', 'private.dump']:
            (self.folder / name).write_bytes(b'private')
        self.assertEqual(list_backups(), [])
        for path in self.folder.iterdir():
            url = reverse('panel:backup_download', args=[path.name])
            self.assertEqual(self.client.get(url).status_code, 404)

    @patch('apps.core.backups.subprocess.run')
    def test_create_publishes_only_after_successful_check(self, run):
        def simulate(args, **kwargs):
            self.assertEqual(list_backups(), [])
            if args[0] == 'pg_dump':
                kwargs['stdout'].write(b'PGDMP')
                with self.assertRaises(BackupInProgress):
                    create_backup()
            else:
                self.assertEqual(args[0], 'pg_restore')
                self.assertEqual(Path(args[-1]).read_bytes(), b'PGDMP')

        run.side_effect = simulate
        response = self.client.post(self.create, follow=True)
        self.assertRedirects(response, self.index)
        self.assertEqual(run.call_count, 2)
        row, = response.context['rows']
        self.assertEqual(row['size'], 5)
        self.assertContains(response, 'создана и проверена')
        self.assertEqual((self.folder / row['title']).stat().st_mode & 0o777, 0o600)

    @patch('apps.core.backups.subprocess.run')
    def test_cron_and_manual_backups_share_seven_slots(self, run):
        self.folder.mkdir()
        names = [f'fbko_2025-01-{i:02}.dump' for i in range(1, 10)]
        for i, name in enumerate(names):
            path = self.folder / name
            path.write_bytes(b'old dump')
            os.utime(path, (i + 1, i + 1))
        unrelated = self.folder / 'other.dump'
        unrelated.write_bytes(b'keep')
        link = self.folder / 'fbko_2024-01-01.dump'
        link.symlink_to(unrelated)

        def simulate(args, **kwargs):
            if args[0] == 'pg_dump':
                kwargs['stdout'].write(b'PGDMP')

        run.side_effect = simulate
        call_command('backup_db', stdout=StringIO())
        self.assertEqual(len(list_backups()), 7)
        self.assertEqual([row['title'] for row in list_backups()[1:]], names[-6:][::-1])
        response = self.client.post(self.create, follow=True)
        self.assertContains(response, 'Хранятся последние 7 копий')
        self.assertEqual(len(list_backups()), 7)
        self.assertEqual([row['title'] for row in list_backups()[2:]], names[-5:][::-1])
        self.assertTrue(link.is_symlink())
        self.assertEqual(unrelated.read_bytes(), b'keep')

    @patch('apps.core.backups.subprocess.run')
    def test_failure_removes_partial_output_and_preserves_old_copy(self, run):
        self.folder.mkdir()
        (self.folder / self.name).write_bytes(b'previous')
        for day in range(1, 9):
            (self.folder / f'fbko_2025-01-{day:02}.dump').write_bytes(b'old')
        previous = list_backups()
        run.side_effect = [None, subprocess.CalledProcessError(1, 'pg_restore')]
        with self.assertLogs('apps.panel.views', level='ERROR'):
            response = self.client.post(self.create, follow=True)
        self.assertContains(response, 'Не удалось создать копию')
        self.assertEqual(list_backups(), previous)
        self.assertEqual((self.folder / self.name).read_bytes(), b'previous')
        self.assertFalse(any(path.is_dir() for path in self.folder.iterdir()))
