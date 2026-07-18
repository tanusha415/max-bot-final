#!/usr/bin/env python3

import sys
import os

# Добавление корневой папки проекта в путь
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.parser.group_parser import GroupParser
from src.db.database import SessionLocal, engine, Base
from src.db import crud

def main():
    print("=" * 50)
    print("ОБНОВЛЕНИЕ СПИСКА ГРУПП")
    print("=" * 50)
    
    # Создание таблиц, если их нет
    print("Создание таблиц (если отсутствуют)...")
    Base.metadata.create_all(bind=engine)
    
    db = SessionLocal()
    try:
        # Очищение расписания, чтобы снять зависимости
        crud.clear_schedule(db)
        print("[Parser] Таблица расписания очищена")
        
        # Очищение групп
        crud.clear_groups(db)
        print("[Parser] Таблица групп очищена")
        
        # Запуск парсера
        parser = GroupParser()
        success = parser.update_groups_in_db(db)
        
        if success:
            print("\nОбновление завершено успешно!")
        else:
            print("\nОбновление завершено с ошибками!")
            sys.exit(1)
            
    except Exception as e:
        print(f"Ошибка: {e}")
        db.rollback()
        sys.exit(1)
    finally:
        db.close()

if __name__ == "__main__":
    main()