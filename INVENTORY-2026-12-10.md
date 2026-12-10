# Опись проекта — 2026-12-10 (только чтение, ничего не перемещено)

Снимок: тег `snapshot-2026-12-10` (коммит 2e4aa43). Хеши эталонных тайлов: `_work/baseline_tiles_painted.sha256` (900 файлов, вне git).

## Карта: что где

| Место | Размер | Роль | Решение по плану |
|---|---|---|---|
| `public/tiles_painted/` | 44 МБ | Раскрашенная карта, L0–L5, в git | эталон (ответ владельца: да) |
| `public/tiles/` | 28 МБ | Базовая карта, в git | оставить |
| `assets/owner_edits/` | 19 МБ | Правки владельца, в git | оставить, перенести в `repaint/owner/` |
| `scripts/repaint/` | мало | Скрипты раскраски, в git | основа `repaint/` |
| `_work/nb/out/` | 144 МБ | Результаты Nano Banana | архив после сборки из `repaint/` |
| `_work/nb/out_alt/` | 32 МБ | Альтернативные прогоны | архив |
| `_work/nb/tiles/` | 129 МБ | Чистые L5 под композит | архив (нужен сборке до переноса) |
| `_work/nb/preview_gemini/` | 1.8 ГБ | Превью с правками | архив |
| `_work/nb/big/` | 216 МБ | Большие промежуточные | архив |
| `_work/nb/landmarks/` | 48 МБ | Кропы ориентиров | архив после переноса нужного |
| `_work/nb/gemini_in/` | 17 МБ | Вход Gemini | архив |

## Код и данные

| Место | Размер | Роль | Решение |
|---|---|---|---|
| `src/` | 264 КБ | Сайт (3D-карта) | оставить |
| `public/data/` | 119 МБ | 3D-слои (terrain.bin и др.) | оставить (3D-карта нужна) |
| `data/` | 161 МБ | Сырьё и обработка | оставить (`raw` в .gitignore) |
| `scripts/` | 1.8 МБ, 68 файлов | Сборка | см. план, шаг 7 |
| `scripts/patches/` | 46 .py, описаны 3 в манифесте | Патчи данных | шаг 7: проверить каждый |
| `review/` | 94 МБ, 88 файлов | Старые проверочные картинки | кандидат на архив |
| `dist/` | 96 МБ | Сборка сайта | пересобирается, можно в архив |
| `_sample/` | 9 МБ | Образцы | оставить до шага 7 |
| `.venv/`, `node_modules/` | 299 МБ, 81 МБ | Окружения | не трогаем |

## Вне репо (в папке проекта)

| Папка | Размер | Решение |
|---|---|---|
| `archive-2026-12-07/` | 1.4 ГБ | архив (уже архив) |
| `bank-investigation/` | 531 МБ | архив |
| `wt-white/` | 446 МБ | архив после шага 8 |
| `nanobanana-test/` | 227 МБ | архив |
| `shared-raw/` | 191 МБ | архив, проверить что нужно |
| `_depth_fix_copy/` | 16 МБ | архив |
| `wt-combined/`, `wt-white-combined/` | — | шаг 8 |
| `Utrecht Knowledge Base/` | — | **не трогаем**, там старые georef-заметки |

## Git

- Worktree: 7, из них 3 `locked` (wt-watertoren, wt-colours, wt-windows). Их пути в `/sessions/...`, созданы другими сессиями.
- Ветки: 11 (`main`, `work/combined`, `exp/ai-repaint`, `feat/colours`, `feat/facades`, `fix/model-r13`, `fix/watertoren-lauwerhof`, `fix/window-density-2`, `style/white-outside-singel`, `style/white-outside-singel-combined`, `archive/main-local-2026-12-07`). Какие слиты в main — шаг 8.

## Старые карты 1500–1600 годов (georef)

В репо и папке знаний не найдено файлов с названиями Van Deventer, trajectum/allmaps, utrecht-through-time, utrecht-1649. Упоминания только в `scripts/patches/oudegracht_corridor.geojson`, `_sample/city/data/buildings_meta.json`, `Utrecht Knowledge Base/03-options.md`. Нужно, чтобы владелец указал, где лежат эти файлы.

## Старые карты: внешние места (keep, external, не перемещать)

Пути указаны координатором по памяти проекта; существование проверено командой `ls` (2026-12-10), содержимое не открывалось.

| Место | Что | Решение |
|---|---|---|
| `~/Documents/ChatGPT/kayak/utrecht-through-time` | Van Deventer, Allmaps-тайлы | keep, external |
| `~/Documents/ChatGPT/kayak/utrecht-1649` | карта 1649 | keep, external |
| `~/Documents/deepseek-harness/default-workspace/utrecht-historical` | trajectum (utrecht-1569-v004.geojson), allmaps (utrecht-1581-v017.geojson) | keep, external |
| `~/Documents/utrecht ancient map/sources` | RCE 1575, векторы | keep, external |
| github.com/dumdimdumdim/utrecht-through-time | копия репозитория | keep |

Ссылок из кода `utrecht-isometric` на эти места нет.
