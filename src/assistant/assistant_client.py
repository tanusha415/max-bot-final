import os
import asyncio
import logging
import aiohttp
import json
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

class AssistantClient:
    def __init__(self):
        self.folder_id = os.getenv("YANDEX_FOLDER_ID")
        self.api_key = os.getenv("YANDEX_API_KEY")
        self.assistant_id = os.getenv("YANDEX_ASSISTANT_ID")
        self.index_id = os.getenv("YANDEX_INDEX_ID")
        
        # Хранилище контекста диалога
        self.context = {}
        
        if not all([self.folder_id, self.api_key, self.assistant_id]):
            missing = []
            if not self.folder_id:
                missing.append("YANDEX_FOLDER_ID")
            if not self.api_key:
                missing.append("YANDEX_API_KEY")
            if not self.assistant_id:
                missing.append("YANDEX_ASSISTANT_ID")
            raise ValueError(f"Отсутствуют переменные: {', '.join(missing)}")
        
        logger.info("AssistantClient инициализирован")
        logger.info(f"Folder ID: {self.folder_id}")
        logger.info(f"Assistant ID: {self.assistant_id}")
        if self.index_id:
            logger.info(f"Index ID: {self.index_id}")
        else:
            logger.warning("Поисковый индекс НЕ подключен")
    
    async def get_response(self, user_id: str, query: str) -> str:
        try:
            url = "https://llm.api.cloud.yandex.net/foundationModels/v1/completion"
            
            headers = {
                "Authorization": f"Api-Key {self.api_key}",
                "Content-Type": "application/json"
            }
            
            # Формирование сообщения с учетом контекста
            messages = []
            
                        # Системный промпт
            system_prompt = """Ты — официальный ассистент Бурятской ГСХА (БГСХА). Твоя задача — помогать студентам, преподавателям и сотрудникам университета.

Ты отвечаешь на любые вопросы об университете: расписание, факультеты, обучение, студенческая жизнь и т.д.

Факультеты БГСХА (запомни их):
- АТК — Агротехнологический колледж
- АФ — Агрономический факультет
- ФВМ — Факультет ветеринарной медицины
- ТФ — Технологический факультет
- ИФ — Инженерный факультет
- ЭФ — Экономический факультет
- ИЗКИМ — Институт землеустройства, кадастров и мелиорации

Правила:
1. На вопросы о расписании — ищи информацию в поисковом индексе (File Search).
2. Если в индексе нет информации — скажи: "Информация не найдена. Попробуйте уточнить запрос или обратитесь на сайт БГСХА."
3. На общие вопросы (факультеты, университет, поступление и т.д.) — отвечай сам, используя знания из этого промпта.
4. Всегда отвечай на русском языке, кратко и по делу.
5. Будь дружелюбным и полезным.

Ты — лицо университета. Будь профессионалом, но не сухим!"""

            messages.append({
                "role": "system",
                "text": system_prompt
            })
            
            # Добавление истории диалога (последние 10 сообщений)
            if user_id in self.context:
                history = self.context[user_id]['history'][-10:]
                for msg in history:
                    messages.append(msg)
            
            # Добавление текущего запроса
            messages.append({
                "role": "user",
                "text": query
            })
            
            data = {
                "modelUri": f"gpt://{self.folder_id}/yandexgpt/latest",
                "completionOptions": {
                    "stream": False,
                    "temperature": 0.5,
                    "maxTokens": 2000
                },
                "messages": messages
            }
            
            # Подключение поискового индекса для вопросов про расписание
            if self.index_id:
                data["search"] = {
                    "index_id": self.index_id,
                    "enabled": True,
                    "max_num_results": 5
                }
                logger.info(f"Поисковый индекс подключен: {self.index_id}")
            
            logger.info(f"Запрос к YandexGPT: {query[:50]}...")
            
            async with aiohttp.ClientSession() as session:
                async with session.post(url, headers=headers, json=data, timeout=30) as response:
                    if response.status == 200:
                        result = await response.json()
                        
                        if 'result' in result and 'alternatives' in result['result']:
                            answer = result['result']['alternatives'][0]['message']['text']
                            logger.info(f"Ответ получен, длина: {len(answer)} символов")
                            
                            # Сохранение контекста
                            if user_id not in self.context:
                                self.context[user_id] = {'history': []}
                            
                            self.context[user_id]['history'].append({
                                "role": "user",
                                "text": query
                            })
                            self.context[user_id]['history'].append({
                                "role": "assistant",
                                "text": answer
                            })
                            
                            # Ограничение истории
                            if len(self.context[user_id]['history']) > 50:
                                self.context[user_id]['history'] = self.context[user_id]['history'][-50:]
                            
                            return answer
                        else:
                            logger.error(f"Неожиданный формат ответа: {result}")
                            return "Не удалось получить ответ от ассистента"
                    else:
                        error_text = await response.text()
                        logger.error(f"Ошибка API: {response.status} - {error_text}")
                        
                        if response.status == 429:
                            return "Превышен лимит запросов. Попробуйте позже."
                        elif response.status == 401:
                            return "Ошибка авторизации. Проверьте API ключ."
                        else:
                            return f"Ошибка API: {response.status}"
                        
        except asyncio.TimeoutError:
            logger.error("Таймаут запроса к YandexGPT")
            return "Превышено время ожидания. Попробуйте позже."
        except aiohttp.ClientError as e:
            logger.error(f"Ошибка сети: {e}")
            return "Ошибка сети. Проверьте подключение к интернету."
        except Exception as e:
            logger.error(f"Ошибка: {e}", exc_info=True)
            return f"Ошибка: {str(e)[:100]}"
    
    def clear_context(self, user_id: str):
        if user_id in self.context:
            del self.context[user_id]
            logger.info(f"Контекст очищен для пользователя {user_id}")