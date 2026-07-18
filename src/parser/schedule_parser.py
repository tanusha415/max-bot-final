# schedule_parser.py

import requests
from bs4 import BeautifulSoup
import re
from datetime import datetime, timedelta
from src.db.database import SessionLocal
from src.db import models, crud

class ScheduleParser:
    def __init__(self):
        self.base_url = "https://lk.bgsha.ru/Rasp/Rasp.aspx"
    
    def parse_schedule(self, group_id: int, semester: int = 2):
        url = f"{self.base_url}?group={group_id}&sem={semester}"
        print(f"[Parser] Загрузка расписания для группы {group_id}...")
        
        try:
            response = requests.get(url, timeout=10)
            response.encoding = 'windows-1251'
            
            if response.status_code != 200:
                print(f"[Parser] Ошибка загрузки: статус {response.status_code}")
                return []
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Поиск всех строк с занятиями
            data_rows = soup.find_all('tr', class_='dxgvDataRow_MaterialCompact')
            print(f"[Parser] Найдено строк с занятиями: {len(data_rows)}")
            
            if not data_rows:
                print("[Parser] Нет строк с занятиями")
                return []
            
            schedules = []
            
            for row in data_rows:
                # Поиск предыдущей строки с датой
                prev_row = row.find_previous_sibling('tr')
                date_obj = None
                week_type = None
                
                while prev_row:
                    if 'dxgvGroupRow_MaterialCompact' in prev_row.get('class', []):
                        tds = prev_row.find_all('td')
                        if len(tds) >= 2:
                            # Извлечение даты и информации о неделе
                            date_text = tds[1].text.strip()
                            if date_text and '.' in date_text:
                                try:
                                    # Проверка наличия информации о неделе
                                    week_match = re.search(r'\((\w+)\)', date_text)
                                    if week_match:
                                        week_type = week_match.group(1)
                                        date_text = date_text.split('(')[0].strip()
                                    
                                    date_obj = datetime.strptime(date_text, "%d.%m.%Y")
                                except Exception as e:
                                    print(f"[Parser] Ошибка парсинга даты: {e}")
                        break
                    prev_row = prev_row.find_previous_sibling('tr')
                
                # Пропуск занятия, если дата не найдена
                if not date_obj:
                    continue
                
                cols = row.find_all('td')
                if len(cols) < 4:
                    continue
                
                # Извлечение времени
                time_cell = cols[1].text.strip()
                time_match = re.findall(r'(\d{2}:\d{2})', time_cell)
                time_start = time_match[0] if len(time_match) > 0 else ""
                time_end = time_match[1] if len(time_match) > 1 else ""
                
                # Извлечение дисциплины
                lesson_cell = cols[2].text.strip()
                lesson_type = ""
                discipline = lesson_cell
                subgroup = ""
                
                # Определение типа занятия и подгруппы
                type_patterns = [
                    (r'^лек\s*', 'лек'),
                    (r'^лаб\s*', 'лаб'),
                    (r'^пр\s*', 'пр'),
                    (r'^практика\s*', 'практика'),
                    (r'^лабораторная\s*', 'лабораторная'),
                    (r'^сем\s*', 'семинар'),
                    (r'^зач\s*', 'зачёт'),
                    (r'^экз\s*', 'экзамен'),
                ]
                
                for pattern, type_name in type_patterns:
                    if re.match(pattern, lesson_cell):
                        lesson_type = type_name
                        discipline = re.sub(pattern, '', lesson_cell).strip()
                        break
                
                # Извлечение подгруппы
                subgroup_match = re.search(r'п/г\s*(\d+)', discipline)
                if subgroup_match:
                    subgroup = f"п/г {subgroup_match.group(1)}"
                    discipline = re.sub(r'[, ]*п/г\s*\d+', '', discipline).strip()
                
                # Извлечение преподавателя и аудитории
                teacher_room = cols[3].text.strip()
                teacher = ""
                auditorium = ""
                
                if '\n' in teacher_room:
                    parts = teacher_room.split('\n')
                    teacher = parts[0].strip()
                    auditorium = parts[1].strip() if len(parts) > 1 else ""
                else:
                    room_match = re.search(r'ауд\.?\s*(.+)$', teacher_room)
                    if room_match:
                        auditorium = room_match.group(1).strip()
                        teacher = teacher_room[:room_match.start()].strip()
                    else:
                        teacher = teacher_room
                
                schedules.append({
                    'group_id': group_id,
                    'date': date_obj,
                    'time_start': time_start,
                    'time_end': time_end,
                    'lesson_type': lesson_type,
                    'discipline': discipline,
                    'teacher': teacher,
                    'auditorium': auditorium,
                    'subgroup': subgroup,
                    'week_type': week_type
                })
            
            print(f"[Parser] Найдено {len(schedules)} занятий для группы {group_id}")
            return schedules
            
        except Exception as e:
            print(f"[Parser] Ошибка: {e}")
            import traceback
            traceback.print_exc()
            return []
    
    def save_schedule_to_db(self, group_id: int, semester: int = 2):
        schedules = self.parse_schedule(group_id, semester)
        if not schedules:
            return False
        
        db = SessionLocal()
        try:
            db.query(models.Schedule).filter(models.Schedule.group_id == group_id).delete()
            
            for s in schedules:
                crud.create_schedule(
                    db,
                    group_id=s['group_id'],
                    date=s['date'],
                    time_start=s['time_start'],
                    time_end=s['time_end'],
                    lesson_type=s['lesson_type'],
                    discipline=s['discipline'],
                    teacher=s['teacher'],
                    auditorium=s['auditorium'],
                    subgroup=s['subgroup']
                )
            db.commit()
            print(f"[Parser] Сохранено {len(schedules)} занятий для группы {group_id}")
            return True
        except Exception as e:
            print(f"[Parser] Ошибка сохранения: {e}")
            db.rollback()
            return False
        finally:
            db.close()