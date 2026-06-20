"""
================================================================================
СТАТИСТИКА ЗОНЫ ДЕЙСТВИЯ
================================================================================
Описание:
    Векторизованный расчёт метрик для спутников, попавших в зону видимости.
    Все вычисления выполняются через NumPy без явных циклов.
================================================================================
"""
import numpy as np
from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Optional


class ZoneStatsCalculator:
    """Расчёт статистики по спутникам в зоне действия станции."""

    def __init__(self, station):
        self.station = station
        # Берём преобразователь координат из станции; None если станция не инициализирована
        self.ct = station.ct if hasattr(station, 'ct') else None

    def calculate_all(
        self,
        satellites: list,
        start_time: datetime,
        end_time: datetime,
        step: float = 1.0,
        time_bin_minutes: float = 1.0
    ) -> Dict[str, np.ndarray]:
        """
        Рассчитывает все метрики для спутников в зоне действия.

        Returns:
            Словарь с массивами:
            - 'time_bins': середины временных окон (datetime)
            - 'sat_count': количество спутников в зоне в каждый момент
            - 'ranges': дальности всех точек в зоне (м)
            - 'elevations': углы места всех точек в зоне (градусы)
            - 'azimuths': азимуты всех точек в зоне (градусы)
            - 'dwell_times': длительности пролётов (мин)
            - 'max_elevations': максимальные углы места для каждого пролёта
        """
        # Если CoordinateTransformer недоступен — расчёт невозможен
        if not self.ct:
            return {}

        # Границы зоны в радианах/метрах
        r_min, r_max = self.station.range_min_m, self.station.range_max_m
        az_min = np.radians(self.station.azimuth_min_deg)
        az_max = np.radians(self.station.azimuth_max_deg)
        el_min = np.radians(self.station.elevation_min_deg)
        el_max = np.radians(self.station.elevation_max_deg)

        # Накопители данных по всем спутникам
        all_ranges, all_az, all_el = [], [], []   # сырые точки внутри ЗД для гистограмм
        pass_durations, pass_max_el = [], []       # метрики по каждому непрерывному пролёту
        time_series = []                           # индексы временных бинов для подсчёта числа спутников

        # Полная длительность интервала и сетка временных бинов (в секундах от start_time)
        total_seconds = int((end_time - start_time).total_seconds())
        time_bins = np.arange(0, total_seconds, time_bin_minutes * 60)  # шаг — ширина бина в секундах

        for sat in satellites:
            try:
                # Генерируем траекторию в ПГСК и переводим в СССК (дальность, азимут, угол места)
                x, y, z = sat.generate_trajectory_by_step(start_time, end_time, step)
                R, alpha, beta = self.ct.pgsk_to_sssk_bulk(x, y, z)

                # Маска: True для точек траектории, попадающих в зону дискриминации
                in_zone = (
                    (R >= r_min) & (R <= r_max) &
                    (alpha >= az_min) & (alpha <= az_max) &
                    (beta >= el_min) & (beta <= el_max)
                )

                # Если спутник ни разу не попал в ЗД — пропускаем
                if not np.any(in_zone):
                    continue

                # Данные для гистограмм: собираем координаты СССК только для точек внутри ЗД
                all_ranges.extend(R[in_zone])                    # дальности (м)
                all_az.extend(np.degrees(alpha[in_zone]))        # азимуты (градусы)
                all_el.extend(np.degrees(beta[in_zone]))         # углы места (градусы)

                # Временной ряд: считаем, в какие бины попадает спутник
                idx_in_zone = np.where(in_zone)[0]  # индексы шагов внутри ЗД
                for idx in idx_in_zone:
                    # Переводим индекс шага в номер временного бина
                    bin_idx = int((idx * step) // (time_bin_minutes * 60))
                    if bin_idx < len(time_bins):
                        time_series.append(bin_idx)  # запоминаем, в каком бине был спутник

                # Метрики пролётов (непрерывные сегменты)
                # breaks — позиции разрывов: индексы, где между соседними точками пропуск > 1 шага
                breaks = np.where(np.diff(idx_in_zone) != 1)[0] + 1
                # segments — список подмассивов индексов для каждого непрерывного пролёта
                segments = np.split(idx_in_zone, breaks)
                for seg in segments:
                    # Длительность сегмента в минутах: (кол-во шагов) × шаг / 60
                    dur = (seg[-1] - seg[0] + 1) * step / 60.0
                    # Максимальный угол места за пролёт
                    max_el = np.max(np.degrees(beta[seg]))
                    pass_durations.append(dur)
                    pass_max_el.append(max_el)

            except Exception:
                continue  # ошибка одного спутника не прерывает обработку остальных

        # Формируем временной ряд: подсчёт числа спутников в каждом бине
        sat_count = np.zeros(len(time_bins))  # изначально 0 в каждом бине
        for bin_idx in time_series:
            if bin_idx < len(sat_count):
                sat_count[bin_idx] += 1  # инкрементируем бин при каждом попадании спутника

        return {
            # Метки времени для каждого бина — начало бина от start_time
            'time_bins': np.array([start_time + timedelta(seconds=int(t)) for t in time_bins]),
            'sat_count': sat_count,                          # число спутников в ЗД по бинам
            'ranges': np.array(all_ranges) / 1000.0,        # дальности в км (исходные в м)
            'elevations': np.array(all_el),                  # углы места (градусы)
            'azimuths': np.array(all_az),                    # азимуты (градусы)
            'dwell_times': np.array(pass_durations),         # длительности пролётов (мин)
            'max_elevations': np.array(pass_max_el),         # максимальные углы места (градусы)
        }