"""
Модуль хранения отчётов, логов действий и экспорта данных.
ReportStorage отвечает за:
    - Журналирование всех операций пользователя (JSON)
    - Персистентные логи сессий (TXT)
    - Автоочистку старых записей
    - Генерацию человекочитаемых отчётов
    - Обратную совместимость (CSV, JSON экспорт)
Все файлы сохраняются в папку output/.
"""

import pandas as pd
import json
import os
from typing import Dict, List
from datetime import datetime, timedelta
from pathlib import Path


class ReportStorage:
    """
    Хранилище отчётов и логов.
    Использует три файла:
        - actions_log.json  — структурированный журнал операций
        - session_log.txt   — текстовый лог с временными метками
        - report.txt        — сгенерированный отчёт за день
    """

    OUTPUT_DIR = "output"
    ACTIONS_LOG = "actions_log.json"
    SESSION_LOG = "session_log.txt"

    def __init__(self):
        """
        Создаёт папку output/, если она отсутствует.
        """
        os.makedirs(self.OUTPUT_DIR, exist_ok=True)
        self.actions_file = os.path.join(self.OUTPUT_DIR, self.ACTIONS_LOG)
        self.session_file = os.path.join(self.OUTPUT_DIR, self.SESSION_LOG)

    # ═══════════════════════════════════════════════════════
    # АВТООЧИСТКА ЛОГОВ
    # ═══════════════════════════════════════════════════════

    def cleanup_old_logs(self, days: int):
        """
        Удаляет записи из session_log, старше указанного числа дней.
        Args:
            days: Порог в днях. Записи старше этого порога удаляются.
                  Если 0 или меньше — ничего не делает.
        Returns:
            Количество удалённых строк или None.
        """
        if days <= 0 or not os.path.exists(self.session_file):
            return

        cutoff = datetime.now() - timedelta(days=days)
        kept_lines = []
        removed = 0

        with open(self.session_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    # Формат строки: [YYYY-MM-DD HH:MM:SS] сообщение
                    ts_str = line[1:20]
                    ts = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
                    if ts >= cutoff:
                        kept_lines.append(line + "\n")
                    else:
                        removed += 1
                except Exception:
                    # Если строка имеет нестандартный формат — оставляем её.
                    kept_lines.append(line + "\n")

        with open(self.session_file, "w", encoding="utf-8") as f:
            f.writelines(kept_lines)

        return removed

    # ═══════════════════════════════════════════════════════
    # СИСТЕМА ЛОГИРОВАНИЯ ДЕЙСТВИЙ
    # ═══════════════════════════════════════════════════════

    def log_action(self, action_type: str, details: Dict) -> Dict:
        """
        Записывает действие пользователя в JSON-журнал.
        Args:
            action_type: Тип действия ("scan", "delete", "organize" и т.д.).
            details: Словарь с деталями операции.
        Returns:
            Словарь-запись, которая была добавлена.
        """
        entry = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "date": datetime.now().strftime("%d.%m.%Y"),
            "action_type": action_type,
            "details": details
        }

        actions = self._load_actions()
        actions.append(entry)
        self._save_actions(actions)

        return entry

    def _load_actions(self) -> List[Dict]:
        """Внутренний метод: загружает весь JSON-журнал."""
        if os.path.exists(self.actions_file):
            try:
                with open(self.actions_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError):
                return []
        return []

    def _save_actions(self, actions: List[Dict]):
        """Внутренний метод: сохраняет JSON-журнал на диск."""
        with open(self.actions_file, "w", encoding="utf-8") as f:
            json.dump(actions, f, ensure_ascii=False, indent=2)

    def get_today_actions(self) -> List[Dict]:
        """
        Возвращает все действия, выполненные сегодня.
        Returns:
            Список записей, у которых поле "date" совпадает с текущей датой.
        """
        today = datetime.now().strftime("%d.%m.%Y")
        return [a for a in self._load_actions() if a.get("date") == today]

    def get_all_actions(self) -> List[Dict]:
        """Возвращает полный список действий."""
        return self._load_actions()

    def generate_session_report(self) -> str:
        """
        Генерирует человекочитаемый отчёт за сегодня и сохраняет в report.txt.
        Группирует действия по типу и форматирует их в виде текстового документа
        с разделителями и эмодзи.
        Returns:
            Текст отчёта.
        """
        actions = self.get_today_actions()

        report = []
        report.append("=" * 70)
        report.append(f"  ОТЧЁТ О ДЕЙСТВИЯХ ЗА {datetime.now().strftime('%d.%m.%Y')}")
        report.append("=" * 70)
        report.append("")

        if not actions:
            report.append("  За сегодня действий не выполнено.")
            report.append("")
            report.append("=" * 70)
            return "\n".join(report)

        # Группировка по типу действия для удобства чтения.
        grouped = {}
        for a in actions:
            t = a["action_type"]
            if t not in grouped:
                grouped[t] = []
            grouped[t].append(a)

        for action_type, items in grouped.items():
            report.append(f"\n{'─' * 70}")
            report.append(f"  📌 {self._translate_action_type(action_type)}")
            report.append(f"{'─' * 70}")

            for item in items:
                ts = item["timestamp"]
                det = item["details"]

                # Форматирование зависит от типа действия.
                if action_type == "delete":
                    report.append(f"\n  🕐 {ts}")
                    report.append(f"     Удалено элементов: {det.get('count', 0)}")
                    report.append(f"     Освобождено: {det.get('freed_mb', 0):.2f} MB")
                    if det.get('items'):
                        for i, it in enumerate(det['items'][:5]):
                            report.append(f"       • {it}")
                        if len(det['items']) > 5:
                            report.append(f"       ... и ещё {len(det['items']) - 5}")

                elif action_type == "system_cleanup":
                    report.append(f"\n  🕐 {ts}")
                    report.append(f"     Очищено категорий: {', '.join(det.get('categories', []))}")
                    report.append(f"     Удалено: {det.get('deleted', 0)} элементов")
                    report.append(f"     Освобождено: {det.get('freed_mb', 0):.2f} MB")

                elif action_type == "organize":
                    report.append(f"\n  🕐 {ts}")
                    report.append(f"     Организовано операций: {det.get('total', 0)}")
                    report.append(f"     Файлов по категориям: {det.get('files', 0)}")
                    report.append(f"     Подпапок целиком: {det.get('folders', 0)}")
                    if det.get('target_path'):
                        report.append(f"     Директория: {det['target_path']}")

                elif action_type == "scan":
                    report.append(f"\n  🕐 {ts}")
                    report.append(f"     Просканировано файлов: {det.get('total_files', 0)}")
                    report.append(f"     Общий размер: {det.get('total_size_mb', 0):.2f} MB")
                    if det.get('target_path'):
                        report.append(f"     Директория: {det['target_path']}")

                elif action_type == "duplicates_found":
                    report.append(f"\n  🕐 {ts}")
                    report.append(f"     Найдено групп дубликатов: {det.get('groups', 0)}")
                    report.append(f"     Лишних файлов: {det.get('files', 0)}")
                    report.append(f"     Потрачено места: {det.get('wasted_mb', 0):.2f} MB")

                elif action_type == "large_files":
                    report.append(f"\n  🕐 {ts}")
                    report.append(f"     Найдено больших файлов: {det.get('count', 0)}")

                elif action_type == "empty_folders":
                    report.append(f"\n  🕐 {ts}")
                    report.append(f"     Найдено пустых папок: {det.get('count', 0)}")

                else:
                    report.append(f"\n  🕐 {ts}")
                    report.append(f"     {json.dumps(det, ensure_ascii=False)}")

        report.append("")
        report.append("=" * 70)

        report_text = "\n".join(report)

        filepath = os.path.join(self.OUTPUT_DIR, "report.txt")
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(report_text)

        return report_text

    def _translate_action_type(self, action_type: str) -> str:
        """
        Переводит технические названия действий на русский.
        Args:
            action_type: Тип действия на английском.
        Returns:
            Человекочитаемое название.
        """
        translations = {
            "delete": "УДАЛЕНИЕ ФАЙЛОВ",
            "system_cleanup": "ОЧИСТКА СИСТЕМЫ",
            "organize": "ОРГАНИЗАЦИЯ ПАПОК",
            "scan": "СКАНИРОВАНИЕ",
            "duplicates_found": "ПОИСК ДУБЛИКАТОВ",
            "large_files": "ПОИСК БОЛЬШИХ ФАЙЛОВ",
            "empty_folders": "ПОИСК ПУСТЫХ ПАПОК",
        }
        return translations.get(action_type, action_type.upper())

    # ═══════════════════════════════════════════════════════
    # ПЕРСИСТЕНТНЫЕ ЛОГИ ПРИЛОЖЕНИЯ
    # ═══════════════════════════════════════════════════════

    def append_session_log(self, message: str):
        """
        Дописывает строку в персистентный лог сессий.
        Формат: [YYYY-MM-DD HH:MM:SS] сообщение
        Args:
            message: Текст сообщения.
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{timestamp}] {message}\n"
        with open(self.session_file, "a", encoding="utf-8") as f:
            f.write(line)

    def get_session_log(self) -> str:
        """
        Читает весь лог сессий.
        Returns:
            Содержимое session_log.txt или пустая строка, если файл отсутствует.
        """
        if os.path.exists(self.session_file):
            with open(self.session_file, "r", encoding="utf-8") as f:
                return f.read()
        return ""

    def clear_session_log(self):
        """
        Полностью очищает лог сессий.
        """
        if os.path.exists(self.session_file):
            with open(self.session_file, "w", encoding="utf-8") as f:
                f.write("")

    # ═══════════════════════════════════════════════════════
    # ОБРАТНАЯ СОВМЕСТИМОСТЬ
    # ═══════════════════════════════════════════════════════

    def save_to_csv(self, df: pd.DataFrame, filename: str) -> str:
        """
        Сохраняет pandas DataFrame в CSV-файл с BOM для корректного отображения
        кириллицы в Excel.
        Args:
            df: Таблица данных.
            filename: Имя файла (без пути, будет сохранено в output/).
        Returns:
            Полный путь к сохранённому файлу.
        """
        filepath = os.path.join(self.OUTPUT_DIR, filename)
        df.to_csv(filepath, index=False, encoding="utf-8-sig")
        return filepath

    def save_to_json(self, data: Dict, filename: str) -> str:
        """
        Сохраняет словарь в JSON-файл.
        Args:
            data: Данные для сериализации.
            filename: Имя файла (без пути).
        Returns:
            Полный путь к сохранённому файлу.
        """
        filepath = os.path.join(self.OUTPUT_DIR, filename)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return filepath

    def generate_report(self, stats: Dict, dup_stats: Dict, operations: List[Dict]) -> str:
        """
        Устаревший метод для обратной совместимости.
        Делегирует generate_session_report(), который формирует отчёт
        на основе действий за сегодня.
        """
        return self.generate_session_report()
