"""
================================================================================
МОДУЛЬ МОДЕЛИ СТАНЦИИ
================================================================================

Описание:
    Класс Station представляет РЛС с географическими
    координатами и высотой над поверхностью Земли.

================================================================================
"""

from typing import Tuple, Dict, List, Any, Optional
from dataclasses import dataclass, field

import numpy as np

from core.coordinate_transforms import CoordinateTransformer

@dataclass
class Station:
    """
    Класс описания наземной станции слежения.

    Атрибуты:
        name (str): Название станции.
        longitude_deg (float): Долгота (градусы, восточная положительная).
        latitude_deg (float): Широта (градусы, северная положительная).
        altitude_m (float): Высота над эллипсоидом (метры).
        azimuth_deg (float): Поворот антенны относительно направления на север (градусы).
        tilt_angle_deg (float): Угол наклона полотна антенны (градусы).
        azimuth_min_deg (float): Минимальный азимут ЗД (градусы).
        azimuth_max_deg (float): Максимальный азимут ЗД (градусы).
        elevation_min_deg (float): Минимальный угол места ЗД (градусы).
        elevation_max_deg (float): Максимальный угол места ЗД (градусы).
        range_min_m (float): Минимальная дальность ЗД (метры).
        range_max_m (float): Максимальная дальность ЗД (метры).
    """

    # Обязательные параметры
    name: str
    longitude_deg: float
    latitude_deg: float
    altitude_m: float

    # Вычисляемые поля — заполняются в __post_init__, не передаются при создании объекта
    ct: CoordinateTransformer = field(init=False, repr=False)      # преобразователь координат
    position_pgsk_m: Tuple = field(init=False, repr=False)         # положение станции в ПГСК (метры)

    # Ориентация антенны
    azimuth_deg: float = 0.0     # азимут оси Z_M МПСК от севера по часовой стрелке
    tilt_angle_deg: float = 20   # угол наклона полотна антенны к горизонту

    # Ограничения по азимуту
    azimuth_min_deg: float = -60.0   # левая граница зоны дискриминации (ЗД)
    azimuth_max_deg: float = 60.0    # правая граница зоны дискриминации (ЗД)

    # Ограничения по углу места (градусы, 0° = горизонт, 90° = зенит)
    elevation_min_deg: float = 0.0   # нижняя граница ЗД
    elevation_max_deg: float = 70.0  # верхняя граница ЗД

    # Ограничения по дальности (м)
    range_min_m: float = 100_000.0    # минимальная дальность обнаружения
    range_max_m: float = 6_000_000.0  # максимальная дальность обнаружения

    def __post_init__(self) -> None:
        """Инициализация вычисляемых полей после создания объекта."""
        # Преобразование координат
        self.ct = CoordinateTransformer(
            latitude_deg=self.latitude_deg,
            longitude_deg=self.longitude_deg,
            altitude_m=self.altitude_m,
            azimuth_deg=self.azimuth_deg + 90,  # +90° — смещение азимута МПСК относительно введённого азимута РЛС
            tilt_angle_deg=self.tilt_angle_deg
        )
        # Вычисляем и кэшируем положение станции в ПГСК для последующих расчётов
        self.position_pgsk_m = self.ct.geodetic_to_pgsk(self.latitude_deg, self.longitude_deg, self.altitude_m)


    def generate_zone_surfaces(
            self,
            azimuth_steps: int = 20,
            elevation_steps: int = 20,
            distance_steps: int = 10,
    ) -> Dict[str, Dict[str, np.ndarray]]:
        """
        Генерирует 3D поверхности зоны видимости в виде 2D сеток (X, Y, Z).

        Метод полностью векторизован: использует возможности NumPy для
        одновременного вычисления координат всех точек поверхности, что
        исключает явные циклы Python и обеспечивает значительный прирост
        производительности.

        Args:
            azimuth_steps: Количество дискретных шагов по азимуту.
            elevation_steps: Количество дискретных шагов по углу места.
            distance_steps: Количество дискретных шагов по дальности.

        Returns:
            Словарь с поверхностями: 'outer', 'inner' (если r_min > 0),
            'az_min', 'az_max', 'el_min', 'el_max'.
            Каждая поверхность содержит:
                - 'X': 2D массив координат X (метры)
                - 'Y': 2D массив координат Y (метры)
                - 'Z': 2D массив координат Z (метры)
        """
        # =========================================================================
        # ИНИЦИАЛИЗАЦИЯ ПАРАМЕТРОВ
        # =========================================================================
        # Перевод угловых границ зоны дискриминации в радианы
        az_min_rad = np.radians(self.azimuth_min_deg)
        az_max_rad = np.radians(self.azimuth_max_deg)
        el_min_rad = np.radians(self.elevation_min_deg)
        el_max_rad = np.radians(self.elevation_max_deg)
        r_min_m = self.range_min_m
        r_max_m = self.range_max_m

        # Одномерные узлы сетки — равномерные отсчёты по каждому параметру
        el_vals = np.linspace(el_min_rad, el_max_rad, elevation_steps + 1)  # углы места
        az_vals = np.linspace(az_min_rad, az_max_rad, azimuth_steps + 1)    # азимуты
        r_vals = np.linspace(r_min_m, r_max_m, distance_steps + 1)          # дальности

        surfaces: Dict[str, Dict[str, np.ndarray]] = {}

        def _build_surface(
                R: np.ndarray | float,
                az: np.ndarray | float,
                el: np.ndarray | float,
        ) -> Dict[str, np.ndarray]:
            """Векторизованное преобразование сетки параметров в декартовы координаты ПГСК."""
            # sssk_to_pgsk_bulk принимает 2D-массивы и возвращает X, Y, Z той же формы
            X, Y, Z = self.ct.sssk_to_pgsk_bulk(R, az, el)
            return {"X": X, "Y": Y, "Z": Z}

        # =========================================================================
        # 1. ВНЕШНЯЯ И ВНУТРЕННЯЯ ПОВЕРХНОСТИ (по дальности)
        # =========================================================================
        # Сетка: угол места (строки) × азимут (столбцы) — при фиксированной дальности
        AZ_2D, EL_2D = np.meshgrid(az_vals, el_vals, indexing='xy')

        # Внешняя сфера ЗД — поверхность на максимальной дальности
        surfaces["outer"] = _build_surface(r_max_m, AZ_2D, EL_2D)

        if r_min_m > 0:
            # Внутренняя сфера ЗД — поверхность на минимальной дальности (мёртвая зона)
            surfaces["inner"] = _build_surface(r_min_m, AZ_2D, EL_2D)

        # =========================================================================
        # 2. ГРАНИЦЫ ПО АЗИМУТУ (az_min, az_max)
        # =========================================================================
        # Сетка: угол места (строки) × дальность (столбцы) — при фиксированном азимуте
        R_AZ, EL_AZ = np.meshgrid(r_vals, el_vals, indexing='xy')

        # Левая и правая боковые грани ЗД
        surfaces["az_min"] = _build_surface(R_AZ, az_min_rad, EL_AZ)
        surfaces["az_max"] = _build_surface(R_AZ, az_max_rad, EL_AZ)

        # =========================================================================
        # 3. ГРАНИЦЫ ПО УГЛУ МЕСТА (el_min, el_max)
        # =========================================================================
        # Сетка: азимут (строки) × дальность (столбцы) — при фиксированном угле места
        R_EL, AZ_EL = np.meshgrid(r_vals, az_vals, indexing='xy')

        # Нижняя и верхняя грани ЗД
        surfaces["el_min"] = _build_surface(R_EL, AZ_EL, el_min_rad)
        surfaces["el_max"] = _build_surface(R_EL, AZ_EL, el_max_rad)

        return surfaces

    @staticmethod
    def save_visible_satellites_catalog(
            satellites: List[Any],  # список объектов Satellite
            filename: str,
            catalog: Optional[object] = None
    ) -> int:
        """
        Сохраняет каталог спутников в TXT файл в формате TLE.

        Args:
            satellites: Список объектов Satellite (должны иметь поля name, line1, line2).
            filename: Путь к выходному файлу.
            catalog: Опциональный объект каталога для получения TLE строк,
                     если они отсутствуют в объектах спутников.

        Returns:
            Количество успешно записанных спутников.
        """
        if not satellites:
            print("⚠ Список спутников пуст. Файл не создан.")
            return 0

        # Дедупликация по имени спутника — оставляем последнее вхождение для каждого имени
        unique_sats = {}
        for sat in satellites:
            name = getattr(sat, 'name', None)
            if name:
                unique_sats[name] = sat  # повторные записи перезаписывают предыдущие

        written_count = 0  # счётчик успешно записанных спутников
        with open(filename, 'w', encoding='utf-8') as f:
            for name, sat in unique_sats.items():
                # 1. Пытаемся взять TLE строки напрямую из объекта спутника
                line1_raw = str(getattr(sat, 'line1', '')).strip()
                line2_raw = str(getattr(sat, 'line2', '')).strip()

                if line1_raw and line2_raw:
                    # Убираем префиксы "1 " и "2 ", если они уже присутствуют,
                    # чтобы не дублировать их при записи в формат "0 / 1 / 2"
                    if line1_raw.startswith('1 '):
                        line1_raw = line1_raw[2:]
                    if line2_raw.startswith('2 '):
                        line2_raw = line2_raw[2:]
                    # Записываем в стандартный 3-строчный TLE-формат (строка 0 — название)
                    f.write(f"0 {name}\n1 {line1_raw}\n2 {line2_raw}\n")
                    written_count += 1
                    continue  # TLE найдены, переходим к следующему спутнику

                # 2. Если в объекте нет строк, пробуем запросить у каталога
                if catalog is not None:
                    tle_str = None
                    if hasattr(catalog, 'get_tle'):
                        tle_str = catalog.get_tle(name)   # интерфейс TLECatalog
                    elif hasattr(catalog, 'get'):
                        tle_str = catalog.get(name)        # словарный интерфейс

                    if tle_str:
                        lines = [ln.strip() for ln in str(tle_str).splitlines() if ln.strip()]
                        if len(lines) >= 3:
                            # Полный TLE: название + две строки данных
                            f.write(f"0 {lines[0]}\n1 {lines[1]}\n2 {lines[2]}\n")
                        elif len(lines) == 2:
                            # Только две строки данных — подставляем имя из словаря
                            f.write(f"0 {name}\n1 {lines[0]}\n2 {lines[1]}\n")
                        written_count += 1
                        continue  # TLE получены из каталога, переходим к следующему

                # 3. Если данные недоступны ни в объекте, ни в каталоге — пропускаем
                print(f"⚠ Пропущен спутник '{name}': отсутствуют строки TLE (line1/line2).")

        print(f"✓ Каталог сохранён в '{filename}'. Записано уникальных спутников: {written_count}")
        return written_count