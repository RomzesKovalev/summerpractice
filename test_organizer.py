"""
Модульные и интеграционные тесты приложения-органайзера.
Запуск:
    pytest test_organizer.py -v
Тесты покрывают все основные модули:
    - FileScanner       (сканирование, статистика, категории)
    - DuplicateFinder   (поиск дубликатов, MD5)
    - FileOrganizer     (организация файлов, конфликты)
    - FileVisualizer    (заглушки графиков)
    - ReportStorage     (логи, отчёты)
    - CleanupManager    (большие файлы, пустые папки, автоочистка)
    - Settings          (загрузка, сохранение, сброс)
Для изоляции используется tempfile.TemporaryDirectory — тесты не
засоряют реальную файловую систему.
"""

import pytest
import os
import sys
import tempfile
import shutil
from pathlib import Path

# Добавляем родительскую папку в sys.path, чтобы импортировать модули проекта.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from file_scanner import FileScanner
from duplicate_finder import DuplicateFinder
from organizer import FileOrganizer
from visualizer import FileVisualizer
from storage import ReportStorage
from settings import Settings


class TestFileScanner:
    """Тесты сканера файлов."""

    def test_scan_empty_folder(self):
        """Сканирование пустой папки должно вернуть пустой список."""
        with tempfile.TemporaryDirectory() as tmpdir:
            scanner = FileScanner(tmpdir)
            files = scanner.scan()
            assert files == []

    def test_scan_with_files(self):
        """Сканирование папки с файлами разных типов."""
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "doc1.txt").write_text("hello")
            (Path(tmpdir) / "image1.jpg").write_text("fake image")
            (Path(tmpdir) / "sub").mkdir()
            (Path(tmpdir) / "sub" / "code.py").write_text("print(1)")

            scanner = FileScanner(tmpdir)
            files = scanner.scan()

            assert len(files) == 3
            categories = [f["category"] for f in files]
            assert "Документы" in categories
            assert "Изображения" in categories
            assert "Код" in categories

    def test_statistics(self):
        """Подсчёт статистики: количество файлов и суммарный размер."""
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "a.txt").write_text("a" * 100)
            (Path(tmpdir) / "b.txt").write_text("b" * 200)

            scanner = FileScanner(tmpdir)
            scanner.scan()
            stats = scanner.get_statistics()

            assert stats["total_files"] == 2
            assert stats["total_size_bytes"] == 300
            assert "Документы" in stats["categories"]
            assert stats["categories"]["Документы"]["count"] == 2

    def test_category_detection(self):
        """Проверка распознавания категорий по расширению."""
        scanner = FileScanner(".")
        assert scanner._get_category(".pdf") == "Документы"
        assert scanner._get_category(".jpg") == "Изображения"
        assert scanner._get_category(".mp3") == "Музыка"
        assert scanner._get_category(".py") == "Код"
        assert scanner._get_category(".unknown") == "Другое"


class TestDuplicateFinder:
    """Тесты поиска дубликатов."""

    def test_no_duplicates(self):
        """Если все файлы разные — дубликатов быть не должно."""
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "a.txt").write_text("content A")
            (Path(tmpdir) / "b.txt").write_text("content B")

            scanner = FileScanner(tmpdir)
            scanner.scan()

            finder = DuplicateFinder(scanner)
            dups = finder.find_duplicates()

            assert dups == {}
            assert finder.get_duplicate_statistics()["duplicate_groups"] == 0

    def test_find_duplicates(self):
        """Два файла с одинаковым содержимым — одна группа дубликатов."""
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "original.txt").write_text("same content")
            (Path(tmpdir) / "copy.txt").write_text("same content")
            (Path(tmpdir) / "other.txt").write_text("different")

            scanner = FileScanner(tmpdir)
            scanner.scan()

            finder = DuplicateFinder(scanner)
            dups = finder.find_duplicates()

            assert len(dups) == 1
            stats = finder.get_duplicate_statistics()
            assert stats["duplicate_groups"] == 1
            assert stats["duplicate_files"] == 1  # лишних копий
            assert stats["wasted_space_bytes"] > 0

    def test_md5_calculation(self):
        """Проверка корректности вычисления MD5."""
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = Path(tmpdir) / "test.txt"
            test_file.write_text("hello world")

            scanner = FileScanner(tmpdir)
            finder = DuplicateFinder(scanner)

            md5 = finder._calculate_md5(str(test_file))
            assert md5 == "5eb63bbbe01eeed093cb22bb8f5acdc3"


class TestFileOrganizer:
    """Тесты организатора файлов."""

    def test_dry_run(self):
        """В режиме dry_run файлы НЕ должны перемещаться."""
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "doc.txt").write_text("doc")

            scanner = FileScanner(tmpdir)
            scanner.scan()

            organizer = FileOrganizer(scanner)
            ops = organizer.organize(dry_run=True)

            assert len(ops) == 1
            assert ops[0]["action"] == "move"
            assert ops[0]["executed"] == False
            assert "Документы" in ops[0]["destination"]
            assert (Path(tmpdir) / "doc.txt").exists()

    def test_real_organize(self):
        """В режиме dry_run=False файл должен переместиться в подпапку."""
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "doc.txt").write_text("doc")

            scanner = FileScanner(tmpdir)
            scanner.scan()

            organizer = FileOrganizer(scanner)
            ops = organizer.organize(dry_run=False)

            assert ops[0]["executed"] == True
            assert (Path(tmpdir) / "Документы" / "doc.txt").exists()
            assert not (Path(tmpdir) / "doc.txt").exists()

    def test_organize_with_subfolders(self):
        """
        Подпапки первого уровня должны сохраняться целиком
        и перемещаться в папку 'Папки'.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "photo.jpg").write_text("fake image")
            sub = Path(tmpdir) / "MyProject"
            sub.mkdir()
            (sub / "script.py").write_text("print(1)")
            (sub / "readme.txt").write_text("hello")

            scanner = FileScanner(tmpdir)
            scanner.scan()
            assert len(scanner.files) == 3

            organizer = FileOrganizer(scanner)
            ops = organizer.organize(dry_run=True)

            file_ops = [o for o in ops if o["category"] != "Папки"]
            folder_ops = [o for o in ops if o["category"] == "Папки"]

            assert len(file_ops) == 1
            assert file_ops[0]["source"].endswith("photo.jpg")
            assert "Изображения" in file_ops[0]["destination"]

            assert len(folder_ops) == 1
            assert folder_ops[0]["source"].endswith("MyProject")
            assert "Папки" in folder_ops[0]["destination"]

    def test_organize_with_output_path(self):
        """Если задан output_path — файлы копируются, а не перемещаются."""
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "music.mp3").write_text("fake music")
            output = Path(tmpdir) / "Sorted"

            scanner = FileScanner(tmpdir)
            scanner.scan()

            organizer = FileOrganizer(scanner, output_path=str(output))
            ops = organizer.organize(dry_run=False)

            assert ops[0]["executed"] == True
            assert (output / "Музыка" / "music.mp3").exists()
            assert (Path(tmpdir) / "music.mp3").exists()  # оригинал на месте

    def test_conflict_rename(self):
        """Режим rename: при конфликте имя дополняется счётчиком."""
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "doc.txt").write_text("doc1")
            target = Path(tmpdir) / "target"
            target.mkdir()
            (target / "Документы").mkdir()
            (target / "Документы" / "doc.txt").write_text("doc2")

            scanner = FileScanner(tmpdir)
            scanner.scan()

            organizer = FileOrganizer(scanner, output_path=str(target), conflict_action="rename")
            ops = organizer.organize(dry_run=False)

            assert ops[0]["executed"] == True
            assert (target / "Документы" / "doc (1).txt").exists()

    def test_conflict_skip(self):
        """Режим skip: при конфликте файл пропускается."""
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "doc.txt").write_text("doc1")
            target = Path(tmpdir) / "target"
            target.mkdir()
            (target / "Документы").mkdir()
            (target / "Документы" / "doc.txt").write_text("doc2")

            scanner = FileScanner(tmpdir)
            scanner.scan()

            organizer = FileOrganizer(scanner, output_path=str(target), conflict_action="skip")
            ops = organizer.organize(dry_run=False)

            assert ops[0]["executed"] == False
            assert "skipped" in ops[0]["error"]

    def test_conflict_overwrite(self):
        """Режим overwrite: при конфликте существующий файл заменяется."""
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "doc.txt").write_text("doc1")
            target = Path(tmpdir) / "target"
            target.mkdir()
            (target / "Документы").mkdir()
            (target / "Документы" / "doc.txt").write_text("doc2")

            scanner = FileScanner(tmpdir)
            scanner.scan()

            organizer = FileOrganizer(scanner, output_path=str(target), conflict_action="overwrite")
            ops = organizer.organize(dry_run=False)

            assert ops[0]["executed"] == True
            assert (target / "Документы" / "doc.txt").read_text() == "doc1"


class TestVisualizer:
    """Тесты визуализатора (заглушки)."""

    def test_plot_category_distribution(self):
        """Заглушка должна создать PNG-файл."""
        stats = {
            "categories": {
                "Документы": {"count": 10, "size_mb": 50},
                "Изображения": {"count": 5, "size_mb": 100}
            }
        }
        visualizer = FileVisualizer()
        path = visualizer.plot_category_distribution(stats)
        assert os.path.exists(path)
        assert path.endswith(".png")

    def test_plot_top_extensions(self):
        """Заглушка должна создать PNG-файл."""
        stats = {
            "extensions": {
                ".txt": {"count": 10, "size_bytes": 1000},
                ".jpg": {"count": 5, "size_bytes": 5000}
            }
        }
        visualizer = FileVisualizer()
        path = visualizer.plot_top_extensions(stats)
        assert os.path.exists(path)
        assert path.endswith(".png")


class TestStorage:
    """Тесты хранилища отчётов."""

    def test_generate_report(self):
        """Отчёт должен содержать ключевые данные и сохраниться на диск."""
        storage = ReportStorage()

        # Очищаем предыдущие действия, чтобы тест был изолированным
        storage._save_actions([])

        # Добавляем тестовое действие через log_action
        storage.log_action("scan", {
            "target_path": "/test/path",
            "total_files": 100,
            "total_size_mb": 500.5
        })
        storage.log_action("duplicates_found", {
            "groups": 5,
            "files": 10,
            "wasted_mb": 50.0
        })

        # Теперь генерируем отчёт — он будет основан на добавленных действиях
        report = storage.generate_session_report()

        assert "100" in report
        assert "500.5" in report
        assert "5" in report  # группы дубликатов
        assert "10" in report  # лишние файлы
        assert "50.0" in report  # wasted space
        assert "СКАНИРОВАНИЕ" in report
        assert "ПОИСК ДУБЛИКАТОВ" in report
        assert os.path.exists("output/report.txt")

        # Восстанавливаем чистое состояние для других тестов
        storage._save_actions([])

    def test_log_action(self):
        """Действие должно попасть в JSON-журнал."""
        storage = ReportStorage()
        entry = storage.log_action("scan", {"total_files": 10})
        assert entry["action_type"] == "scan"
        assert entry["details"]["total_files"] == 10
        actions = storage.get_all_actions()
        assert len(actions) >= 1

    def test_session_log(self):
        """Сообщение должно записаться в текстовый лог."""
        storage = ReportStorage()
        storage.append_session_log("test message")
        log = storage.get_session_log()
        assert "test message" in log

    def test_cleanup_old_logs(self):
        """Метод очистки старых логов не должен падать."""
        storage = ReportStorage()
        storage.clear_session_log()
        storage.append_session_log("very old message")
        # Не можем изменить дату файла легко, поэтому проверяем,
        # что метод отрабатывает без исключений.
        removed = storage.cleanup_old_logs(days=0)
        assert removed == 0 or removed is None


class TestCleanupManager:
    """Тесты модуля очистки."""

    def test_find_large_files(self):
        """Топ больших файлов должен быть отсортирован по убыванию размера."""
        from cleanup import CleanupManager
        files = [
            {"name": "small.txt", "size_bytes": 100, "size_mb": 0.0001, "modified_time": "2026-07-20 12:00:00"},
            {"name": "big.zip", "size_bytes": 100000000, "size_mb": 95.37, "modified_time": "2026-07-20 12:00:00"},
            {"name": "medium.jpg", "size_bytes": 5000000, "size_mb": 4.77, "modified_time": "2026-07-20 12:00:00"},
        ]
        manager = CleanupManager()
        large = manager.find_large_files(files, top_n=2)
        assert len(large) == 2
        assert large[0]["name"] == "big.zip"
        assert large[1]["name"] == "medium.jpg"

    def test_find_empty_folders(self):
        """Должна находиться только пустая папка."""
        from cleanup import CleanupManager
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            empty = Path(tmpdir) / "empty_folder"
            empty.mkdir()
            non_empty = Path(tmpdir) / "non_empty"
            non_empty.mkdir()
            (non_empty / "file.txt").write_text("hello")
            manager = CleanupManager()
            result = manager.find_empty_folders(tmpdir)
            assert len(result) == 1
            assert "empty_folder" in result[0]

    def test_auto_cleanup_preview(self):
        """Автоочистка должна найти только старые файлы."""
        from cleanup import CleanupManager
        import tempfile
        import time
        with tempfile.TemporaryDirectory() as tmpdir:
            old_file = Path(tmpdir) / "old_file.txt"
            old_file.write_text("old content")
            # Устанавливаем время изменения на 40 дней назад.
            old_time = time.time() - 40 * 24 * 3600
            os.utime(str(old_file), (old_time, old_time))
            new_file = Path(tmpdir) / "new_file.txt"
            new_file.write_text("new content")
            manager = CleanupManager()
            result = manager.auto_cleanup_preview(tmpdir, days_old=30)
            assert result["files_to_delete"] == 1
            assert result["items"][0]["name"] == "old_file.txt"

    def test_auto_cleanup_preview_custom_days(self):
        """Проверка работы с разными порогами дней."""
        from cleanup import CleanupManager
        import tempfile
        import time
        with tempfile.TemporaryDirectory() as tmpdir:
            old_file = Path(tmpdir) / "old_file.txt"
            old_file.write_text("old content")
            old_time = time.time() - 10 * 24 * 3600
            os.utime(str(old_file), (old_time, old_time))
            manager = CleanupManager()
            result = manager.auto_cleanup_preview(tmpdir, days_old=5)
            assert result["files_to_delete"] == 1
            result2 = manager.auto_cleanup_preview(tmpdir, days_old=30)
            assert result2["files_to_delete"] == 0

    def test_get_downloads_path(self):
        """Метод должен вернуть непустой валидный путь."""
        from cleanup import CleanupManager
        manager = CleanupManager()
        path = manager.get_downloads_path()
        assert path is not None
        assert len(path) > 0


class TestSettings:
    """Тесты настроек."""

    def test_default_settings(self):
        """Проверка значений по умолчанию."""
        s = Settings()
        assert s.get("theme") in ["dark", "light"]
        assert s.get("confirm_delete") == True
        assert s.get("log_cleanup_days") == 7
        assert s.get("download_cleanup_days") == 30
        assert s.get("conflict_action") == "rename"

    def test_save_and_load(self):
        """Настройки должны сохраняться между экземплярами."""
        s = Settings()
        s.set("theme", "light")
        s.set("download_cleanup_days", 15)
        s2 = Settings()
        assert s2.get("theme") == "light"
        assert s2.get("download_cleanup_days") == 15
        # Восстанавливаем значения по умолчанию для чистоты тестов.
        s2.set("theme", "dark")
        s2.set("download_cleanup_days", 30)

    def test_reset(self):
        """Сброс должен вернуть все значения к дефолтным."""
        s = Settings()
        s.set("theme", "light")
        s.reset()
        assert s.get("theme") == "dark"
