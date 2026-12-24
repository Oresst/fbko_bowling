#!/bin/sh
set -eu

# При первом запуске миграции выполняет web.
until python manage.py migrate --check; do
    sleep 5
done

# Первый замер сразу, последующие в 00, 05, 10 и далее по часам сервера.
timeout 60 python manage.py collect_metrics || echo "Первый замер не выполнен, повтор по расписанию." >&2
exec busybox crond -f -L /dev/stderr -c /etc/fbko-cron
