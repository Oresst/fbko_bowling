# ФБКО · Локальная разработка

Проект проверен на Python 3.11 и Django 5.2. База разработки SQLite создаётся в `db.sqlite3`. Язык интерфейса русский, часовой пояс `Europe/Moscow`.

## Запуск

В корне проекта уже есть окружение `.venv`. В новой копии проекта его можно создать командой `python3 -m venv .venv`.

```sh
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Откройте [главную страницу](http://127.0.0.1:8000/) или [админку](http://127.0.0.1:8000/admin/). Для первого входа в админку создайте учётную запись командой `python manage.py createsuperuser`.

## Структура

| Путь | Назначение |
| --- | --- |
| `config/` | Настройки Django, общие маршруты, WSGI и ASGI |
| `apps/core/` | Главная страница, маршрут `core:home` и тесты |
| `apps/core/templates/core/home.html` | Шаблон главной страницы |
| `templates/base.html` | Общая разметка и блоки `title`, `extra_head`, `content`, `scripts` |
| `templates/includes/` | Шапка и подвал |
| `static/` | Стили, логотип и иллюстрация из [макета](../mockups/news/desktop-light.svg) |

Стартовая страница показывает пустую ленту новостей. Временно используются системная цветовая схема и локальные шрифты Impact и Arial с запасными вариантами. Полная вёрстка [варианта 03](README.md), переключатель темы и управление публикациями остаются на следующих этапах. Корневой `index.html` сохранён как пример и в Django не подключён.

## Настройки и проверки

По умолчанию включён режим локальной разработки с `DJANGO_DEBUG=1`. При `DJANGO_DEBUG=0` нужно задать `DJANGO_SECRET_KEY` в окружении. Разрешённые имена хостов задаются через запятую в `DJANGO_ALLOWED_HOSTS`. По умолчанию разрешены только локальные адреса.

```sh
python manage.py check
python manage.py test
python manage.py makemigrations --check --dry-run
```
