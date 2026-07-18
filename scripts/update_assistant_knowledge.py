#!/usr/bin/env python3
import sys
import os
import json

# Добавление корневую папку проекта в путь
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.db.database import SessionLocal
from src.db import crud
# Генеририрование базы знаний для Yandex Assistant в формате JSON
def generate_knowledge_base():

    print("=" * 50)
    print("ГЕНЕРАЦИЯ БАЗЫ ЗНАНИЙ ДЛЯ YANDEX ASSISTANT")
    print("=" * 50)
    
    db = SessionLocal()
    try:
        groups = crud.get_all_groups(db)
        print(f"Найдено групп в БД: {len(groups)}")
        
        knowledge = {
            "groups": [],
            "schedule": []
        }
        
        for group in groups:
            knowledge["groups"].append({
                "name": group.name,
                "faculty": group.faculty,
                "course": group.course
            })
            
            schedules = crud.get_schedule_by_group(db, group.group_id, limit=500)
            for s in schedules:
                knowledge["schedule"].append({
                    "group": group.name,
                    "date": s.date.strftime("%d.%m.%Y"),
                    "day": s.date.strftime("%A"),
                    "time_start": s.time_start,
                    "time_end": s.time_end,
                    "discipline": s.discipline,
                    "teacher": s.teacher,
                    "auditorium": s.auditorium,
                    "lesson_type": s.lesson_type,
                    "subgroup": s.subgroup or ""
                })
        
        # Сохранение в файл
        with open('knowledge_base.json', 'w', encoding='utf-8') as f:
            json.dump(knowledge, f, ensure_ascii=False, indent=2)
        
        print(f"\nСгенерировано записей расписания: {len(knowledge['schedule'])}")
        print(f"Всего групп: {len(knowledge['groups'])}")
        print(f"Файл сохранён: knowledge_base.json")
        
        return True
        
    except Exception as e:
        print(f"Ошибка: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        db.close()