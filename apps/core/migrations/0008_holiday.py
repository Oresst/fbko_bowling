from django.db import migrations, models


def create_new_year(apps, schema_editor):
    Holiday = apps.get_model('core', 'Holiday')
    Holiday.objects.using(schema_editor.connection.alias).create(name='Новый год', code='new_year', is_active=True)


class Migration(migrations.Migration):
    dependencies = [('core', '0007_protocol_format_and_unlink')]

    operations = [
        migrations.CreateModel(
            name='Holiday',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=100, verbose_name='Название')),
                ('code', models.SlugField(help_text='Для новогоднего оформления используйте new_year.',
                                          unique=True, verbose_name='Код оформления')),
                ('is_active', models.BooleanField(default=False, verbose_name='Активен')),
            ],
            options={
                'verbose_name': 'праздник', 'verbose_name_plural': 'праздники',
                'db_table': 'holidays', 'ordering': ['name'],
            },
        ),
        migrations.RunPython(create_new_year, migrations.RunPython.noop),
    ]
