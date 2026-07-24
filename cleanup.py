"""
Модуль очистки и анализа файловой системы.
Содержит два класса:
    - CleanupManager   — поиск больших файлов, пустых папок, длинных имён,
                         автоочистка папки Загрузок.
    - SystemCleaner    — системная очистка Windows (корзина, temp, prefetch,
                         кэш обновлений и т.д.).
Все методы, взаимодействующие с диском, обёрнуты в try/except, чтобы
приложение не падало из-за недостатка прав доступа.
"""

import os
import shutil
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime, timedelta


class CleanupManager:
    """
    Менеджер очистки пользовательских данных.
    Не требует прав администратора. Работает с файлами, доступными
    текущему пользователю.
    """
    def __init__(self, scanner=None):
        """
        Args:
            scanner: Опциональный FileScanner. Если задан, используется
                     для анализа уже отсканированных файлов (например,
                     поиск больших файлов без повторного обхода диска).
        """
        self.scanner = scanner
        self.cleanup_results = []

    # ═══════════════════════════════════════════════════════
    # 1. ПОИСК ТОП БОЛЬШИХ ФАЙЛОВ
    # ═══════════════════════════════════════════════════════

    def find_large_files(self, files: List[Dict], top_n: int = 50) -> List[Dict]:
        """
        Возвращает N самых больших файлов из списка.
        Args:
            files: Список словарей с ключом "size_bytes" (например, из scanner.files).
            top_n: Сколько файлов вернуть (по умолчанию 50).
        Returns:
            Отсортированный по убыванию размера список файлов.
        """
        if not files:
            return []
        sorted_files = sorted(files, key=lambda x: x["size_bytes"], reverse=True)
        return sorted_files[:top_n]

    # ═══════════════════════════════════════════════════════
    # 2. ПОИСК ПУСТЫХ ПАПОК
    # ═══════════════════════════════════════════════════════

    def find_empty_folders(self, target_path: str) -> List[str]:
        """
        Находит пустые папки внутри target_path.
        Args:
            target_path: Корневая папка для поиска.
        Returns:
            Список абсолютных путей пустых папок.
        """
        empty_folders = []
        target = Path(target_path)
        if not target.exists():
            return empty_folders
        for root, dirs, files in os.walk(str(target)):
            # Если в папке нет ни файлов, ни подпапок — она пуста.
            if not dirs and not files:
                empty_folders.append(root)
        return empty_folders

    # ═══════════════════════════════════════════════════════
    # 3. ДЛИННЫЕ ИМЕНА ФАЙЛОВ
    # ═══════════════════════════════════════════════════════

    def find_long_names(self, files: List[Dict], max_length: int = 200) -> List[Dict]:
        """
        Находит файлы с именами длиннее заданного порога.
        Длинные имена могут вызывать проблемы при копировании на некоторые
        файловые системы или при работе через старые программы.
        Args:
            files: Список файлов из scanner.files.
            max_length: Максимально допустимая длина имени (по умолчанию 200).
        Returns:
            Список файлов с дополнительным полем "name_length".
        """
        if not files:
            return []
        long_names = []
        for f in files:
            if len(f["name"]) > max_length:
                long_names.append({**f, "name_length": len(f["name"])})
        return sorted(long_names, key=lambda x: x["name_length"], reverse=True)

    # ═══════════════════════════════════════════════════════
    # 4. АВТООЧИСТКА ЗАГРУЗОК (preview)
    # ═══════════════════════════════════════════════════════

    def auto_cleanup_preview(self, target_path: str, days_old: int = 30) -> Dict:
        """
        Формирует список файлов и папок в target_path, которые не изменялись
        более чем days_old дней.
        Это "preview"-метод: он НЕ удаляет ничего, только анализирует.
        Реальное удаление выполняется через execute_cleanup().
        Args:
            target_path: Папка для анализа (обычно Downloads/Загрузки).
            days_old: Порог в днях. Файлы старше этого порога попадают в список.
        Returns:
            Словарь с полями:
                - target_path      — путь к папке
                - days_threshold   — порог в днях
                - files_to_delete  — количество элементов для удаления
                - total_size_bytes — суммарный размер файлов
                - total_size_mb    — суммарный размер в MB
                - items            — список словарей с метаданными каждого элемента
        """
        target = Path(target_path)
        if not target.exists():
            return {"error": "Путь не существует"}

        cutoff_date = datetime.now() - timedelta(days=days_old)
        to_delete = []
        total_size = 0

        # iterdir() возвращает только непосредственное содержимое папки
        # (без рекурсии), так как это папка "Загрузки".
        for item in target.iterdir():
            try:
                stat = item.stat()
                modified = datetime.fromtimestamp(stat.st_mtime)
                if modified < cutoff_date:
                    size = stat.st_size if item.is_file() else 0
                    to_delete.append({
                        "path": str(item),
                        "name": item.name,
                        "modified": modified.strftime("%Y-%m-%d %H:%M:%S"),
                        "size_bytes": size,
                        "size_mb": round(size / (1024 * 1024), 2),
                        "type": "file" if item.is_file() else "folder"
                    })
                    total_size += size
            except (OSError, PermissionError):
                continue

        return {
            "target_path": str(target),
            "days_threshold": days_old,
            "files_to_delete": len(to_delete),
            "total_size_bytes": total_size,
            "total_size_mb": round(total_size / (1024 * 1024), 2),
            "items": to_delete
        }

    def execute_cleanup(self, items: List[Dict]) -> Dict:
        """
        Реально удаляет файлы и папки из списка.
        Args:
            items: Список словарей с ключами "path" и "type" (file/folder).
        Returns:
            Словарь с результатами:
                - deleted        — количество успешно удалённых элементов
                - errors         — количество ошибок
                - freed_space_mb — освобождённое место в мегабайтах
        """
        deleted = 0
        errors = 0
        freed_space = 0

        for item in items:
            path = Path(item["path"])
            try:
                if item["type"] == "file":
                    freed_space += item["size_bytes"]
                    os.remove(str(path))
                else:
                    shutil.rmtree(str(path))
                deleted += 1
            except (OSError, PermissionError):
                errors += 1

        return {
            "deleted": deleted,
            "errors": errors,
            "freed_space_mb": round(freed_space / (1024 * 1024), 2)
        }

    def get_downloads_path(self) -> str:
        """
        Определяет путь к стандартной папке Загрузок.
        Проверяет сначала "Downloads", затем "Загрузки" (для русской Windows).
        Если ни одной нет — возвращает домашнюю папку пользователя.
        Returns:
            Абсолютный путь к папке загрузок.
        """
        home = Path.home()
        downloads = home / "Downloads"
        if downloads.exists():
            return str(downloads)
        downloads_ru = home / "Загрузки"
        if downloads_ru.exists():
            return str(downloads_ru)
        return str(home)


class SystemCleaner:
    """
    Системный клинер для Windows.
    Работает со стандартными системными папками: корзина, temp, prefetch,
    кэш эскизов, кэш обновлений и т.д.
    ВНИМАНИЕ: некоторые категории (prefetch, windows_update, logs) требуют
    прав администратора. Если прав недостаточно — метод вернёт ошибку,
    но приложение не упадёт.
    """

    def __init__(self):
        self.scan_cache = {}

    # ═══════════════════════════════════════════════════════
    # КАТЕГОРИИ
    # ═══════════════════════════════════════════════════════

    def get_safe_categories(self) -> Dict[str, Dict]:
        """
        Возвращает "безопасные" категории очистки.
        Эти категории не повлияют на стабильность системы.
        """
        return {
            "downloads": {
                "label": "📥 Загрузки (старше N дней)",
                "desc": "Старые файлы из папки Загрузки",
            },
            "recycle_bin": {
                "label": "🗑️ Корзина",
                "desc": "Удалённые файлы из корзины",
            },
            "recent": {
                "label": "📄 Недавние документы",
                "desc": "Ярлыки недавно открытых файлов",
            },
            "temp_user": {
                "label": "🧹 Temp пользователя (%TEMP%)",
                "desc": "Временные файлы текущего пользователя",
            },
            "temp_windows": {
                "label": "🧹 Temp Windows",
                "desc": "Системные временные файлы",
            },
        }

    def get_advanced_categories(self) -> Dict[str, Dict]:
        """
        Возвращает "расширенные" категории.
        Очистка этих папок безопасна, но может повлиять на скорость
        первого запуска программ или пересоздание миниатюр.
        """
        return {
            "prefetch": {
                "label": "⚡ Prefetch (кэш запуска)",
                "desc": "Первые запуски программ станут медленнее",
            },
            "thumbnails": {
                "label": "🖼️ Кэш эскизов (thumbcache)",
                "desc": "Проводник пересоздаст миниатюры",
            },
            "windows_update": {
                "label": "🔄 Кэш обновлений Windows",
                "desc": "Загруженные файлы обновлений",
            },
            "crash_dumps": {
                "label": "💥 Дампы падений (CrashDumps)",
                "desc": "Файлы отчётов об ошибках приложений",
            },
            "logs": {
                "label": "📋 Логи Windows (старше 7 дней)",
                "desc": "Системные журналы",
            },
        }

    # ═══════════════════════════════════════════════════════
    # СКАНИРОВАНИЕ
    # ═══════════════════════════════════════════════════════

    def scan_category(self, key: str, download_days: int = 30) -> Dict:
        """
        Сканирует одну категорию системного мусора.
        Args:
            key: Ключ категории (downloads, recycle_bin, temp_user и т.д.).
            download_days: Порог в днях только для категории "downloads".
        Returns:
            Словарь стандартного формата:
                - items            — список элементов
                - count            — их количество
                - total_size_bytes — суммарный размер
                - total_size_mb    — суммарный размер в MB
                - error            — (опционально) текст ошибки
        """
        try:
            if key == "downloads":
                return self._scan_downloads(days=download_days)
            elif key == "recycle_bin":
                return self._scan_recycle_bin()
            elif key == "recent":
                return self._scan_path(os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Recent"))
            elif key == "temp_user":
                return self._scan_path(os.path.expandvars("%TEMP%"))
            elif key == "temp_windows":
                return self._scan_path(r"C:\Windows\Temp")
            elif key == "prefetch":
                return self._scan_pattern(r"C:\Windows\Prefetch", "*.pf")
            elif key == "thumbnails":
                base = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\Explorer")
                return self._scan_pattern(base, "thumbcache_*.db")
            elif key == "windows_update":
                return self._scan_path(r"C:\Windows\SoftwareDistribution\Download")
            elif key == "crash_dumps":
                return self._scan_path(os.path.expandvars(r"%LOCALAPPDATA%\CrashDumps"))
            elif key == "logs":
                return self._scan_old_files(r"C:\Windows\Logs", days=7)
            else:
                return {"error": "Неизвестная категория", "items": [], "count": 0, "total_size_bytes": 0, "total_size_mb": 0}
        except Exception as e:
            return {"error": str(e), "items": [], "count": 0, "total_size_bytes": 0, "total_size_mb": 0}

    def _scan_downloads(self, days: int = 30) -> Dict:
        """Внутренний метод: сканирует Downloads по дате изменения."""
        home = Path.home()
        dl = home / "Downloads"
        if not dl.exists():
            dl = home / "Загрузки"
        if not dl.exists():
            return {"items": [], "count": 0, "total_size_bytes": 0, "total_size_mb": 0}
        items, total = self._scan_old_files_raw(dl, days=days)
        return self._pack(items, total)

    def _scan_recycle_bin(self) -> Dict:
        """Внутренний метод: обходит $Recycle.Bin по всем пользователям."""
        items = []
        total = 0
        drive = os.environ.get("SystemDrive", "C:")
        bin_path = Path(drive) / "$Recycle.Bin"
        if not bin_path.exists():
            return {"items": [], "count": 0, "total_size_bytes": 0, "total_size_mb": 0}

        # $Recycle.Bin содержит подпапки для каждого SID пользователя.
        for user_dir in bin_path.iterdir():
            if not user_dir.is_dir() or user_dir.name.startswith("."):
                continue
            for item in user_dir.iterdir():
                try:
                    s = item.stat().st_size if item.is_file() else 0
                    items.append({
                        "path": str(item), "name": item.name,
                        "size_bytes": s, "size_mb": round(s / (1024 * 1024), 2),
                        "type": "file" if item.is_file() else "folder",
                    })
                    total += s
                except (OSError, PermissionError):
                    continue
        return self._pack(items, total)

    def _scan_path(self, folder: str) -> Dict:
        """Внутренний метод: рекурсивное сканирование всей папки."""
        items, total = self._scan_folder_raw(folder)
        return self._pack(items, total)

    def _scan_pattern(self, folder: str, pattern: str) -> Dict:
        """Внутренний метод: поиск файлов по glob-шаблону."""
        items, total = [], 0
        target = Path(folder)
        if not target.exists():
            return self._pack(items, total)
        for p in target.glob(pattern):
            try:
                s = p.stat().st_size
                items.append({
                    "path": str(p), "name": p.name,
                    "size_bytes": s, "size_mb": round(s / (1024 * 1024), 2),
                    "type": "file",
                })
                total += s
            except (OSError, PermissionError):
                continue
        return self._pack(items, total)

    def _scan_old_files(self, folder: str, days: int) -> Dict:
        """Внутренний метод: файлы старше N дней в указанной папке."""
        items, total = self._scan_old_files_raw(Path(folder), days)
        return self._pack(items, total)

    def _scan_folder_raw(self, folder: str):
        """
        Низкоуровневое рекурсивное сканирование.
        Returns:
            Кортеж (items_list, total_size_bytes).
        """
        items, total = [], 0
        target = Path(folder)
        if not target.exists():
            return items, total
        for root, dirs, files in os.walk(str(target)):
            for f in files:
                fp = Path(root) / f
                try:
                    s = fp.stat().st_size
                    items.append({
                        "path": str(fp), "name": f,
                        "size_bytes": s, "size_mb": round(s / (1024 * 1024), 2),
                        "type": "file",
                    })
                    total += s
                except (OSError, PermissionError):
                    continue
            # Пустые папки тоже включаем в список.
            if not dirs and not files:
                items.append({
                    "path": root, "name": Path(root).name,
                    "size_bytes": 0, "size_mb": 0, "type": "folder",
                })
        return items, total

    def _scan_old_files_raw(self, target: Path, days: int):
        """
        Сканирование только непосредственного содержимого папки по дате.
        Returns:
            Кортеж (items_list, total_size_bytes).
        """
        items, total = [], 0
        if not target.exists():
            return items, total
        cutoff = datetime.now() - timedelta(days=days)
        for item in target.iterdir():
            try:
                st = item.stat()
                if datetime.fromtimestamp(st.st_mtime) < cutoff:
                    s = st.st_size if item.is_file() else 0
                    items.append({
                        "path": str(item), "name": item.name,
                        "size_bytes": s, "size_mb": round(s / (1024 * 1024), 2),
                        "type": "file" if item.is_file() else "folder",
                        "modified": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                    })
                    total += s
            except (OSError, PermissionError):
                continue
        return items, total

    def _pack(self, items, total):
        """
        Упаковывает результаты сканирования в стандартный словарь.
        Этот вспомогательный метод избавляет от дублирования кода
        в других _scan_* методах.
        """
        return {
            "items": items,
            "count": len(items),
            "total_size_bytes": total,
            "total_size_mb": round(total / (1024 * 1024), 2),
        }

    # ═══════════════════════════════════════════════════════
    # УДАЛЕНИЕ
    # ═══════════════════════════════════════════════════════

    def delete_items(self, items: List[Dict]) -> Dict:
        """
        Удаляет список элементов (файлов и папок).
        Args:
            items: Список словарей с ключами "path" и "type".
        Returns:
            Словарь с результатами:
                - deleted        — количество удалённых
                - errors         — количество ошибок
                - freed_space_mb — освобождённое место
        """
        deleted = errors = freed = 0
        for it in items:
            p = Path(it["path"])
            try:
                if it.get("type") == "file" or p.is_file():
                    freed += it.get("size_bytes", 0)
                    os.remove(str(p))
                else:
                    shutil.rmtree(str(p))
                deleted += 1
            except (OSError, PermissionError):
                errors += 1
        return {
            "deleted": deleted,
            "errors": errors,
            "freed_space_mb": round(freed / (1024 * 1024), 2),
        }
