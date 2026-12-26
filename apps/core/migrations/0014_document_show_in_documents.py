from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0013_calendar_optional_format'),
    ]

    operations = [
        migrations.AddField(
            model_name='document',
            name='show_in_documents',
            field=models.BooleanField(default=False, verbose_name='Показывать в разделе «Документы»'),
        ),
    ]
