from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('core', '0003_team_round_rolloffs')]

    operations = [
        migrations.AddField(
            model_name='protocol', name='title',
            field=models.CharField('Название в панели управления', max_length=255, default=''),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='protocol', name='import_id',
            field=models.UUIDField('Идентификатор подтверждения', null=True, unique=True, editable=False),
        ),
    ]
