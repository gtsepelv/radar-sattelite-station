"""
================================================================================
ДИАЛОГИ ВВОДА И РЕДАКТИРОВАНИЯ ПАРАМЕТРОВ СТАНЦИИ
================================================================================

Описание:
    Диалоговые окна для первичного ввода и последующего редактирования
    параметров станции.
================================================================================
"""
from PyQt5.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QGroupBox,
    QLabel,
    QDoubleSpinBox,
    QPushButton,
    QMessageBox,
    QFormLayout
)
from PyQt5.QtCore import Qt

from core.station import Station
from ui.styles import ApplicationStyles


class StationDialog(QDialog):
    """Диалог первичного ввода параметров станции и зоны действия."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Параметры станции и зоны действия")
        self.setMinimumSize(520, 680)
        self.setModal(True)
        self.setStyleSheet(ApplicationStyles.MAIN_WINDOW)
        self._create_ui()

    def _create_ui(self) -> None:
        layout = QVBoxLayout(self)

        # ── 1. Положение ────────────────────────────────────────────────────
        g1 = QGroupBox("Положение")
        f1 = QFormLayout()
        self.lat = self._spin(-90, 90, 55.7558, 4, "°")
        self.lon = self._spin(-180, 180, 37.6173, 4, "°")
        self.h = self._spin(-500, 10000, 1000, 1, " м")
        f1.addRow("Широта:", self.lat)
        f1.addRow("Долгота:", self.lon)
        f1.addRow("Высота:", self.h)
        g1.setLayout(f1)
        layout.addWidget(g1)

        # ── 2. Ориентация антенны ───────────────────────────────────────────
        g2 = QGroupBox("Ориентация полотна антенны")
        f2 = QFormLayout()
        self.az = self._spin(0, 360, 35.75, 4, "°")
        self.tilt = self._spin(-90, 90, 20.25, 4, "°")
        f2.addRow("Азимут:", self.az)
        f2.addRow("Наклон:", self.tilt)
        g2.setLayout(f2)
        layout.addWidget(g2)

        # ── 3. Характеристики зоны действия ─────────────────────────────────
        g3 = QGroupBox("Характеристики зоны действия")
        f3 = QFormLayout()

        r1 = QHBoxLayout()
        self.az_min = self._spin(-180, 180, -60, 1, "°")
        self.az_max = self._spin(-180, 180, 60, 1, "°")
        r1.addWidget(self.az_min)
        r1.addWidget(self.az_max)
        f3.addRow("Азимут:", r1)

        r2 = QHBoxLayout()
        self.el_min = self._spin(0, 90, 0, 1, "°")
        self.el_max = self._spin(0, 90, 70, 1, "°")
        r2.addWidget(self.el_min)
        r2.addWidget(self.el_max)
        f3.addRow("Угол места:", r2)

        r3 = QHBoxLayout()
        self.r_min = self._spin(0, 20_000_000, 100_000, 0, " м")
        self.r_max = self._spin(0, 20_000_000, 6_000_000, 0, " м")
        r3.addWidget(self.r_min)
        r3.addWidget(self.r_max)
        f3.addRow("Дальность:", r3)

        g3.setLayout(f3)
        layout.addWidget(g3)

        # ── 4. Кнопки ──────────────────────────────────────────────────────
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        ok_btn = QPushButton("✓ Запустить")
        # noinspection PyUnresolvedReferences
        ok_btn.clicked.connect(self._on_accept)
        ok_btn.setMinimumWidth(110)

        cn_btn = QPushButton("✕ Отмена")
        cn_btn.clicked.connect(self.reject)
        cn_btn.setMinimumWidth(110)

        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cn_btn)
        layout.addLayout(btn_layout)

    @staticmethod
    def _spin(mn: float, mx: float, v: float, d: int, suffix: str) -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setRange(mn, mx)
        s.setDecimals(d)
        s.setValue(v)
        s.setSuffix(suffix)
        return s

    def _on_accept(self) -> None:
        if (self.az_min.value() >= self.az_max.value() or
            self.el_min.value() >= self.el_max.value() or
            self.r_min.value() >= self.r_max.value()):
            QMessageBox.warning(self, "Ошибка валидации",
                                "Минимальное значение должно быть строго меньше максимального.")
            return
        self.accept()

    def get_station(self) -> Station:
        return Station(
            name="РЛС",
            latitude_deg=self.lat.value(),
            longitude_deg=self.lon.value(),
            altitude_m=self.h.value(),
            azimuth_deg=self.az.value(),
            tilt_angle_deg=self.tilt.value(),
            azimuth_min_deg=self.az_min.value(),
            azimuth_max_deg=self.az_max.value(),
            elevation_min_deg=self.el_min.value(),
            elevation_max_deg=self.el_max.value(),
            range_min_m=self.r_min.value(),
            range_max_m=self.r_max.value()
        )


class EditStationDialog(QDialog):
    """Диалог редактирования параметров существующей станции."""

    def __init__(self, station: Station, parent=None):
        super().__init__(parent)
        self.orig_station = station
        self.setWindowTitle(f"Редактирование: {station.name}")
        self.setMinimumSize(520, 680)  # 👈 Идентичный размер
        self.setModal(True)
        self.setStyleSheet(ApplicationStyles.MAIN_WINDOW)
        self._create_ui()
        self._fill_fields()

    def _create_ui(self) -> None:
        """Интерфейс полностью повторяет StationDialog."""
        layout = QVBoxLayout(self)

        # 1. Положение
        g1 = QGroupBox("Положение")
        f1 = QFormLayout()
        self.lat = self._spin(-90, 90, 0, 4, "°")
        self.lon = self._spin(-180, 180, 0, 4, "°")
        self.h = self._spin(-500, 10000, 0, 1, " м")
        f1.addRow("Широта:", self.lat)
        f1.addRow("Долгота:", self.lon)
        f1.addRow("Высота:", self.h)
        g1.setLayout(f1)
        layout.addWidget(g1)

        # 2. Ориентация антенны
        g2 = QGroupBox("Ориентация полотна антенны")
        f2 = QFormLayout()
        self.az = self._spin(0, 360, 0, 1, "°")
        self.tilt = self._spin(-90, 90, 0, 1, "°")
        f2.addRow("Азимут:", self.az)
        f2.addRow("Наклон:", self.tilt)
        g2.setLayout(f2)
        layout.addWidget(g2)

        # 3. Характеристики зоны действия
        g3 = QGroupBox("Характеристики зоны действия")
        f3 = QFormLayout()

        r1 = QHBoxLayout()
        self.az_min = self._spin(-180, 180, 0, 1, "°")
        self.az_max = self._spin(-180, 180, 0, 1, "°")
        r1.addWidget(self.az_min)
        r1.addWidget(self.az_max)
        f3.addRow("Азимут:", r1)

        r2 = QHBoxLayout()
        self.el_min = self._spin(0, 90, 0, 1, "°")
        self.el_max = self._spin(0, 90, 0, 1, "°")
        r2.addWidget(self.el_min)
        r2.addWidget(self.el_max)
        f3.addRow("Угол места:", r2)

        r3 = QHBoxLayout()
        self.r_min = self._spin(0, 20_000_000, 0, 0, " м")
        self.r_max = self._spin(0, 20_000_000, 0, 0, " м")
        r3.addWidget(self.r_min)
        r3.addWidget(self.r_max)
        f3.addRow("Дальность:", r3)

        g3.setLayout(f3)
        layout.addWidget(g3)

        # Кнопки
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        ap_btn = QPushButton("✓ Применить")
        # noinspection PyUnresolvedReferences
        ap_btn.clicked.connect(self._on_accept)
        ap_btn.setMinimumWidth(110)
        cn_btn = QPushButton("✕ Отмена")
        cn_btn.clicked.connect(self.reject)
        cn_btn.setMinimumWidth(110)
        btn_layout.addWidget(ap_btn)
        btn_layout.addWidget(cn_btn)
        layout.addLayout(btn_layout)

    @staticmethod
    def _spin(mn: float, mx: float, v: float, d: int, suffix: str) -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setRange(mn, mx)
        s.setDecimals(d)
        s.setValue(v)
        s.setSuffix(suffix)
        return s

    def _fill_fields(self) -> None:
        """Заполняет все поля текущими значениями станции."""
        s = self.orig_station
        self.lat.setValue(s.latitude_deg)
        self.lon.setValue(s.longitude_deg)
        self.h.setValue(s.altitude_m)
        self.az.setValue(s.azimuth_deg)
        self.tilt.setValue(s.tilt_angle_deg)
        self.az_min.setValue(s.azimuth_min_deg)
        self.az_max.setValue(s.azimuth_max_deg)
        self.el_min.setValue(s.elevation_min_deg)
        self.el_max.setValue(s.elevation_max_deg)
        self.r_min.setValue(s.range_min_m)
        self.r_max.setValue(s.range_max_m)

    def _on_accept(self) -> None:
        """Валидация перед применением изменений."""
        if (self.az_min.value() >= self.az_max.value() or
            self.el_min.value() >= self.el_max.value() or
            self.r_min.value() >= self.r_max.value()):
            QMessageBox.warning(self, "Ошибка валидации",
                                "Минимальное значение должно быть строго меньше максимального.")
            return
        self.accept()

    def get_station(self) -> Station:
        """Возвращает объект Station с обновлёнными параметрами."""
        return Station(
            name=self.orig_station.name,
            latitude_deg=self.lat.value(),
            longitude_deg=self.lon.value(),
            altitude_m=self.h.value(),
            azimuth_deg=self.az.value(),
            tilt_angle_deg=self.tilt.value(),
            azimuth_min_deg=self.az_min.value(),
            azimuth_max_deg=self.az_max.value(),
            elevation_min_deg=self.el_min.value(),
            elevation_max_deg=self.el_max.value(),
            range_min_m=self.r_min.value(),
            range_max_m=self.r_max.value()
        )