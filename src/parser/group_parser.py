# src/parser/group_parser.py

import requests
from bs4 import BeautifulSoup
import re
import time
from src.db import crud


class GroupParser:
    def __init__(self):
        self.base_url = "https://lk.bgsha.ru/Rasp/"
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'ru-RU,ru;q=0.8,en-US;q=0.5,en;q=0.3',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Referer': 'https://lk.bgsha.ru/Rasp/',
        })
    
    def _extract_hidden_field(self, soup, field_name):
        # Извлечение значения скрытого поля из HTML
        if not soup:
            return ""
        tag = soup.find('input', {'type': 'hidden', 'name': field_name})
        if tag and tag.get('value'):
            return tag.get('value')
        return ""
    
    def get_all_groups(self):
        # Парсинг списка всех групп с https://lk.bgsha.ru/Rasp/
        all_groups = []
        page = 1
        max_pages = 5
        
        print("[Parser] Начинаем парсинг групп...")
        
        while page <= max_pages:
            print(f"[Parser] Загрузка страницы {page}...")
            
            try:
                time.sleep(1.5)
                
                if page == 1:
                    response = self.session.get(self.base_url, timeout=15)
                else:
                    # Попытка GET с параметром page
                    response = self.session.get(f"{self.base_url}?page={page}", timeout=15)
                
                response.encoding = 'windows-1251'
                
                if response.status_code != 200:
                    print(f"[Parser] Ошибка загрузки: статус {response.status_code}")
                    break
                
                soup = BeautifulSoup(response.text, 'html.parser')
                
                # Проверка на ошибку ViewState
                if "Неверное состояние вида" in response.text or "Invalid viewstate" in response.text:
                    print("[Parser] Ошибка ViewState! Перезагружаем сессию...")
                    self.session = requests.Session()
                    self.session.headers.update({
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                    })
                    response = self.session.get(self.base_url, timeout=15)
                    response.encoding = 'windows-1251'
                    soup = BeautifulSoup(response.text, 'html.parser')
                    page = 1
                    continue
                
                # Поиск таблицы
                table = soup.find('table')
                if not table:
                    table = soup.find('table', class_='dxgvTable')
                    if not table:
                        print("[Parser] Таблица не найдена")
                        break
                
                rows = table.find_all('tr')
                found_on_page = 0
                
                for row in rows:
                    cols = row.find_all('td')
                    if len(cols) >= 4:
                        name_tag = cols[0].find('a')
                        if name_tag:
                            name = name_tag.text.strip()
                            href = name_tag.get('href', '')
                            group_id = None
                            if href:
                                match = re.search(r'group=(\d+)', href)
                                if match:
                                    group_id = int(match.group(1))
                        else:
                            name = cols[0].text.strip()
                            group_id = None
                        
                        if not name or name in ['Группа', 'Направления/специальности', 'Факультет', 'Курс']:
                            continue
                        
                        if not group_id:
                            continue
                        
                        faculty = cols[2].text.strip()
                        course_text = cols[3].text.strip()
                        course_match = re.search(r'\d+', course_text)
                        course = int(course_match.group()) if course_match else None
                        
                        group_data = {
                            'id': group_id,
                            'name': name,
                            'faculty': faculty,
                            'course': course
                        }
                        all_groups.append(group_data)
                        found_on_page += 1
                        
                        if found_on_page <= 10 or found_on_page % 10 == 0:
                            print(f"[Parser] Найдена группа: {name} (ID: {group_id})")
                
                print(f"[Parser] На странице {page} найдено групп: {found_on_page}")
                
                # Проверка наличия следующей страницы
                page_text = re.search(r'Страница\s+(\d+)\s+из\s+(\d+)', response.text)
                if page_text:
                    current = int(page_text.group(1))
                    total = int(page_text.group(2))
                    print(f"[Parser] Страница {current} из {total}")
                    if current < total:
                        page += 1
                        continue
                    else:
                        break
                
                # Поиск ссылок на страницы
                page_links = soup.find_all('a', href=re.compile(r'page=\d+'))
                if page_links:
                    max_page = 1
                    for link in page_links:
                        match = re.search(r'page=(\d+)', link.get('href', ''))
                        if match:
                            num = int(match.group(1))
                            if num > max_page:
                                max_page = num
                    if max_page > page:
                        page += 1
                        continue
                
                break
                
            except Exception as e:
                print(f"[Parser] Ошибка: {e}")
                import traceback
                traceback.print_exc()
                break
        
        print(f"[Parser] Всего найдено групп: {len(all_groups)}")
        return all_groups
    
    def update_groups_in_db(self, db):
        # Обновление списка групп в базе данных
        print("[Parser] Начинаем обновление списка групп...")
        
        try:
            groups = self.get_all_groups()
            
            if not groups:
                print("[Parser] Не найдено ни одной группы. Проверьте доступность сайта.")
                return False
            
            saved_count = 0
            for group_data in groups:
                try:
                    crud.create_group(
                        db,
                        group_id=group_data['id'],
                        name=group_data['name'],
                        faculty=group_data['faculty'],
                        course=group_data['course']
                    )
                    saved_count += 1
                except Exception as e:
                    print(f"[Parser] Ошибка сохранения группы {group_data['name']}: {e}")
            
            db.commit()
            print(f"[Parser] Успешно сохранено {saved_count} групп")
            
            total = crud.count_groups(db)
            print(f"[Parser] Всего групп в БД: {total}")
            
            return True
            
        except Exception as e:
            print(f"[Parser] Ошибка: {e}")
            db.rollback()
            import traceback
            traceback.print_exc()
            return False