"""
Модуль управления настройками приложения.
Настройки хранятся в JSON-файле (output/settings.json).
Класс Settings автоматически загружает существующие настройки при создании
и сохраняет изменения сразу после вызова set().
Если файл настроек повреждён или отсутствует — используются DEFAULTS.
"""

import json
import os
from pathlib import Path


class Settings:
    """
    Менеджер настроек приложения.
    Паттерн: простое key-value хранилище с автосохранением.
    """

    # Путь относительно рабочей директории.
    FILE = "output/settings.json"

    # Значения по умолчанию для всех настроек.
    DEFAULTS = {
        "theme": "dark",               # "dark" или "light" — влияет на цвета GUI
        "default_path": "",          # Путь по умолчанию для диалога выбора папки
        "confirm_delete": True,        # Показывать подтверждение перед удалением
        "confirm_organize": True,      # Показывать подтверждение перед организацией
        "sound_notifications": True,   # Звуковые уведомления (заготовка для будущего)
        "log_cleanup_days": 7,       # Автоочистка session_log старше N дней (0 = выкл)
        "download_cleanup_days": 30, # Порог для автоочистки Загрузок (дней)
        "conflict_action": "rename",   # Действие при конфликте имён: overwrite / skip / rename
    }

    def __init__(self):
        """
        Создаёт экземпляр и сразу пытается загрузить настройки из файла.
        """
        self._data = dict(self.DEFAULTS)
        self.load()

    def load(self):
        """
        Загружает настройки из JSON-файла.
        Если файл не существует или повреждён — оставляет DEFAULTS.
        """
        if os.path.exists(self.FILE):
            try:
                with open(self.FILE, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    # update() перезапишет только существующие в loaded ключи,
                    # оставив остальные значения по умолчанию.
                    self._data.update(loaded)
            except Exception:
                pass

    def save(self):
        """
        Сохраняет текущие настройки в JSON-файл.
        Создаёт папку output/, если она ещё не существует.
        """
        os.makedirs(os.path.dirname(self.FILE), exist_ok=True)
        with open(self.FILE, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)

    def get(self, key):
        """
        Получить значение настройки.
        Args:
            key: Имя настройки.
        Returns:
            Значение настройки или значение по умолчанию, если ключ неизвестен.
        """
        return self._data.get(key, self.DEFAULTS.get(key))

    def set(self, key, value):
        """
        Установить значение настройки и немедленно сохранить в файл.
        Args:
            key: Имя настройки.
            value: Новое значение.
        """
        self._data[key] = value
        self.save()

    def reset(self):
        """
        Сбросить все настройки к значениям по умолчанию и сохранить.
        """
        self._data = dict(self.DEFAULTS)
        self.save()
