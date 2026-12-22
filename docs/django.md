# ФБКО · Локальная разработка

Проект использует Python 3.11, Django 5.2 и PostgreSQL 17 с драйвером Psycopg 3. Язык интерфейса русский, часовой пояс `Europe/Moscow`.

## Запуск через Docker Compose

В новой копии проекта создайте `.env` из [.env.example](../.env.example) и замените `POSTGRES_PASSWORD` своим паролем до первого запуска. Существующий `.env` сохраните.

```sh
test -f .env || cp .env.example .env
```

Из корня проекта запустите оба сервиса.

```sh
docker compose up -d --build
docker compose ps
docker compose logs -f web
```

Сервис `web` ждёт готовности `db`, выполняет миграции и запускает Django. Изменения исходного кода доступны в контейнере без пересборки. После изменения зависимостей повторите запуск с `--build`.

Откройте [главную страницу](http://127.0.0.1:8000/) или [админку](http://127.0.0.1:8000/admin/). Для первого входа выполните `docker compose exec web python manage.py createsuperuser`.

Команда `docker compose down` останавливает проект и сохраняет базу в томе `postgres_data`. Переменные `POSTGRES_DB`, `POSTGRES_USER` и `POSTGRES_PASSWORD` инициализируют пустой том. Изменение пароля в `.env` не меняет пароль существующей роли в PostgreSQL.

## Запуск Django из виртуального окружения

Можно запустить в Docker только базу. При переходе с полного запуска сначала остановите `web` командой `docker compose stop web`. Дождитесь статуса `healthy` у `db`. Если окружения ещё нет, создайте его командой `python3 -m venv .venv`.

```sh
docker compose up -d db
docker compose ps
source .venv/bin/activate
set -a
source .env
set +a
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver "127.0.0.1:${WEB_PORT:-8000}"
```

Оба порта доступны на `127.0.0.1`. Если они заняты, измените `WEB_PORT` или `POSTGRES_PORT` в `.env`. Внутри Compose Django всегда подключается к `db:5432`.

## Структура

Все шаблоны проекта храним в корневой папке `templates/`. Для каждого приложения используем подпапку с его именем.

| Путь | Назначение |
| --- | --- |
| `config/` | Настройки Django, общие маршруты, WSGI и ASGI |
| `apps/core/` | Главная страница, маршрут `core:home` и тесты |
| `templates/core/` | Шаблоны страниц приложения `core`, включая главную `home.html` |
| `templates/base.html` | Общая разметка и блоки `title`, `extra_head`, `content`, `scripts` |
| `templates/includes/` | Шапка и подвал |
| `apps/core/content.py` | Вымышленные новости, календарь и группы документов |
| `static/` | Стили, скрипт меню и темы, логотип и иллюстрация из [макета](../mockups/news/desktop-light.svg) |

## Главная страница

На `/` подключён [вариант 03 «Новости»](README.md). По умолчанию выбрано «Все». Рубрика «Новости» открывается по `/?category=news`, «Турниры» по `/?category=tournaments`. Django выводит первую публикацию выбранной рубрики как главную и ещё до четырёх в ленте. Документы доступны на `/documents/`. Корневой `index.html` остаётся отдельным примером.

Страница «Все новости» на `/news/` показывает по шесть публикаций, начиная с самых свежих. Список годов строится по датам публикаций. Год и рубрика сохраняются при переходах между страницами и при возврате из статьи по ссылке «Все новости». Например, `/news/?year=2026&page=2` открывает вторую страницу за 2026 год.

При первом открытии используется тема устройства. Переключатель сохраняет выбор в `localStorage` под ключом `fbko-theme`. Вёрстка использует локальные Impact и Arial с запасными шрифтами.

Данные из макета выводятся при любом значении `DEBUG`. Кнопки связи открывают почтовый клиент с вымышленным адресом `info@fbko.example` из `templates/base.html`. Перед публикацией нужно заменить данные и адрес, добавить файлы документов и утверждённую политику конфиденциальности, затем снять `noindex` в базовом шаблоне.

## Настройки и проверки

По умолчанию включён режим локальной разработки с `DJANGO_DEBUG=1`. При `DJANGO_DEBUG=0` нужно задать `DJANGO_SECRET_KEY` в окружении. Разрешённые имена хостов задаются через запятую в `DJANGO_ALLOWED_HOSTS`. По умолчанию разрешены только локальные адреса.

```sh
docker compose exec web python manage.py check
docker compose exec web python manage.py test
docker compose exec web python manage.py migrate --check
docker compose exec web python manage.py makemigrations --check --dry-run
```
