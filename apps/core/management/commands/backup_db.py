from subprocess import SubprocessError

from django.core.management.base import BaseCommand, CommandError

from apps.core.backups import BackupInProgress, create_backup


class Command(BaseCommand):
    help = 'Создать и проверить резервную копию PostgreSQL в папке backups.'

    def handle(self, *args, **options):
        try:
            name = create_backup()
        except BackupInProgress:
            self.stdout.write('Резервное копирование уже выполняется.')
        except (OSError, SubprocessError, ValueError) as error:
            raise CommandError(f'Не удалось создать резервную копию: {error}') from error
        else:
            self.stdout.write(f'Создана резервная копия {name}.')
