import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import os
import shutil
import threading
from pathlib import Path
import pandas as pd

from file_scanner import FileScanner
from duplicate_finder import DuplicateFinder
from organizer import FileOrganizer
from storage import ReportStorage
from cleanup import CleanupManager, SystemCleaner


# ═══════════════════════════════════════════════════════
# ЦВЕТА
# ═══════════════════════════════════════════════════════
COLORS = {
    "bg": "#1e1e2e",
    "bg_secondary": "#252537",
    "bg_card": "#2a2a40",
    "accent": "#7aa2f7",
    "accent_hover": "#bb9af7",
    "text": "#c0caf5",
    "text_secondary": "#565f89",
    "success": "#73daca",
    "warning": "#e0af68",
    "danger": "#f7768e",
    "border": "#414868",
    "selected": "#3d59a1",
}


class StyledButton(tk.Button):
    """Красивые кнопки."""

    def __init__(self, parent, text, command, color="accent", width=20, **kwargs):
        self.color = COLORS[color]
        self.hover_color = COLORS["accent_hover"] if color == "accent" else COLORS["bg_secondary"]

        super().__init__(
            parent,
            text=text,
            command=command,
            font=("Segoe UI", 10),
            bg=self.color,
            fg="white",
            activebackground=self.hover_color,
            activeforeground="white",
            bd=0,
            padx=10,
            pady=8,
            cursor="hand2",
            relief=tk.FLAT,
            width=width,
            **kwargs
        )

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def _on_enter(self, event):
        self.config(bg=self.hover_color)

    def _on_leave(self, event):
        self.config(bg=self.color)


class FileOrganizerApp:
    """Главное окно."""

    def __init__(self, root):
        self.root = root
        self.root.title("📁 File Organizer Pro")
        self.root.geometry("1200x800")
        self.root.minsize(1000, 700)
        self.root.configure(bg=COLORS["bg"])

        # Данные
        self.scanner = None
        self.finder = None
        self.organizer = None
        self.storage = ReportStorage()
        self.cleanup_manager = CleanupManager()
        self.target_path = tk.StringVar(value="")
        # Для хранения результатов поиска
        self._current_items = []
        self._selected_items = set()
        self._results_show_checkbox = False
        self._sort_direction = {}
        self._all_selected = False

        self._setup_styles()
        self._build_ui()

        # ═══════════════════════════════════════════════════════
        # ПЕРСИСТЕНТНЫЕ ЛОГИ — загружаем историю при старте
        # ═══════════════════════════════════════════════════════
        self._load_persistent_log()
        self._log("🚀 File Organizer Pro запущен")
        self._log("📂 Выберите папку для анализа")
        self._log("Нажмите 'Обзор' или введите путь вручную")

    def _setup_styles(self):
        """Стили."""
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background=COLORS["bg"])
        style.configure("TLabel", background=COLORS["bg"], foreground=COLORS["text"], font=("Segoe UI", 10))
        style.configure("TNotebook", background=COLORS["bg"], tabmargins=[2, 5, 2, 0])
        style.configure("TNotebook.Tab",
                       background=COLORS["bg_secondary"],
                       foreground=COLORS["text_secondary"],
                       font=("Segoe UI", 10, "bold"),
                       padding=[15, 8])
        style.map("TNotebook.Tab",
                  background=[("selected", COLORS["accent"])],
                  foreground=[("selected", "white")])
        style.configure("Treeview",
                       background=COLORS["bg_card"],
                       foreground=COLORS["text"],
                       fieldbackground=COLORS["bg_card"],
                       font=("Consolas", 10),
                       rowheight=28)
        style.configure("Treeview.Heading",
                       background=COLORS["bg_secondary"],
                       foreground=COLORS["text"],
                       font=("Segoe UI", 10, "bold"),
                       padding=5)
        style.map("Treeview",
                  background=[("selected", COLORS["selected"])],
                  foreground=[("selected", "white")])
        style.configure("Horizontal.TProgressbar",
                       background=COLORS["accent"],
                       troughcolor=COLORS["bg_secondary"],
                       borderwidth=0,
                       thickness=20)

    def _build_ui(self):
        """Построение интерфейса."""
        main_frame = tk.Frame(self.root, bg=COLORS["bg"])
        main_frame.pack(fill=tk.BOTH, expand=True)

        # ═══════════════════════════════════════════
        # ВЕРХНЯЯ ПАНЕЛЬ
        # ═══════════════════════════════════════════
        top_frame = tk.Frame(main_frame, bg=COLORS["bg"], padx=15, pady=10)
        top_frame.pack(fill=tk.X)

        tk.Label(top_frame, text="📁 File Organizer Pro", font=("Segoe UI", 18, "bold"),
                bg=COLORS["bg"], fg=COLORS["text"]).pack(side=tk.LEFT)

        path_frame = tk.Frame(top_frame, bg=COLORS["bg"])
        path_frame.pack(side=tk.LEFT, padx=(30, 0))

        tk.Label(path_frame, text="📂 Папка:", font=("Segoe UI", 10, "bold"),
                bg=COLORS["bg"], fg=COLORS["accent"]).pack(side=tk.LEFT)

        path_entry = tk.Entry(path_frame, textvariable=self.target_path,
                             font=("Consolas", 10), bg=COLORS["bg_secondary"],
                             fg=COLORS["text"], insertbackground=COLORS["text"],
                             bd=0, highlightthickness=1, highlightcolor=COLORS["accent"],
                             highlightbackground=COLORS["border"], width=50)
        path_entry.pack(side=tk.LEFT, padx=5, ipady=4)

        tk.Button(path_frame, text="Обзор", command=self._browse_target,
                 font=("Segoe UI", 9), bg=COLORS["bg_secondary"], fg=COLORS["text"],
                 activebackground=COLORS["accent"], activeforeground="white",
                 bd=0, padx=15, pady=4, cursor="hand2").pack(side=tk.LEFT, padx=3)

        StyledButton(top_frame, "🔍 Сканировать", self._scan, color="accent", width=15).pack(side=tk.LEFT, padx=(20, 0))

        # ═══════════════════════════════════════════
        # ЦЕНТРАЛЬНАЯ ЧАСТЬ
        # ═══════════════════════════════════════════
        center_frame = tk.Frame(main_frame, bg=COLORS["bg"])
        center_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=(0, 10))

        # ═══════════════════════════════════════════
        # БОКОВАЯ ПАНЕЛЬ
        # ═══════════════════════════════════════════
        self.sidebar = tk.Frame(center_frame, bg=COLORS["bg_secondary"], width=220, padx=10, pady=10)
        self.sidebar.pack(side=tk.LEFT, fill=tk.Y)
        self.sidebar.pack_propagate(False)

        tk.Label(self.sidebar, text="⚡ Действия", font=("Segoe UI", 12, "bold"),
                bg=COLORS["bg_secondary"], fg=COLORS["accent"]).pack(anchor=tk.W, pady=(0, 15))

        tk.Label(self.sidebar, text="АНАЛИЗ", font=("Segoe UI", 9, "bold"),
                bg=COLORS["bg_secondary"], fg=COLORS["text_secondary"]).pack(anchor=tk.W, pady=(5, 3))

        StyledButton(self.sidebar, "📋 Дубликаты", self._find_duplicates, color="bg_secondary", width=22).pack(fill=tk.X, pady=2)
        StyledButton(self.sidebar, "🐋 Большие файлы", self._find_large_files, color="bg_secondary", width=22).pack(fill=tk.X, pady=2)
        StyledButton(self.sidebar, "📂 Пустые папки", self._find_empty_folders, color="bg_secondary", width=22).pack(fill=tk.X, pady=2)

        tk.Label(self.sidebar, text="ОРГАНИЗАЦИЯ", font=("Segoe UI", 9, "bold"),
                bg=COLORS["bg_secondary"], fg=COLORS["text_secondary"]).pack(anchor=tk.W, pady=(15, 3))

        StyledButton(self.sidebar, "📁 Организовать", self._preview_organize, color="bg_secondary", width=22).pack(fill=tk.X, pady=2)
        StyledButton(self.sidebar, "✅ Выполнить", self._execute_organize, color="success", width=22).pack(fill=tk.X, pady=2)

        tk.Label(self.sidebar, text="ОЧИСТКА", font=("Segoe UI", 9, "bold"),
                bg=COLORS["bg_secondary"], fg=COLORS["text_secondary"]).pack(anchor=tk.W, pady=(15, 3))

        StyledButton(self.sidebar, "🧹 Очистка системы", self._auto_cleanup, color="bg_secondary", width=22).pack(fill=tk.X, pady=2)
        StyledButton(self.sidebar, "🗑️ Удалить выбранное", self._delete_selected, color="danger", width=22).pack(fill=tk.X, pady=2)

        tk.Label(self.sidebar, text="ОТЧЁТЫ", font=("Segoe UI", 9, "bold"),
                bg=COLORS["bg_secondary"], fg=COLORS["text_secondary"]).pack(anchor=tk.W, pady=(15, 3))

        StyledButton(self.sidebar, "📊 Отчёт за сегодня", self._show_today_report, color="accent", width=22).pack(fill=tk.X, pady=2)
        StyledButton(self.sidebar, "📋 Полный отчёт", self._full_analysis, color="accent", width=22).pack(fill=tk.X, pady=2)

        # ═══════════════════════════════════════════
        # КОНТЕНТ
        # ═══════════════════════════════════════════
        content_frame = tk.Frame(center_frame, bg=COLORS["bg_card"], padx=10, pady=10)
        content_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(10, 0))

        progress_frame = tk.Frame(content_frame, bg=COLORS["bg_card"])
        progress_frame.pack(fill=tk.X, pady=(0, 10))

        self.progress_var = tk.DoubleVar(value=0)
        self.progress_bar = ttk.Progressbar(progress_frame, variable=self.progress_var,
                                           maximum=100, mode="determinate")
        self.progress_bar.pack(fill=tk.X, side=tk.LEFT, expand=True, padx=(0, 10))

        self.status_var = tk.StringVar(value="✅ Готово")
        self.status_label = tk.Label(progress_frame, textvariable=self.status_var,
                                    font=("Segoe UI", 10, "bold"), bg=COLORS["bg_card"],
                                    fg=COLORS["success"])
        self.status_label.pack(side=tk.RIGHT)

        self.notebook = ttk.Notebook(content_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        # Вкладка 1: Результаты
        self.results_frame = tk.Frame(self.notebook, bg=COLORS["bg_card"], padx=5, pady=5)
        self.notebook.add(self.results_frame, text=" 📊 Результаты ")

        columns = ("☐", "Имя", "Категория", "Размер", "Дата", "Путь")
        self.results_tree = ttk.Treeview(self.results_frame, columns=columns, show="headings", height=20)

        # Заголовки с сортировкой
        self.results_tree.heading("☐", text="☐", command=self._toggle_all_checkboxes)
        self.results_tree.heading("Имя", text="Имя", command=lambda: self._sort_tree("Имя"))
        self.results_tree.heading("Категория", text="Категория", command=lambda: self._sort_tree("Категория"))
        self.results_tree.heading("Размер", text="Размер", command=lambda: self._sort_tree("Размер"))
        self.results_tree.heading("Дата", text="Дата изменения", command=lambda: self._sort_tree("Дата"))
        self.results_tree.heading("Путь", text="Полный путь")

        self.results_tree.column("☐", width=30, anchor=tk.CENTER)
        self.results_tree.column("Имя", width=200)
        self.results_tree.column("Категория", width=100)
        self.results_tree.column("Размер", width=80)
        self.results_tree.column("Дата", width=130)
        self.results_tree.column("Путь", width=350)

        self.results_tree.pack(fill=tk.BOTH, expand=True, side=tk.LEFT)

        vsb = ttk.Scrollbar(self.results_frame, orient=tk.VERTICAL, command=self.results_tree.yview)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        self.results_tree.configure(yscrollcommand=vsb.set)

        self.results_tree.bind("<ButtonRelease-1>", self._on_tree_click)

        # Вкладка 2: Детали
        self.details_frame = tk.Frame(self.notebook, bg=COLORS["bg_card"], padx=10, pady=10)
        self.notebook.add(self.details_frame, text=" 📝 Детали ")

        self.details_text = tk.Text(self.details_frame, wrap=tk.WORD, font=("Consolas", 11),
                                    bg=COLORS["bg_card"], fg=COLORS["text"],
                                    insertbackground=COLORS["text"], bd=0, padx=10, pady=10)
        self.details_text.pack(fill=tk.BOTH, expand=True)

        dsb = ttk.Scrollbar(self.details_text, orient=tk.VERTICAL, command=self.details_text.yview)
        dsb.pack(side=tk.RIGHT, fill=tk.Y)
        self.details_text.configure(yscrollcommand=dsb.set)

        # Вкладка 3: Лог
        self.log_frame = tk.Frame(self.notebook, bg=COLORS["bg_card"], padx=10, pady=10)
        self.notebook.add(self.log_frame, text=" 📝 Лог ")

        self.log_text = tk.Text(self.log_frame, wrap=tk.WORD, font=("Consolas", 9),
                                bg=COLORS["bg_card"], fg=COLORS["text_secondary"],
                                insertbackground=COLORS["text"], bd=0, padx=10, pady=10)
        self.log_text.pack(fill=tk.BOTH, expand=True)

        lsb = ttk.Scrollbar(self.log_text, orient=tk.VERTICAL, command=self.log_text.yview)
        lsb.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.configure(yscrollcommand=lsb.set)

    # ═══════════════════════════════════════════════════════
    # ПЕРСИСТЕНТНЫЕ ЛОГИ
    # ═══════════════════════════════════════════════════════

    def _load_persistent_log(self):
        """Загрузить историю логов из файла при старте."""
        history = self.storage.get_session_log()
        if history:
            self.log_text.insert(tk.END, history)
            self.log_text.see(tk.END)

    def _log(self, message: str):
        """Записать в GUI-лог и в персистентный файл."""
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, f"{message}\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)
        # Также пишем в файл
        self.storage.append_session_log(message)

    def _set_status(self, message: str, progress: int = None, color="success"):
        self.status_var.set(message)
        self.status_label.config(fg=COLORS[color])
        if progress is not None:
            self.progress_var.set(progress)
        self.root.update_idletasks()

    def _browse_target(self):
        path = filedialog.askdirectory()
        if path:
            self.target_path.set(path)
            self._log(f"📂 Выбрана папка: {path}")

    def _run_in_thread(self, func):
        def wrapper():
            try:
                func()
            except Exception as e:
                self.root.after(0, lambda: self._handle_thread_error(e))
        thread = threading.Thread(target=wrapper, daemon=True)
        thread.start()

    def _handle_thread_error(self, error):
        self._set_status(f"❌ Ошибка: {str(error)[:50]}", 100, "danger")
        self._log(f"❌ Ошибка: {error}")
        messagebox.showerror("Ошибка", str(error))

    def _clear_results(self):
        for item in self.results_tree.get_children():
            self.results_tree.delete(item)
        self._current_items = []
        self._selected_items = set()
        self._all_selected = False
        self.results_tree.heading("☐", text="☐")

    def _populate_results(self, items, show_checkbox=True):
        """Заполнение таблицы с чекбоксами."""
        self._clear_results()
        self._current_items = items
        self._results_show_checkbox = show_checkbox

        for i, item in enumerate(items):
            checkbox = "☐" if show_checkbox else ""
            size = f"{item.get('size_mb', 0):.2f} MB" if 'size_mb' in item else ""
            date = item.get('modified_time', '')[:16] if 'modified_time' in item else ''
            path = item.get('path', '')
            name = item.get('name', '')
            category = item.get('category', '')

            self.results_tree.insert("", tk.END, iid=str(i), values=(
                checkbox, name, category, size, date, path
            ))

    def _sort_tree(self, col: str):
        """Сортировка таблицы по клику на заголовок."""
        if not self._current_items:
            return

        reverse = self._sort_direction.get(col, False)
        self._sort_direction[col] = not reverse

        if col == "Имя":
            key = lambda x: x.get("name", "").lower()
        elif col == "Категория":
            key = lambda x: x.get("category", "")
        elif col == "Размер":
            key = lambda x: x.get("size_bytes", 0)
        elif col == "Дата":
            key = lambda x: x.get("modified_time", "")
        else:
            return

        self._current_items.sort(key=key, reverse=reverse)
        self._populate_results(self._current_items, show_checkbox=self._results_show_checkbox)

    def _toggle_all_checkboxes(self):
        """Выбрать / снять выбор всех элементов в таблице."""
        if not self._current_items or not self._results_show_checkbox:
            return

        if self._all_selected:
            # Снять выбор со всех
            self._selected_items.clear()
            for item_id in self.results_tree.get_children():
                self.results_tree.set(item_id, "☐", "☐")
            self.results_tree.heading("☐", text="☐")
            self._all_selected = False
        else:
            # Выбрать все
            self._selected_items = set(range(len(self._current_items)))
            for item_id in self.results_tree.get_children():
                self.results_tree.set(item_id, "☐", "☑")
            self.results_tree.heading("☐", text="☑")
            self._all_selected = True

    def _on_tree_click(self, event):
        """Обработка клика по чекбоксу в таблице."""
        region = self.results_tree.identify("region", event.x, event.y)
        if region == "cell":
            column = self.results_tree.identify_column(event.x)
            if column == "#1":
                item = self.results_tree.identify_row(event.y)
                if item:
                    idx = int(item)
                    if idx in self._selected_items:
                        self._selected_items.remove(idx)
                        self.results_tree.set(item, "☐", "☐")
                    else:
                        self._selected_items.add(idx)
                        self.results_tree.set(item, "☐", "☑")

    def _show_details(self, title: str, lines: list):
        """Показ деталей во вкладке."""
        self.details_text.delete("1.0", tk.END)
        self.details_text.insert(tk.END, f"{'═'*70}\n")
        self.details_text.insert(tk.END, f"  {title}\n")
        self.details_text.insert(tk.END, f"{'═'*70}\n\n")
        for line in lines:
            self.details_text.insert(tk.END, f"{line}\n")

    # ═══════════════════════════════════════════════════════
    # ОТЧЁТ ЗА СЕГОДНЯ
    # ═══════════════════════════════════════════════════════

    def _show_today_report(self):
        """Показать отчёт о действиях за сегодня."""
        report = self.storage.generate_session_report()
        self._show_details("📊 ОТЧЁТ ЗА СЕГОДНЯ", report.split("\n"))
        self.notebook.select(1)
        self._log("📊 Просмотрен отчёт за сегодня")

    # ═══════════════════════════════════════════════════════
    # ДЕЙСТВИЯ
    # ═══════════════════════════════════════════════════════

    def _scan(self):
        def task():
            if not self.target_path.get().strip():
                self.root.after(0, lambda: messagebox.showwarning("Внимание", "Сначала выберите папку!"))
                return

            self._set_status("⏳ Сканирование...", 0, "warning")
            self._log(f"🔍 Сканирование: {self.target_path.get()}")

            self.scanner = FileScanner(self.target_path.get())
            files = self.scanner.scan()

            if not files:
                self._set_status("❌ Файлы не найдены", 100, "danger")
                messagebox.showwarning("Внимание", "Файлы не найдены")
                return

            stats = self.scanner.get_statistics()
            self._populate_results(files, show_checkbox=False)
            self.notebook.select(0)

            lines = [
                f"Всего файлов: {stats['total_files']}",
                f"Общий размер: {stats['total_size_mb']} MB",
                "",
                "По категориям:",
            ]
            for cat, info in stats["categories"].items():
                lines.append(f"  {cat:20s} {info['count']:5d} файлов  {info['size_mb']:8.2f} MB")

            self._show_details("📊 СТАТИСТИКА", lines)

            df = pd.DataFrame(files)
            self.storage.save_to_csv(df, "files_list.csv")
            self.storage.save_to_json(stats, "statistics.json")

            # Логируем действие
            self.storage.log_action("scan", {
                "target_path": self.target_path.get(),
                "total_files": stats['total_files'],
                "total_size_mb": stats['total_size_mb']
            })

            self._log(f"✅ {stats['total_files']} файлов, {stats['total_size_mb']} MB")
            self._set_status(f"✅ {stats['total_files']} файлов", 100, "success")

        self._run_in_thread(task)

    def _find_duplicates(self):
        def task():
            if not self.scanner or not self.scanner.files:
                messagebox.showwarning("Внимание", "Сначала выполните сканирование")
                return

            self._set_status("⏳ Поиск дубликатов...", 0, "warning")
            self._log("📋 Поиск дубликатов...")

            self.finder = DuplicateFinder(self.scanner)

            def progress(current, total):
                pct = int((current / total) * 100)
                self._set_status(f"Хеширование: {current}/{total}", pct, "warning")

            duplicates = self.finder.find_duplicates(progress_callback=progress)
            dup_stats = self.finder.get_duplicate_statistics()

            dup_items = []
            for file_hash, files in duplicates.items():
                for f in files[1:]:
                    dup_items.append({
                        **f,
                        "category": f"Дубликат ({file_hash[:8]}...)"
                    })

            self._populate_results(dup_items, show_checkbox=True)
            self.notebook.select(0)

            lines = [
                f"Групп дубликатов: {dup_stats['duplicate_groups']}",
                f"Лишних файлов: {dup_stats['duplicate_files']}",
                f"Потрачено места: {dup_stats['wasted_space_mb']} MB",
                "",
                "Выберите файлы для удаления (☐ → ☑) и нажмите '🗑️ Удалить выбранное'",
            ]
            self._show_details("🔍 ДУБЛИКАТЫ", lines)

            self.storage.save_to_json(dup_stats, "duplicates_stats.json")

            # Логируем действие
            self.storage.log_action("duplicates_found", {
                "groups": dup_stats['duplicate_groups'],
                "files": dup_stats['duplicate_files'],
                "wasted_mb": dup_stats['wasted_space_mb']
            })

            self._log(f"✅ {dup_stats['duplicate_groups']} групп, {dup_stats['wasted_space_mb']} MB")
            self._set_status(f"✅ {dup_stats['duplicate_groups']} групп", 100, "success")

        self._run_in_thread(task)

    def _find_large_files(self):
        def task():
            if not self.scanner or not self.scanner.files:
                messagebox.showwarning("Внимание", "Сначала выполните сканирование")
                return

            self._set_status("⏳ Поиск больших файлов...", 0, "warning")
            self._log("🐋 Поиск топ-50 больших файлов...")

            large_files = self.cleanup_manager.find_large_files(self.scanner.files, top_n=50)

            self._populate_results(large_files, show_checkbox=True)
            self.notebook.select(0)

            total_size = sum(f["size_mb"] for f in large_files)
            lines = [
                f"Найдено: {len(large_files)} файлов",
                f"Общий размер топ-50: {total_size:.2f} MB ({total_size/1024:.2f} GB)",
                "",
                "Выберите файлы для удаления (☐ → ☑) и нажмите '🗑️ Удалить выбранное'",
            ]
            self._show_details("🐋 ТОП БОЛЬШИХ ФАЙЛОВ", lines)

            # Логируем действие
            self.storage.log_action("large_files", {
                "count": len(large_files),
                "total_size_mb": round(total_size, 2)
            })

            self._set_status(f"✅ {len(large_files)} файлов", 100, "success")

        self._run_in_thread(task)


    def _find_empty_folders(self):
        def task():
            self._set_status("⏳ Поиск пустых папок...", 0, "warning")
            self._log("📂 Поиск пустых папок...")

            empty_folders = self.cleanup_manager.find_empty_folders(self.target_path.get())

            items = []
            for folder in empty_folders:
                p = Path(folder)
                items.append({
                    "name": p.name,
                    "path": str(p),
                    "category": "Пустая папка",
                    "size_mb": 0,
                    "modified_time": ""
                })

            self._populate_results(items, show_checkbox=True)
            self.notebook.select(0)

            lines = [
                f"Найдено: {len(empty_folders)} пустых папок",
                "",
                "Выберите папки для удаления (☐ → ☑) и нажмите '🗑️ Удалить выбранное'",
            ]
            for folder in empty_folders[:20]:
                lines.append(f"  {folder}")
            if len(empty_folders) > 20:
                lines.append(f"  ... и ещё {len(empty_folders) - 20}")

            self._show_details("📂 ПУСТЫЕ ПАПКИ", lines)

            # Логируем действие
            self.storage.log_action("empty_folders", {
                "count": len(empty_folders),
                "target_path": self.target_path.get()
            })

            self._set_status(f"✅ {len(empty_folders)} папок", 100, "success")

        self._run_in_thread(task)

    def _auto_cleanup(self):
        """Открыть диалог очистки системы."""
        CleanupDialog(self.root, self)

    def _delete_selected(self):
        if not self._selected_items:
            messagebox.showwarning("Внимание", "Ничего не выбрано!\nПоставьте ☑ напротив файлов для удаления")
            return

        items_to_delete = [self._current_items[i] for i in self._selected_items if i < len(self._current_items)]
        total_size = sum(item.get("size_mb", 0) for item in items_to_delete)

        names = [item.get("name", "unknown") for item in items_to_delete[:5]]
        names_str = "\n".join(f"  • {n}" for n in names)
        if len(items_to_delete) > 5:
            names_str += f"\n  ... и ещё {len(items_to_delete) - 5}"

        if not messagebox.askyesno("Подтверждение удаления",
                                   f"Удалить {len(items_to_delete)} элементов?\n"
                                   f"Будет освобождено: {total_size:.2f} MB\n\n"
                                   f"{names_str}"):
            return

        def task():
            self._set_status("⏳ Удаление...", 0, "danger")
            self._log(f"🗑️ Удаление {len(items_to_delete)} элементов...")

            deleted = 0
            errors = 0
            freed = 0
            deleted_names = []

            for item in items_to_delete:
                path = Path(item.get("path", ""))
                try:
                    if path.is_file():
                        freed += item.get("size_bytes", 0)
                        os.remove(str(path))
                    elif path.is_dir():
                        shutil.rmtree(str(path))
                    deleted += 1
                    deleted_names.append(item.get("name", str(path)))
                except (OSError, PermissionError) as e:
                    errors += 1
                    self._log(f"❌ Ошибка удаления {path}: {e}")

            remaining = [item for i, item in enumerate(self._current_items) if i not in self._selected_items]
            self._populate_results(remaining, show_checkbox=True)
            self._selected_items = set()

            freed_mb = freed / (1024 * 1024)

            # Логируем действие
            self.storage.log_action("delete", {
                "count": deleted,
                "freed_mb": round(freed_mb, 2),
                "errors": errors,
                "items": deleted_names[:10]
            })

            self._log(f"✅ Удалено: {deleted}, ошибок: {errors}, освобождено: {freed_mb:.2f} MB")
            self._set_status(f"✅ {deleted} удалено", 100, "success")

            messagebox.showinfo("Готово", f"Удаление завершено!\n"
                              f"Удалено: {deleted}\n"
                              f"Ошибок: {errors}\n"
                              f"Освобождено: {freed_mb:.2f} MB")

        self._run_in_thread(task)

    def _preview_organize(self):
        if not self.scanner or not self.scanner.files:
            messagebox.showwarning("Внимание", "Сначала выполните сканирование")
            return

        self.organizer = FileOrganizer(self.scanner)
        operations = self.organizer.organize(dry_run=True)

        items = []
        for op in operations:
            items.append({
                "name": Path(op["source"]).name,
                "path": f"{op['source']} → {op['destination']}",
                "category": op["category"],
                "size_mb": 0,
                "modified_time": ""
            })

        self._populate_results(items, show_checkbox=False)
        self.notebook.select(0)

        files_count = sum(1 for o in operations if o["category"] != "Папки")
        folders_count = sum(1 for o in operations if o["category"] == "Папки")

        lines = [
            f"Всего операций: {len(operations)}",
            f"  Файлов (по категориям): {files_count}",
            f"  Подпапок (целиком): {folders_count}",
            "",
            "Файлы из корня папки → сортируются по категориям",
            "Подпапки → переносятся целиком в 'Папки/'",
        ]
        for op in operations[:20]:
            lines.append(f"  [{op['action'].upper()}] {Path(op['source']).name} → {op['destination']}")
        if len(operations) > 20:
            lines.append(f"  ... и ещё {len(operations) - 20}")

        self._show_details("📁 ОРГАНИЗАЦИЯ", lines)
        self._log(f"📁 Просмотр: {len(operations)} операций ({files_count} файлов, {folders_count} папок)")

    def _execute_organize(self):
        if not self.scanner or not self.scanner.files:
            messagebox.showwarning("Внимание", "Сначала выполните сканирование")
            return

        if not messagebox.askyesno("Подтверждение", "Файлы будут перемещены!\nПодпапки сохранятся целиком.\nПродолжить?"):
            return

        def task():
            self._set_status("⏳ Организация...", 0, "warning")
            self.organizer = FileOrganizer(self.scanner)
            operations = self.organizer.organize(dry_run=False)

            executed = sum(1 for o in operations if o.get("executed"))
            files_count = sum(1 for o in operations if o["category"] != "Папки" and o.get("executed"))
            folders_count = sum(1 for o in operations if o["category"] == "Папки" and o.get("executed"))

            # Логируем действие
            self.storage.log_action("organize", {
                "target_path": str(self.scanner.target_path),
                "total": len(operations),
                "files": files_count,
                "folders": folders_count
            })

            self._log(f"✅ Организация: {executed}/{len(operations)} выполнено")
            self._log(f"   Файлов: {files_count}, Папок: {folders_count}")
            self._set_status(f"✅ {executed} выполнено", 100, "success")

            messagebox.showinfo("Готово", f"Организация завершена!\n"
                              f"Выполнено: {executed}/{len(operations)}\n"
                              f"Файлов по категориям: {files_count}\n"
                              f"Подпапок целиком: {folders_count}")

        self._run_in_thread(task)

    def _full_analysis(self):
        def task():
            self._set_status("⏳ Полный анализ...", 0, "warning")
            self._log("🚀 Полный анализ...")

            self.scanner = FileScanner(self.target_path.get())
            files = self.scanner.scan()
            if not files:
                self._set_status("❌ Файлы не найдены", 100, "danger")
                return

            stats = self.scanner.get_statistics()

            self.finder = DuplicateFinder(self.scanner)
            self.finder.find_duplicates()
            dup_stats = self.finder.get_duplicate_statistics()

            self.storage.generate_report(stats, dup_stats, [])
            df = pd.DataFrame(files)
            self.storage.save_to_csv(df, "files_list.csv")
            self.storage.save_to_json(stats, "statistics.json")
            self.storage.save_to_json(dup_stats, "duplicates_stats.json")

            self._populate_results(files, show_checkbox=False)

            lines = [
                f"Всего файлов: {stats['total_files']}",
                f"Общий размер: {stats['total_size_mb']} MB",
                "",
                "По категориям:",
            ]
            for cat, info in stats["categories"].items():
                lines.append(f"  {cat:20s} {info['count']:5d} файлов  {info['size_mb']:8.2f} MB")
            lines.append("")
            lines.append(f"Дубликатов: {dup_stats['duplicate_groups']} групп")
            lines.append(f"Потрачено на дубликаты: {dup_stats['wasted_space_mb']} MB")
            lines.append("")
            lines.append("Отчёты сохранены в папку output/")

            self._show_details("📊 ПОЛНЫЙ ОТЧЁТ", lines)

            self._log("✅ Полный анализ завершён!")
            self._set_status("✅ Анализ завершён!", 100, "success")

            messagebox.showinfo("Готово", "Полный отчёт сохранён в output/")

        self._run_in_thread(task)


class CleanupDialog(tk.Toplevel):

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.cleaner = SystemCleaner()
        self.title("🧹 Очистка системы")
        self.geometry("560x680")
        self.configure(bg=COLORS["bg"])
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.safe_vars = {}
        self.adv_vars = {}
        self.scan_results = {}

        self._build_ui()
        self._run_analysis()

    def _build_ui(self):
        # Заголовок
        hdr = tk.Frame(self, bg=COLORS["bg"], padx=18, pady=12)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="🧹 Очистка системы", font=("Segoe UI", 16, "bold"),
                 bg=COLORS["bg"], fg=COLORS["text"]).pack(anchor=tk.W)
        tk.Label(hdr, text="Выберите категории и нажмите «Очистить»",
                 font=("Segoe UI", 9), bg=COLORS["bg"], fg=COLORS["text_secondary"]).pack(anchor=tk.W)

        # Область с прокруткой
        container = tk.Frame(self, bg=COLORS["bg"])
        container.pack(fill=tk.BOTH, expand=True, padx=18, pady=(0, 8))

        canvas = tk.Canvas(container, bg=COLORS["bg"], highlightthickness=0)
        vsb = ttk.Scrollbar(container, orient=tk.VERTICAL, command=canvas.yview)
        self.inner = tk.Frame(canvas, bg=COLORS["bg"])
        self.inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.inner, anchor=tk.NW, width=500)
        canvas.configure(yscrollcommand=vsb.set)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

        # ═══ БЕЗОПАСНАЯ ═══
        safe_box = tk.LabelFrame(self.inner, text=" 🛡️ Безопасная очистка ",
                                 font=("Segoe UI", 11, "bold"),
                                 bg=COLORS["bg_card"], fg=COLORS["success"],
                                 bd=1, relief=tk.SOLID, padx=10, pady=10)
        safe_box.pack(fill=tk.X, pady=(0, 12))

        tk.Label(safe_box, text="Можно удалять без риска для системы",
                 font=("Segoe UI", 9), bg=COLORS["bg_card"], fg=COLORS["text_secondary"]).pack(anchor=tk.W, pady=(0, 8))

        for key, info in self.cleaner.get_safe_categories().items():
            var = tk.BooleanVar(value=True)
            self.safe_vars[key] = var
            self._make_row(safe_box, key, var, info, safe=True)

        # ═══ РАСШИРЕННАЯ ═══
        adv_box = tk.LabelFrame(self.inner, text=" ⚠️ Расширенная очистка ",
                                font=("Segoe UI", 11, "bold"),
                                bg=COLORS["bg_card"], fg=COLORS["warning"],
                                bd=1, relief=tk.SOLID, padx=10, pady=10)
        adv_box.pack(fill=tk.X, pady=(0, 12))

        tk.Label(adv_box, text="Влияет на работу системы — будьте осторожны",
                 font=("Segoe UI", 9), bg=COLORS["bg_card"], fg=COLORS["text_secondary"]).pack(anchor=tk.W, pady=(0, 8))

        for key, info in self.cleaner.get_advanced_categories().items():
            var = tk.BooleanVar(value=False)
            self.adv_vars[key] = var
            self._make_row(adv_box, key, var, info, safe=False)

        # ═══ ИТОГ ═══
        self.total_frame = tk.Frame(self.inner, bg=COLORS["bg_secondary"], padx=10, pady=10)
        self.total_frame.pack(fill=tk.X)
        self.total_lbl = tk.Label(self.total_frame, text="⏳ Анализ...",
                                  font=("Segoe UI", 11, "bold"),
                                  bg=COLORS["bg_secondary"], fg=COLORS["accent"])
        self.total_lbl.pack()

        # ═══ КНОПКИ ═══
        bf = tk.Frame(self, bg=COLORS["bg"], padx=18, pady=12)
        bf.pack(fill=tk.X)

        tk.Button(bf, text="🔍 Обновить анализ", command=self._run_analysis,
                  font=("Segoe UI", 10), bg=COLORS["bg_secondary"], fg=COLORS["text"],
                  activebackground=COLORS["accent"], bd=0, padx=14, pady=5, cursor="hand2").pack(side=tk.LEFT)

        tk.Button(bf, text="❌ Отмена", command=self.destroy,
                  font=("Segoe UI", 10), bg=COLORS["bg_secondary"], fg=COLORS["text"],
                  activebackground=COLORS["danger"], bd=0, padx=14, pady=5, cursor="hand2").pack(side=tk.RIGHT, padx=6)

        StyledButton(bf, "🗑️ Очистить выбранное", self._execute,
                     color="danger", width=18).pack(side=tk.RIGHT)

    def _make_row(self, parent, key, var, info, safe=True):
        row = tk.Frame(parent, bg=COLORS["bg_card"])
        row.pack(fill=tk.X, pady=3)

        cb = tk.Checkbutton(row, variable=var, bg=COLORS["bg_card"],
                            activebackground=COLORS["bg_card"], selectcolor=COLORS["accent"])
        cb.pack(side=tk.LEFT)

        txt = tk.Frame(row, bg=COLORS["bg_card"])
        txt.pack(side=tk.LEFT, fill=tk.X, expand=True)

        tk.Label(txt, text=info["label"], font=("Segoe UI", 10, "bold"),
                 bg=COLORS["bg_card"], fg=COLORS["text"], anchor=tk.W).pack(fill=tk.X)

        color = COLORS["text_secondary"] if safe else COLORS["warning"]
        tk.Label(txt, text=info["desc"], font=("Segoe UI", 9),
                 bg=COLORS["bg_card"], fg=color, anchor=tk.W).pack(fill=tk.X)

        lbl = tk.Label(row, text="…", font=("Consolas", 9),
                       bg=COLORS["bg_card"], fg=COLORS["accent"], width=11)
        lbl.pack(side=tk.RIGHT, padx=4)
        (self.safe_vars if safe else self.adv_vars)[key + "_lbl"] = lbl

    def _run_analysis(self):
        self.total_lbl.config(text="⏳ Анализируем…", fg=COLORS["warning"])
        self.update()

        total_b = 0
        total_n = 0

        for key in self.cleaner.get_safe_categories():
            res = self.cleaner.scan_category(key)
            self.scan_results[key] = res
            lbl = self.safe_vars.get(key + "_lbl")
            if lbl:
                if "error" not in res:
                    lbl.config(text=f"{res['total_size_mb']:.1f} MB", fg=COLORS["accent"])
                    total_b += res["total_size_bytes"]
                    total_n += res["count"]
                else:
                    lbl.config(text="—", fg=COLORS["danger"])

        for key in self.cleaner.get_advanced_categories():
            res = self.cleaner.scan_category(key)
            self.scan_results[key] = res
            lbl = self.adv_vars.get(key + "_lbl")
            if lbl:
                if "error" not in res:
                    lbl.config(text=f"{res['total_size_mb']:.1f} MB", fg=COLORS["accent"])
                    total_b += res["total_size_bytes"]
                    total_n += res["count"]
                else:
                    lbl.config(text="—", fg=COLORS["danger"])

        self.total_lbl.config(
            text=f"📊 Найдено {total_n} элементов • можно освободить {total_b / (1024 * 1024):.1f} MB",
            fg=COLORS["success"])

    def _execute(self):
        to_delete = []
        cats = []

        for key, var in self.safe_vars.items():
            if key.endswith("_lbl"):
                continue
            if var.get() and key in self.scan_results:
                cats.append(key)
                to_delete.extend(self.scan_results[key].get("items", []))

        for key, var in self.adv_vars.items():
            if key.endswith("_lbl"):
                continue
            if var.get() and key in self.scan_results:
                cats.append(key)
                to_delete.extend(self.scan_results[key].get("items", []))

        if not to_delete:
            messagebox.showwarning("Внимание", "Ничего не выбрано!", parent=self)
            return

        mb = sum(i.get("size_mb", 0) for i in to_delete)
        names = "\n".join(f"  • {self.cleaner.get_safe_categories().get(k, {}).get('label', '') or self.cleaner.get_advanced_categories().get(k, {}).get('label', k)}" for k in cats)

        if not messagebox.askyesno("Подтверждение",
                                   f"Удалить {len(to_delete)} элементов ({mb:.1f} MB)?\n\nКатегории:\n{names}\n\nПродолжить?",
                                   parent=self):
            return

        res = self.cleaner.delete_items(to_delete)

        # Логируем действие системной очистки
        self.app.storage.log_action("system_cleanup", {
            "categories": cats,
            "deleted": res['deleted'],
            "freed_mb": res['freed_space_mb']
        })

        messagebox.showinfo("Готово",
                            f"✅ Удалено: {res['deleted']}\n"
                            f"❌ Ошибок: {res['errors']}\n"
                            f"💾 Освобождено: {res['freed_space_mb']:.1f} MB",
                            parent=self)

        self.app._log(f"🧹 Очистка системы: {res['deleted']} удалено, {res['freed_space_mb']:.1f} MB освобождено")
        self.destroy()


def main():
    root = tk.Tk()
    app = FileOrganizerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
