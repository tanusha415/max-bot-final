import asyncio
import os
import re
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, List
from collections import defaultdict
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

try:
    from obabot import create_bot
    logger.info("Используется obabot")
except ImportError:
    try:
        from max import create_bot
        logger.info("Используется max")
    except ImportError:
        logger.error("Не найден модуль create_bot")
        exit(1)

from src.assistant.assistant_client import AssistantClient
from src.db.database import SessionLocal
from src.db import crud

# Константы
DAYS_RU = {
    'Monday': 'ПН', 'Tuesday': 'ВТ', 'Wednesday': 'СР',
    'Thursday': 'ЧТ', 'Friday': 'ПТ', 'Saturday': 'СБ', 'Sunday': 'ВС'
}

CACHE = {
    'groups': None,
    'groups_last_update': None,
    'schedule': defaultdict(list),
    'schedule_last_update': defaultdict(datetime)
}
CACHE_TTL = 300

USER_CONTEXT: Dict[str, Dict] = {}
processed_messages = set()


def get_welcome_text():
    return """Привет! Я бот-расписание Бурятской ГСХА.

ЧТО Я УМЕЮ:
- Показ расписания занятий
- Поиск по преподавателю
- Показ групп факультета
- Ответы на вопросы через ИИ

КАК СПРОСИТЬ:
1. "521 на 25.05" - расписание на дату
2. "расписание 521" - на текущую неделю
3. "преподаватель Иванов" - поиск по преподавателю
4. "АФ" - список групп

КОМАНДЫ:
/stats - моя статистика"""


def get_help_text():
    return """ПОМОЩЬ ПО БОТУ

ЧТО Я УМЕЮ:
- Показ расписания занятий
- Поиск по преподавателю
- Показ групп факультета
- Ответы на вопросы через ИИ

КАК СПРОСИТЬ:
- "521 на 25.05" - расписание на дату
- "расписание 521" - на текущую неделю
- "преподаватель Иванов" - поиск по преподавателю
- "АФ" - список групп

КОМАНДЫ:
/start - показ этого сообщения
/stats - моя статистика"""


def get_week_type(date: datetime) -> str:
    week_number = date.isocalendar()[1]
    return 'Вторая' if week_number % 2 == 0 else 'Первая'


def get_lesson_number(time_start: str) -> str:
    time_map = {
        '08:30': '1', '08:00': '1',
        '09:40': '2', '10:10': '2',
        '11:50': '3', '12:00': '3',
        '13:30': '4', '14:00': '4',
        '15:20': '5', '15:30': '5',
        '17:00': '6', '18:30': '7'
    }
    return time_map.get(time_start[:5], '')


def parse_date_from_query(text: str) -> Optional[datetime]:
    text_lower = text.lower()
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    current_year = datetime.now().year
    
    if re.search(r'сегодня', text_lower):
        return today
    if re.search(r'завтра', text_lower):
        return today + timedelta(days=1)
    if re.search(r'послезавтра', text_lower):
        return today + timedelta(days=2)
    
    day_mapping = {
        'понедельник': 0, 'пн': 0,
        'вторник': 1, 'вт': 1,
        'среда': 2, 'ср': 2,
        'четверг': 3, 'чт': 3,
        'пятница': 4, 'пт': 4,
        'суббота': 5, 'сб': 5,
        'воскресенье': 6, 'вс': 6
    }
    
    for day_name, day_num in day_mapping.items():
        if day_name in text_lower:
            current_weekday = today.weekday()
            days_until = (day_num - current_weekday) % 7
            if days_until == 0:
                days_until = 7
            return today + timedelta(days=days_until)
    
    patterns = [
        r'(\d{2})\.(\d{2})\.(\d{4})',
        r'(\d{2})\.(\d{2})',
        r'на\s+(\d{2})\s*[\.]\s*(\d{2})',
        r'(\d{2})\s*[\.]\s*(\d{2})',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            groups = match.groups()
            if len(groups) == 3:
                day, month, year = map(int, groups)
                try:
                    return datetime(year, month, day)
                except ValueError:
                    return None
            elif len(groups) == 2:
                day, month = map(int, groups)
                try:
                    return datetime(current_year, month, day)
                except ValueError:
                    return None
    return None


def normalize_group_name(name: str) -> str:
    name = re.sub(r'\s*[-]\s*', '-', name.strip())
    name = name.replace('О', 'O').replace('о', 'o')
    name = re.sub(r'\s+', '', name)
    return name.lower()


def find_group(query: str, groups_cache: List) -> Optional:
    """Поиск группы в кэше (список словарей)"""
    if not groups_cache:
        return None
    
    clean_query = re.sub(r'(расписание|группа|на|за|в)\s*', '', query, flags=re.IGNORECASE).strip()
    
    digits = re.search(r'\b(\d{3})\b', clean_query)
    if digits:
        digit_str = digits.group(1)
        
        # Сначала точное совпадение (группа заканчивается на эти цифры)
        exact_matches = []
        partial_matches = []
        
        for g in groups_cache:
            # Проверка окончания группы на номер
            if g['name'].endswith(f"-{digit_str}") or g['name'].endswith(f"-{digit_str}-") or g['name'].endswith(f"-{digit_str}]"):
                exact_matches.append(g)
            elif digit_str in g['name']:
                partial_matches.append(g)
        
        # Сначала точные совпадения
        if exact_matches:
            # При нескольких точных совпадениях - выбор первой
            return exact_matches[0]
        elif partial_matches:
            return partial_matches[0]
    
    # Поиск по полному названию группы
    normalized_query = normalize_group_name(clean_query)
    for g in groups_cache:
        if normalize_group_name(g['name']) == normalized_query:
            return g
    
    # Частичное совпадение
    for g in groups_cache:
        norm_name = normalize_group_name(g['name'])
        if normalized_query in norm_name or norm_name in normalized_query:
            return g
    
    return None


def format_schedule_text(schedules: List, group_name: str = None, date: datetime = None, teacher: str = None) -> str:
    if not schedules:
        if teacher:
            return f"Нет занятий у преподавателя {teacher}"
        if group_name and date:
            return f"Нет занятий для группы {group_name} на {date.strftime('%d.%m.%Y')}."
        return f"Нет занятий для группы {group_name if group_name else 'указанной группы'}"
    
    days = defaultdict(list)
    for s in schedules:
        date_key = s['date'].strftime("%Y-%m-%d")
        days[date_key].append(s)
    
    text_parts = []
    
    if teacher:
        text_parts.append(f"Расписание преподавателя {teacher}")
    elif group_name:
        if date:
            text_parts.append(f"Расписание группы {group_name} на {date.strftime('%d.%m.%Y')}")
        else:
            text_parts.append(f"Расписание группы {group_name}")
    else:
        text_parts.append("Расписание занятий")
    
    text_parts.append("")
    text_parts.append("=" * 50)
    text_parts.append("")
    
    for date_key in sorted(days.keys())[:7]:
        day_schedules = sorted(days[date_key], key=lambda x: x['time_start'])
        date_obj = day_schedules[0]['date']
        
        date_str = date_obj.strftime("%d.%m.%Y")
        day_name = DAYS_RU.get(date_obj.strftime('%A'), date_obj.strftime('%A'))
        week_type = get_week_type(date_obj)
        
        text_parts.append(f"[ {date_str} ({day_name}, {week_type} неделя) ]")
        text_parts.append("")
        
        for s in day_schedules:
            lesson_num = get_lesson_number(s['time_start'])
            if lesson_num:
                text_parts.append(f"  {lesson_num}. {s['time_start']}-{s['time_end']} {s['discipline']}")
            else:
                text_parts.append(f"     {s['time_start']}-{s['time_end']} {s['discipline']}")
            
            details = []
            if s.get('teacher'):
                details.append(s['teacher'])
            if s.get('auditorium'):
                details.append(f"ауд. {s['auditorium']}")
            if s.get('lesson_type'):
                details.append(s['lesson_type'])
            if s.get('subgroup'):
                details.append(s['subgroup'])
            
            if details:
                text_parts.append(f"     ({', '.join(details)})")
            
            text_parts.append("")
        
        text_parts.append("-" * 50)
        text_parts.append("")
    
    return "\n".join(text_parts)


async def get_cached_groups(db) -> List:
    """Возврат списка словарей групп (не объектов SQLAlchemy)"""
    current_time = datetime.now()
    if (CACHE['groups'] is None or 
        CACHE['groups_last_update'] is None or 
        (current_time - CACHE['groups_last_update']).seconds > CACHE_TTL):
        
        groups = crud.get_all_groups(db)
        CACHE['groups'] = [
            {
                'id': g.id,
                'group_id': g.group_id,
                'name': g.name,
                'faculty': g.faculty,
                'course': g.course
            }
            for g in groups
        ]
        CACHE['groups_last_update'] = current_time
        logger.info(f"Обновление кэша групп: {len(CACHE['groups'])}")
    
    return CACHE['groups']


async def get_cached_schedule(db, group_id: int) -> List:
    """Возврат списка словарей расписания (не объектов SQLAlchemy)"""
    current_time = datetime.now()
    key = str(group_id)
    if (key not in CACHE['schedule'] or 
        key not in CACHE['schedule_last_update'] or 
        (current_time - CACHE['schedule_last_update'][key]).seconds > CACHE_TTL):
        
        schedules = crud.get_schedule_by_group(db, group_id, limit=500)
        CACHE['schedule'][key] = [
            {
                'id': s.id,
                'group_id': s.group_id,
                'date': s.date,
                'time_start': s.time_start,
                'time_end': s.time_end,
                'lesson_type': s.lesson_type,
                'discipline': s.discipline,
                'teacher': s.teacher,
                'auditorium': s.auditorium,
                'subgroup': s.subgroup
            }
            for s in schedules
        ]
        CACHE['schedule_last_update'][key] = current_time
        logger.info(f"Обновление кэша расписания: {len(CACHE['schedule'][key])} занятий")
    
    return CACHE['schedule'][key]


def check_env():
    required = ['MAX_TOKEN', 'YANDEX_FOLDER_ID', 'YANDEX_API_KEY', 'YANDEX_ASSISTANT_ID']
    missing = [var for var in required if not os.getenv(var)]
    if missing:
        raise ValueError(f"Отсутствуют: {', '.join(missing)}")
    logger.info("Все переменные на месте")

try:
    check_env()
except Exception as e:
    logger.error(str(e))
    exit(1)

logger.info("Создание бота...")
try:
    bot, dp, router = create_bot(max_token=os.getenv("MAX_TOKEN"))
    logger.info("Бот создан")
except Exception as e:
    logger.error(f"Ошибка: {e}")
    exit(1)

assistant_client = None
try:
    assistant_client = AssistantClient()
    logger.info("Инициализация ассистента")
except Exception as e:
    logger.error(f"Ошибка: {e}")
    logger.warning("Бот без ассистента")


@router.message()
async def handle_message(message):
    msg_key = f"{message.from_user.id}_{message.message_id}"
    if msg_key in processed_messages:
        return
    
    processed_messages.add(msg_key)
    
    logger.info("=" * 60)
    logger.info(f"Обработка: {message.text if hasattr(message, 'text') else 'голосовое'}")
    logger.info("=" * 60)
    
    try:
        user_id = str(message.from_user.id)
        user_name = message.from_user.first_name or ""
        username = message.from_user.username or None
        user_query = message.text if hasattr(message, 'text') else ""
        
        if not user_query:
            processed_messages.discard(msg_key)
            return
        
        # Сохранение пользователя
        db = SessionLocal()
        try:
            user = crud.get_user_by_id(db, user_id)
            if not user:
                crud.get_or_create_user(
                    db,
                    user_id,
                    username=username,
                    first_name=user_name,
                    last_name=message.from_user.last_name if hasattr(message.from_user, 'last_name') else None
                )
                welcome_text = get_welcome_text()
                await message.answer(welcome_text)
                crud.save_message(db, user_id, user_name, user_query, welcome_text)
                processed_messages.discard(msg_key)
                return
        except Exception as e:
            logger.error(f"Ошибка: {e}")
        finally:
            db.close()
        
        # ====== ОСНОВНАЯ ЛОГИКА ======
        db = SessionLocal()
        handled = False
        response_text = None
        
        try:
            # 1. КОМАНДЫ
            if user_query.startswith('/start'):
                response_text = get_welcome_text()
                await message.answer(response_text)
                crud.save_message(db, user_id, user_name, user_query, response_text)
                handled = True
            
            elif user_query.startswith('/help'):
                response_text = get_help_text()
                await message.answer(response_text)
                crud.save_message(db, user_id, user_name, user_query, response_text)
                handled = True
            
            elif user_query.startswith('/stats'):
                try:
                    user = crud.get_user_by_id(db, user_id)
                    if user:
                        user.last_activity = datetime.utcnow()
                        db.commit()
                    
                    stats = crud.get_user_stats(db, user_id)
                    if stats:
                        response_text = f"Статистика\n\nИмя: {stats['first_name']}\nСообщений: {stats['messages_count']}\nПоследняя активность: {stats['last_activity'].strftime('%d.%m.%Y %H:%M')} (UTC)"
                        await message.answer(response_text)
                        crud.save_message(db, user_id, user_name, user_query, response_text)
                    else:
                        response_text = "У вас пока нет статистики"
                        await message.answer(response_text)
                except Exception as e:
                    logger.error(f"Ошибка: {e}")
                    response_text = "Ошибка получения статистики"
                    await message.answer(response_text)
                handled = True
            
            # 2. ПРИВЕТСТВИЕ
            if not handled:
                words = user_query.lower().strip().split()
                if len(words) == 1 and re.search(r'^(привет|здравствуй|добрый день|hello|hi|ку|здравствуйте)$', words[0]):
                    response_text = get_help_text()
                    await message.answer(response_text)
                    crud.save_message(db, user_id, user_name, user_query, response_text)
                    handled = True
            
            # 3. ПОМОЩЬ
            if not handled and re.search(r'(что ты умеешь|как пользоваться|помощь|help|команды|что можешь|справка)', user_query.lower()):
                response_text = get_help_text()
                await message.answer(response_text)
                crud.save_message(db, user_id, user_name, user_query, response_text)
                handled = True
            
            # 4. ФАКУЛЬТЕТ
            if not handled:
                general_words = ['какие', 'расскажи', 'что такое', 'что значит', 'про', 'о', 'об']
                is_general = any(word in user_query.lower() for word in general_words)
                
                faculty_list = ['АТК', 'АФ', 'ФВМ', 'ТФ', 'ИФ', 'ЭФ']
                faculty_name = None
                
                if not is_general:
                    for fac in faculty_list:
                        if fac in user_query.upper():
                            faculty_name = fac
                            break
                
                if not faculty_name and not is_general:
                    match = re.search(r'(?:факультет|фак|специальность|спец)\s+([а-яА-Яa-zA-Z]+)', user_query)
                    if match:
                        faculty_name = match.group(1).strip().upper()
                
                if faculty_name:
                    all_groups = await get_cached_groups(db)
                    faculty_groups = [g for g in all_groups if g['faculty'] and faculty_name in g['faculty'].strip().upper()]
                    
                    if faculty_groups:
                        groups_list = "\n".join([f"- {g['name']}" for g in faculty_groups])
                        response_text = f"Группы факультета {faculty_name} ({len(faculty_groups)} групп):\n\n{groups_list}"
                        await message.answer(response_text)
                        crud.save_message(db, user_id, user_name, user_query, response_text)
                    else:
                        available = ", ".join(sorted(set(g['faculty'] for g in all_groups if g['faculty'])))
                        response_text = f"Факультет '{faculty_name}' не найден.\n\nДоступные: {available}"
                        await message.answer(response_text)
                    handled = True
            
            # 5. ПОИСК ПО ПРЕПОДАВАТЕЛЮ
            if not handled:
                logger.info("Поиск преподавателя...")
                teacher_match = re.search(r'(?:преподаватель|преп|учитель)\s+([а-яА-Яa-zA-Z\s\.\-]+)', user_query, re.IGNORECASE)
                logger.info(f"teacher_match: {teacher_match}")
                
                if teacher_match:
                    teacher_name = teacher_match.group(1).strip()
                    logger.info(f"teacher_name: {teacher_name}")
                    
                    target_date = parse_date_from_query(user_query)
                    
                    all_groups = await get_cached_groups(db)
                    all_schedules = []
                    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
                    
                    for group in all_groups:
                        schedules = await get_cached_schedule(db, group['group_id'])
                        for s in schedules:
                            if s['teacher'] and teacher_name.lower() in s['teacher'].lower():
                                if target_date:
                                    if s['date'].date() == target_date.date():
                                        all_schedules.append(s)
                                else:
                                    if today <= s['date'] <= today + timedelta(days=7):
                                        all_schedules.append(s)
                    
                    logger.info(f"Найдено занятий: {len(all_schedules)}")
                    
                    if all_schedules:
                        all_schedules.sort(key=lambda x: x['date'])
                        response_text = format_schedule_text(all_schedules, teacher=teacher_name)
                        
                        if len(response_text) > 4000:
                            for i in range(0, len(response_text), 4000):
                                await message.answer(response_text[i:i+4000])
                        else:
                            await message.answer(response_text)
                        crud.save_message(db, user_id, user_name, user_query, response_text)
                    else:
                        teacher_exists = False
                        for group in all_groups:
                            schedules = await get_cached_schedule(db, group['group_id'])
                            for s in schedules:
                                if s['teacher'] and teacher_name.lower() in s['teacher'].lower():
                                    teacher_exists = True
                                    break
                            if teacher_exists:
                                break
                        
                        if not teacher_exists:
                            response_text = f"Преподаватель '{teacher_name}' не найден."
                        else:
                            if target_date:
                                response_text = f"Нет занятий у преподавателя {teacher_name} на {target_date.strftime('%d.%m.%Y')}."
                            else:
                                response_text = f"Нет занятий у преподавателя {teacher_name} на текущей неделе."
                        await message.answer(response_text)
                    handled = True
            
            # 6. ПОИСК ПО ГРУППЕ (с проверкой контекста)
            if not handled:
                all_groups = await get_cached_groups(db)
                found = None
                
                # Проверка признаков группы/расписания в запросе
                has_group_indicators = (
                    re.search(r'\b\d{3}\b', user_query) or  # три цифры
                    re.search(r'(расписание|группа|занятия|пар)', user_query.lower()) or  # ключевые слова
                    re.search(r'(завтра|сегодня|послезавтра|\d{2}\.\d{2}|понедельник|вторник|среда|четверг|пятница|суббота|воскресенье)', user_query.lower())  # дата/день
                )
                
                if has_group_indicators:
                    # Проверка контекста
                    context = USER_CONTEXT.get(user_id)
                    if context and 'group' in context:
                        has_date = re.search(r'(завтра|сегодня|послезавтра|\d{2}\.\d{2}|понедельник|вторник|среда|четверг|пятница|суббота|воскресенье)', user_query.lower())
                        if has_date:
                            logger.info(f"Использование контекста: группа {context['group']}")
                            for g in all_groups:
                                if g['name'] == context['group']:
                                    found = g
                                    break
                    
                    # Поиск группы в запросе (при отсутствии контекста)
                    if not found:
                        found = find_group(user_query, all_groups)
                    
                    if found:
                        USER_CONTEXT[user_id] = {'group': found['name'], 'group_id': found['group_id']}
                        logger.info(f"Сохранение контекста: группа {found['name']} для пользователя {user_id}")
                        
                        schedules = await get_cached_schedule(db, found['group_id'])
                        target_date = parse_date_from_query(user_query)
                        
                        if target_date:
                            filtered = [s for s in schedules if s['date'].date() == target_date.date()]
                            if filtered:
                                response_text = format_schedule_text(filtered, found['name'], target_date)
                            else:
                                response_text = f"Нет занятий для группы {found['name']} на {target_date.strftime('%d.%m.%Y')}."
                        else:
                            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
                            future_limit = today + timedelta(days=7)
                            filtered = [s for s in schedules if today <= s['date'] <= future_limit]
                            if filtered:
                                response_text = format_schedule_text(filtered, found['name'])
                            else:
                                response_text = f"Нет занятий для группы {found['name']} на текущей неделе."
                        
                        await message.answer(response_text)
                        crud.save_message(db, user_id, user_name, user_query, response_text)
                        handled = True
                    else:
                        # Обработка случая, когда группа не найдена
                        digits = re.search(r'\b(\d{3})\b', user_query)
                        if digits:
                            response_text = f"Группа '{digits.group(1)}' не найдена."
                        else:
                            response_text = "Не удалось найти группу. Попробуйте указать номер группы (например, 521)."
                        await message.answer(response_text)
                        handled = True

            # 7. АССИСТЕНТ (для общих вопросов)
            if not handled and assistant_client and user_query:
                logger.info("Отправка запроса в ассистент...")
                try:
                    response_text = await assistant_client.get_response(user_id, user_query)
                    await message.answer(response_text)
                    crud.save_message(db, user_id, user_name, user_query, response_text)
                except Exception as e:
                    logger.error(f"Ошибка: {e}")
                    response_text = "Ошибка при обращении к ассистенту"
                    await message.answer(response_text)
                handled = True
            
            if not handled:
                response_text = "Не удалось обработать запрос"
                await message.answer(response_text)
            
        except Exception as e:
            logger.error(f"Ошибка: {e}")
            await message.answer(f"Ошибка: {str(e)[:100]}")
        finally:
            db.close()
        
    except Exception as e:
        logger.error(f"Ошибка: {e}")
        try:
            await message.answer(f"Ошибка: {str(e)[:100]}")
        except:
            pass
    
    finally:
        await asyncio.sleep(3)
        processed_messages.discard(msg_key)


async def main():
    logger.info("Запуск бота!")
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Остановка бота")