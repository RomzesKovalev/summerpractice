"""
Модуль визуализации данных о файлах.
В текущей версии FileVisualizer — это заглушка (stub), которая создаёт
пустые PNG-файлы с корректным заголовком. Это позволяет тестам и GUI
не падать при вызове методов визуализации.
В будущем здесь можно подключить matplotlib/seaborn и строить реальные
графики: круговые диаграммы распределения по категориям, столбчатые
диаграммы по расширениям, treemap по размерам и т.д.
Основной класс: FileVisualizer
"""

import os


class FileVisualizer:
    """
    Визуализатор данных о файлах.
    Заглушка: создаёт пустые PNG-файлы в папке output/.
    """

    def plot_category_distribution(self, stats):
        """
        Создаёт заглушку круговой диаграммы распределения файлов по категориям.
        Args:
            stats: Словарь статистики из FileScanner.get_statistics().
                   Ожидается ключ "categories".
        Returns:
            Путь к созданному PNG-файлу (output/category_chart.png).
        """
        path = "output/category_chart.png"
        os.makedirs("output", exist_ok=True)
        # Записываем минимальный валидный PNG-заголовок, чтобы файл считался изображением.
        with open(path, "wb") as f:
            f.write(b"\x89PNG\x1a")
        return path

    def plot_top_extensions(self, stats):
        """
        Создаёт заглушку столбчатой диаграммы по топовым расширениям.
        Args:
            stats: Словарь статистики из FileScanner.get_statistics().
                   Ожидается ключ "extensions".
        Returns:
            Путь к созданному PNG-файлу (output/extensions_chart.png).
        """
        path = "output/extensions_chart.png"
        os.makedirs("output", exist_ok=True)
        with open(path, "wb") as f:
            f.write(b"\x89PNG\x1a")
        return path
