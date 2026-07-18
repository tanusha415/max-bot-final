# Чат-бот расписания Бурятской ГСХА

Чат-бот для мессенджера MAX с интеграцией Yandex Assistant для поиска расписания занятий, преподавателей и групп факультетов.

## Как обратиться к боту

Перейти по ссылке: https://max.ru/bot/se13552686_bot

## Что умеет бот

- `расписание 521` — расписание группы
- `521 на 25.05` — расписание на дату
- `преподаватель Гармаева` — занятия преподавателя
- `АФ` — группы факультета
- `привет` — справка
- `на завтра` — контекст
- `кто ты?` — ответ через YandexGPT

## Технологии

Python 3.12, PostgreSQL 16, SQLAlchemy 2.0.23, BeautifulSoup4 4.12.2, Yandex Cloud, obabot

## Установка и запуск

```bash
pip install -r requirements.txt
cp .env.example .env
python scripts/update_groups.py
python scripts/update_schedules.py
python bot.py