"""
Модуль сканирования файловой системы.
Задача — рекурсивно обойти указанную папку, собрать метаданные о каждом файле
(имя, расширение, размер, даты создания/изменения) и распределить файлы
по категориям (Документы, Изображения, Видео и т.д.).
Основнй класс: FileScanner
"""

import os
from pathlib import Path
from typing import Dict, List
from datetime import datetime


class FileScanner:
    """
    Сканер файловой системы.
    При создании принимает путь к целевой папке. Метод scan() обходит все
    подпапки рекурсивно и формирует список словарей с метаданными.
    Категоризация работает по расширению файла (см. CATEGORIES).
    """
    # Словарь категорий: ключ — человекочитаемое название,
    # значение — список расширений (в нижнем регистре).
    # Файлы с расширениями вне этого списка попадают в категорию "Другое".
    CATEGORIES = {
        "Документы": [".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt", ".xls", ".xlsx", ".ppt", ".pptx", ".csv"],
        "Изображения": [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".svg", ".webp", ".ico", ".tiff"],
        "Видео": [".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm", ".m4v"],
        "Музыка": [".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma", ".m4a"],
        "Архивы": [".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"],
        "Программы": [".exe", ".msi", ".dmg", ".pkg", ".deb", ".rpm", ".appimage"],
        "Код": [".py", ".js", ".html", ".css", ".java", ".cpp", ".c", ".h", ".go", ".rs", ".php", ".json", ".xml"],
        "Другое": []  # резервная категория
    }

    def __init__(self, target_path: str):
        """
        Инициализация сканера.
        Args:
            target_path: Путь к папке, которую нужно просканировать.
                         Приводится к абсолютному пути через resolve().
        """
        self.target_path = Path(target_path).resolve()
        self.files: List[Dict] = []

    def scan(self) -> List[Dict]:
        """
        Рекурсивно сканирует target_path и заполняет self.files.
        Returns:
            Список словарей с метаданными о каждом файле.
            Каждый словарь содержит:
                - path          — абсолютный путь (str)
                - name          — имя файла (str)
                - extension     — расширение в нижнем регистре (str)
                - category      — категория из CATEGORIES (str)
                - size_bytes    — размер в байтах (int)
                - size_mb       — размер в мегабайтах (float)
                - modified_time — время последнего изменения (str, YYYY-MM-DD HH:MM:SS)
                - modified_date — только дата изменения (str, YYYY-MM-DD)
                - created_time  — время создания (str, YYYY-MM-DD HH:MM:SS)
        Примечание:
            Файлы, к которым нет доступа (PermissionError) или которые вызывают
            OSError, пропускаются без остановки сканирования.
        """
        self.files = []

        # Если путь не существует, сразу возвращаем пустой список.
        if not self.target_path.exists():
            return self.files

        # os.walk обходит все поддиректории рекурсивно.
        # root — текущая директория, dirs — список подпапок, filenames — файлы.
        for root, dirs, filenames in os.walk(self.target_path):
            for filename in filenames:
                filepath = Path(root) / filename
                try:
                    # Получаем метаданные файла через stat().
                    stat = filepath.stat()
                    ext = filepath.suffix.lower()  # suffix возвращает точку + расширение
                    category = self._get_category(ext)

                    self.files.append({
                        "path": str(filepath),
                        "name": filename,
                        "extension": ext,
                        "category": category,
                        "size_bytes": stat.st_size,
                        "size_mb": round(stat.st_size / (1024 * 1024), 4),
                        "modified_time": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                        "modified_date": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d"),
                        "created_time": datetime.fromtimestamp(stat.st_ctime).strftime("%Y-%m-%d %H:%M:%S"),
                    })
                except (OSError, PermissionError):
                    # Пропускаем системные файлы, к которым нет доступа.
                    continue
        return self.files

    def _get_category(self, extension: str) -> str:
        """
        Определяет категорию файла по его расширению.
        Args:
            extension: Расширение файла (например, ".pdf").
        Returns:
            Название категории из CATEGORIES или "Другое", если расширение
            не найдено ни в одном списке.
        """
        for category, extensions in self.CATEGORIES.items():
            if extension in extensions:
                return category
        return "Другое"

    def get_statistics(self) -> Dict:
        """
        Подсчитывает агрегированную статистику по отсканированным файлам.
        Returns:
            Словарь со следующими ключами:
                - total_files      — общее количество файлов (int)
                - total_size_bytes — суммарный размер в байтах (int)
                - total_size_mb    — суммарный размер в MB (float)
                - categories       — dict[cat_name, {count, size_bytes, size_mb}]
                - extensions       — dict[ext, {count, size_bytes}] (отсортировано по count DESC)
        """
        if not self.files:
            return {}

        total_size = sum(f["size_bytes"] for f in self.files)
        categories = {}

        # Группируем файлы по категориям.
        for f in self.files:
            cat = f["category"]
            if cat not in categories:
                categories[cat] = {"count": 0, "size_bytes": 0, "size_mb": 0}
            categories[cat]["count"] += 1
            categories[cat]["size_bytes"] += f["size_bytes"]

        # Переводим байты в MB для каждой категории.
        for cat in categories:
            categories[cat]["size_mb"] = round(categories[cat]["size_bytes"] / (1024 * 1024), 2)

        return {
            "total_files": len(self.files),
            "total_size_bytes": total_size,
            "total_size_mb": round(total_size / (1024 * 1024), 2),
            "categories": categories,
            "extensions": self._get_extension_stats()
        }

    def _get_extension_stats(self) -> Dict:
        """
        Внутренний метод: собирает статистику по каждому расширению.
        Returns:
            Словарь {расширение: {count, size_bytes}}, отсортированный
            по убыванию количества файлов.
        """
        ext_stats = {}
        for f in self.files:
            # Если расширения нет (например, файл без точки), показываем как "(без расширения)".
            ext = f["extension"] if f["extension"] else "(без расширения)"
            if ext not in ext_stats:
                ext_stats[ext] = {"count": 0, "size_bytes": 0}
            ext_stats[ext]["count"] += 1
            ext_stats[ext]["size_bytes"] += f["size_bytes"]
        return dict(sorted(ext_stats.items(), key=lambda x: x[1]["count"], reverse=True))
