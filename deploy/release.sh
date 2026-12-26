#!/bin/sh
# Сборка на сервере из origin/main. Режим remote запускается с Mac.
set -eu
cd "$(dirname "$0")/.."

usage() {
    echo "Использование: $0 [deploy|remote|check|cleanup [--apply]]" >&2
    exit 2
}

notify() {
    if [ "${FBKO_NOTIFY_VIA_SSH:-}" = 1 ]; then
        # В режиме remote дескриптор 3 передаёт только уведомления клиенту SSH.
        printf '%s\n' "$1" | python3 -c 'import json, sys; print(json.dumps(sys.stdin.read()))' >&3
    else
        printf '%s\n' "$1" | python3 deploy/telegram.py
    fi ||
        echo "Предупреждение: уведомление о релизе не отправлено." >&2
}

finish_release() {
    status=$1
    trap - 0 HUP INT TERM
    if [ "$status" -eq 0 ]; then
        notify "✅ ФБКО · Релиз $release успешно завершён
🌐 https://fb40.ru"
    else
        notify "❌ ФБКО · Ошибка релиза $release
📍 Этап — $stage
Код завершения — $status"
    fi
    exit "$status"
}

update_code() {
    branch=$(git branch --show-current)
    if [ "$branch" != main ]; then
        echo "Для релиза на сервере нужна ветка main." >&2
        exit 1
    fi
    changes=$(git status --porcelain)
    if [ -n "$changes" ]; then
        echo "На сервере есть незакоммиченные изменения. Обновление отменено." >&2
        printf '%s\n' "$changes" >&2
        exit 1
    fi

    before=$(git rev-parse HEAD)
    GIT_TERMINAL_PROMPT=0 git pull --ff-only origin main
    current=$(git rev-parse HEAD)
    fetched=$(git rev-parse FETCH_HEAD)
    if [ "$current" != "$fetched" ]; then
        echo "Серверная ветка main опережает origin/main. Сборка отменена." >&2
        exit 1
    fi

    # При обновлении самого скрипта продолжаем с новой версией под той же блокировкой.
    if ! git diff --quiet "$before" "$current" -- deploy/release.sh; then
        export FBKO_UPDATED_PID=$$
        exec ./deploy/release.sh deploy
    fi
}

cleanup_images() {
    count=0
    for repo in fbko-web fbko-monitor; do
        active=$(docker image inspect "$repo:latest" --format '{{.Id}}') || return 1
        tags=$(docker image ls "$repo" --format '{{.Tag}}') || return 1
        for tag in $tags; do
            case "$tag" in *[!0-9]*) continue ;; esac
            [ "${#tag}" -eq 14 ] || continue
            image=$repo:$tag
            id=$(docker image inspect "$image" --format '{{.Id}}') || return 1
            [ "$id" != "$active" ] || continue
            users=$(docker container ls -aq --filter "ancestor=$id") || return 1
            [ -z "$users" ] || continue
            if [ "$1" = --apply ]; then
                docker image rm "$image" || return 1
            else
                echo "К удалению $image"
            fi
            count=$((count + 1))
        done
    done
    if [ "$count" -eq 0 ]; then
        echo "Неиспользуемых образов релизов нет."
    fi
}

check_site() {
    deploy/compose exec -T proxy nginx -t
    for path in / /static/admin/css/base.css /panel/login/ /calendar/; do
        code=$(curl -sS --max-time 15 --retry 3 --retry-connrefused \
            --resolve fb40.ru:443:127.0.0.1 -o /dev/null -w '%{http_code}' "https://fb40.ru$path")
        echo "$path HTTP $code"
        [ "$code" = 200 ] || return 1
    done
}

action=${1-deploy}
case "$action" in
    remote)
        [ "$#" -eq 1 ] || usage
        exec python3 deploy/telegram.py --remote
        ;;
    deploy|check) [ "$#" -le 1 ] || usage ;;
    cleanup) [ "$#" -eq 1 ] || { [ "$#" -eq 2 ] && [ "$2" = --apply ]; } || usage ;;
    *) usage ;;
esac

if [ "${FBKO_UPDATED_PID:-}" != "$$" ]; then
    exec 8>/var/lock/fbko-release.lock
fi
flock -n 8 || { echo "Уже выполняется релиз или очистка ФБКО." >&2; exit 1; }
if [ "$action" = cleanup ]; then
    cleanup_images "${2-}"
    exit 0
fi

release=$(date -u +%Y%m%d%H%M%S)
export FBKO_RELEASE="$release"
if [ "$action" = deploy ]; then
    stage="Обновление кода из Git"
    trap 'finish_release "$?"' 0
    trap 'exit 129' HUP
    trap 'exit 130' INT
    trap 'exit 143' TERM
    if [ "${FBKO_UPDATED_PID:-}" != "$$" ]; then
        update_code
    fi
    commit=$(git log -1 --format='%h %B')
    printf 'Последний коммит Git\n%s\n' "$commit"
    notify "🚀 ФБКО · Старт релиза $release
🌐 https://fb40.ru

📝 Последний коммит Git
$commit"
fi
stage="Проверка конфигурации"
echo "Сборка релиза $release"
deploy/compose config --quiet
deploy/compose exec -T proxy nginx -t
stage="Сборка образов"
deploy/compose build web
deploy/compose build monitor
stage="Тесты Django"
deploy/compose run --rm -T --no-deps -e "POSTGRES_DB=fbko_release_$release" \
    -e MINIO_ENDPOINT=127.0.0.1:9000 -e DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1 \
    web python manage.py test --noinput
stage="Проверка настроек Django"
deploy/compose run --rm -T --no-deps web python manage.py check --deploy --fail-level ERROR

# Обычные команды Compose и релиз используют одни и те же локальные образы.
unset FBKO_RELEASE
if [ "$action" = check ]; then
    check_site
    echo "Проверки пройдены. Контейнеры приложения не обновлялись."
    exit 0
fi
stage="Обновление тегов Docker"
for repo in fbko-web fbko-monitor; do
    docker image tag "$repo:$release" "$repo:latest"
done
stage="Запуск web"
deploy/compose up -d --no-build --no-deps --wait --wait-timeout 120 web
stage="Запуск monitor"
deploy/compose up -d --no-build --no-deps --wait --wait-timeout 60 monitor
stage="Проверка Nginx и HTTPS"
check_site
echo "Релиз $release запущен."
if [ -f /etc/fbko/auto-cleanup ]; then
    cleanup_images --apply || echo "Предупреждение: не удалось завершить очистку образов." >&2
fi
