#!/usr/bin/env bash
# Скрипт сборки для Render: зависимости, статика, миграции и администратор.
set -o errexit

pip install -r requirements.txt

python manage.py collectstatic --no-input
python manage.py migrate

# createsuperuser --noinput берёт данные из DJANGO_SUPERUSER_USERNAME,
# DJANGO_SUPERUSER_EMAIL и DJANGO_SUPERUSER_PASSWORD.
if [ -n "$DJANGO_SUPERUSER_USERNAME" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
  python manage.py createsuperuser --noinput || true
fi

# Тестовый пользователь demo с задачами для проверки на сервере (идемпотентно).
python manage.py seed_demo
