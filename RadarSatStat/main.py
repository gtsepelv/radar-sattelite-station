import os
import sys

# Автоматически находим путь к плагинам Qt до инициализации QApplication,
# иначе PyQt5 не сможет найти платформенный плагин (например, qwindows.dll / libqxcb.so)
try:
    import PyQt5

    pyqt_path = os.path.dirname(PyQt5.__file__)  # директория установки пакета PyQt5

    # Пробуем оба возможных пути: Qt5 (PyQt5 <= 5.14) и Qt (PyQt5 >= 5.15)
    for qt_folder in ['Qt5', 'Qt']:
        plugin_dir = os.path.join(pyqt_path, qt_folder, 'plugins')
        platforms_dir = os.path.join(plugin_dir, 'platforms')
        if os.path.exists(platforms_dir):
            # Сообщаем Qt, где искать плагины (платформы, стили, иконки и т.д.)
            os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = plugin_dir
            print(f"✅ Плагины Qt найдены: {plugin_dir}")
            break  # нашли рабочий путь — дальше не ищем
    else:
        # Цикл завершился без break — ни один из вариантов не подошёл
        print("⚠ Не удалось найти папку platforms, проверьте установку PyQt5")
except Exception as e:
    print(f"Ошибка: {e}")
# ================================

from PyQt5.QtWidgets import QApplication, QStyleFactory, QDialog
from ui.main_window import MainWindow
from ui.styles import ApplicationStyles
from ui.station_dialog import StationDialog


def main():
    # Устанавливаем стиль Fusion до создания QApplication — влияет на все виджеты
    QApplication.setStyle(QStyleFactory.create("Fusion"))
    app = QApplication(sys.argv)
    # Применяем глобальную таблицу стилей CSS для всего приложения
    app.setStyleSheet(ApplicationStyles.MAIN_WINDOW)

    # Показываем диалог настройки станции перед запуском основного окна
    dialog = StationDialog()
    if dialog.exec_() == QDialog.Accepted:
        # Пользователь подтвердил параметры — получаем объект Station
        station = dialog.get_station()
    else:
        # Пользователь закрыл диалог или нажал «Отмена» — завершаем приложение
        sys.exit(0)

    # Создаём и показываем главное окно с инициализированной станцией
    window = MainWindow(station=station)
    window.show()
    # Передаём управление циклу событий Qt; sys.exit обеспечивает корректный код завершения
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()