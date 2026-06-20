"""
================================================================================
РАСЧЁТ ВИДИМОСТИ СПУТНИКОВ
================================================================================
Описание:
    Асинхронная проверка прохождения траекторий через зону действия станции.
    Использует векторизованные вычисления NumPy и CoordinateTransformer.
================================================================================
"""
from datetime import timedelta
from typing import List, Dict
import numpy as np
from PyQt5.QtCore import QThread, pyqtSignal


class VisibilityWorker(QThread):
    # Сигнал по завершении: передаёт список пролётов через ЗД
    finished = pyqtSignal(list)  # Список dict: {"sat": Satellite, "entry": dt, "exit": dt, "duration": float}
    # Сигнал прогресса: процент выполнения и имя текущего спутника
    progress = pyqtSignal(int, str)
    # Сигнал ошибки: текстовое описание проблемы
    error = pyqtSignal(str)

    def __init__(self, station, satellites: list, start_time, end_time, step: float = 1.0):
        super().__init__()
        self.station = station          # объект Station с параметрами РЛС и ЗД
        self.satellites = satellites    # список спутников для проверки
        self.start_time = start_time    # начало временного интервала расчёта
        self.end_time = end_time        # конец временного интервала расчёта
        self.step = step                # шаг по времени (секунды)

    def run(self) -> None:
        # Защита от вызова без инициализированного CoordinateTransformer
        if not hasattr(self.station, "ct"):
            self.error.emit("Станция не инициализирована (отсутствует CoordinateTransformer)")
            return

        visible_passes = []    # результирующий список пролётов через ЗД
        total = len(self.satellites)
        ct = self.station.ct   # преобразователь координат станции (ПГСК <-> СССК)

        # Границы зоны дискриминации в радианах и метрах
        r_min, r_max = self.station.range_min_m, self.station.range_max_m
        az_min = np.radians(self.station.azimuth_min_deg)
        az_max = np.radians(self.station.azimuth_max_deg)
        el_min = np.radians(self.station.elevation_min_deg)
        el_max = np.radians(self.station.elevation_max_deg)

        for i, sat in enumerate(self.satellites):
            try:
                # 1. Генерация траектории (м)
                # Возвращает три 1D-массива координат X, Y, Z в ПГСК для каждого шага по времени
                x, y, z = sat.generate_trajectory_by_step(self.start_time, self.end_time, self.step)

                # 2. Векторизованный перевод в СССК
                # R — дальности, alpha — азимуты, beta — углы места для всех точек траектории
                R, alpha, beta = ct.pgsk_to_sssk_bulk(x, y, z)

                # 3. Проверка попадания в ЗД
                # Побитовое И: точка считается видимой, если одновременно выполнены все 5 условий
                in_zone = (
                        (R >= r_min) & (R <= r_max) &
                        (alpha >= az_min) & (alpha <= az_max) &
                        (beta >= el_min) & (beta <= el_max)
                )

                if np.any(in_zone):
                    # Находим первый и последний момент входа/выхода
                    idx_true = np.where(in_zone)[0]           # индексы всех точек внутри ЗД
                    entry_idx, exit_idx = idx_true[0], idx_true[-1]
                    # Восстанавливаем реальное время по индексу и шагу
                    entry_time = self.start_time + timedelta(seconds=entry_idx * self.step)
                    exit_time = self.start_time + timedelta(seconds=exit_idx * self.step)
                    duration_min = (exit_time - entry_time).total_seconds() / 60.0

                    visible_passes.append({
                        "sat": sat,
                        "entry": entry_time,
                        "exit": exit_time,
                        "duration": duration_min
                    })

                # Обновляем прогресс-бар: процент обработанных спутников и текущее имя
                self.progress.emit(int((i + 1) / total * 100), sat.name)

            except Exception as e:
                self.error.emit(f"{sat.name}: {str(e)}")

        # Передаём итоговый список пролётов в основной поток через сигнал
        self.finished.emit(visible_passes)

class VisibleTrajectoryWorker(QThread):
    """Расчёт траекторий только для спутников, попадающих в ЗД."""
    # Сигнал по завершении: словарь траекторий, словарь видимости, список лучших пролётов
    finished = pyqtSignal(dict, dict, list)  # (trajectories, visibility, passes)
    progress = pyqtSignal(int, str)
    error = pyqtSignal(str)

    def __init__(self, station, satellites: list, start_time, end_time, step: float = 1.0):
        super().__init__()
        self.station = station
        self.satellites = satellites
        self.start_time = start_time
        self.end_time = end_time
        self.step = step

    def run(self) -> None:
        if not hasattr(self.station, "ct"):
            self.error.emit("Станция не инициализирована (нет CoordinateTransformer)")
            return

        trajectories = {}   # norad_id -> {x, y, z, name} — траектории видимых спутников в ПГСК
        visibility = {}     # norad_id -> True — флаги видимости для быстрой проверки
        passes = []         # список лучших (наиболее длинных) пролётов по каждому спутнику
        ct = self.station.ct

        # Границы зоны дискриминации в радианах и метрах
        r_min, r_max = self.station.range_min_m, self.station.range_max_m
        az_min = np.radians(self.station.azimuth_min_deg)
        az_max = np.radians(self.station.azimuth_max_deg)
        el_min = np.radians(self.station.elevation_min_deg)
        el_max = np.radians(self.station.elevation_max_deg)

        total = len(self.satellites)
        for i, sat in enumerate(self.satellites):
            try:
                # Генерируем траекторию и переводим в СССК (аналогично VisibilityWorker)
                x, y, z = sat.generate_trajectory_by_step(self.start_time, self.end_time, self.step)
                R, alpha, beta = ct.pgsk_to_sssk_bulk(x, y, z)

                # Маска видимости: True для каждой точки траектории внутри ЗД
                in_zone = (
                    (R >= r_min) & (R <= r_max) &
                    (alpha >= az_min) & (alpha <= az_max) &
                    (beta >= el_min) & (beta <= el_max)
                )

                if np.any(in_zone):
                    norad = sat.norad_id
                    # Сохраняем полную траекторию в ПГСК для последующей визуализации
                    trajectories[norad] = {"x": x, "y": y, "z": z, "name": sat.name}
                    visibility[norad] = True

                    # 🔑 Находим непрерывные сегменты попадания в ЗД
                    in_zone_idx = np.where(in_zone)[0]  # индексы всех точек внутри ЗД
                    # breaks — позиции разрывов: где разница между соседними индексами > 1
                    # (т.е. спутник вышел из ЗД и снова вошёл)
                    breaks = np.where(np.diff(in_zone_idx) != 1)[0] + 1
                    # Разбиваем массив индексов на непрерывные подмассивы по каждому пролёту
                    segments = np.split(in_zone_idx, breaks)

                    best_pass = None  # лучший пролёт для данного спутника
                    max_dur = 0       # длительность лучшего пролёта (секунды)

                    for seg in segments:
                        # Восстанавливаем время входа и выхода из ЗД для текущего сегмента
                        t_entry = self.start_time + timedelta(seconds=int(seg[0]) * self.step)
                        t_exit  = self.start_time + timedelta(seconds=int(seg[-1]) * self.step)
                        # Минимальная длительность — один шаг (чтобы избежать нулевого деления)
                        dur_sec = max((t_exit - t_entry).total_seconds(), self.step)

                        # Расстояние по сегменту
                        xs, ys, zs = x[seg[0]:seg[-1]+1], y[seg[0]:seg[-1]+1], z[seg[0]:seg[-1]+1]
                        if len(xs) > 1:
                            # Суммируем длины шагов между последовательными точками траектории
                            dist_m = np.sqrt(np.sum(np.diff(xs)**2 + np.diff(ys)**2 + np.diff(zs)**2))
                        else:
                            # Если попал только в 1 точку → длительность = шаг, скорость ≈ орбитальная
                            dur_sec = self.step
                            dist_m = 7600.0 * self.step  # ~7.6 км/с для НОО

                        # Средняя скорость спутника в км/с вдоль траектории в ЗД
                        speed_kms = dist_m / dur_sec / 1000.0

                        # Выбираем наиболее длинный пролёт как "лучший" для данного спутника
                        if dur_sec > max_dur:
                            max_dur = dur_sec
                            best_pass = {
                                "sat": sat,
                                "entry": t_entry,
                                "exit": t_exit,
                                "duration": dur_sec / 60.0,  # переводим в минуты
                                "avg_speed": speed_kms
                            }

                    if best_pass:
                        passes.append(best_pass)

                self.progress.emit(int((i + 1) / total * 100), sat.name)
            except Exception as e:
                self.error.emit(f"{getattr(sat, 'name', '?')}: {str(e)}")
                continue  # ошибка одного спутника не прерывает обработку остальных

        # Передаём все результаты в основной поток одним сигналом
        self.finished.emit(trajectories, visibility, passes)