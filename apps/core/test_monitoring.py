from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from .management.commands import collect_metrics
from .models import Technical


class MonitoringTests(TestCase):
    def setUp(self):
        self.enterContext(patch.object(collect_metrics.time, 'sleep'))
        self.enterContext(patch.object(collect_metrics.shutil, 'disk_usage', return_value=SimpleNamespace(
            total=500000, free=400000,
        )))

    def test_linux_counters_and_singleton_update(self):
        samples = iter([
            'cpu  100 0 20 1000 0 0 0 0 10 0\ncpu0 0\ncpu1 0\n',
            'cpu  120 0 25 1070 5 0 0 0 20 0\ncpu0 0\ncpu1 0\n',
            'MemTotal: 8192 kB\nMemFree: 512 kB\nMemAvailable: 3072 kB\n',
            '93720.25 1234.56',
        ])
        with patch.object(collect_metrics.Path, 'read_text', side_effect=samples):
            call_command('collect_metrics', stdout=StringIO())
        row = Technical.objects.get()
        self.assertEqual(row.pk, 1)
        self.assertEqual(row.cpu_usage, 25)
        self.assertEqual(row.cpu_cores, 2)
        self.assertEqual(row.uptime, 93720)
        self.assertEqual(row.ram_total, 8192 * 1024)
        self.assertEqual(row.ram_available, 3072 * 1024)
        self.assertEqual(row.disk_total, 500000)
        self.assertEqual(row.disk_free, 400000)
        self.assertGreater(row.database_size, 0)
        values = Technical.objects.values().get()
        for key in ('id', 'updated_at'):
            values.pop(key)
        with patch.object(collect_metrics, 'measure', return_value=values | {'cpu_usage': 50}):
            call_command('collect_metrics', stdout=StringIO())
        latest = Technical.objects.get()
        self.assertEqual(latest.cpu_usage, 50)
        self.assertGreater(latest.updated_at, row.updated_at)

    def test_failure_does_not_replace_previous_values(self):
        original = Technical.objects.create(
            ram_total=100, ram_available=50, disk_total=250, disk_free=42,
            cpu_usage=12, cpu_cores=1, uptime=60, database_size=300,
        )
        for error in [OSError('no /proc'), IndexError()]:
            with patch.object(collect_metrics, 'cpu_sample', side_effect=error), self.assertRaises(CommandError):
                call_command('collect_metrics')
        with patch.object(collect_metrics, 'cpu_sample', return_value=(200, 150, 2)), self.assertRaises(CommandError):
            call_command('collect_metrics')
        latest = Technical.objects.get()
        self.assertEqual(latest.updated_at, original.updated_at)
        self.assertEqual(latest.cpu_usage, 12)
