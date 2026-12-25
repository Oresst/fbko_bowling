from pathlib import Path

from django.db import migrations


def add_doubles_template(apps, schema_editor):
    book = Path(__file__).parent / 'data' / 'FBKO-Doubles.xlsx'
    data = book.read_bytes()
    apps.get_model('core', 'ExcelTemplate').objects.using(schema_editor.connection.alias).create(
        title='Протокол парных соревнований', original_name=book.name, size=len(data), data=data,
    )


def remove_doubles_template(apps, schema_editor):
    apps.get_model('core', 'ExcelTemplate').objects.using(schema_editor.connection.alias).filter(
        original_name='FBKO-Doubles.xlsx', updated_by__isnull=True,
    ).delete()


class Migration(migrations.Migration):
    dependencies = [('core', '0009_excel_templates')]

    operations = [
        migrations.RunPython(add_doubles_template, remove_doubles_template),
    ]
