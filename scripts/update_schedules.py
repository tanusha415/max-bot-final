#!/usr/bin/env python3

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.parser.schedule_parser import ScheduleParser
from src.parser.group_parser import GroupParser
from src.db.database import SessionLocal, engine, Base
from src.db import crud

def main():
    print("=" * 50)
    print("ОБНОВЛЕНИЕ РАСПИСАНИЯ")
    print("=" * 50)
    
    # Создание таблиц
    Base.metadata.create_all(bind=engine)
    
    db = SessionLocal()
    try:
        #Обновление списка групп 
        print("\n[1/2] Обновление списка групп...")
        group_parser = GroupParser()
        group_parser.update_groups_in_db(db)
        
        # Обновление расписания
        print("\n[2/2] Обновление расписания...")
        groups = crud.get_all_groups(db)
        print(f"Найдено групп в БД: {len(groups)}")
        
        parser = ScheduleParser()
        success_count = 0
        
        for group in groups:
            group_id = group.group_id
            if parser.save_schedule_to_db(group_id):
                success_count += 1
        
        print(f"\nОбновлено расписание для {success_count} групп")
        
    except Exception as e:
        print(f"Ошибка: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    main()