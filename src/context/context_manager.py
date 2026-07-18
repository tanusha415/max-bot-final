# src/context/context_manager.py

from typing import Dict, Optional, Any
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)

class ContextManager:
    #Управление контекстом диалога пользователя
    
    def __init__(self, ttl_minutes: int = 60):
        self.contexts: Dict[str, Dict] = {}
        self.ttl = timedelta(minutes=ttl_minutes)
        logger.info(f"ContextManager инициализирован (TTL: {ttl_minutes} мин)")
    
    def get_context(self, user_id: str) -> Optional[Dict]:
        #Получение контекста пользователя
        if user_id not in self.contexts:
            return None
        
        context = self.contexts[user_id]
        
        # Проверка срока действия
        if datetime.now() - context['updated_at'] > self.ttl:
            logger.info(f"Контекст пользователя {user_id} истек")
            del self.contexts[user_id]
            return None
        
        return context['data']
    
    def set_context(self, user_id: str, data: Dict):
        #Устанавливание контекста пользователя
        self.contexts[user_id] = {
            'data': data,
            'updated_at': datetime.now()
        }
        logger.info(f"Контекст установлен для {user_id}: {data}")
    
    def update_context(self, user_id: str, key: str, value: Any):
        #Обновление конкретного поля в контексте
        context = self.get_context(user_id)
        if context is None:
            context = {}
        
        context[key] = value
        self.set_context(user_id, context)
    
    def clear_context(self, user_id: str):
        #Очищение контекста пользователя
        if user_id in self.contexts:
            del self.contexts[user_id]
            logger.info(f"Контекст очищен для {user_id}")
    
    def get_last_group(self, user_id: str) -> Optional[str]:
        #Получение последней группы из контекста
        context = self.get_context(user_id)
        if context and 'group' in context:
            return context['group']
        return None
    
    def get_last_group_id(self, user_id: str) -> Optional[int]:
        #Получtybt ID последней группы из контекста
        context = self.get_context(user_id)
        if context and 'group_id' in context:
            return context['group_id']
        return None
    
    def set_last_group(self, user_id: str, group_name: str, group_id: int = None):
        #Сохранение последней группы в контекст
        data = {'group': group_name}
        if group_id:
            data['group_id'] = group_id
        self.update_context(user_id, 'group', group_name)
        if group_id:
            self.update_context(user_id, 'group_id', group_id)
    
    def get_last_date(self, user_id: str) -> Optional[str]:
        #Получение последней даты из контекста
        context = self.get_context(user_id)
        if context and 'date' in context:
            return context['date']
        return None
    
    def set_last_date(self, user_id: str, date_str: str):
        self.update_context(user_id, 'date', date_str)
    
    def is_question_about_schedule(self, text: str) -> bool:
        keywords = ['расписание', 'пары', 'занятия', 'уроки', 'расписан', 'пар', 'занят', 'пара']
        return any(kw in text.lower() for kw in keywords)
    
    def extract_question_without_group(self, text: str) -> str:
        #Извлечение вопрос без упоминания группы"""
        import re
        # Удаление названия групп (например, oБ-521-ПИ, 521)
        cleaned = re.sub(r'[а-яА-Яa-zA-Z]+\s*[-]?\s*\d{3}\s*[-]?\s*[а-яА-Яa-zA-Z]*', '', text)
        # Удаление лишних пробелов
        cleaned = ' '.join(cleaned.split())
        return cleaned.strip()

# Глобальный экземпляр
context_manager = ContextManager()