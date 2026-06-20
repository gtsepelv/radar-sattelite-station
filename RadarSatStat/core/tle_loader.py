"""
================================================================================
ЗАГРУЗКА КАТАЛОГА TLE
================================================================================
Описание:
    Парсинг локальных TLE-файлов (.txt) в структурированный формат.
    Готов к передаче в sgp4 / skyfield для расчёта орбит.
================================================================================
"""
import pathlib
from typing import List, Dict


def load_tle_catalog(filepath: str) -> List[Dict[str, str]]:
    """
    Загружает каталог спутников из TLE-файла.

    Args:
        filepath: Путь к .txt файлу с каталогом.

    Returns:
        Список словарей: [{"name": str, "line1": str, "line2": str}, ...]
    """
    path = pathlib.Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"Файл каталога не найден: {filepath}")

    with open(path, 'r', encoding='utf-8') as f:
        # Читаем все строки, отбрасывая пустые и пробельные
        lines = [line.strip() for line in f if line.strip()]

    catalog = []
    i = 0
    # Останавливаемся за одну строку до конца, чтобы всегда иметь хотя бы пару строк впереди
    while i < len(lines) - 1:
        # Определяем структуру: 3 строки (Name + Line1 + Line2) или 2 строки (Line1 + Line2)
        if lines[i].startswith('1 ') and lines[i+1].startswith('2 '):
            # Формат без строки названия: сразу идут Line1 и Line2
            # Генерируем имя автоматически по порядковому номеру в каталоге
            name = f"SAT_{len(catalog)+1:03d}"
            l1, l2 = lines[i], lines[i+1]
            i += 2  # переходим через обе строки TLE
        elif len(lines) > i + 2 and lines[i+1].startswith('1 ') and lines[i+2].startswith('2 '):
            # Формат с тремя строками: строка 0 (название) + Line1 + Line2
            # lstrip('0 ') убирает префикс "0 ", который используется в 3-строчном TLE-формате
            name = lines[i].lstrip('0 ').strip()
            l1, l2 = lines[i+1], lines[i+2]
            i += 3  # переходим через все три строки TLE
        else:
            # Строка не соответствует ни одному известному формату — пропускаем
            i += 1
            continue

        catalog.append({"name": name, "line1": l1, "line2": l2})

    return catalog