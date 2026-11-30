# Utrecht · изометрическая 3D-карта исторического центра

Интерактивная изометрическая миниатюра Oude Binnenstad Утрехта на **реальных открытых геоданных**:
кольцо сингелей Stadsbuitengracht, внутренние каналы (Oudegracht, Nieuwegracht, Kromme Nieuwegracht,
Drift, Plompetorengracht), здания 3DBAG, вода/улицы/мосты/зелень PDOK BGT, деревья Bomenkaart.
Пилотный отрезок Oudegracht **Maartensbrug → Stadhuisbrug** детализирован: два уровня набережной
(werf), арки werfkelders, лестницы, болларды, анимированные люди/велосипеды/лодки; рядом Domtoren.

Сцена работает **локально, без API-ключей и запросов к геосервисам во время просмотра** — все меши
подготовлены заранее и лежат в `public/data/`, three.js вендорен.

Пререндер-просмотрщик (тайлы, маршруты, карточки зданий): [viewer.html](viewer.html), локально `python3 scripts/serve.py 8801`, затем http://localhost:8801/viewer.html.

---

## Быстрый старт

Нужны: **Node.js ≥ 18**, **Python ≥ 3.10**, npm.

```bash
cd utrecht-isometric
npm install                 # three (r170) + vite

# 1) Данные уже подготовлены и лежат в public/data/ (~80 МБ) и data/raw/.
#    Если нужно воспроизвести конвейер с нуля — см. раздел «Конвейер данных» ниже.

# 2) Запуск (любой из трёх режимов):
npm run serve               # без сборки: python-сервер на http://localhost:8770
python3 scripts/serve.py 8791   # тот же сервер на любом порту: no-cache + HTTP Range
npm run dev                 # Vite dev-сервер на http://localhost:8771
npm run build && npm run preview   # прод-сборка в dist/ + preview на http://localhost:8772

# 3) Тесты (чистая логика + целостность данных):
npm test                    # node --test tests/*.mjs  → 19 тестов
```

Откройте указанный адрес в браузере. Главный экран — сама карта.

> Режим `npm run serve` отдаёт корень репозитория, данные читаются из `public/data/`.
> Режимы Vite (`dev`/`build`/`preview`) отдают `public/` в корень, данные читаются из `data/`.
> `src/loader.js` выбирает путь автоматически по наличию `import.meta.env`.

## Управление

| Действие | Управление |
|---|---|
| Панорама | ЛКМ + перетаскивание (тач: один палец) |
| Масштаб | колесо / щипок |
| Поворот (ограниченный) | ПКМ + перетаскивание |
| Виды | кнопки «Общий вид», «Oudegracht · werf», «Domplein» |
| Сброс к обзору | «↺ Сбросить вид» |
| Пауза движения | «⏸ Движение» (учитывается `prefers-reduced-motion`) |
| Слои | чекбоксы: Здания, Окна/двери, Вода, Деревья, Зелень, Мосты, Werf/Dom, Люди/лодки |

Ортографическая камера, наклон ≈ 35–45°, тёплый боковой дневной свет с мягкими тенями.
Число активных персонажей уменьшается при отдалении (LOD). При загрузке/ошибке ассетов
показывается индикатор прогресса и текст ошибки.

## Конвейер данных (воспроизведение с нуля)

```bash
# Python-окружение для геообработки (GDAL не требуется):
python3 -m venv .venv
.venv/bin/pip install shapely numpy pyproj mapbox_earcut Pillow

npm run fetch     # python3 scripts/fetch_data.py  → data/raw/  (3DBAG тайлы, BGT, Bomenkaart)
npm run process   # .venv/bin/python scripts/process.py → public/data/ (меши + manifest + pilot)
```

Этапы:
1. **`scripts/fetch_data.py`** — граница с запасом; 16 тайлов 3DBAG CityJSON `.city.json.gz`
   (v20250903), 7 коллекций BGT OGC GeoJSON (EPSG:28992), Bomenkaart ArcGIS JSON.
2. **`scripts/boundary.py`** — граница сцены = внешний контур объединения ближней воды BGT
   (`dist < 1250`, `area < 60000`) + buffer 85 м + simplify 6 м. Сохраняется в
   `data/processed/boundary.geojson`. Все 10 ориентиров внутри (проверка).
3. **`scripts/process.py`** — фильтрация по границе, триангуляция (mapbox_earcut),
   сохранение целиком зданий/мостов на границе, раздельные поверхности стен/крыш,
   экспорт interleaved Float32 (stride 9: xyz·normal·rgb) в `public/data/cell_*.bin`,
   `water/streets/green/terrain/bridges.bin`, `manifest.json`, `pilot.json`, `trees.json`.

### Система координат (единая для всех слоёв)

- XY: **RD New `EPSG:28992`**, метры; высоты: **NAP**.
- Общее начало: `OX, OY = 136680.0, 455680.0` (вычитается перед мешами).
- Преобразование в three.js: `sceneX = rd_x − OX; sceneY = nap_z; sceneZ = −(rd_y − OY)`.
- Ячейки зданий 250 м; ключ `floor(sceneX/250)_floor(sceneZ/250)`; здание не разрезается.
- Уровни пилота: вода `0.5`, нижняя набережная (wharf) `1.3`, верхняя улица `3.0` (NAP-привязка).

## Источники и лицензии

| Данные | Версия / дата | Лицензия | Атрибуция |
|---|---|---|---|
| 3DBAG (здания LoD2.2/1.3) | v2025.09.03, CityJSON 2.0, EPSG:7415 | CC BY 4.0 | © 3DBAG / Kadaster |
| PDOK BGT (вода, дороги, мосты, зелень) | выгрузка 2026-11-22 | CC0 | © Kadaster / PDOK |
| Bomenkaart Utrecht (деревья) | выгрузка 2026-11-22 | © gemeente Utrecht | gemeente Utrecht |
| three.js | r170 (вендорен) | MIT | © three.js authors |

Точные строки атрибуции и условия: <https://docs.3dbag.nl/en/copyright/>,
<https://www.pdok.nl/ogc-apis/-/article/basisregistratie-grootschalige-topografie-bgt->.
Google Maps/Earth/Street View в конвейере **не использовались**.

## Структура

```
src/            клиентские ESM-модули (config, geo, loader, scene, buildings, water, trees, pilot, life, main)
  geo.js        чистая логика без three (node-тестируема): кривые, фасады, трансформ
scripts/        fetch_data.py, boundary.py, process.py, serve.py
tests/          test_geo.mjs (10) + test_data.mjs (9)
public/data/    готовые меши + manifest.json + pilot.json (~80 МБ)
data/raw/       исходные выгрузки (BGT GeoJSON, Bomenkaart, тайлы 3DBAG)
data/processed/ boundary.geojson + отладочные контуры
vendor/three/   three r170 для режима без сборки
review/         скриншоты и материалы ревью (см. REVIEW.md)
```

Подробности проверки, версии, счётчики, пробелы покрытия и измеренная производительность — в **[REVIEW.md](REVIEW.md)**.
