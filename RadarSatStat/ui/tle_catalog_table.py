"""
================================================================================
ТАБЛИЦА КАТАЛОГА TLE
================================================================================
Описание:
    Отображает загруженный каталог спутников с расширенными орбитальными
    параметрами. Исправлено зависание при сортировке, добавлены стили
    скроллбаров и убран белый цвет угловой ячейки.
================================================================================
"""
from PyQt5.QtWidgets import QTableWidget, QTableWidgetItem, QHeaderView, QVBoxLayout, QWidget, QLabel, QScrollBar
from PyQt5.QtCore import Qt, pyqtSignal
from typing import List, Dict


class SortableItem(QTableWidgetItem):
    """Элемент таблицы с корректной числовой сортировкой."""
    def __lt__(self, other):
        col = self.column()
        # Числовые колонки: 2 (NORAD), 3-8 (параметры)
        if col >= 2:
            try:
                v1 = float(self.text().replace(',', '.').replace('✗', '').replace('✓', '').strip())
                v2 = float(other.text().replace(',', '.').replace('✗', '').replace('✓', '').strip())
                return v1 < v2
            except (ValueError, AttributeError):
                pass
        return super().__lt__(other)


class TLECatalogTable(QWidget):
    """Виджет таблицы каталога TLE с расширенными параметрами."""
    selection_changed = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.catalog_data: List[Dict[str, str]] = []
        self.selected_indices = set()
        self._is_loading = False  # Флаг для блокировки сигналов при сортировке

        self.table = QTableWidget()
        self.table.setColumnCount(9)
        self.table.setHorizontalHeaderLabels([
            "", "Название", "NORAD", "Накл. (°)", "Эксц.", "Период (мин)",
            "Апогей (км)", "Перигей (км)", "Тип"
        ])

        # Настройка заголовков
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        for i in list(range(2, 6)) + [6, 7, 8]:
            self.table.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeToContents)

        # Настройки таблицы
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSortingEnabled(True)
        self.table.setAlternatingRowColors(False)
        self.table.setWordWrap(False)
        self.table.cellClicked.connect(self._on_cell_clicked)

        # 🔧 ИСПРАВЛЕНИЕ ЗАВИСАНИЯ: отключаем сортировку во время клика
        self.table.horizontalHeader().sortIndicatorChanged.connect(self._on_sort_start)

        # 🎨 СТИЛИЗАЦИЯ
        self.table.setStyleSheet("""
            QTableWidget {
                background-color: #1a1a2e; 
                color: #e0e0e0;
                border: 1px solid #4a4a6a; 
                border-radius: 4px;
                gridline-color: #2a2a4a;
                outline: none;
            }
            QTableWidget::item { 
                padding: 4px; 
                background: transparent; 
                border: none;
            }
            QTableWidget::item:selected { 
                background-color: #2a2a4a; 
            }
            QTableWidget::item:focus {
                outline: none;
                background-color: #2a2a4a;
            }
            /* 🔧 Убираем белый цвет угловой ячейки */
            QTableCornerButton::section {
                background-color: #2a2a4a;
                border: none;
                border-right: 1px solid #4a4a6a;
                border-bottom: 1px solid #4a4a6a;
            }
            QHeaderView::section {
                background-color: #2a2a4a; 
                color: #ffffff;
                border: none; 
                padding: 6px; 
                font-weight: bold;
                border-right: 1px solid #3a3a5a;
            }
            QHeaderView::section:hover {
                background-color: #3a3a5a;
            }
            QHeaderView::section:pressed {
                background-color: #4a4a6a;
            }
            /* 🎨 Стилизация скроллбаров */
            QScrollBar:horizontal {
                background: #1a1a2e;
                height: 12px;
                border-radius: 6px;
                margin: 0px;
            }
            QScrollBar::handle:horizontal {
                background: #4a4a6a;
                border-radius: 6px;
                min-width: 30px;
            }
            QScrollBar::handle:horizontal:hover {
                background: #5a5a7a;
            }
            QScrollBar::handle:horizontal:pressed {
                background: #6a6a8a;
            }
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
                width: 0px;
                height: 0px;
            }
            QScrollBar:vertical {
                background: #1a1a2e;
                width: 12px;
                border-radius: 6px;
                margin: 0px;
            }
            QScrollBar::handle:vertical {
                background: #4a4a6a;
                border-radius: 6px;
                min-height: 30px;
            }
            QScrollBar::handle:vertical:hover {
                background: #5a5a7a;
            }
            QScrollBar::handle:vertical:pressed {
                background: #6a6a8a;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                width: 0px;
                height: 0px;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: none;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.table)

        self.lbl_status = QLabel("Спутников: 0 | Выбрано: 0")
        self.lbl_status.setStyleSheet("color: #888; font-size: 11px; margin-top: 4px; padding: 2px;")
        layout.addWidget(self.lbl_status)

    def _on_sort_start(self):
        """🔧 Временная блокировка обработки сигналов во время сортировки."""
        self._is_loading = True
        self.table.blockSignals(True)
        # Сбрасываем фокус чтобы избежать белого выделения
        self.table.clearSelection()
        self.table.blockSignals(False)
        self._is_loading = False

    @staticmethod
    def _parse_line2_extended(line1: str, line2: str) -> dict:
        """Извлекает все доступные параметры из TLE."""
        try:
            # Базовые параметры
            inc = float(line2[8:16].strip())
            raan = float(line2[17:25].strip())
            ecc_str = line2[26:33].strip()
            ecc = float(f"0.{ecc_str}") if ecc_str else 0.0
            arg_per = float(line2[34:42].strip())
            mean_anom = float(line2[43:51].strip())
            mean_motion = float(line2[52:63].strip())
            rev_num = int(line2[63:68].strip()) if len(line2) >= 68 else 0

            # Вычисляемые параметры
            period_min = 1440.0 / mean_motion if mean_motion > 0 else 0

            # Полуось (км) через третий закон Кеплера: a = (μ/n²)^(1/3)
            # n в рад/с = mean_motion * 2π / 86400
            # μ = 398600.4418 км³/с²
            import math
            n_rad_s = mean_motion * 2 * math.pi / 86400.0
            mu = 398600.4418
            semi_major_axis = (mu / (n_rad_s ** 2)) ** (1/3)

            # Апогей и перигей (км над поверхностью)
            R_E = 6371.0
            apogee_km = semi_major_axis * (1 + ecc) - R_E
            perigee_km = semi_major_axis * (1 - ecc) - R_E

            # Тип орбиты
            if mean_motion > 11.25:
                orbit_type = "LEO"
            elif mean_motion > 2.0:
                orbit_type = "MEO"
            elif 1.9 < mean_motion < 2.1:
                orbit_type = "GEO"
            else:
                orbit_type = "HEO"

            return {
                "inclination": inc,
                "eccentricity": ecc,
                "mean_motion": mean_motion,
                "period_min": period_min,
                "apogee_km": apogee_km,
                "perigee_km": perigee_km,
                "orbit_type": orbit_type,
                "rev_number": rev_num
            }
        except (ValueError, IndexError, ZeroDivisionError):
            return {
                "inclination": 0.0, "eccentricity": 0.0, "mean_motion": 0.0,
                "period_min": 0.0, "apogee_km": 0.0, "perigee_km": 0.0,
                "orbit_type": "N/A", "rev_number": 0
            }

    def load_catalog(self, data: List[Dict[str, str]]):
        """Загружает распарсенный каталог в таблицу."""
        self._is_loading = True
        self.catalog_data = data
        self.selected_indices.clear()
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(data))

        for i, sat in enumerate(data):
            # 1. Чекбокс
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            chk.setCheckState(Qt.Unchecked)
            chk.setData(Qt.UserRole, i)
            self.table.setItem(i, 0, chk)

            # 2. Название
            self.table.setItem(i, 1, SortableItem(sat.get("name", "Unknown")))

            # 3. NORAD ID
            l1 = sat.get("line1", "")
            norad = l1[2:7].strip() if len(l1) >= 7 else ""
            self.table.setItem(i, 2, SortableItem(norad))

            # 4. Расширенные параметры
            l2 = sat.get("line2", "")
            p = self._parse_line2_extended(l1, l2)

            self.table.setItem(i, 3, SortableItem(f"{p['inclination']:.4f}"))
            self.table.setItem(i, 4, SortableItem(f"{p['eccentricity']:.7f}"))
            self.table.setItem(i, 5, SortableItem(f"{p['period_min']:.2f}"))
            self.table.setItem(i, 6, SortableItem(f"{p['apogee_km']:.1f}"))
            self.table.setItem(i, 7, SortableItem(f"{p['perigee_km']:.1f}"))
            self.table.setItem(i, 8, SortableItem(p['orbit_type']))

        self.table.setSortingEnabled(True)
        self._is_loading = False
        self.lbl_status.setText(f"Спутников: {len(data)} | Выбрано: 0")
        self.selection_changed.emit([])

    def _on_cell_clicked(self, row: int, col: int):
        """Переключает чекбокс при клике на первую колонку."""
        if self._is_loading or col != 0:
            return

        chk = self.table.item(row, 0)
        if not chk:
            return

        orig_idx = chk.data(Qt.UserRole)
        new_state = Qt.Checked if chk.checkState() == Qt.Unchecked else Qt.Unchecked
        chk.setCheckState(new_state)

        if new_state == Qt.Checked:
            self.selected_indices.add(orig_idx)
        else:
            self.selected_indices.discard(orig_idx)

        selected = [self.catalog_data[i] for i in sorted(self.selected_indices)]
        self.lbl_status.setText(f"Спутников: {len(self.catalog_data)} | Выбрано: {len(selected)}")
        self.selection_changed.emit(selected)

    def clear(self) -> None:
        """Очищает таблицу каталога и сбрасывает выбор."""
        self.catalog_data = []
        self.selected_indices.clear()
        self.table.setRowCount(0)
        self.lbl_status.setText("Спутников: 0 | Выбрано: 0")
        self.selection_changed.emit([])