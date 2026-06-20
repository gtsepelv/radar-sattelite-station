"""
================================================================================
ВИДЖЕТ ТАБЛИЧНЫХ ДАННЫХ СТАТИСТИКИ
================================================================================
Описание:
    Отображает исходные массивы данных, используемые для построения графиков.
    Поддержка выбора метрики, пагинации и экспорта в CSV.
================================================================================
"""
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QLabel, QPushButton, QFileDialog, QComboBox, QSpinBox
)
from PyQt5.QtCore import Qt, pyqtSignal
import numpy as np
import csv
from datetime import datetime


class StatsWidget(QWidget):
    """Виджет с таблицами исходных данных статистики зоны действия."""

    export_message = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.stats_data = {}
        self.current_metric = "time_series"
        self.page_size = 1000
        self.current_page = 0

        layout = QVBoxLayout(self)

        # 🔹 Выбор метрики
        metric_layout = QHBoxLayout()
        metric_layout.addWidget(QLabel("Данные:"))
        self.combo_metric = QComboBox()


        self.combo_metric.addItem("Спутники во времени", "time_series")
        self.combo_metric.addItem("Дальность, км", "ranges")
        self.combo_metric.addItem("Угол места, °", "elevations")
        self.combo_metric.addItem("Азимут, °", "azimuths")
        self.combo_metric.addItem("Длительность пролёта, мин", "dwell_times")
        self.combo_metric.addItem("Макс. угол места, °", "max_elevations")

        self.combo_metric.currentIndexChanged.connect(self._on_metric_changed)
        metric_layout.addWidget(self.combo_metric)
        metric_layout.addStretch()
        layout.addLayout(metric_layout)

        # Сводная статистика
        self.summary_lbl = QLabel("")
        self.summary_lbl.setStyleSheet("color: #888; font-size: 11px; padding: 4px;")
        layout.addWidget(self.summary_lbl)

        # Таблица данных
        self.table = QTableWidget()
        self.table.setColumnCount(2)
        self.table.setHorizontalHeaderLabels(["# Индекс", "Значение"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setAlternatingRowColors(False)
        self.table.setStyleSheet("""
            QTableWidget {
                background-color: #1a1a2e; color: #e0e0e0;
                border: 1px solid #4a4a6a; border-radius: 4px;
                gridline-color: #2a2a4a;
            }
            QTableWidget::item { padding: 4px; background: transparent; }
            QTableWidget::item:selected { background-color: #2a2a4a; }
            QHeaderView::section {
                background-color: #2a2a4a; color: #ffffff;
                border: none; padding: 6px; font-weight: bold;
            }
        """)
        layout.addWidget(self.table)

        # 🔹 Пагинация
        page_layout = QHBoxLayout()
        page_layout.addWidget(QLabel("Страница:"))
        self.spin_page = QSpinBox()
        self.spin_page.setMinimum(1)
        self.spin_page.valueChanged.connect(self._on_page_changed)
        page_layout.addWidget(self.spin_page)
        self.lbl_pages = QLabel("из 1")
        page_layout.addWidget(self.lbl_pages)
        page_layout.addStretch()
        self.lbl_count = QLabel("Всего: 0")
        page_layout.addWidget(self.lbl_count)
        layout.addLayout(page_layout)

        # 🔹 Кнопки
        btn_layout = QHBoxLayout()
        btn_export_all = QPushButton("Экспорт ВСЕХ данных")
        btn_export_current = QPushButton("Экспорт текущей таблицы")
        btn_export_all.clicked.connect(lambda: self._export_csv(all_data=True))
        btn_export_current.clicked.connect(lambda: self._export_csv(all_data=False))
        btn_layout.addWidget(btn_export_all)
        btn_layout.addWidget(btn_export_current)
        layout.addLayout(btn_layout)

        self._clear_table()

    def set_stats(self, stats: dict) -> None:
        """Загружает статистику и обновляет интерфейс."""
        self.stats_data = stats
        self._update_metric_options()
        self._refresh_view()

    def _update_metric_options(self) -> None:
        """Обновляет список доступных метрик на основе загруженных данных."""
        current = self.combo_metric.currentData()
        self.combo_metric.blockSignals(True)
        self.combo_metric.clear()

        available = []
        if 'time_bins' in self.stats_data and 'sat_count' in self.stats_data:
            available.append(("time_series", "Спутники во времени"))
        if 'ranges' in self.stats_data and len(self.stats_data['ranges']) > 0:
            available.append(("ranges", "Дальность, км"))
        if 'elevations' in self.stats_data and len(self.stats_data['elevations']) > 0:
            available.append(("elevations", "Угол места, °"))
        if 'azimuths' in self.stats_data and len(self.stats_data['azimuths']) > 0:
            available.append(("azimuths", "Азимут, °"))
        if 'dwell_times' in self.stats_data and len(self.stats_data['dwell_times']) > 0:
            available.append(("dwell_times", "Длительность пролёта, мин"))
        if 'max_elevations' in self.stats_data and len(self.stats_data['max_elevations']) > 0:
            available.append(("max_elevations", "Макс. угол места, °"))

        for key, label in available:
            self.combo_metric.addItem(label, key)

        # Восстанавливаем выбор, если возможно
        if current and self.combo_metric.findData(current) >= 0:
            self.combo_metric.setCurrentIndex(self.combo_metric.findData(current))
            self.current_metric = current
        elif available:
            self.current_metric = available[0][0]
            self.combo_metric.setCurrentIndex(0)

        self.combo_metric.blockSignals(False)

    def _on_metric_changed(self, index: int) -> None:
        """Обрабатывает смену выбранной метрики."""
        self.current_metric = self.combo_metric.itemData(index)
        self.current_page = 0
        self._refresh_view()

    def _on_page_changed(self, page: int) -> None:
        """Обрабатывает смену страницы."""
        self.current_page = page - 1
        self._refresh_table_page()

    def _refresh_view(self) -> None:
        """Обновляет сводку и таблицу для текущей метрики."""
        self._update_summary()
        self._refresh_table_page()

    def _get_current_data(self):
        """Возвращает кортеж (values_array, labels_array, unit, name) для текущей метрики."""
        if self.current_metric == "time_series":
            t = self.stats_data.get('time_bins', [])
            y = self.stats_data.get('sat_count', [])
            if len(t) != len(y):
                return None, None, "", ""
            return np.array(y), np.array([dt.strftime("%H:%M:%S") for dt in t]), "шт", "Спутников в зоне"
        elif self.current_metric == "ranges":
            data = self.stats_data.get('ranges', []) / 1000.0
            return np.array(data), None, "км", "Дальность"
        elif self.current_metric == "elevations":
            data = self.stats_data.get('elevations', [])
            return np.array(data), None, "°", "Угол места"
        elif self.current_metric == "azimuths":
            data = self.stats_data.get('azimuths', [])
            return np.array(data), None, "°", "Азимут"
        elif self.current_metric == "dwell_times":
            data = self.stats_data.get('dwell_times', [])
            return np.array(data), None, "мин", "Длительность пролёта"
        elif self.current_metric == "max_elevations":
            data = self.stats_data.get('max_elevations', [])
            return np.array(data), None, "°", "Макс. угол места"
        return None, None, "", ""

    def _update_summary(self) -> None:
        """Обновляет сводную статистику по текущей метрике."""
        values, _, unit, name = self._get_current_data()
        if values is None or len(values) == 0:
            self.summary_lbl.setText("⚠️ Нет данных для отображения")
            return

        stats_text = (
            f"{name}: {len(values)} точек | "
            f"Среднее: {np.mean(values):.2f} {unit} | "
            f"Медиана: {np.median(values):.2f} {unit} | "
            f"Мин: {np.min(values):.2f} {unit} | "
            f"Макс: {np.max(values):.2f} {unit} | "
            f"σ: {np.std(values):.2f} {unit}"
        )
        self.summary_lbl.setText(stats_text)

    def _refresh_table_page(self) -> None:
        """Обновляет таблицу для текущей страницы."""
        values, labels, unit, name = self._get_current_data()
        if values is None or len(values) == 0:
            self._clear_table()
            self.lbl_count.setText("Всего: 0")
            self.spin_page.setRange(1, 1)
            self.lbl_pages.setText("из 1")
            return

        total = len(values)
        total_pages = (total + self.page_size - 1) // self.page_size

        self.lbl_count.setText(f"Всего: {total}")
        self.spin_page.setRange(1, max(1, total_pages))
        self.lbl_pages.setText(f"из {total_pages}")
        self.spin_page.setValue(self.current_page + 1)

        start_idx = self.current_page * self.page_size
        end_idx = min(start_idx + self.page_size, total)

        self.table.setRowCount(end_idx - start_idx)
        for i, idx in enumerate(range(start_idx, end_idx)):
            self.table.setItem(i, 0, QTableWidgetItem(str(idx + 1)))
            val_str = f"{values[idx]:.4f} {unit}" if unit else f"{values[idx]:.4f}"
            if labels is not None:
                val_str = f"{labels[idx]} → {val_str}"
            self.table.setItem(i, 1, QTableWidgetItem(val_str))

    def _clear_table(self) -> None:
        """Очищает таблицу."""
        self.table.setRowCount(0)
        self.summary_lbl.setText("")
        self.lbl_count.setText("Всего: 0")
        self.spin_page.setRange(1, 1)
        self.lbl_pages.setText("из 1")

    def _export_csv(self, all_data: bool = True) -> None:
        """Экспорт данных в CSV."""
        if not self.stats_data:
            self.export_message.emit("⚠️ Данные не загружены")
            return

        filepath, _ = QFileDialog.getSaveFileName(
            self, "Экспорт данных", f"stats_{self.current_metric}.csv", "CSV Files (*.csv)"
        )
        if not filepath:
            return

        try:
            with open(filepath, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)

                if all_data:
                    # Экспорт ВСЕХ метрик
                    writer.writerow(["=== РАДАРСТАТ — ЭКСПОРТ ВСЕХ ДАННЫХ ==="])
                    writer.writerow([f"Дата экспорта: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
                    writer.writerow([])

                    # Временной ряд
                    t = self.stats_data.get('time_bins', [])
                    y = self.stats_data.get('sat_count', [])
                    if len(t) == len(y) and len(y) > 0:
                        writer.writerow(["--- Спутники во времени ---"])
                        writer.writerow(["Время (UTC)", "Количество"])
                        for dt, val in zip(t, y):
                            writer.writerow([dt.strftime("%Y-%m-%d %H:%M:%S"), int(val)])
                        writer.writerow([])

                    # Остальные метрики
                    for key, label, unit in [
                        ('ranges', 'Дальность', 'км'),
                        ('elevations', 'Угол места', '°'),
                        ('azimuths', 'Азимут', '°'),
                        ('dwell_times', 'Длительность пролёта', 'мин'),
                        ('max_elevations', 'Макс. угол места', '°')
                    ]:
                        data = self.stats_data.get(key, [])
                        if isinstance(data, np.ndarray) and len(data) > 0:
                            writer.writerow([f"--- {label} ---"])
                            writer.writerow(["Индекс", f"{label} ({unit})"])
                            for i, val in enumerate(data):
                                v = val / 1000 if key == 'ranges' else val
                                writer.writerow([i + 1, f"{v:.4f}"])
                            writer.writerow([])
                else:
                    # Экспорт только текущей метрики
                    values, labels, unit, name = self._get_current_data()
                    if values is None or len(values) == 0:
                        self.export_message.emit("⚠️ Нет данных для экспорта")
                        return

                    writer.writerow([f"Метрика: {name}", f"Единица: {unit}", f"Всего точек: {len(values)}"])
                    writer.writerow(["Индекс", "Значение" + (f" ({unit})" if unit else "")])

                    # 🔑 Исправлено: было if all_, должно быть if all_data
                    if all_data:
                        for i, val in enumerate(values):
                            label_str = labels[i] if labels is not None else ""
                            writer.writerow([i + 1, f"{label_str} → {val:.6f}" if label_str else f"{val:.6f}"])
                    else:
                        start = self.current_page * self.page_size
                        end = min(start + self.page_size, len(values))
                        for i in range(start, end):
                            label_str = labels[i] if labels is not None else ""
                            writer.writerow([i + 1, f"{label_str} → {values[i]:.6f}" if label_str else f"{values[i]:.6f}"])

            msg = f"✅ Экспортировано в {filepath}"
            self.export_message.emit(msg)
            print(msg)

        except Exception as e:
            err = f"❌ Ошибка экспорта: {e}"
            self.export_message.emit(err)
            print(err)