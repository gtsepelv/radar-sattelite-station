"""
================================================================================
ВИДЖЕТ ГРАФИКОВ СТАТИСТИКИ
================================================================================
Описание:
    Отображение статистики зоны действия через matplotlib.
    Поддержка переключения между типами графиков.
================================================================================
"""
import numpy as np
import csv
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QComboBox, QFileDialog
from PyQt5.QtCore import Qt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from matplotlib import rcParams

# Настройка шрифтов для корректного отображения кириллицы
rcParams['font.family'] = 'DejaVu Sans'
rcParams['axes.unicode_minus'] = False


class ChartsWidget(QWidget):
    """Виджет с графиками статистики зоны действия."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.stats_data: dict = {}

        # Matplotlib figure
        self.figure = Figure(figsize=(10, 6), facecolor='#1a1a2e')
        self.ax = self.figure.add_subplot(111)
        self.ax.set_facecolor('#0d1117')
        self.canvas = FigureCanvas(self.figure)

        # Управление
        self.combo_chart = QComboBox()
        self.combo_chart.addItems([
            "Спутники во времени",
            "Распределение по дальности",
            "Распределение по углу места",
            "Распределение по азимуту",
            "Длительность пролётов",
            "Макс. угол места"
        ])
        self.combo_chart.currentTextChanged.connect(self._draw_chart)
        self.combo_chart.setStyleSheet("""
            QComboBox { background: #2a2a4a; color: #e0e0e0; border: 1px solid #4a4a6a;
                       border-radius: 4px; padding: 4px; }
            QComboBox::drop-down { border: none; }
            QComboBox QAbstractItemView { background: #1a1a2e; color: #e0e0e0; }
        """)

        self.lbl_info = QLabel("")
        self.lbl_info.setStyleSheet("color: #888; font-size: 11px; margin-top: 4px;")

        # Кнопки и компоновка
        btn_layout = QHBoxLayout()
        btn_export = QPushButton("📥 Экспорт CSV")
        btn_export.clicked.connect(self._export_csv)
        btn_layout.addWidget(self.combo_chart)
        btn_layout.addStretch()
        btn_layout.addWidget(btn_export)

        layout = QVBoxLayout(self)
        layout.addLayout(btn_layout)
        layout.addWidget(self.canvas)
        layout.addWidget(self.lbl_info)

        self.canvas.setStyleSheet("background-color: #0d1117; border: 1px solid #4a4a6a; border-radius: 4px;")

    def set_stats(self, stats: dict) -> None:
        """Загружает рассчитанную статистику и рисует график."""
        self.stats_data = stats
        self._draw_chart()

    def _draw_chart(self) -> None:
        """Отрисовывает выбранный тип графика."""
        if not self.stats_data:
            self._clear_plot()
            return

        chart_type = self.combo_chart.currentText()
        self.ax.clear()
        self.ax.set_facecolor('#0d1117')

        if chart_type == "Спутники во времени":
            self._plot_time_series()
        elif chart_type == "Распределение по дальности":
            self._plot_histogram(self.stats_data.get('ranges', []), "Дальность, км", "#4a9eff")
        elif chart_type == "Распределение по углу места":
            self._plot_histogram(self.stats_data.get('elevations', []), "Угол места, °", "#50c878")
        elif chart_type == "Распределение по азимуту":
            self._plot_histogram(self.stats_data.get('azimuths', []), "Азимут, °", "#ffa500", bins=36)
        elif chart_type == "Длительность пролётов":
            self._plot_histogram(self.stats_data.get('dwell_times', []), "Длительность, мин", "#9370db", bins=20)
        elif chart_type == "Макс. угол места":
            self._plot_histogram(self.stats_data.get('max_elevations', []), "Макс. угол места, °", "#ff6b6b", bins=20)

        # Стили осей
        self.ax.tick_params(colors='#aaa')
        for spine in self.ax.spines.values():
            spine.set_color('#4a4a6a')
        self.figure.tight_layout()
        self.canvas.draw()

    def _plot_time_series(self) -> None:
        t = self.stats_data.get('time_bins', [])
        y = self.stats_data.get('sat_count', [])
        if len(y) == 0:
            self._clear_plot()
            return

        self.ax.plot(t, y, color='#4a9eff', linewidth=1.5, marker='o', markersize=3)
        self.ax.set_xlabel("Время (UTC)", color='#ccc')
        self.ax.set_ylabel("Спутников в зоне", color='#ccc')
        self.ax.set_title("Плотность потока спутников", color='#fff', fontsize=12)
        self.ax.grid(True, alpha=0.2, color='#4a4a6a')
        self.ax.tick_params(axis='x', rotation=45)

        max_val = np.max(y)
        mean_val = np.mean(y)
        self.lbl_info.setText(f"Пик: {max_val} спутников | Среднее: {mean_val:.1f}")

    def _plot_histogram(self, data: np.ndarray, xlabel: str, color: str, bins: int = 30) -> None:
        if len(data) == 0:
            self._clear_plot()
            return

        self.ax.hist(data, bins=bins, color=color, alpha=0.7, edgecolor='#2a2a4a')
        self.ax.set_xlabel(xlabel, color='#ccc')
        self.ax.set_ylabel("Частота", color='#ccc')
        self.ax.set_title(f"Распределение: {xlabel}", color='#fff', fontsize=12)
        self.ax.grid(True, alpha=0.2, color='#4a4a6a', axis='y')

        self.lbl_info.setText(f"Среднее: {np.mean(data):.2f} | Медиана: {np.median(data):.2f} | σ: {np.std(data):.2f}")

    def _clear_plot(self) -> None:
        self.ax.clear()
        self.ax.set_facecolor('#0d1117')
        self.ax.text(0.5, 0.5, "Нет данных для отображения",
                     ha='center', va='center', color='#888', transform=self.ax.transAxes)
        self.lbl_info.setText("")
        self.canvas.draw()

    def _export_csv(self) -> None:
        """Экспорт текущих данных в CSV."""
        # 🔑 Исправлено: корректная проверка
        if not self.stats_data:
            self.lbl_info.setText("⚠️ Данные не загружены")
            return

        filepath, _ = QFileDialog.getSaveFileName(self, "Экспорт статистики", "zone_stats.csv", "CSV Files (*.csv)")
        if not filepath:
            return

        try:
            with open(filepath, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(["Метрика", "Значение"])
                for key, arr in self.stats_data.items():
                    if isinstance(arr, np.ndarray) and len(arr) > 0:
                        # 🔑 Исправлено: проверка на числовой тип, чтобы np.mean() не падал на datetime
                        if np.issubdtype(arr.dtype, np.number):
                            writer.writerow([key, f"{np.mean(arr):.4f} ± {np.std(arr):.4f}"])
                        else:
                            writer.writerow([key, f"Количество точек: {len(arr)}"])
            self.lbl_info.setText(f"✅ Экспортировано в {filepath}")
        except Exception as e:
            self.lbl_info.setText(f"❌ Ошибка экспорта: {e}")