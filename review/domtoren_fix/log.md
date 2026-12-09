# Domtoren: посадка на землю и ориентация по футпринту 3DBAG

- Файл: public/data/pilot.json (preview-копия в wt-combined), поле domtoren.
- base: 5.46 → 3.0 (уровень улицы pilot.levels.street). Башня больше не висит над землёй.
- axis: [0.9867, -0.1624] (9.35°) → [0.9494, -0.314] (18.3° RD, реальный футпринт NL.IMBAG.Pand.0344100000039864). Тот же расчёт, что в scripts/patches/domtoren_align.py.
- Центр XY не менялся: pos [97.5, -175.0]. Изменений XY других точек нет.
- Кадры: одна камера для до/после (dom-пресет, iso; сверху; сбоку с уровня улицы). Снято с dev-сервера wt-combined (vite :8020), рендер через canvas.
- Проверка визуальная, на 960×600. Точное совпадение с контуром футпринта не измерялось по геометрии: 18.3° взят из предыдущего анализа.

- passage floor: cream tower stone -> PALETTE.street (red-pink brick, same as footpaths). Close-up: review/domtoren_fix/passage_floor.png.
