"""
================================================================================
ТАБЛИЦА ВИДИМЫХ СПУТНИКОВ
================================================================================
"""
from PyQt5.QtWidgets import QTableWidget, QTableWidgetItem, QHeaderView, QVBoxLayout, QWidget, QPushButton, QHBoxLayout, \
    QFileDialog
from PyQt5.QtCore import Qt, pyqtSignal
from core.station import Station


class SortableItem(QTableWidgetItem):
    def __lt__(self, other):
        col = self.column()
        if col >= 3:
            try:
                return float(self.text()) < float(other.text())
            except ValueError:
                pass
        return super().__lt__(other)


class VisibilityTable(QWidget):
    save_requested = pyqtSignal(list)  # Список выбранных Satellite

    def __init__(self, parent=None):
        super().__init__(parent)
        self.passes_list = []

        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels([
            "", "Название", "NORAD", "Вход (UTC)", "Выход (UTC)", "Длит. (мин)", "Ср. ск. (км/с)"
        ])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        for i in [0, 2, 3, 4, 5, 6]:
            self.table.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeToContents)
        self.table.setSortingEnabled(True)
        self.table.setAlternatingRowColors(False)
        self.table.setStyleSheet("""
            QTableWidget { background: #1a1a2e; color: #e0e0e0; border: 1px solid #4a4a6a; border-radius: 4px; gridline-color: #2a2a4a; }
            QTableWidget::item { padding: 4px; background: transparent; }
            QTableWidget::item:selected { background: #2a2a4a; }
            QTableCornerButton::section { background: #2a2a4a; border: none; border-right: 1px solid #4a4a6a; border-bottom: 1px solid #4a4a6a; }
            QHeaderView::section { background: #2a2a4a; color: #fff; border: none; padding: 6px; font-weight: bold; }
        """)
        self.table.cellClicked.connect(self._on_click)

        layout = QVBoxLayout(self)
        layout.addWidget(self.table)

        btn_layout = QHBoxLayout()
        self.btn_save = QPushButton("Сохранить каталог TLE")
        self.btn_save.clicked.connect(self._on_save)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_save)
        layout.addLayout(btn_layout)

    def load_passes(self, passes: list) -> None:
        self.passes_data = passes
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(passes))

        for i, p in enumerate(passes):
            sat = p["sat"]
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            chk.setCheckState(Qt.Checked)
            self.table.setItem(i, 0, chk)

            self.table.setItem(i, 1, SortableItem(sat.name))
            self.table.setItem(i, 2, SortableItem(sat.norad_id))
            self.table.setItem(i, 3, SortableItem(p["entry"].strftime("%H:%M:%S")))
            self.table.setItem(i, 4, SortableItem(p["exit"].strftime("%H:%M:%S")))
            self.table.setItem(i, 5, SortableItem(f"{p['duration']:.1f}"))
            self.table.setItem(i, 6, SortableItem(f"{p.get('avg_speed', 0.0):.2f}"))

        self.table.setSortingEnabled(True)

    def _on_click(self, row: int, col: int) -> None:
        if col == 0:
            chk = self.table.item(row, 0)
            new_state = Qt.Checked if chk.checkState() == Qt.Unchecked else Qt.Unchecked
            chk.setCheckState(new_state)

    def _on_save(self) -> None:
        # Собираем только отмеченные
        selected = []
        for i in range(self.table.rowCount()):
            if self.table.item(i, 0).checkState() == Qt.Checked:
                selected.append(self.passes_data[i]["sat"])

        if not selected:
            return

        filepath, _ = QFileDialog.getSaveFileName(self, "Сохранить каталог TLE", "visible_catalog.txt",
                                                  "TLE Files (*.txt)")
        if filepath:
            Station.save_visible_satellites_catalog(selected, filepath)
            self.save_requested.emit(selected)

    def clear(self) -> None:
        """Очищает таблицу видимых пролётов."""
        self.passes_data = []
        self.table.setRowCount(0)
        self.save_requested.emit([])