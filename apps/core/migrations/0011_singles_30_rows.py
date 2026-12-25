from pathlib import Path

from django.db import migrations
from django.utils import timezone


DATA = Path(__file__).parent / 'data'
ORIGINAL = DATA / 'FBKO-Singles.xlsx'
EXPANDED = DATA / '0011' / ORIGINAL.name


def replace_book(apps, schema_editor, book):
    data = book.read_bytes()
    apps.get_model('core', 'ExcelTemplate').objects.using(schema_editor.connection.alias).filter(
        original_name=book.name, updated_by__isnull=True,
    ).update(data=data, size=len(data), updated_at=timezone.now())


def expand_singles(apps, schema_editor):
    replace_book(apps, schema_editor, EXPANDED)


def restore_singles(apps, schema_editor):
    replace_book(apps, schema_editor, ORIGINAL)


class Migration(migrations.Migration):
    dependencies = [('core', '0010_doubles_template')]

    operations = [
        migrations.RunPython(expand_singles, restore_singles),
    ]
