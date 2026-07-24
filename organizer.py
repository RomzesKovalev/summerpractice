"""
Модуль организации файлов по категориям.
FileOrganizer берёт результаты сканирования и либо:
    - перемещает файлы из корня target_path в подпапки по категориям
      (Документы, Изображения, Видео...),
    - либо копирует их в отдельную output-папку, если она задана.
Также поддерживает удаление найденных дубликатов (оставляя один файл
из каждой группы).
Основной класс: FileOrganizer
"""

import os
import shutil
from pathlib import Path
from typing import Dict, List


class FileOrganizer:
    """
    Органайзер файлов.
    Работает в двух режимах:
        1. move — файлы из корня target_path раскладываются по подпапкам
                  прямо внутри target_path.
        2. copy — файлы копируются в output_path, оригиналы остаются на месте.
    Подпапки первого уровня (внутри target_path) не раскладываются по файлам,
    а перемещаются целиком в папку "Папки", чтобы сохранить их структуру.
    """

    def __init__(self, scanner, output_path: str = None, conflict_action: str = "rename"):
        """
        Инициализация.
        Args:
            scanner: Экземпляр FileScanner с заполненным списком files.
            output_path: Если задан, файлы копируются сюда вместо перемещения.
                         Если None — организация происходит in-place (move).
            conflict_action: Поведение при совпадении имён:
                - "rename"    — добавить "(1)", "(2)" и т.д. к имени
                - "skip"      — пропустить файл
                - "overwrite" — заменить существующий файл/папку
        """
        self.scanner = scanner
        self.output_path = Path(output_path).resolve() if output_path else None
        self.operations = []
        self.conflict_action = conflict_action

    def _unique_dest(self, dest: Path) -> Path:
        """
        Генерирует уникальное имя файла или папки при конфликте.
        Например, если "file.txt" уже существует, возвращается "file (1).txt".
        Args:
            dest: Желаемый путь назначения.
        Returns:
            Путь, гарантированно не существующий на диске.
        """
        if not dest.exists():
            return dest
        counter = 1
        while True:
            if dest.is_dir():
                new_dest = dest.parent / f"{dest.name} ({counter})"
            else:
                new_dest = dest.parent / f"{dest.stem} ({counter}){dest.suffix}"
            if not new_dest.exists():
                return new_dest
            counter += 1

    def organize(self, dry_run: bool = True) -> List[Dict]:
        """
        Выполняет (или имитирует) организацию файлов.
        Args:
            dry_run: True — только формирует список операций, не трогает файлы.
                     False — реально перемещает/копирует файлы и папки.
        Returns:
            Список операций. Каждая операция — dict:
                - source     — исходный путь
                - destination — путь назначения
                - category   — категория (или "Папки")
                - action     — "move" или "copy"
                - executed   — True/False (было ли выполнено)
                - error      — сообщение об ошибке (если есть)
        """
        self.operations = []
        if not self.scanner.files:
            return self.operations

        # Целевая папка: либо output_path, либо исходная папка сканирования.
        target = self.output_path if self.output_path else self.scanner.target_path

        # ═══════════════════════════════════════════════════════
        # ЭТАП 1: Файлы, лежащие непосредственно в корне target_path
        # ═══════════════════════════════════════════════════════
        # Мы обрабатываем ТОЛЬКО файлы из корневой директории.
        # Файлы внутри подпапок останутся нетронутыми (они пойдут как часть
        # подпапки на этапе 2).
        for file_info in self.scanner.files:
            source = Path(file_info["path"])
            if source.parent != self.scanner.target_path:
                continue

            category = file_info["category"]
            dest = target / category / source.name

            operation = {
                "source": str(source),
                "destination": str(dest),
                "category": category,
                "action": "copy" if self.output_path else "move",
                "executed": False
            }

            if not dry_run:
                try:
                    # Создаём подпапку категории, если её ещё нет.
                    dest.parent.mkdir(parents=True, exist_ok=True)

                    # Обработка конфликта имён.
                    if dest.exists():
                        if self.conflict_action == "skip":
                            operation["executed"] = False
                            operation["error"] = "skipped (already exists)"
                            self.operations.append(operation)
                            continue
                        elif self.conflict_action == "rename":
                            dest = self._unique_dest(dest)
                            operation["destination"] = str(dest)
                        elif self.conflict_action == "overwrite":
                            # Удаляем существующий файл или папку перед записью.
                            if dest.is_file():
                                os.remove(str(dest))
                            elif dest.is_dir():
                                shutil.rmtree(str(dest))

                    if self.output_path:
                        # copy2 сохраняет метаданные (время создания и т.д.).
                        shutil.copy2(source, dest)
                    else:
                        shutil.move(str(source), str(dest))
                    operation["executed"] = True
                except (OSError, PermissionError, shutil.Error) as e:
                    operation["error"] = str(e)

            self.operations.append(operation)

        # ═══════════════════════════════════════════════════════
        # ЭТАП 2: Подпапки первого уровня
        # ═══════════════════════════════════════════════════════
        # Вместо того чтобы разбирать подпапки по отдельным файлам,
        # мы сохраняем их целиком в папку "Папки". Это защищает структуру
        # проектов, фотоальбомов и т.д.
        top_folders = set()
        for file_info in self.scanner.files:
            source = Path(file_info["path"])
            try:
                # relative_to даёт путь относительно target_path.
                rel = source.relative_to(self.scanner.target_path)
                if len(rel.parts) > 1:
                    # parts[0] — имя подпапки первого уровня.
                    folder = self.scanner.target_path / rel.parts[0]
                    if folder.is_dir():
                        top_folders.add(folder)
            except ValueError:
                continue

        for folder in sorted(top_folders):
            if not folder.exists():
                continue

            dest = target / "Папки" / folder.name

            operation = {
                "source": str(folder),
                "destination": str(dest),
                "category": "Папки",
                "action": "copy" if self.output_path else "move",
                "executed": False
            }

            if not dry_run:
                try:
                    dest.parent.mkdir(parents=True, exist_ok=True)

                    if dest.exists():
                        if self.conflict_action == "skip":
                            operation["executed"] = False
                            operation["error"] = "skipped (already exists)"
                            self.operations.append(operation)
                            continue
                        elif self.conflict_action == "rename":
                            dest = self._unique_dest(dest)
                            operation["destination"] = str(dest)
                        elif self.conflict_action == "overwrite":
                            if dest.is_dir():
                                shutil.rmtree(str(dest))
                            elif dest.is_file():
                                os.remove(str(dest))

                    if self.output_path:
                        # copytree копирует всю иерархию подпапок.
                        shutil.copytree(folder, dest, dirs_exist_ok=True)
                    else:
                        shutil.move(str(folder), str(dest))
                    operation["executed"] = True
                except (OSError, PermissionError, shutil.Error) as e:
                    operation["error"] = str(e)

            self.operations.append(operation)

        return self.operations

    def remove_duplicates(self, duplicates: Dict, dry_run: bool = True) -> List[Dict]:
        """
        Удаляет (или имитирует удаление) лишние копии дубликатов.
        Args:
            duplicates: Словарь {md5_hash: [file_info, ...]} из DuplicateFinder.
            dry_run: True — только формирует список, False — реально удаляет.
        Returns:
            Список операций удаления. Каждая запись:
                - action   — "remove_duplicate"
                - kept     — путь к оставленному файлу
                - removed  — путь к удалённому файлу
                - size_mb  — размер удалённого файла
                - executed — True/False
                - error    — ошибка (если есть)
        Примечание:
            Из каждой группы оставляется ПЕРВЫЙ файл в списке,
            остальные считаются дубликатами и удаляются.
        """
        operations = []
        for file_hash, files in duplicates.items():
            keep = files[0]
            remove_list = files[1:]

            for file_info in remove_list:
                operation = {
                    "action": "remove_duplicate",
                    "kept": keep["path"],
                    "removed": file_info["path"],
                    "size_mb": file_info["size_mb"],
                    "executed": False
                }

                if not dry_run:
                    try:
                        os.remove(file_info["path"])
                        operation["executed"] = True
                    except (OSError, PermissionError) as e:
                        operation["error"] = str(e)

                operations.append(operation)

        return operations
