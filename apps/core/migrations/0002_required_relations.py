"""Проверки, для которых нужны строки из двух таблиц.

Родитель и его обязательные дочерние записи создаются в одной транзакции.
Проверяем итоговое состояние, в том числе при замене фото или протокола.
"""

from django.db import migrations


CHECKS = [
    (
        'news_cover', 'news', 'photos', 'news_id',
        'INSERT OR UPDATE OF cover_template_id', 'INSERT OR UPDATE OF news_id, is_cover OR DELETE',
        '(p.cover_template_id IS NOT NULL) = EXISTS (SELECT 1 FROM photos WHERE news_id = p.id AND is_cover)',
        'У новости должна быть ровно одна обложка.',
    ),
    (
        'tournament_protocol', 'tournaments', 'protocols', 'tournament_id',
        'INSERT', 'UPDATE OF tournament_id OR DELETE',
        'NOT EXISTS (SELECT 1 FROM protocols WHERE tournament_id = p.id)',
        'У турнира должен быть протокол.',
    ),
    (
        'protocol_divisions', 'protocols', 'divisions', 'protocol_id',
        'INSERT', 'UPDATE OF protocol_id OR DELETE',
        '(SELECT COUNT(*) FROM divisions WHERE protocol_id = p.id) <> 2',
        'В протоколе должны быть оба зачёта.',
    ),
]


def install(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return
    for name, parent, child, fk, parent_events, child_events, invalid, message in CHECKS:
        # При переносе дочерней записи проверяем и прежнего, и нового родителя.
        schema_editor.execute(f"""
            CREATE FUNCTION check_{name}() RETURNS trigger LANGUAGE plpgsql AS $$
            DECLARE
                old_id bigint;
                new_id bigint;
            BEGIN
                IF TG_TABLE_NAME = '{parent}' THEN
                    new_id := NEW.id;
                ELSE
                    IF TG_OP <> 'INSERT' THEN old_id := OLD.{fk}; END IF;
                    IF TG_OP <> 'DELETE' THEN new_id := NEW.{fk}; END IF;
                END IF;
                IF EXISTS (
                    SELECT 1 FROM {parent} p
                    WHERE p.id IN (old_id, new_id) AND ({invalid})
                ) THEN
                    RAISE EXCEPTION '{message}' USING ERRCODE = '23514', CONSTRAINT = '{name}';
                END IF;
                RETURN NULL;
            END $$;
        """)
        for table, events in [(parent, parent_events), (child, child_events)]:
            schema_editor.execute(f"""
                CREATE CONSTRAINT TRIGGER {name}_{table}
                AFTER {events} ON {table} DEFERRABLE INITIALLY DEFERRED
                FOR EACH ROW EXECUTE FUNCTION check_{name}();
            """)


def uninstall(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return
    for name, parent, child, *_ in CHECKS:
        for table in (parent, child):
            schema_editor.execute(f'DROP TRIGGER {name}_{table} ON {table}')
        schema_editor.execute(f'DROP FUNCTION check_{name}()')


class Migration(migrations.Migration):
    dependencies = [('core', '0001_initial')]
    operations = [migrations.RunPython(install, uninstall)]
