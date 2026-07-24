"""
Модуль поиска дублирующихся файлов.
Алгоритм работает в два этапа:
    1. Группировка по размеру — файлы разного размера не могут быть дубликатами,
       поэтому мы исключаем их из дальнейшего хеширования.
    2. MD5-хеширование — для оставшихся кандидатов вычисляется MD5 по блокам
       (чтобы не загружать в память огромные файлы целиком).
Основной класс: DuplicateFinder
"""

import hashlib
import os
from typing import Dict, List
from collections import defaultdict


class DuplicateFinder:
    """
    Поиск дубликатов среди файлов, найденных FileScanner.
    Использует оптимизацию: перед хешированием файлы группируются по размеру.
    Только файлы с одинаковым размером попадают на этап MD5.
    """

    def __init__(self, scanner):
        """
        Инициализация.
        Args:
            scanner: Экземпляр FileScanner с уже заполненным списком files.
                     DuplicateFinder использует scanner.files для анализа.
        """
        self.scanner = scanner
        self.duplicates = {}

    def _calculate_md5(self, filepath: str, chunk_size: int = 8192) -> str:
        """
        Вычисляет MD5-хеш файла поблочно.
        Args:
            filepath: Абсолютный путь к файлу.
            chunk_size: Размер блока чтения в байтах (по умолчанию 8 KB).
                        Меньшие блоки экономят память, но увеличивают число
                        системных вызовов.
        Returns:
            Строка с шестнадцатеричным представлением MD5 или пустая строка,
            если файл недоступен.
        """
        md5 = hashlib.md5()
        try:
            # Читаем файл блоками, чтобы работать с файлами любого размера.
            with open(filepath, "rb") as f:
                for chunk in iter(lambda: f.read(chunk_size), b""):
                    md5.update(chunk)
            return md5.hexdigest()
        except (OSError, PermissionError):
            # Если нет прав на чтение — возвращаем пустую строку;
            # такой файл не будет считаться дубликатом.
            return ""

    def find_duplicates(self, progress_callback=None) -> Dict:
        """
        Основной метод: находит группы дублирующихся файлов.
        Логика:
            1. Группируем все файлы по size_bytes.
            2. Для каждого файла, у которого есть "соседи" по размеру,
               вычисляем MD5.
            3. Формируем словарь {md5_hash: [file_info, ...]}, оставляя
               только те группы, где больше одного файла.
        Args:
            progress_callback: Опциональная функция (current, total), вызываемая
                               после обработки каждого файла. Используется GUI
                               для обновления прогресс-бара.
        Returns:
            Словарь дубликатов: {hash: [file_info1, file_info2, ...]}.
        """
        if not self.scanner.files:
            return {}

        # Шаг 1: группировка по размеру.
        # defaultdict(list) автоматически создаёт пустой список для новых ключей.
        size_map = defaultdict(list)
        for file_info in self.scanner.files:
            size_map[file_info["size_bytes"]].append(file_info)

        # Шаг 2: хеширование только кандидатов.
        hash_map = defaultdict(list)
        total = len(self.scanner.files)

        for i, file_info in enumerate(self.scanner.files):
            # Сообщаем GUI о прогрессе, если передан callback.
            if progress_callback:
                progress_callback(i + 1, total)

            # Оптимизация: если файл один такого размера, он точно не дубликат.
            if len(size_map[file_info["size_bytes"]]) > 1:
                file_hash = self._calculate_md5(file_info["path"])
                if file_hash:
                    hash_map[file_hash].append(file_info)

        # Шаг 3: оставляем только группы с двумя и более файлами.
        self.duplicates = {h: files for h, files in hash_map.items() if len(files) > 1}
        return self.duplicates

    def get_duplicate_statistics(self) -> Dict:
        """
        Подсчитывает статистику по найденным дубликатам.
        Returns:
            Словарь с ключами:
                - duplicate_groups  — количество групп дубликатов
                - duplicate_files   — количество "лишних" файлов (не считая оригинал)
                - wasted_space_bytes — суммарный размер лишних копий
                - wasted_space_mb   — то же в мегабайтах
        """
        if not self.duplicates:
            return {
                "duplicate_groups": 0,
                "duplicate_files": 0,
                "wasted_space_bytes": 0,
                "wasted_space_mb": 0
            }

        total_dup_files = 0
        wasted_space = 0

        # Для каждой группы: лишние копии = len(group) - 1.
        for file_list in self.duplicates.values():
            group_size = file_list[0]["size_bytes"]
            extra_copies = len(file_list) - 1
            total_dup_files += extra_copies
            wasted_space += group_size * extra_copies

        return {
            "duplicate_groups": len(self.duplicates),
            "duplicate_files": total_dup_files,
            "wasted_space_bytes": wasted_space,
            "wasted_space_mb": round(wasted_space / (1024 * 1024), 2)
        }

    def get_duplicate_details(self) -> List[Dict]:
        """
        Формирует детальную информацию о каждой группе дубликатов.
        Returns:
            Список словарей, отсортированный по убыванию потраченного места:
                - hash            — MD5-хеш группы
                - count           — количество файлов в группе
                - size_per_file   — размер одного файла (байты)
                - size_per_file_mb — размер одного файла (MB)
                - total_wasted_mb  — суммарно занятое лишними копиями место (MB)
                - files           — список абсолютных путей
        """
        details = []
        for file_hash, files in self.duplicates.items():
            details.append({
                "hash": file_hash,
                "count": len(files),
                "size_per_file": files[0]["size_bytes"],
                "size_per_file_mb": files[0]["size_mb"],
                "total_wasted_mb": round(files[0]["size_bytes"] * (len(files) - 1) / (1024 * 1024), 2),
                "files": [f["path"] for f in files]
            })
        return sorted(details, key=lambda x: x["total_wasted_mb"], reverse=True)
