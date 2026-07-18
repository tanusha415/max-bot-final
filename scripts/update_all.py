#!/usr/bin/env python3
import os
import sys
import time
import logging
from datetime import datetime

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.db.database import SessionLocal
from src.db import crud
from src.parser.group_parser import GroupParser
from src.parser.schedule_parser import ScheduleParser

# Резервный список групп
FALLBACK_GROUPS = []

def load_groups_from_fallback(db):
    logger.info(f"Загрузка {len(FALLBACK_GROUPS)} групп из резервного списка...")
    saved = 0
    for group_id, name, faculty, course in FALLBACK_GROUPS:
        try:
            crud.create_group(db, group_id, name, faculty, course)
            saved += 1
        except Exception as e:
            logger.error(f"Ошибка загрузки {name}: {e}")
    db.commit()
    logger.info(f"Загружено {saved} групп")
    return saved

def load_groups_from_site(db):
    logger.info("Попытка загрузить группы с сайта...")
    try:
        parser = GroupParser()
        groups = parser.get_all_groups()
        if not groups:
            return 0
        saved = 0
        for g in groups:
            try:
                crud.create_group(db, g['id'], g['name'], g['faculty'], g['course'])
                saved += 1
            except Exception as e:
                logger.error(f"Ошибка: {g['name']} - {e}")
        db.commit()
        return saved
    except Exception as e:
        logger.error(f"Ошибка: {e}")
        return 0

def update_schedules(db):
    groups = crud.get_all_groups(db)
    logger.info(f"Обновление расписания для {len(groups)} групп...")
    parser = ScheduleParser()
    success = 0
    fail = 0
    for i, group in enumerate(groups):
        try:
            logger.info(f"[{i+1}/{len(groups)}] {group.name}...")
            if parser.save_schedule_to_db(group.group_id):
                success += 1
            else:
                fail += 1
            time.sleep(0.5)
        except Exception as e:
            logger.error(f"Ошибка {group.name}: {e}")
            fail += 1
    logger.info(f"Обновлено: {success} успешно, {fail} ошибок")
    return success, fail

def generate_knowledge():
    logger.info("Генерация базы знаний...")
    try:
        import json
        db = SessionLocal()
        groups = crud.get_all_groups(db)
        knowledge = {"groups": [], "schedule": []}
        for group in groups:
            knowledge["groups"].append({"name": group.name, "faculty": group.faculty, "course": group.course})
            schedules = crud.get_schedule_by_group(db, group.group_id, limit=500)
            for s in schedules:
                knowledge["schedule"].append({
                    "group": group.name,
                    "date": s.date.strftime("%d.%m.%Y"),
                    "time_start": s.time_start,
                    "time_end": s.time_end,
                    "discipline": s.discipline,
                    "teacher": s.teacher,
                    "auditorium": s.auditorium,
                    "lesson_type": s.lesson_type
                })
        db.close()
        with open('knowledge_base.json', 'w', encoding='utf-8') as f:
            json.dump(knowledge, f, ensure_ascii=False, indent=2)
        logger.info(f"Сохранено {len(knowledge['schedule'])} записей")
        return True
    except Exception as e:
        logger.error(f"Ошибка: {e}")
        return False

def main():
    print("=" * 60)
    print("ПОЛНОЕ ОБНОВЛЕНИЕ БОТА")
    print("=" * 60)
    
    db = SessionLocal()
    try:
        # 1. Очистка
        print("\n[1/4] Очистка БД...")
        crud.clear_schedule(db)
        crud.clear_groups(db)
        db.commit()
        print("База данных очищена")
        
        # 2. Загрузка групп
        print("\n[2/4] Загрузка групп...")
        loaded = load_groups_from_site(db)
        if loaded < 100:
            print(f"С сайта загружено {loaded} групп, используем резервный список")
            crud.clear_groups(db)
            db.commit()
            load_groups_from_fallback(db)
        
        print(f"Всего групп в БД: {crud.count_groups(db)}")
        
        # 3. Обновление расписания
        print("\n[3/4] Обновление расписания...")
        success, fail = update_schedules(db)
        
        # 4. Генерация базы знаний
        print("\n[4/4] Генерация базы знаний...")
        generate_knowledge()
        
        print("\n" + "=" * 60)
        print(f"ГОТОВО! Обновлено {success} групп")
        print("=" * 60)
        
    except Exception as e:
        print(f"Ошибка: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    main()