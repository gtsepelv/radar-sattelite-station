"""
================================================================================
МОДУЛЬ OPENGL ВИДЖЕТА (QOpenGLWidget)
================================================================================
Описание:
    Низкоуровневый OpenGL-рендер с эллипсоидом вращения, корректной осью Z (ПГСК),
    фокусировкой камеры на объектах, точной цветопередачей текстур
    и отрисовкой 3D-зоны действия РЛС через CoordinateTransformer.
================================================================================
"""
import numpy as np
import pathlib
from PIL import Image
from typing import Optional, List, Tuple, Dict

from PyQt5.QtWidgets import QOpenGLWidget
from PyQt5.QtCore import Qt

from OpenGL.GL import *
from OpenGL.GLU import *

from core.station import Station
from core.constants import EARTH_RADIUS_EQ, EARTH_RADIUS_POL


class TextureManager:
    """Управление OpenGL-текстурами"""
    def __init__(self):
        self.texture_id = None

    def load(self, filepath: str) -> bool:
        try:
            if not pathlib.Path(filepath).exists():
                print(f"⚠️ Текстура не найдена: {filepath}")
                return False

            img = Image.open(filepath).convert('RGB')
            img_data = np.array(img, dtype=np.uint8)[::-1, :, :]

            self.texture_id = glGenTextures(1)
            glBindTexture(GL_TEXTURE_2D, self.texture_id)
            glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB, img_data.shape[1], img_data.shape[0],
                         0, GL_RGB, GL_UNSIGNED_BYTE, img_data)

            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT)
            print("✅ Текстура Земли загружена в GPU.")
            return True
        except Exception as e:
            print(f"❌ Ошибка загрузки текстуры: {e}")
            return False

    def bind(self):
        if self.texture_id is not None:
            glBindTexture(GL_TEXTURE_2D, self.texture_id)
            glEnable(GL_TEXTURE_2D)

    def unbind(self):
        glDisable(GL_TEXTURE_2D)


class EarthGLWidget(QOpenGLWidget):
    """OpenGL виджет для визуализации Земли и зоны действия РЛС"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.station: Optional[Station] = None

        # 🎥 Камера
        self.rotation_x = 30.0
        self.rotation_y = 0.0
        self.rotation_z = 0.0
        self.zoom = -4.5
        self.pivot = np.array([0.0, 0.0, 0.0])

        # 🌍 Данные и настройки отображения
        self.markers: List[dict] = []
        self.texture_manager = TextureManager()
        self.show_zone = True

        # 🖱️ Мышь
        self._last_mouse_pos = None

    def initializeGL(self):
        glEnable(GL_DEPTH_TEST)
        glDepthFunc(GL_LEQUAL)
        glShadeModel(GL_SMOOTH)

        glEnable(GL_LIGHTING)
        glEnable(GL_LIGHT0)
        glLightfv(GL_LIGHT0, GL_POSITION, [5.0, 5.0, 5.0, 1.0])
        glLightfv(GL_LIGHT0, GL_AMBIENT, [0.3, 0.3, 0.3, 1.0])
        glLightfv(GL_LIGHT0, GL_DIFFUSE, [0.9, 0.9, 0.9, 1.0])

        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

        tex_path = pathlib.Path(__file__).parent.parent / "resources" / "earth.png"
        self.texture_manager.load(str(tex_path))

    def resizeGL(self, w: int, h: int):
        if h == 0: h = 1
        glViewport(0, 0, w, h)
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        gluPerspective(45.0, w / h, 0.1, 100.0)
        glMatrixMode(GL_MODELVIEW)

    def paintGL(self):
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        glClearColor(0.02, 0.02, 0.05, 1.0)

        glLoadIdentity()
        glTranslatef(0.0, 0.0, self.zoom)
        glRotatef(self.rotation_x, 1.0, 0.0, 0.0)
        glRotatef(self.rotation_y, 0.0, 1.0, 0.0)
        glRotatef(self.rotation_z, 0.0, 0.0, 1.0)
        glTranslatef(-self.pivot[0], -self.pivot[1], -self.pivot[2])

        # Земля (без освещения для точной цветопередачи)
        glDisable(GL_LIGHTING)
        glColor3f(1.0, 1.0, 1.0)
        if self.texture_manager.texture_id:
            self.texture_manager.bind()

        glPushMatrix()
        glRotatef(-90.0, 1.0, 0.0, 0.0)
        glRotatef(90.0, 0.0, 0.0, 1.0)
        self._draw_earth()  # 🔑 Эллипсоид вместо сферы
        glPopMatrix()

        self.texture_manager.unbind()
        glEnable(GL_LIGHTING)

        # Зона действия РЛС
        if self.show_zone and self.station:
            self._draw_zone()

        # Траектории спутников
        self._draw_trajectories()

        # Маркеры
        glDisable(GL_LIGHTING)
        for m in self.markers:
            x, y, z = self._geo_to_gl(m['lat'], m['lon'], m.get('alt', 0.0))
            self._draw_marker(x, y, z, m.get('color', (0.75, 0.25, 0.25)), m.get('size', 0.005))
        glEnable(GL_LIGHTING)

    # ─────────────────────────────────────────────────────────────────────────
    # 🌍 Отрисовка эллипсоида Земли
    # ─────────────────────────────────────────────────────────────────────────
    def _draw_earth(self):
        """Отрисовывает Землю в форме эллипсоида вращения."""
        quadric = gluNewQuadric()
        gluQuadricNormals(quadric, GLU_SMOOTH)
        gluQuadricTexture(quadric, GL_TRUE)

        glPushMatrix()
        # Масштабируем полярную ось (Y в OpenGL) для получения эллипсоида
        # В нашем маппинге Y_gl соответствует геоцентрической оси Z (ось вращения)
        polar_ratio = EARTH_RADIUS_POL / EARTH_RADIUS_EQ
        glScalef(1.0, polar_ratio, 1.0)
        gluSphere(quadric, 1.0, 64, 32)
        glPopMatrix()

        gluDeleteQuadric(quadric)

    # ─────────────────────────────────────────────────────────────────────────
    # 📡 Отрисовка зоны действия
    # ─────────────────────────────────────────────────────────────────────────
    def _draw_zone(self) -> None:
        """Отрисовывает зону видимости РЛС с корректной прозрачностью и сеткой"""
        if not hasattr(self.station, 'generate_zone_surfaces'):
            return

        try:
            surfaces = self.station.generate_zone_surfaces()
        except Exception as e:
            print(f"⚠️ Ошибка генерации зоны: {e}")
            return

        quads = []

        for surface_data in surfaces.values():
            X, Y, Z = surface_data['X'], surface_data['Y'], surface_data['Z']
            if X.size == 0: continue
            rows, cols = X.shape
            for i in range(rows - 1):
                for j in range(cols - 1):
                    pts_m = [
                        (X[i, j], Y[i, j], Z[i, j]),
                        (X[i, j+1], Y[i, j+1], Z[i, j+1]),
                        (X[i+1, j+1], Y[i+1, j+1], Z[i+1, j+1]),
                        (X[i+1, j], Y[i+1, j], Z[i+1, j])
                    ]
                    pts_gl = [self._pgsk_to_gl(*p) for p in pts_m]
                    center = np.mean(pts_gl, axis=0)
                    quads.append((center, pts_gl))

        quads.sort(key=lambda q: np.linalg.norm(q[0]), reverse=True)

        glDisable(GL_LIGHTING)
        glDepthMask(GL_FALSE)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

        glColor4f(0.15, 0.65, 1.0, 0.22)
        glBegin(GL_QUADS)
        for _, pts in quads:
            for p in pts:
                glVertex3f(*p)
        glEnd()

        glColor4f(0.0, 0.5, 1.0, 0.3)
        glLineWidth(2.0)
        glBegin(GL_LINES)
        for _, pts in quads:
            for k in range(4):
                glVertex3f(*pts[k])
                glVertex3f(*pts[(k+1) % 4])
        glEnd()

        glDepthMask(GL_TRUE)
        glEnable(GL_LIGHTING)

    # ─────────────────────────────────────────────────────────────────────────
    # 🌐 Преобразование координат
    # ─────────────────────────────────────────────────────────────────────────
    def _geo_to_gl(self, lat_deg: float, lon_deg: float, alt_m: float = 0.0) -> Tuple[float, float, float]:
        """Геодезические -> OpenGL. Использует CoordinateTransformer станции."""
        if self.station and hasattr(self.station, 'ct'):
            X_G, Y_G, Z_G = self.station.ct.geodetic_to_pgsk(lat_deg, lon_deg, alt_m)
        else:
            # Фоллбэк: эллипсоидальное приближение
            R_eq = EARTH_RADIUS_EQ + alt_m
            R_pol = EARTH_RADIUS_POL + alt_m
            lat, lon = np.radians(lat_deg), np.radians(lon_deg)
            X_G = R_eq * np.cos(lat) * np.cos(lon)
            Y_G = R_eq * np.cos(lat) * np.sin(lon)
            Z_G = R_pol * np.sin(lat)

        return self._pgsk_to_gl(X_G, Y_G, Z_G)

    @staticmethod
    def _pgsk_to_gl(X_G: float, Y_G: float, Z_G: float) -> Tuple[float, float, float]:
        """ПГСК (метры) -> OpenGL. Масштабирование к экваториальному радиусу = 1.0"""
        SCALE = 1.0 / EARTH_RADIUS_EQ
        return X_G * SCALE, Z_G * SCALE, -Y_G * SCALE

    def _draw_marker(self, x, y, z, color, size):
        glColor3f(*color)
        glPushMatrix()
        glTranslatef(x, y, z)
        quadric = gluNewQuadric()
        gluSphere(quadric, size, 12, 8)
        gluDeleteQuadric(quadric)
        glPopMatrix()

    # ─────────────────────────────────────────────────────────────────────────
    # 📡 Публичный API
    # ─────────────────────────────────────────────────────────────────────────
    def set_station(self, station: Station):
        self.station = station
        self.markers = [{
            'lat': station.latitude_deg,
            'lon': station.longitude_deg,
            'alt': station.altitude_m,
            'color': (0.75, 0.25, 0.25),
            'size': 0.005,
            'name': station.name
        }]
        self.update()

    def toggle_zone(self, enabled: bool) -> None:
        self.show_zone = enabled
        self.update()

    def view_on_station(self):
        if not self.station: return
        self.pivot = np.array(self._geo_to_gl(
            self.station.latitude_deg,
            self.station.longitude_deg,
            self.station.altitude_m
        ))
        zone_rad = getattr(self.station, 'range_max_m', 6_000_000) / EARTH_RADIUS_EQ
        self.zoom = max(-2.5, min(-1.4, -1.8 - zone_rad * 0.5))
        self.rotation_x = 35.0
        self.rotation_y = -self.station.longitude_deg
        self.rotation_z = 0.0
        self.update()

    def reset_view(self):
        self.pivot = np.array([0.0, 0.0, 0.0])
        self.rotation_x = 30.0
        self.rotation_y = 0.0
        self.rotation_z = 0.0
        self.zoom = -4.5
        self.update()

    # ─────────────────────────────────────────────────────────────────────────
    # 🖱️ Ввод
    # ─────────────────────────────────────────────────────────────────────────
    def mousePressEvent(self, event):
        self._last_mouse_pos = event.pos()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            dx = event.x() - self._last_mouse_pos.x()
            dy = event.y() - self._last_mouse_pos.y()
            self.rotation_y += dx * 0.5
            self.rotation_x += dy * 0.5
            self.rotation_x = max(-90.0, min(90.0, self.rotation_x))
            self._last_mouse_pos = event.pos()
            self.update()
        elif event.buttons() & Qt.RightButton:
            dx = event.x() - self._last_mouse_pos.x()
            self.rotation_z += dx * 0.3
            self._last_mouse_pos = event.pos()
            self.update()

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        self.zoom += delta * 0.01
        self.zoom = max(-6.0, min(-1.2, self.zoom))
        self.update()

    def set_satellite_catalog(self, catalog: List[Dict[str, str]]) -> None:
        """
        Принимает распарсенный TLE-каталог.
        В будущем здесь будет инициализация sgp4.Satrec и кэширование траекторий.
        """
        self.satellite_catalog = catalog
        self.show_satellites = True  # Включим отображение при загрузке
        print(f"✅ Каталог загружен: {len(catalog)} спутников.")
        self.update()

    def set_selected_tles(self, tles: List[Dict[str, str]]):
        """Принимает список выбранных спутников для расчёта траекторий."""
        self.selected_tles = tles
        print(f"🛰️ Выбрано {len(tles)} спутников для визуализации.")
        # TODO: На следующем шаге здесь будет вызов SGP4 и перерисовка линий
        self.update()

    def set_trajectories(self, trajectories: dict) -> None:
        """Принимает словарь {norad_id: {'x': np, 'y': np, 'z': np, 'name': str}}"""
        self.trajectories = trajectories
        # Случайные яркие цвета для каждой орбиты
        np.random.seed(42)
        self.traj_colors = {
            norad: tuple(np.random.rand(3) * 0.5 + 0.5)  # (0.5..1.0)
            for norad in trajectories
        }
        print(f"🛰️ Получено {len(trajectories)} траекторий для рендера.")
        self.update()

    def _draw_trajectories(self) -> None:
        """Отрисовывает линии орбит с учётом видимости."""
        if not hasattr(self, "trajectories") or not self.trajectories:
            return

        glDisable(GL_LIGHTING)
        glLineWidth(2.0)

        for norad, data in self.trajectories.items():
            if norad not in self.visible_trajectories:
                continue

            color = self.traj_colors.get(norad, (1.0, 0.0, 0.0))
            glColor3f(*color)
            glBegin(GL_LINE_STRIP)
            for x, y, z in zip(data["x"], data["y"], data["z"]):
                glVertex3f(*self._pgsk_to_gl(x, y, z))
            glEnd()

        glEnable(GL_LIGHTING)

    def update_trajectories(self, trajectories: dict, visibility: dict = None) -> None:
        """Загружает новые траектории и сбрасывает видимость."""
        self.trajectories = trajectories
        self.visible_trajectories = set(visibility.keys()) if visibility else set(trajectories.keys())

        # Случайные цвета для каждой орбиты
        self.traj_colors = {
            norad: tuple(np.random.rand(3) * 0.5 + 0.5)
            for norad in trajectories
        }
        self.update()

    def set_trajectory_visible(self, norad_id: str, visible: bool) -> None:
        """Мгновенно включает/выключает отображение одной траектории."""
        if visible:
            self.visible_trajectories.add(norad_id)
        else:
            self.visible_trajectories.discard(norad_id)
        self.update()

    def clear_trajectories(self) -> None:
        """Полностью очищает рассчитанные траектории и перерисовывает сцену."""
        self.trajectories = {}
        self.traj_colors = {}
        self.visible_trajectories = set()
        self.update()

    def update_trajectories(self, trajectories: dict, visibility: dict = None) -> None:
        self.trajectories = trajectories

        # 🔑 ИСПРАВЛЕНИЕ: фильтруем ключи только по значению True
        if visibility is not None:
            self.visible_trajectories = {k for k, v in visibility.items() if v}
        else:
            self.visible_trajectories = set(trajectories.keys())

        # Сохраняем цвета между обновлениями (чтобы не перекрашивались при скрытии/показе)
        if not hasattr(self, 'traj_colors'):
            self.traj_colors = {}
        for norad in trajectories:
            if norad not in self.traj_colors:
                self.traj_colors[norad] = tuple(np.random.rand(3) * 0.5 + 0.5)

        self.update()