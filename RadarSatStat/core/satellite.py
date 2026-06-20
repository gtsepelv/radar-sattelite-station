"""
================================================================================
РАСЧЁТ ТРАЕКТОРИЙ СПУТНИКОВ (SGP4/WGS84)
================================================================================
Описание:
    Классы Satellite и TLECatalog для пропагации орбит и конвертации координат
    из TEME в ECEF (ПГСК) с учётом полярного движения.
================================================================================
"""
import math
from typing import Optional, List, Dict, Tuple
from datetime import datetime, timedelta, timezone
import numpy as np
from sgp4.api import Satrec, WGS84, jday
from sgp4.propagation import gstime


# =============================================================================
# КОНВЕРТАЦИЯ КООРДИНАТ
# =============================================================================

def _polarm_matrix(jd_ut1: float) -> np.ndarray:
    # Модифицированная юлианская дата — стандартная запись для полярного движения
    mjd = jd_ut1 - 2400000.5

    # Угловые аргументы периодических членов модели полярного движения:
    # a — годовая составляющая (период ~365.25 суток)
    a = 2 * math.pi * (mjd - 57226.0) / 365.25
    # c — чандлеровская составляющая (период ~435 суток)
    c = 2 * math.pi * (mjd - 57226.0) / 435.0

    # Координаты полюса xp, yp по модели IERS (в радианах):
    # базовый смещение + годовая + чандлеровская гармоники.
    # Коэффициент 4.84813681e-6 переводит угловые миллисекунды дуги в радианы.
    xp = (0.1033 + 0.0494 * math.cos(a) + 0.0482 * math.sin(a) + 0.0297 * math.cos(c) + 0.0307 * math.sin(c)) * 4.84813681e-6
    yp = (0.3498 + 0.0441 * math.cos(a) - 0.0393 * math.sin(a) + 0.0307 * math.cos(c) - 0.0297 * math.sin(c)) * 4.84813681e-6

    # Тригонометрические функции углов полярного движения
    cx, sx = math.cos(xp), math.sin(xp)  # по оси X
    cy, sy = math.cos(yp), math.sin(yp)  # по оси Y

    # Матрица полярного движения W: поворот из PEF (псевдо-земного фрейма) в ITRF/ECEF.
    # Приближение малых углов — перемножение двух поворотов вокруг осей X и Y.
    return np.array([[cx, 0.0, -sx], [sx * sy, cy, cx * sy], [sx * cy, -sy, cx * cy]])


def teme_to_ecef(rteme: np.ndarray, jd_ut1: float) -> np.ndarray:
    # Гринвичское среднее звёздное время (GMST) — угол поворота Земли относительно звёзд
    gmst = gstime(jd_ut1)

    # Тригонометрические функции GMST для матрицы суточного вращения
    cg, sg = math.cos(gmst), math.sin(gmst)

    # Поворот из TEME в PEF (псевдо-земной фрейм): вращение вокруг оси Z на угол GMST
    r_pef = np.array([cg * rteme[0] + sg * rteme[1], -sg * rteme[0] + cg * rteme[1], rteme[2]])

    # Матрица поправки на полярное движение (смещение мгновенного полюса от условного)
    pm = _polarm_matrix(jd_ut1)

    # Применяем поправку полярного движения: PEF -> ECEF (ПГСК)
    return pm @ r_pef


# =============================================================================
# КЛАСС SATELLITE
# =============================================================================

class Satellite:
    def __init__(self, name: str, line1: str, line2: str) -> None:
        # Название спутника (без ведущих/завершающих пробелов)
        self.name = name.strip()
        # Строки TLE в стандартном формате NORAD
        self.line1 = line1.strip()
        self.line2 = line2.strip()
        # NORAD ID спутника — уникальный каталожный номер, позиции 3–7 первой строки TLE
        self.norad_id = self.line1[2:7].strip()
        # Инициализация SGP4-модели на основе TLE с константами WGS84
        self.satrec = Satrec.twoline2rv(line1, line2, WGS84)
        # Эпоха TLE — момент, к которому привязаны элементы орбиты
        self.epoch = self._parse_epoch(line1)

    @staticmethod
    def _parse_epoch(line1: str) -> datetime:
        # Двузначный год из TLE: >= 57 → 19xx (спутники с 1957 г.), иначе → 20xx
        year = int(line1[18:20]) + (1900 if int(line1[18:20]) >= 57 else 2000)
        # Дробный номер дня от начала года (день + дробная часть суток)
        doy = float(line1[20:32])
        # Собираем дату: начало года + смещение в днях (doy-1, т.к. первый день — 1, а не 0)
        return datetime(year, 1, 1, tzinfo=timezone.utc) + timedelta(days=doy - 1)

    def get_position_at(self, time: datetime) -> np.ndarray:
        # Если часовой пояс не задан — считаем UTC
        if time.tzinfo is None:
            time = time.replace(tzinfo=timezone.utc)

        # Разбиваем момент времени на целую (jd) и дробную (fr) части юлианской даты
        # для передачи в SGP4 (повышает численную точность)
        jd, fr = jday(time.year, time.month, time.day, time.hour, time.minute, time.second)

        # Пропагация SGP4: возвращает код ошибки, радиус-вектор r (км) и скорость v (км/с) в TEME
        error, r, v = self.satrec.sgp4(jd, fr)
        if error != 0:
            raise RuntimeError(f"SGP4 error {error} for {self.name}")

        # Конвертируем TEME -> ECEF (ПГСК) и переводим из километров в метры
        return teme_to_ecef(np.array(r), jd + fr) * 1000.0  # км → м

    def generate_trajectory_by_step(
        self,
        start_time: datetime,
        end_time: datetime,
        step_seconds: float = 10.0
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        # Нормализация временных меток к UTC
        if start_time.tzinfo is None: start_time = start_time.replace(tzinfo=timezone.utc)
        if end_time.tzinfo is None: end_time = end_time.replace(tzinfo=timezone.utc)
        if end_time <= start_time:
            raise ValueError("end_time должен быть > start_time")
        if step_seconds <= 0:
            raise ValueError("step_seconds > 0")

        # Полная длительность интервала в секундах
        duration = (end_time - start_time).total_seconds()
        # Количество точек включает обе граничные (начало и конец)
        num_points = int(duration / step_seconds) + 1
        # Формируем список моментов времени с равномерным шагом
        times = [start_time + timedelta(seconds=i * step_seconds) for i in range(num_points)]

        # Вычисляем положение спутника в ПГСК для каждого момента времени
        positions = []
        for t in times:
            positions.append(self.get_position_at(t))

        # Собираем список позиций в массив формата (N, 3) и разделяем по осям
        arr = np.array(positions)
        return arr[:, 0], arr[:, 1], arr[:, 2]  # X_G, Y_G, Z_G в метрах


# =============================================================================
# КЛАСС TLECATALOG
# =============================================================================

class TLECatalog:
    def __init__(self) -> None:
        # Словарь спутников: ключ — NORAD ID (строка), значение — объект Satellite
        self.satellites: Dict[str, Satellite] = {}

    @classmethod
    def from_dicts(cls, data: List[Dict[str, str]]) -> "TLECatalog":
        catalog = cls()  # создаём пустой каталог
        for item in data:
            name = item.get("name", "Unknown")
            l1, l2 = item.get("line1", ""), item.get("line2", "")
            # Базовая валидация TLE: первая строка начинается с "1", вторая — с "2"
            if l1.startswith("1") and l2.startswith("2"):
                try:
                    sat = Satellite(name, l1, l2)
                    # Добавляем спутник в каталог, используя NORAD ID как ключ
                    catalog.satellites[sat.norad_id] = sat
                except Exception as e:
                    # Некорректные TLE пропускаем с предупреждением, не прерывая загрузку
                    print(f"⚠️ Пропуск {name}: {e}")
        return catalog