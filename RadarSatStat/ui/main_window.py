"""
================================================================================
ГЛАВНОЕ ОКНО ПРИЛОЖЕНИЯ
================================================================================
"""
from datetime import timezone
from pathlib import Path
from typing import Optional

from PyQt5.QtWidgets import (
    QMainWindow, QVBoxLayout, QHBoxLayout, QWidget, QPushButton, QLabel,
    QGroupBox, QStatusBar, QMessageBox, QDialog, QStackedWidget, QFileDialog, QDateTimeEdit, QDoubleSpinBox,
    QProgressBar, QListWidget, QDateEdit, QTimeEdit, QListWidgetItem
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QDateTime, QDate, QTime

from core.satellite import TLECatalog
from core.tle_loader import load_tle_catalog
from core.visibility_worker import VisibilityWorker
from ui.styles import ApplicationStyles
from core.station import Station
from ui.station_dialog import EditStationDialog
from ui.visibility_table import VisibilityTable
from visualization.globe_widget import EarthGLWidget
from ui.tle_catalog_table import TLECatalogTable
from core.visibility_worker import VisibilityWorker, VisibleTrajectoryWorker
from core.zone_stats import ZoneStatsCalculator
from ui.charts_widget import ChartsWidget
from ui.stats_widget import StatsWidget

# ─────────────────────────────────────────────────────────────────────────────
# ЗАГЛУШКИ ПРЕДСТАВЛЕНИЙ (Временные, пока не подключим реальные модули)
# ─────────────────────────────────────────────────────────────────────────────

class ChartsPlaceholder(QWidget):
    def __init__(self):
        super().__init__()
        self.setStyleSheet("background-color: #0d1117; border-radius: 8px;")
        lbl = QLabel("📊 Графики\n(Азимут/угол места, дальность, траектории)", self)
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setStyleSheet("color: #4a4a6a; font-size: 16px;")
        lay = QVBoxLayout(self)
        lay.addWidget(lbl)


class StatsPlaceholder(QWidget):
    def __init__(self):
        super().__init__()
        self.setStyleSheet("background-color: #0d1117; border-radius: 8px;")
        lbl = QLabel("📋 Таблицы статистики\n(Время сеансов, зоны видимости, метрики)", self)
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setStyleSheet("color: #4a4a6a; font-size: 16px;")
        lay = QVBoxLayout(self)
        lay.addWidget(lbl)


class TrajectoryWorker(QThread):
    finished = pyqtSignal(dict)  # {norad_id: {'x':..., 'y':..., 'z':...}}
    progress = pyqtSignal(int)
    error = pyqtSignal(str)

    def __init__(self, satellites, start_dt, end_dt, step):
        super().__init__()
        self.satellites = satellites
        self.start_dt = start_dt
        self.end_dt = end_dt
        self.step = step

    def run(self):
        result = {}
        total = len(self.satellites)
        for i, sat in enumerate(self.satellites):
            try:
                x, y, z = sat.generate_trajectory_by_step(self.start_dt, self.end_dt, self.step)
                result[sat.norad_id] = {"x": x, "y": y, "z": z, "name": sat.name}
                self.progress.emit(int((i + 1) / total * 100))
            except Exception as e:
                self.error.emit(f"Ошибка {sat.name}: {e}")
        self.finished.emit(result)

# ─────────────────────────────────────────────────────────────────────────────
class MainWindow(QMainWindow):
    def __init__(self, station: Station):
        super().__init__()
        self.station = station
        self.selected_tles: list = []
        self.trajectories_data: dict = {}
        self.traj_visibility: dict = {}
        self.setWindowTitle("RadarSatStat v1.0.0")
        self.setMinimumSize(1200, 800)
        self.setStyleSheet(ApplicationStyles.MAIN_WINDOW)
        self.worker: Optional[TrajectoryWorker] = None

        self.view_visible = VisibilityTable()
        self.view_visible.save_requested.connect(
            lambda s: self.statusBar().showMessage(f"Сохранено {len(s)} TLE", 3000))

        # Представления для стека
        self.view_globe = EarthGLWidget()
        self.view_charts = ChartsWidget()
        self.view_stats = StatsWidget()
        self.view_stats.export_message.connect(self.statusBar().showMessage)
        self.view_globe.set_station(station)
        self.view_catalog = TLECatalogTable()


        # Подключаем сигнал выбора к методу окна
        self.view_catalog.selection_changed.connect(self._on_tle_selection_changed)

        self._create_ui()
        self._update_status()
        self.view_globe.view_on_station()

    def _create_ui(self) -> None:
        """Создаёт основную раскладку окна."""
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(10)

        # ── Левая область: Навигация + Контент ──────────────────────────────
        left_container = QWidget()
        left_layout = QVBoxLayout(left_container)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(8)

        # Панель переключения видов
        nav_layout = QHBoxLayout()
        self.btn_globe = QPushButton("3D Глобус")
        self.btn_charts = QPushButton("Графики")
        self.btn_stats = QPushButton("Статистика")
        self.btn_catalog = QPushButton("Каталог TLE")
        self.btn_visible = QPushButton("Видимые траектории")

        for btn in (self.btn_globe, self.btn_charts, self.btn_stats, self.btn_catalog, self.btn_visible):
            btn.setCheckable(True)
            btn.clicked.connect(lambda _, b=btn: self._switch_view(b))
            # Стиль кнопок навигации
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #2a2a4a; color: #ffffff; border: 1px solid #4a4a6a;
                    padding: 8px 12px; border-radius: 4px; font-weight: bold;
                }
                QPushButton:hover { background-color: #3a3a5a; }
                QPushButton:checked { background-color: #4a4a6a; border-color: #6a6a8a; }
            """)

        nav_layout.addWidget(self.btn_globe)
        nav_layout.addWidget(self.btn_charts)
        nav_layout.addWidget(self.btn_stats)
        nav_layout.addWidget(self.btn_catalog)
        nav_layout.addWidget(self.btn_visible)
        nav_layout.addStretch()
        self.btn_globe.setChecked(True)  # По умолчанию активен глобус

        # Стек представлений
        self.view_stack = QStackedWidget()
        self.view_stack.addWidget(self.view_globe)
        self.view_stack.addWidget(self.view_charts)
        self.view_stack.addWidget(self.view_stats)
        self.view_stack.addWidget(self.view_catalog)
        self.view_stack.addWidget(self.view_visible)

        left_layout.addLayout(nav_layout)
        left_layout.addWidget(self.view_stack)

        # ── Правая панель ───────────────────────────────────────────────────
        main_layout.addWidget(left_container, stretch=4)
        main_layout.addWidget(self._panel(), stretch=1)

        self.setStatusBar(QStatusBar())

    def _switch_view(self, active_btn: QPushButton) -> None:
        for btn in (self.btn_globe, self.btn_charts, self.btn_stats, self.btn_catalog, self.btn_visible):
            btn.setChecked(btn == active_btn)

        if active_btn is self.btn_globe:
            self.view_stack.setCurrentWidget(self.view_globe)
        elif active_btn is self.btn_charts:
            self.view_stack.setCurrentWidget(self.view_charts)
        elif active_btn is self.btn_stats:
            self.view_stack.setCurrentWidget(self.view_stats)
        elif active_btn is self.btn_catalog:
            self.view_stack.setCurrentWidget(self.view_catalog)
        elif active_btn is self.btn_visible:
            self.view_stack.setCurrentWidget(self.view_visible)

    def _panel(self) -> QWidget:
        """Создаёт правую боковую панель с прокруткой."""
        from PyQt5.QtWidgets import QScrollArea

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        # Стилизация скроллбара + базовые стили для элементов
        scroll_area.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollBar:vertical {
                background: #1a1a2e; width: 12px; border-radius: 6px; margin: 0px;
            }
            QScrollBar::handle:vertical {
                background: #4a4a6a; border-radius: 6px; min-height: 30px;
            }
            QScrollBar::handle:vertical:hover { background: #5a5a7a; }
            QScrollBar::handle:vertical:pressed { background: #6a6a8a; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { width: 0px; height: 0px; }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }

            /* Стили для кнопок */
            QPushButton {
                background-color: #2a2a4a; color: #ffffff; border: 1px solid #4a4a6a;
                padding: 6px 10px; border-radius: 4px; font-weight: bold;
            }
            QPushButton:hover { background-color: #3a3a5a; }
            QPushButton:pressed { background-color: #4a4a6a; }

            /* Стили для полей ввода */
            QDateEdit, QTimeEdit, QDoubleSpinBox, QSpinBox {
                background-color: #1a1a2e; color: #e0e0e0;
                border: 1px solid #4a4a6a; border-radius: 4px;
                padding: 4px; min-width: 60px;
            }
            QDateEdit:hover, QTimeEdit:hover, QDoubleSpinBox:hover, QSpinBox:hover {
                border-color: #6a6a8a;
            }
            QDateEdit::drop-down, QTimeEdit::drop-down {
                border: none; width: 20px;
            }
            QDateEdit::down-arrow, QTimeEdit::down-arrow {
                image: none; border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid #888;
                margin-right: 8px;
            }

            /* Стили для QLabel */
            QLabel { color: #e0e0e0; }

            /* Стили для QGroupBox */
            QGroupBox {
                background-color: #1a1a2e; border: 1px solid #4a4a6a;
                border-radius: 6px; margin-top: 10px; padding-top: 10px;
                font-weight: bold; color: #ffffff;
            }
            QGroupBox::title {
                subcontrol-origin: margin; left: 10px;
                padding: 0 5px; color: #4a9eff;
            }

            /* Стили для QProgressBar */
            QProgressBar {
                background-color: #2a2a4a; border: 1px solid #4a4a6a;
                border-radius: 4px; text-align: center; color: #e0e0e0;
            }
            QProgressBar::chunk {
                background-color: #4a9eff; border-radius: 3px;
            }
        """)

        # Контейнер для содержимого панели
        p = QWidget()
        p.setStyleSheet("background: transparent;")
        l = QVBoxLayout(p)
        l.setContentsMargins(4, 4, 8, 4)
        l.setSpacing(12)

        # Группа: Информация о станции
        g1 = QGroupBox("Параметры станции")
        l1 = QVBoxLayout(g1)
        self.info_lbl = QLabel()
        self.info_lbl.setWordWrap(True)
        l1.addWidget(self.info_lbl)

        btn_edit = QPushButton("Редактировать")
        btn_edit.clicked.connect(self._edit)
        l1.addWidget(btn_edit)
        l.addWidget(g1)

        # Группа: Управление видом
        g2 = QGroupBox("Ориентация камеры")
        l2 = QVBoxLayout(g2)
        b1 = QPushButton("На станцию")
        b2 = QPushButton("Общий вид")
        b3 = QPushButton("Показать/скрыть зону действия")
        b1.clicked.connect(lambda: self.view_globe.view_on_station())
        b2.clicked.connect(lambda: self.view_globe.reset_view())
        b3.clicked.connect(lambda: self.view_globe.toggle_zone(not self.view_globe.show_zone))
        l2.addWidget(b1)
        l2.addWidget(b2)
        l2.addWidget(b3)
        l.addWidget(g2)

        # Группа: Каталог спутников
        g_sat = QGroupBox("Спутники")
        l_sat = QVBoxLayout(g_sat)
        self.btn_load_tle = QPushButton("Загрузить каталог TLE")
        self.btn_load_tle.clicked.connect(self._load_tle_catalog)
        l_sat.addWidget(self.btn_load_tle)

        self.tle_status_lbl = QLabel("Каталог не загружен")
        self.tle_status_lbl.setStyleSheet("color: #888;")
        self.tle_status_lbl.setWordWrap(True)
        l_sat.addWidget(self.tle_status_lbl)

        btn_clear_cat = QPushButton("Очистить каталог")
        btn_clear_cat.clicked.connect(self.view_catalog.clear)
        l_sat.addWidget(btn_clear_cat)
        l.addWidget(g_sat)

        # Группа: Траектории
        g_traj = QGroupBox("Расчёт траекторий")
        l_traj = QVBoxLayout(g_traj)

        l_start = QHBoxLayout()
        self.date_start = QDateEdit()
        self.date_start.setCalendarPopup(True)
        self.date_start.setDate(QDate.currentDate())
        self.time_start = QTimeEdit()
        self.time_start.setDisplayFormat("HH:mm:ss")
        self.time_start.setTime(QTime.currentTime())
        l_start.addWidget(QLabel("Начало:"))
        l_start.addWidget(self.date_start)
        l_start.addWidget(self.time_start)
        l_traj.addLayout(l_start)

        l_end = QHBoxLayout()
        self.date_end = QDateEdit()
        self.date_end.setCalendarPopup(True)
        self.date_end.setDate(QDate.currentDate())
        self.time_end = QTimeEdit()
        self.time_end.setDisplayFormat("HH:mm:ss")
        self.time_end.setTime(QTime.currentTime().addSecs(600))
        l_end.addWidget(QLabel("Конец:"))
        l_end.addWidget(self.date_end)
        l_end.addWidget(self.time_end)
        l_traj.addLayout(l_end)

        self.step_spin = QDoubleSpinBox()
        self.step_spin.setRange(1, 600)
        self.step_spin.setValue(10.0)
        self.step_spin.setSuffix(" сек")
        self.step_spin.setDecimals(0)
        l_traj.addWidget(QLabel("Шаг дискретизации:"))
        l_traj.addWidget(self.step_spin)

        self.btn_calc = QPushButton("Построить")
        self.btn_calc.clicked.connect(self._start_calculation)
        l_traj.addWidget(self.btn_calc)

        self.calc_progress = QProgressBar()
        self.calc_progress.setVisible(False)
        l_traj.addWidget(self.calc_progress)
        l.addWidget(g_traj)

        # Список траекторий
        g_list = QGroupBox("Траектории")
        l_list = QVBoxLayout(g_list)
        self.traj_list = QListWidget()
        self.traj_list.setStyleSheet("""
            QListWidget { background: #1a1a2e; color: #e0e0e0; border: 1px solid #4a4a6a; border-radius: 4px; }
            QListWidget::item { padding: 4px; border-bottom: 1px solid #2a2a4a; }
            QListWidget::item:hover { background: #2a2a4a; }
            QListWidget::item:selected { background: #3a3a5a; }
        """)
        self.traj_list.itemChanged.connect(self._on_traj_visibility_changed)
        l_list.addWidget(self.traj_list)

        btn_list = QHBoxLayout()
        self.btn_show_all = QPushButton("Все")
        self.btn_hide_all = QPushButton("Скрыть")
        self.btn_show_all.clicked.connect(self._show_all_trajectories)
        self.btn_hide_all.clicked.connect(self._hide_all_trajectories)
        btn_list.addWidget(self.btn_show_all)
        btn_list.addWidget(self.btn_hide_all)
        l_list.addLayout(btn_list)
        l.addWidget(g_list)

        # Группа: Отбор по зоне видимости
        g_vis = QGroupBox("Отбор траекторий по зоне видимости")
        l_vis = QVBoxLayout(g_vis)
        self.btn_calc_vis = QPushButton("Рассчитать пролёты (по выбору)")
        self.btn_calc_vis.clicked.connect(self._start_visibility_calc)
        l_vis.addWidget(self.btn_calc_vis)

        self.btn_all_visible = QPushButton("Все видимые траектории")
        self.btn_all_visible.clicked.connect(self._calc_all_visible_trajectories)
        l_vis.addWidget(self.btn_all_visible)

        self.vis_progress = QProgressBar()
        self.vis_progress.setVisible(False)
        l_vis.addWidget(self.vis_progress)

        btn_clear_vis = QPushButton("Очистить пролёты")
        btn_clear_vis.clicked.connect(self.view_visible.clear)
        l_vis.addWidget(btn_clear_vis)
        l.addWidget(g_vis)

        # Группа: Статистика зоны
        g_stats = QGroupBox("Статистика по ЗД")
        l_stats = QVBoxLayout(g_stats)
        btn_calc_stats = QPushButton("Рассчитать статистику")
        btn_calc_stats.clicked.connect(self._calculate_zone_stats)
        l_stats.addWidget(btn_calc_stats)

        self.stats_progress = QProgressBar()
        self.stats_progress.setVisible(False)
        l_stats.addWidget(self.stats_progress)
        l.addWidget(g_stats)

        l.addStretch()

        # Устанавливаем контейнер в область прокрутки
        scroll_area.setWidget(p)
        return scroll_area

    def _update_status(self) -> None:
        """Обновляет текст в правой панели и статусной строке."""
        s = self.station
        self.info_lbl.setText(
            f"Широта φ: {s.latitude_deg:.4f}°\n"
            f"Долгота λ: {s.longitude_deg:.4f}°\n"
            f"Высота H: {s.altitude_m:.0f} м"
        )
        if hasattr(s, "position_pgsk_m") and s.position_pgsk_m is not None:
            x, y, z = s.position_pgsk_m
            self.statusBar().showMessage(f"ПГСК: ({x:.0f}, {y:.0f}, {z:.0f}) м")
        else:
            self.statusBar().showMessage("Станция инициализирована (ожидание расчётов)")

    def _edit(self) -> None:
        dlg = EditStationDialog(self.station, self)
        if dlg.exec_() == QDialog.Accepted:
            if QMessageBox.question(self, "Подтверждение", "Обновить параметры станции?",
                                    QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
                self.station = dlg.get_station()
                self.view_globe.set_station(self.station)
                self._update_status()
                self.view_globe.view_on_station()

                # 🔑 Сброс зависимых данных при изменении станции
                self.view_globe.clear_trajectories()
                self.view_visible.clear()
                self.statusBar().showMessage("Станция обновлена, траектории и пролёты сброшены", 3000)

    def _load_tle_catalog(self) -> None:
        """Открывает диалог выбора TLE-файла и загружает каталог."""
        filepath, _ = QFileDialog.getOpenFileName(
            self, "Загрузить каталог TLE", "", "TLE Files (*.txt);;All Files (*)"
        )
        if not filepath:
            return

        try:
            catalog = load_tle_catalog(filepath)
            self.view_globe.set_satellite_catalog(catalog)  # Передаём в глобус
            self.view_catalog.load_catalog(catalog)         # Заполняем таблицу
            self.tle_status_lbl.setText(f"✅ Загружено: {len(catalog)} спутников")
            self.statusBar().showMessage(f"✅ Каталог загружен ({len(catalog)} спутников)", 3000)
        except Exception as e:
            QMessageBox.critical(self, "Ошибка загрузки TLE", f"Не удалось обработать файл:\n{e}")

    def _start_calculation(self):
        if not self.selected_tles:
            self.statusBar().showMessage("⚠️ Выберите спутники в каталоге", 3000)
            return

        self.btn_calc.setEnabled(False)
        self.calc_progress.setVisible(True)
        self.calc_progress.setValue(0)

        from core.satellite import TLECatalog
        sats = TLECatalog.from_dicts(self.selected_tles).satellites.values()

        start_dt = QDateTime(self.date_start.date(), self.time_start.time()).toPyDateTime().replace(tzinfo=timezone.utc)
        end_dt = QDateTime(self.date_end.date(), self.time_end.time()).toPyDateTime().replace(tzinfo=timezone.utc)
        step = self.step_spin.value()

        self.worker = TrajectoryWorker(sats, start_dt, end_dt, step)
        self.worker.finished.connect(self._on_calc_finished)
        self.worker.progress.connect(self.calc_progress.setValue)
        self.worker.error.connect(lambda msg: self.statusBar().showMessage(f"⚠️ {msg}", 4000))
        self.worker.start()

    def _on_calc_finished(self, trajectories: dict):
        self.btn_calc.setEnabled(True)
        self.calc_progress.setVisible(False)
        self.trajectories_data = trajectories
        self.traj_visibility = {k: True for k in trajectories}

        # Заполняем список
        self.traj_list.blockSignals(True)
        self.traj_list.clear()
        for norad, data in trajectories.items():
            item = QListWidgetItem(f"{data['name']} ({norad})")
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked)
            item.setData(Qt.UserRole, norad)
            self.traj_list.addItem(item)
        self.traj_list.blockSignals(False)

        self.view_globe.update_trajectories(trajectories, self.traj_visibility)
        self.statusBar().showMessage(f"✅ Построено {len(trajectories)} траекторий", 4000)

    def _on_traj_visibility_changed(self, item: QListWidgetItem):
        norad = item.data(Qt.UserRole)
        visible = item.checkState() == Qt.Checked
        self.traj_visibility[norad] = visible
        self.view_globe.set_trajectory_visible(norad, visible)

    def _show_all_trajectories(self):
        self.traj_list.blockSignals(True)
        for i in range(self.traj_list.count()):
            item = self.traj_list.item(i)
            item.setCheckState(Qt.Checked)
            self.traj_visibility[item.data(Qt.UserRole)] = True
        self.traj_list.blockSignals(False)
        self.view_globe.update_trajectories(self.trajectories_data, self.traj_visibility)

    def _hide_all_trajectories(self):
        self.traj_list.blockSignals(True)
        for i in range(self.traj_list.count()):
            item = self.traj_list.item(i)
            item.setCheckState(Qt.Unchecked)
            self.traj_visibility[item.data(Qt.UserRole)] = False
        self.traj_list.blockSignals(False)
        self.view_globe.update_trajectories(self.trajectories_data, self.traj_visibility)

    def _on_tle_selection_changed(self, selected_list: list):
        """Принимает список выбранных спутников из таблицы каталога."""
        self.selected_tles = selected_list
        if selected_list:
            self.statusBar().showMessage(f"🛰️ Выбрано {len(selected_list)} спутников", 2000)
        else:
            self.statusBar().showMessage("Сброс выбора спутников", 2000)

    def _start_visibility_calc(self) -> None:
        if not self.selected_tles:
            self.statusBar().showMessage("⚠️ Сначала выберите спутники в каталоге", 3000)
            return

        self.btn_calc_vis.setEnabled(False)
        self.vis_progress.setVisible(True)
        self.vis_progress.setValue(0)

        from core.satellite import TLECatalog
        sats = TLECatalog.from_dicts(self.selected_tles).satellites.values()

        start = QDateTime(self.date_start.date(), self.time_start.time()).toPyDateTime().replace(tzinfo=timezone.utc)
        end = QDateTime(self.date_end.date(), self.time_end.time()).toPyDateTime().replace(tzinfo=timezone.utc)
        step = self.step_spin.value()

        self.vis_worker = VisibilityWorker(self.station, list(sats), start, end, step)
        self.vis_worker.finished.connect(self._on_vis_finished)
        self.vis_worker.progress.connect(self.vis_progress.setValue)
        self.vis_worker.error.connect(lambda msg: self.statusBar().showMessage(f"⚠️ {msg}", 4000))
        self.vis_worker.start()

    def _on_vis_finished(self, passes: list) -> None:
        self.btn_calc_vis.setEnabled(True)
        self.vis_progress.setVisible(False)
        self.view_visible.load_passes(passes)
        self.statusBar().showMessage(f"✅ Найдено {len(passes)} пролётов в зоне видимости", 4000)
        # Автоматически переключаем на вкладку видимых
        self._switch_view(self.btn_visible)

    def _calc_all_visible_trajectories(self) -> None:
        """Расчёт и отрисовка траекторий только для спутников из ЗД (по всему каталогу)."""
        catalog_data = self.view_catalog.catalog_data
        if not catalog_data:
            self.statusBar().showMessage("⚠️ Сначала загрузите каталог TLE", 3000)
            return

        self.btn_all_visible.setEnabled(False)
        self.vis_progress.setVisible(True)
        self.vis_progress.setValue(0)

        from core.satellite import TLECatalog
        sats = TLECatalog.from_dicts(catalog_data).satellites.values()

        start = QDateTime(self.date_start.date(), self.time_start.time()).toPyDateTime().replace(tzinfo=timezone.utc)
        end = QDateTime(self.date_end.date(), self.time_end.time()).toPyDateTime().replace(tzinfo=timezone.utc)
        step = self.step_spin.value()

        self.vis_worker = VisibleTrajectoryWorker(self.station, list(sats), start, end, step)
        self.vis_worker.finished.connect(self._on_all_visible_finished)
        self.vis_worker.progress.connect(self.vis_progress.setValue)
        self.vis_worker.error.connect(lambda msg: self.statusBar().showMessage(f"⚠️ {msg}", 4000))
        self.vis_worker.start()

    def _on_all_visible_finished(self, trajectories: dict, visibility: dict, passes: list) -> None:
        self.btn_all_visible.setEnabled(True)
        self.vis_progress.setVisible(False)

        # 🔑 Ограничиваем отрисовку и список первыми 25
        MAX_DISPLAY = 25
        vis_norads = list(trajectories.keys())[:MAX_DISPLAY]
        limited_traj = {k: trajectories[k] for k in vis_norads}
        limited_vis = {k: visibility.get(k, True) for k in vis_norads}

        self.view_globe.clear_trajectories()
        self.trajectories_data = limited_traj
        self.traj_visibility = limited_vis
        self.view_globe.update_trajectories(limited_traj, limited_vis)

        # Обновляем QListWidget
        self.traj_list.blockSignals(True)
        self.traj_list.clear()
        for norad in vis_norads:
            data = limited_traj[norad]
            item = QListWidgetItem(f"{data['name']} ({norad})")
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked)
            item.setData(Qt.UserRole, norad)
            self.traj_list.addItem(item)
        self.traj_list.blockSignals(False)

        # Таблицу заполняем полностью (чтобы видеть все найденные пролёты)
        self.view_visible.load_passes(passes)

        # Статус с указанием лимита
        count_str = f"{len(vis_norads)} (из {len(trajectories)})" if len(trajectories) > MAX_DISPLAY else len(
            vis_norads)
        self.statusBar().showMessage(f"✅ Построено {count_str} видимых траекторий", 4000)

    def _calculate_zone_stats(self) -> None:
        """Запускает расчёт статистики для видимых спутников."""
        passes = getattr(self.view_visible, 'passes_data', [])
        if not passes:
            # Фоллбэк: если пролёты не считали, берём выбранные TLE
            if self.selected_tles:
                from core.satellite import TLECatalog, Satellite
                sats = [Satellite(p['name'], p['line1'], p['line2']) for p in self.selected_tles]
            else:
                self.statusBar().showMessage("⚠️ Загрузите каталог или рассчитайте пролёты", 3000)
                return
        else:
            sats = [p["sat"] for p in passes]

        if not sats:
            self.statusBar().showMessage("⚠️ Нет спутников для расчёта", 3000)
            return

        self.stats_progress.setVisible(True)
        self.stats_progress.setValue(0)

        start = QDateTime(self.date_start.date(), self.time_start.time()).toPyDateTime().replace(tzinfo=timezone.utc)
        end = QDateTime(self.date_end.date(), self.time_end.time()).toPyDateTime().replace(tzinfo=timezone.utc)
        step = self.step_spin.value()

        try:
            from core.zone_stats import ZoneStatsCalculator
            calc = ZoneStatsCalculator(self.station)
            stats = calc.calculate_all(sats, start, end, step, time_bin_minutes=1.0)

            print(f"Статистика рассчитана. Ключи: {list(stats.keys())}")

            self.view_charts.set_stats(stats)
            self.view_stats.set_stats(stats)
            self._switch_view(self.btn_charts)
            self.statusBar().showMessage(f"✅ Готово: {len(sats)} спутников", 3000)
        except Exception as e:
            print(f"❌ Ошибка расчёта: {e}")
            import traceback;
            traceback.print_exc()
            self.statusBar().showMessage("❌ Ошибка расчёта (см. консоль)", 3000)
        finally:
            self.stats_progress.setVisible(False)