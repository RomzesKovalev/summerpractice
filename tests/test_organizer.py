"""
Модульные и интеграционные тесты органайзера файлов.
"""
import pytest
import os
import sys
import tempfile
import shutil
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from file_scanner import FileScanner
from duplicate_finder import DuplicateFinder
from organizer import FileOrganizer
from visualizer import FileVisualizer
from storage import ReportStorage


class TestFileScanner:
    """Тесты сканера файлов."""

    def test_scan_empty_folder(self):
        """Тест сканирования пустой папки."""
        with tempfile.TemporaryDirectory() as tmpdir:
            scanner = FileScanner(tmpdir)
            files = scanner.scan()
            assert files == []

    def test_scan_with_files(self):
        """Тест сканирования папки с файлами."""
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
        """Тест подсчёта статистики."""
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
        """Тест определения категорий."""
        scanner = FileScanner(".")
        assert scanner._get_category(".pdf") == "Документы"
        assert scanner._get_category(".jpg") == "Изображения"
        assert scanner._get_category(".mp3") == "Музыка"
        assert scanner._get_category(".py") == "Код"
        assert scanner._get_category(".unknown") == "Другое"


class TestDuplicateFinder:
    """Тесты поиска дубликатов."""

    def test_no_duplicates(self):
        """Тест когда дубликатов нет."""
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
        """Тест поиска дубликатов."""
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
            assert stats["duplicate_files"] == 1
            assert stats["wasted_space_bytes"] > 0

    def test_md5_calculation(self):
        """Тест вычисления MD5."""
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = Path(tmpdir) / "test.txt"
            test_file.write_text("hello world")

            scanner = FileScanner(tmpdir)
            finder = DuplicateFinder(scanner)

            md5 = finder._calculate_md5(str(test_file))
            assert md5 == "5eb63bbbe01eeed093cb22bb8f5acdc3"


class TestFileOrganizer:
    """Тесты организатора."""

    def test_dry_run(self):
        """Тест режима просмотра — файлы из корня сортируются по категориям."""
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
        """Тест реальной организации — файлы из корня перемещаются."""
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
        """Тест организации с подпапками — подпапки сохраняются целиком в 'Папки/'."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Файл в корне
            (Path(tmpdir) / "photo.jpg").write_text("fake image")
            # Подпапка с файлами
            sub = Path(tmpdir) / "MyProject"
            sub.mkdir()
            (sub / "script.py").write_text("print(1)")
            (sub / "readme.txt").write_text("hello")

            scanner = FileScanner(tmpdir)
            scanner.scan()

            # Всего 3 файла: photo.jpg, script.py, readme.txt
            assert len(scanner.files) == 3

            organizer = FileOrganizer(scanner)
            ops = organizer.organize(dry_run=True)

            # Должно быть 2 операции: 1 файл + 1 папка
            file_ops = [o for o in ops if o["category"] != "Папки"]
            folder_ops = [o for o in ops if o["category"] == "Папки"]

            assert len(file_ops) == 1
            assert file_ops[0]["source"].endswith("photo.jpg")
            assert "Изображения" in file_ops[0]["destination"]

            assert len(folder_ops) == 1
            assert folder_ops[0]["source"].endswith("MyProject")
            assert "Папки" in folder_ops[0]["destination"]

    def test_organize_with_output_path(self):
        """Тест организации с указанием output_path — копирование."""
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "music.mp3").write_text("fake music")
            output = Path(tmpdir) / "Sorted"

            scanner = FileScanner(tmpdir)
            scanner.scan()

            organizer = FileOrganizer(scanner, output_path=str(output))
            ops = organizer.organize(dry_run=False)

            assert ops[0]["executed"] == True
            assert (output / "Музыка" / "music.mp3").exists()
            # Оригинал на месте (copy)
            assert (Path(tmpdir) / "music.mp3").exists()


class TestVisualizer:
    """Тесты визуализатора."""

    def test_plot_category_distribution(self):
        """Тест круговой диаграммы."""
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
        """Тест столбчатой диаграммы."""
        stats = {
            "extensions": {
                ".txt": {"count": 10, "size_bytes": 1000},
                ".jpg": {"count": 5, "size_bytes": 5000}
            }
        }

        visualizer = FileVisualizer()
        path = visualizer.plot_top_extensions(stats)

        assert os.path.exists(path)


class TestStorage:
    """Тесты хранилища."""

    def test_generate_report(self):
        """Тест генерации отчёта."""
        stats = {
            "total_files": 100,
            "total_size_mb": 500.5,
            "categories": {
                "Документы": {"count": 50, "size_mb": 100}
            }
        }
        dup_stats = {
            "duplicate_groups": 5,
            "duplicate_files": 10,
            "wasted_space_mb": 50.0
        }

        storage = ReportStorage()
        report = storage.generate_report(stats, dup_stats, [])

        assert "100" in report
        assert "500.5" in report
        assert "Документы" in report
        assert os.path.exists("output/report.txt")


class TestCleanupManager:
    """Тесты модуля очистки."""

    def test_find_large_files(self):
        """Тест поиска больших файлов."""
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

    def test_find_old_files(self):
        """Тест поиска старых файлов."""
        from cleanup import CleanupManager
        import datetime

        old_date = (datetime.datetime.now() - datetime.timedelta(days=400)).strftime("%Y-%m-%d %H:%M:%S")
        new_date = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        files = [
            {"name": "old.txt", "size_bytes": 100, "size_mb": 0.0001, "modified_time": old_date},
            {"name": "new.txt", "size_bytes": 100, "size_mb": 0.0001, "modified_time": new_date},
        ]

        manager = CleanupManager()
        old = manager.find_old_files(files, days=365)

        assert len(old) == 1
        assert old[0]["name"] == "old.txt"
        assert old[0]["days_since_access"] > 365

    def test_find_empty_folders(self):
        """Тест поиска пустых папок."""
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
        """Тест просмотра автоочистки."""
        from cleanup import CleanupManager
        import tempfile
        import time

        with tempfile.TemporaryDirectory() as tmpdir:
            old_file = Path(tmpdir) / "old_file.txt"
            old_file.write_text("old content")
            old_time = time.time() - 40 * 24 * 3600
            os.utime(str(old_file), (old_time, old_time))

            new_file = Path(tmpdir) / "new_file.txt"
            new_file.write_text("new content")

            manager = CleanupManager()
            result = manager.auto_cleanup_preview(tmpdir, days_old=30)

            assert result["files_to_delete"] == 1
            assert result["items"][0]["name"] == "old_file.txt"

    def test_get_downloads_path(self):
        """Тест получения пути к загрузкам."""
        from cleanup import CleanupManager

        manager = CleanupManager()
        path = manager.get_downloads_path()

        assert path is not None
        assert len(path) > 0
