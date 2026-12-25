from django.db import migrations


def set_protocol_trigger(schema_editor, events):
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute('DROP TRIGGER tournament_protocol_protocols ON protocols')
        schema_editor.execute(f"""
            CREATE CONSTRAINT TRIGGER tournament_protocol_protocols
            AFTER {events} ON protocols DEFERRABLE INITIALLY DEFERRED
            FOR EACH ROW EXECUTE FUNCTION check_tournament_protocol()
        """)


def allow_unlink(apps, schema_editor):
    # Разрешаем отвязку, сохраняя защиту от удаления привязанного протокола.
    set_protocol_trigger(schema_editor, 'DELETE')


def require_replacement(apps, schema_editor):
    set_protocol_trigger(schema_editor, 'UPDATE OF tournament_id OR DELETE')


class Migration(migrations.Migration):
    dependencies = [('core', '0006_news_pin')]

    operations = [
        migrations.RunPython(allow_unlink, require_replacement),
        migrations.RemoveConstraint(model_name='tournament', name='tournament_manual_type'),
        migrations.RemoveField(model_name='tournament', name='manual_type'),
    ]
