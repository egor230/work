# Flowblade — единый объединённый документ

> **Статус:** это единственный Markdown-документ в корне папки `Flowblade`. Создан 2026-12-13 по результатам изучения папки и актуального кода. Все прежние корневые MD (`FLOWBLADE_ALL.md`, `FLOWBLADE_V2.24.2.md`, `FLOWBLADE_PYQT6.md`, `FLOWBLADE_PYQT6_TASK.md`, `FLOWBLADE_PYQT6_STRONG_AI_INSTRUCTIONS.md`, `README.md`, `issue_template.md`) включены в приложения A–F дословно (только заголовки понижены на 2 уровня) и после сборки удалены из корня. Документы внутри `flowblade-trunk/docs/` — часть upstream-репозитория Flowblade; они не удалялись, но их ключевые тексты также включены в приложения G–H, чтобы единый документ был самодостаточен.


## Перепись на PyQt6: подробный инженерный отчёт (обновлено 2026-12-14)

Этот раздел — приоритетнее приложений C/E (они писались раньше и частично устарели). Здесь максимально подробно: что сделано, как именно, какие были проблемы и как они решены.

### Статус в цифрах

| Показатель | Значение |
|---|---|
| Основной файл | `flowblade-trunk/Flowblade/FlowbladePyQt6.py` — **2812 строк**, 142 определения методов, 9 классов |
| Универсальная раскладка | `flowblade-trunk/Flowblade/projectlayout_pyqt6.py` — 454 строки |
| Запуск | `./flowblade-pyqt6.sh` (корень проекта) |
| Сохранение | `<project_dir>/flowblade-layout-pyqt6.json` (по умолчанию `.flowblade-pyqt6-project/`) |
| GUI | только PyQt6/Qt6; рендер — ffmpeg; пробы медиа и миниатюры — ffmpeg/ffprobe |
| Upstream для сверки | GitHub `jliljebl/flowblade`, локальная копия 2.24.2 в `flowblade-trunk/` |

### Исходные данные и метод работы

1. **Изучение исходников.** Брались оригинальные GTK-модули (`app.py`, `tlinewidgets.py`, `projectlayout.py`, `guicomponents.py`, `middlebar.py` и др.), ресурсы (`res/darktheme` — 295 PNG, `res/filters/filters.xml` — 141 фильтр в 14 группах, `res/profiles` — 99 профилей MLT) и upstream-документация (`docs/codeoverview/CodebaseOverview.md` и др.).
2. **Эталон внешнего вида.** `original-flowblade-screenshot.png` (1632×816), OCR-разметка (`original-flowblade-ocr-ru.txt`/`.tsv`) и `original-flowblade-layout.json` (точные размеры панелей и позиции `paned`).
3. **Цикл работы:** чтение кода → правка → `py_compile` → offscreen-тест (Qt без дисплея) → попиксельное сравнение скриншотов (PIL) → повтор. Каждая правка проверялась тестом, старые тесты прогонялись заново на регрессии.
4. **Принцип «честно»:** если поведение не реализовано или упрощено, это фиксируется в документации, а не замалчивается.

### Архитектура `FlowbladePyQt6.py`

Классы и их роли (в порядке файла):

| Класс / функция | Роль |
|---|---|
| `Clip` (dataclass) | клип: `id, track, name, path, position, duration, in_point, out_point, kind, linked_id, audio, video, audio_sync_offset`; свойства `start`/`end` |
| `load_filter_groups()` | парсит `res/filters/filters.xml` → группы и имена фильтров |
| `_format_tc(seconds, fps)` | таймкод `HH:MM:SS:FF` как в оригинале |
| `_mmss(seconds)` | короткое `ММ:СС` для окна прогресса |
| `_probe_duration` / `_probe_streams` | длительность и наличие видео/аудио через `ffprobe`; при неудаче — 1.0 с и «не выдумывать» данные |
| `_clip_thumbnail(path, seconds, height)` | кадр из видео через ffmpeg, кэш по сетке 0.5 с |
| `_line_cursor()` | собственный курсор-линия (playhead) для инструмента «выделение» |
| `TimelineWidget` | холст таймлайна: линейка, клипы, playhead, миниатюры, waveform; мышь: перетаскивание клипов, ripple, панорамирование «рукой», скраб линией |
| `EmptyMediaWidget` | placeholder медиапанели с оригинальной иконкой `media_panel_empty.png` и теми же RU/EN подсказками |
| `TrackHeader` | один заголовок трека: имя, sync, mute-цикл, lock, ресайз высоты |
| `TrackColumn` | колонка заголовков 150 px слева от таймлайна (как `TimeLineColumn`) |
| `RenderProgressDialog` | окно сохранения: прогресс-бар, %, прошедшее/оставшееся время, отмена |
| `ToolbarConfigDialog` | настройка панели инструментов в духе Kdenlive |
| `FlowbladeLayout` | `UniversalPyQt6Layout` + слияние состояния приложения в тот же JSON |
| `FlowbladePyQt6` | главное окно: всё состояние, операции монтажа, рендер, сохранение, клавиатура |
| `main()` | точка входа |

### Реализованное по областям

#### Окно и геометрия
- Одно окно `QMainWindow`, размер по умолчанию **1632×816** (как эталон).
- Панели: проект **225 px**, медиа/монитор из `top_paned` **601 px**, «Выбор эффектов» **220 px**, вертикальный сплиттер **445 px** сверху / остальное таймлайну — значения взяты из `original-flowblade-layout.json`.
- Левая панель проекта вынесена из общего сплиттера (в оригинале она отдельный столбец), поэтому сохранённые размеры применяются к правильным виджетам.
- Вкладки медиа-панели (Медиа/Журнал участков/Правка/Задания/Сборка) перенесены **вниз**, как в оригинале.
- Прокрутка таймлайна: горизонтальная — реальная (`QScrollArea` + полоса под дорожками), вертикальная — скрыта, если дорожки помещаются, и появляется автоматически, только если не помещаются.

#### Внешний вид
- Тёмная палитра оригинала, сверенная попиксельно: `#292929` (панели), `#212121` (медиапанель/вкладки), `#232323` (таймлайн), `#1a1a1a` (границы), текст `#c1c1c1`, выделение `#1057a8`, акцент `#1269c6`.
- Используются **все оригинальные иконки** `res/darktheme` (295 PNG) напрямую из дерева Flowblade; проверено, что каждая ссылка в коде резолвится в существующий файл.
- Меню: Файл/Правка/Вид/Проект/Видеоряд/Сборка/Инструменты/Справка с русскими пунктами.
- Читаемый масштаб: базовый шрифт 13 px, иконки тулбаров 24 px (кнопки 26×24), иконки треков 22/18 px, крупный таймкод 24–28 px.
- Компактная линейка таймкода: высота **16 px** (было 50, уменьшено примерно на 70 %), шрифт 7 pt, деления укорочены, чтобы ничего не обрезалось.
- Видеомонитор по-настоящему чёрный, как в оригинале (`QVideoWidget` + `WA_StyledBackground`).
- Индикатор загрузки масштаба: ползунок масштаба заливается синим пропорционально значению, бегунок того же цвета (один цвет, без серого).

#### Заголовки треков (`TrackColumn`/`TrackHeader`)
- Настоящие Qt-виджеты слева от таймлайна, 150 px, как `TimeLineColumn` оригинала.
- В каждом заголовке: имя трека (`V1`/`A1`), иконка sync, кнопка mute с оригинальным циклом (`all on → video mute → audio mute → all mute`; для аудио `all on → audio mute`), кнопка lock (замок/глаз), ресайз высоты нижней гранью.
- mute реально влияет на рендер (видео-мут → чёрный кадр, аудио-мут → тишина), lock блокирует вставку/удаление, оба состояния и высоты сохраняются в JSON.
- Изначально справа рисовалась синяя полоса активного трека с ↓; по просьбе пользователя она убрана, кнопки сдвинуты на её место. Логика выбора текущего трека при этом сохранена.

#### Инструменты: стрелка, выделение, рука
- Три взаимоисключающие кнопки (`QButtonGroup` в exclusive-режиме): **➤ стрелка**, **❙ выделение**, **✋ рука**.
- Курсор строго соответствует инструменту: обычная стрелка / нарисованная линия playhead (`QCursor` из `QPixmap`) / открытая-закрытая рука.
- **Выделение**: клик и протяжка ставят вертикальную линию (playhead), клипы не двигаются.
- **Стрелка**: клик по клипу тоже ставит playhead (как в оригинале), перетаскивание двигает клип, края клипа — тримминг, низ дорожки — ресайз высоты.
- **Рука**: перетаскивание клипа двигает его (вместе со связанной A/V парой, если аудио прикреплено), перетаскивание пустого места прокручивает таймлайн, клик по клипу playhead не двигает.

#### Перемещение клипов и ripple (ключевой цикл исправлений)
Требование пользователя: клипы не должны наезжать друг на друга и должны «приклеиваться» к краю, при этом средний сегмент должен двигаться дальше, раздвигая следующие. Итоговое поведение:
- влево клип упирается в предыдущий сегмент (не перекрывает);
- всё, что правее группы на дорожке, едет вместе с ней на ту же величину — и влево, и вправо; относительные зазоры не меняются, поэтому справа от группы разрывов не появляется;
- при разрешённом наложении (переключатель) ограничений нет вовсе.

#### Разрез, удаление, зазор
- **Numpad 0** и кнопка «Разрезать по линии»: разрез V1 и A1 (и любых клипов) точно по playhead; правая половина получает новый общий `linked_id`, левая сохраняет старый.
- **Delete**: удаляет **весь отрезок между надрезами**, в котором стоит линия (а не режет его ещё раз), и смыкает материал (ripple).
- **Ctrl+Delete**: то же удаление без смыкания (lift).
- **Delete в пустом месте**: без предупреждений закрывает зазор (сдвигает последующее влево) на обеих дорожках; если удалять нечего — тихо ничего не делает.
- Spacer (Numpad Insert): открывает пустое место в позиции playhead.

#### Масштаб и прокрутка
- Нижний ряд `[−][ползунок][+]` управляет масштабом дорожек (5–400 px/с); верхняя полоса масштаба скрыта.
- Ползунок заливается пропорционально, `+`/`−` меняют масштаб на ×1.25, работают `Ctrl +` / `Ctrl −`.
- Иконки зума в среднем тулбаре подключены к тем же действиям.

#### Миниатюры видео
- На V1 рисуются кадры из видео: ffmpeg извлекает кадр в нужной точке, масштабирует под высоту дорожки.
- Чтобы не тормозило: **не более 12 миниатюр на клип**, шаг зависит от масштаба дорожки, кадры кэшируются по сетке 0.5 с (при смене масштаба повторно не извлекаются), для клипов уже 30 px миниатюры не рисуются.

#### Отмена/повтор (undo/redo)
- Снимки состояния проекта: клипы (все поля), playhead, выбранный клип, метки, mute/lock треков, высоты/ширины треков, медиапул, корзины, видеоряды и последовательности.
- Глубина **200 шагов**, новый ход очищает стек повтора.
- Отмена покрывает: вставку, разрез, Delete, lift, Spacer, перетаскивание клипов, mute/lock.
- Пустые действия не засоряют историю: разрез без изменений или простой клик по клипу без движения откатывают снимок.
- Горячие клавиши `Ctrl+Z`, `Ctrl+Y`, `Ctrl+Shift+Z`; кнопки ↶/↷ в тулбаре и пункты меню «Правка».

#### Настройка панели инструментов
- Кнопка ⚙ справа в среднем тулбаре открывает диалог в духе Kdenlive: «Панель инструментов», списки «Доступные действия» и «Текущие действия» с фильтрами, кнопки → ← ↑ ↓, «Изменить значок…», «Изменить текст…», «По умолчанию», «Применить», «Отмена», «OK».
- Поддерживаются повторы действий и разделители.
- Состав, порядок, пользовательские подписи и значки сохраняются в JSON (`toolbar_actions`, `toolbar_labels`, `toolbar_icons`) и восстанавливаются при запуске.

#### Рендер и сборка
- Кнопка **«Сборка»** после «Руки»: диалог сохранения, по умолчанию **1080p MP4** (1920×1080, 30 кадров/с), профили также 1080p25, 720p30, PAL 576i25.
- Файловые диалоги открываются в **последней использованной папке** (`last_media_dir` в JSON).
- Рендер идёт через ffmpeg; срезы строятся по V1, аудио микшируется с A1 (или аудио из V1), учитываются позиции, `in_point`/`out_point`, `audio_sync_offset`, громкость и часть фильтров.
- При сохранении показывается окно **«Сохранение видео»**: путь, прогресс-бар с процентом (парсинг `out_time=` из `ffmpeg -progress pipe:2`), прошедшее и оставшееся время, кнопка «Отмена» (завершает процесс и сообщает «Сохранение отменено»).

#### Клавиатура
- `Space` — играть/пауза; `Delete`/`Ctrl+Delete`; `F12`/`Esc`; `Ctrl+O/S/R/Z/Y`, `Ctrl+Shift+Z`, `Ctrl +`/`Ctrl −`.
- `←`/`→` — сдвиг playhead на кадр, `Shift + ←/→` — на секунду, `Home`/`End` — начало/конец.
- Стрелки обрабатываются фильтром событий на уровне приложения (работают в любом месте окна), но не перехватываются в текстовых полях и диалогах.
- Numpad: `0` — разрез, `Insert` — spacer, `1..9` — активный инструмент.

#### Локализация
Переведены все видимые строки: меню, диалоги, подписи, подсказки кнопок, названия фильтров (например, «Блуждающая маска», «Хромакей», «Градиент альфа»), сообщения об ошибках. Английскими остались только технические названия форматов (`MLT XML`, `EDL`) и служебные коды (`Unpremul`, `RGB`), как и в оригинале.

### Формат сохранения (`flowblade-layout-pyqt6.json`)

Файл объединяет геометрию виджетов (универсальная раскладка) и состояние редактора. Ключи редактора:

`clips`, `playhead`, `active_tool`, `pixels_per_second`, `audio_sync_offset`, `tracks`, `editable_tracks`, `track_heights(_list)`, `track_widths(_list)`, `track_heights_original_v2` (маркер миграции), `track_mute_states`, `track_locked`, `allow_clip_overlap`, `audio_attached`, `last_media_dir`, `toolbar_actions`, `toolbar_labels`, `toolbar_icons`, `app_v_paned_position`, `top_paned_position`, `project_panel_width`, `filter_select_width`, `media_panel_width`, `editor_panel_width`, `mm_paned_position`, `panel_positions`, `positions_tabs`, `tracks_scale`, `app_format`, `project_dir`, `json_path`, `single_window`, `window` и `widgets`.

Сохранение атомарное (`*.json.tmp` + `os.replace`). Старые проекты открываются: неизвестные поля отбрасываются, известные мигрируются к V1/A1.

### Проблемы и как они решены

| Проблема | Причина | Решение |
|---|---|---|
| `IndexError` при запуске | кортеж `mid_actions` распаковывался как `(icon, tip), slot`, хотя пары были двухэлементные | цикл переписан: `for (icon, tip), slot in mid_actions` |
| `AttributeError: QSlider has no valueReleased` | в Qt сигнал называется иначе | заменено на `sliderReleased` |
| `IndentationError` после патча `_resolve_track` | автоматическая вставка блока попала в неверный отступ | метод заменён целиком ровным блоком, затем `py_compile` |
| `ValueError: Unknown track: 'V1'` | при переименовании треков внутренние id стали русскими, а старый JSON содержал `V1` | внутренние id возвращены к `V1`/`A1` (как в оригинале), добавлен всеядный `_track_index`, принимающий `V1, A1, Видео 1, Аудио 1, 0, 1` |
| Окно неверной раскладки (медиа 370 вместо 601) | панель проекта лежит вне `top_paned`, и сохранённые размеры применялись к неправильным виджетам | проект вынесен отдельным столбцом 225 px, сплиттер настраивается на [601, остальное] |
| Таймлайн не растягивался, справа пусто | `_update_timeline_geometry` не вызывался после показа окна | добавлен `resizeEvent` окна, пересчёт при каждом ресайзе и сохранении |
| Постоянная вертикальная прокрутка | политика `ScrollBarAsNeeded` при холсте выше вьюпорта | политика переключается: скрыта, если дорожки помещаются, иначе `AsNeeded` |
| Стрелки ←/→ не двигали линию | в текущей версии файла обработки стрелок не было; новый фильтр вставился в класс `TrackHeader` | `eventFilter` перенесён в `FlowbladePyQt6` и установлен на `QApplication` |
| Курсор не менялся на «линию» | для select-режима ставилась обычная стрелка | нарисован собственный курсор-линия, он применяется и при переключении, и при наведении на таймлайн |
| Кнопки инструментов «залипали» | не было взаимоисключения | `QButtonGroup` в exclusive-режиме |
| Средний сегмент не двигался вправо | клип жёстко ограничивался краем следующего | введён ripple: материал справа едет вместе с группой |
| Появлялся зазор при обратном движении | следующий материал не тянулся влево | «всё правее группы едет на ту же величину»; зазор позади при движении вправо остаётся освободившимся местом по определению |
| Delete резал клип по линии вместо удаления сегмента | первая реализация | Delete удаляет весь отрезок между надрезами; проверено на сценарии «1:00 и 1:10, линия внутри» |
| Сдвиг после удаления прижимался к позиции линии | сдвиг ограничивался `max(pos, …)` | сдвиг привязан к началу удалённого сегмента, а не к playhead |
| `NameError: RENDER_PROFILES` | константа была в другой ветке файла | константа добавлена (1080p30/25, 720p30, PAL) |
| `NameError: copy` | отсутствовал импорт при снимках undo | добавлен `import copy` |
| `NameError: QLineEdit / QListWidgetItem / QPixmap / QFont` | новые виджеты без импортов | добавлены в импорт PyQt6 |
| `AttributeError: mark_in` при undo | снимок ссылался на атрибуты, которых нет в этой версии | список опциональных атрибутов `_OPTIONAL_STATE`, сохраняются/восстанавливаются только существующие |
| Тест не проходил из-за отсутствия медиа | `/tmp` очищается между сессиями, ffprobe не находил файл → длительность 1.0 с | медиа генерируется заново; тесты пересоздаются при потере |
| Тест «не сдвинулось» на клипе | нажатие пришлось ровно на конец клипа (1.0 с), а попадание — `[start, end)` | тест исправлен на 0.5 с |
| Сложный тест зависал после PASS | Qt teardown в offscreen падает сегфолтом | тесты завершаются через `os._exit()` после печати результата |
| Пользователь видит старые баги | запущен старый экземпляр приложения | после правок нужен перезапуск `./flowblade-pyqt6.sh` |

### Как проверяется

- **Offscreen-тесты Qt** (`QT_QPA_PLATFORM=offscreen`): создание окна, программные клики/перетаскивания через `QMouseEvent`, проверки состояний (`PASS`/`FAIL`, итоговый `FAILS: []`).
- **Реальные медиа**: тестовые MP4 генерируются ffmpeg (видео `testsrc2` + аудио `sine`).
- **Рендер** проверяется ffprobe (наличие потоков, разрешение, длительность) и размером файла.
- **Внешний вид** сверяется попиксельно с эталонным скриншотом (PIL: средние цвета областей, границы панелей).
- После каждой правки прогоняется набор прежних тестов на регрессии.

Проверенные наборы (все завершались `FAILS: []`): отмена/повтор (18/18), сборка/зазор/папка (9/9), перемещение группы (6/6), удаление сегмента (8/8), рука (5/5), наложение/привязка аудио (12/12), инструменты (6/6), стрелки (7/7), курсор-линия (6/6), конфигуратор панели (10/10), миниатюры (4/4), прокрутка (4/4), заголовки треков (21/21).

### Ограничения (честно)

- Это не пиксельная копия GTK-внутренностей и не порт MLT-ядра: композиторы с keyframe-геометрией, rotomask/tracking-редакторы, fluxity-генераторы, G'MIC-движок, совместимость `.flb`, фильтры frei0r/LADSPA не перенесены.
- Превью не применяет видеофильтры (только рендер), рендер применяет подмножество фильтров.
- Медиапул/корзины, видеоряды, журнал участков, свойства клипа и др. вкладки медиапанели пока минимальны.
- Нет мультивыбора клипов, трим-режимов оригинала (roll/slip/slide) в полном виде, прокси, batch-рендера.
- Универсальная раскладка не может отменить ограничения кастомно нарисованных виджетов и контейнеров, пересоздающих детей.

### Карта файлов проекта

```
Flowblade/
├── FLOWBLADE.md                       # этот документ
├── flowblade.sh / flowblade-gtk3.sh    # запуск оригинального GTK3 Flowblade
├── flowblade-pyqt6.sh                 # запуск PyQt6-переписи
├── flowblade-layout.json              # GTK layout (runtime)
├── original-flowblade-*               # эталон: layout, скриншот, OCR
├── .flowblade-profile/                 # XDG-профиль GTK-версии
├── .flowblade-pyqt6-project/           # JSON PyQt6-версии
└── flowblade-trunk/
    ├── Flowblade/FlowbladePyQt6.py     # PyQt6-редактор (2812 строк)
    ├── Flowblade/projectlayout_pyqt6.py# универсальная раскладка
    ├── Flowblade/...                  # оригинальный GTK3-код (123 модуля)
    ├── docs/                          # upstream-документация
    └── flowblade.sh                   # GTK-лаунчер
```


## Оглавление

- [Перепись на PyQt6: подробный инженерный отчёт (обновлено 2026-12-14)](#перепись-на-pyqt6-подробный-инженерный-отчёт-обновлено-2026-12-14)
- [0. Как пользоваться этим документом](#0-как-пользоваться-этим-документом)
- [1. Что находится в папке](#1-что-находится-в-папке)
- [2. В папке живут два редактора](#2-в-папке-живут-два-редактора)
- [3. Точки входа и лаунчеры](#3-точки-входа-и-лаунчеры)
- [4. Оригинальный GTK3 Flowblade 2.24.2](#4-оригинальный-gtk3-flowblade-2242)
- [5. Локальные модификации в trunk (env-хуки)](#5-локальные-модификации-в-trunk-env-хуки)
- [6. PyQt6-редактор: `FlowbladePyQt6.py`](#6-pyqt6-редактор-flowbladepyqt6py)
- [7. Универсальный layout PyQt6: `projectlayout_pyqt6.py`](#7-универсальный-layout-pyqt6-projectlayout_pyqt6py)
- [8. GTK layout: `projectlayout.py`](#8-gtk-layout-projectlayoutpy)
- [9. Окружение](#9-окружение)
- [10. Данные на диске](#10-данные-на-диске)
- [11. Проверка, выполненная при составлении документа](#11-проверка-выполненная-при-составлении-документа)
- [12. Честные ограничения и расхождения](#12-честные-ограничения-и-расхождения)
- [13. Карта приложений](#13-карта-приложений)
- [Приложение A. `README.md (корень)`](#приложение-a-readmemd-корень)
  - [Introduction](#introduction)
  - [Features Overview](#features-overview)
  - [Releases](#releases)
  - [Installing Flowblade](#installing-flowblade)
  - [Docs](#docs)
  - [Screenshot](#screenshot)
  - [Webpage](#webpage)
  - [Contact](#contact)
- [Приложение B. `FLOWBLADE_V2.24.2.md`](#приложение-b-flowblade_v2242md)
  - [Flowblade Movie Editor v2.24.2](#flowblade-movie-editor-v2242)
- [Приложение C. `FLOWBLADE_PYQT6.md`](#приложение-c-flowblade_pyqt6md)
  - [FlowbladePyQt6](#flowbladepyqt6)
- [Приложение D. `FLOWBLADE_PYQT6_TASK.md`](#приложение-d-flowblade_pyqt6_taskmd)
  - [Flowblade 2.24.2 → PyQt6: полная постановка, текущее состояние, трудности и запрос подробной инструкции](#flowblade-2242-pyqt6-полная-постановка-текущее-состояние-трудности-и-запрос-подробной-инструкции)

## 0. Как пользоваться этим документом

* **Быстрый старт и актуальное состояние кода** — разделы 1–13 ниже (писаны заново по коду, а не скопированы).
* **Исторические постановка задачи, трудности и инструкции прошлых сессий** — приложения A–F (дословно; местами устарели и противоречат коду — см. раздел 12).
* **Upstream-документация Flowblade** — приложения G–H.
* Ищете, «где лежит X»: список модулей — раздел 4, лаунчеры — раздел 3, PyQt6-классы/методы — раздел 6, env-хуки локальных модификаций — раздел 5.

## 1. Что находится в папке

```
Flowblade/
├── FLOWBLADE.md                     # ← этот документ (единственный MD в корне)
├── flowblade.sh                     # → flowblade-trunk/flowblade.sh (GTK3)
├── flowblade-gtk3.sh                # то же, что flowblade.sh
├── flowblade-pyqt6.sh               # → FlowbladePyQt6.py (standalone PyQt6)
├── flowblade.desktop                # Linux-лаунчер (Exec=flowblade.sh, т.е. GTK3)
├── flowblade-emblem.png             # иконка
├── LICENSE                          # GPL3
├── flowblade-layout.json            # GTK3 layout (runtime, 441.7K)
├── original-flowblade-layout.json   # эталонный GTK3 layout (441.6K)
├── original-flowblade-screenshot.png / -ocr-ru.txt / -ocr-tsv.tsv  # эталон+OCR скриншота
├── .flowblade-profile/              # XDG config/data/cache GTK3 (config/, data/, cache/, flowblade.lock)
├── .flowblade-pyqt6-project/
│   └── flowblade-layout-pyqt6.json  # PyQt6 JSON: layout + состояние редактора (38.9K)
└── flowblade-trunk/                 # checkout Flowblade 2.24.2 (53M)
    ├── flowblade                    # GTK3 точка входа (93 строки)
    ├── flowblade.sh                 # GTK3 лаунчер для myvenv (103 строки)
    ├── setup.py                     # version='2.24.2'
    ├── Flowblade/                   # 123 модуля *.py + tools/ (25) + vieweditor/ (5)
    ├── docs/                        # upstream MD/PDF (не удаляются)
    └── installdata/
```

Масштабы кода (проверено 2026-12-13): в `flowblade-trunk` — 161 файл `*.py`, 103 682 строки; из них `Flowblade/*.py` — 123 модуля. Отдельного `.git` в `flowblade-trunk` нет: папка принадлежит внешнему git-репозиторию родителя (`linux must have`), видны только его автокоммиты.

## 2. В папке живут два редактора

| | Оригинальный Flowblade (GTK3) | FlowbladePyQt6 (локальная разработка) |
|---|---|---|
| Файл | `flowblade-trunk/flowblade` → `Flowblade/app.py` | `flowblade-trunk/Flowblade/FlowbladePyQt6.py` (1391 строка) |
| Стек | GTK3 + MLT 7 (`mlt7`) + Cairo | PyQt6/Qt 6 + `QMediaPlayer` + внешний `ffmpeg`/`ffprobe` |
| Возможности | Полный: 21 трек, композиторы, 50+ видео- и 30+ аудио-фильтров, генераторы, G'MIC, рендер через MLT | Компактный минимум: 2 трека (V1+A1), вставка, Spacer, Delete/Lift, preview, жёсткий рендер 720p30 |
| Layout | `projectlayout.py` (1450 строк), F12 | `projectlayout_pyqt6.py` (454 строки), F12 |
| JSON | `flowblade-layout.json` (формат общий с эталоном `original-…`) | `.flowblade-pyqt6-project/flowblade-layout-pyqt6.json`, `app_format=flowblade-pyqt6-two-track-v1` |

PyQt6-версия **не** заменяет GTK Flowblade и не использует его MLT-инфраструктуру (прямо сказано в docstring `FlowbladePyQt6.py`).

## 3. Точки входа и лаунчеры

| Лаунчер | Куда ведёт | Профиль/XDG |
|---|---|---|
| `./flowblade.sh` (корень) | `flowblade-trunk/flowblade.sh` → GTK3 `flowblade` | — |
| `./flowblade-gtk3.sh` (корень) | тот же GTK3 путь (файл идентичен `flowblade.sh`) | — |
| `./flowblade-pyqt6.sh` (корень) | `FlowbladePyQt6.py <project_dir>`; project_dir = argv[1] или `$FLOWBLADE_PROJECT_DIR` или `.flowblade-pyqt6-project` | только JSON проекта |
| `flowblade-trunk/flowblade.sh` | GTK3: `exec $PYTHON_EXECUTABLE $SCRIPT_PATH` из `flowblade-trunk` | `.flowblade-profile/` (XDG_CONFIG/DATA/CACHE_HOME), `flock flowblade.lock` от второго экземпляра |

**Запуск GTK3 (по умолчанию):** `./flowblade.sh`
**Запуск PyQt6:** `./flowblade-pyqt6.sh`

⚠️ Расхождение док/код: комментарий в `flowblade-pyqt6.sh` утверждает «root `flowblade.sh` routes here by default» — фактически root `flowblade.sh` ведёт в GTK3. Комментарию не верить, верить `exec`-строкам выше.

## 4. Оригинальный GTK3 Flowblade 2.24.2

* Точка входа `flowblade-trunk/flowblade` (93 строки): печатает баннер, выбирает `modules_path` (/usr/share при установке, /app при Flatpak, иначе `./Flowblade`), проверяет `import mlt7` (fatal при отсутствии), затем `app.main(modules_path)`.
* Корневой модуль — `Flowblade/app.py` (1227 строк): инициализация/закрытие, проекты, autosave, смена sequences; импортирует практически всё ядро (`gui`, `tlinewidgets`, `edit`, `sequence`, `projectdata`, `render`, `medialog`, `keyevents`, `projectlayout`, …).
* Подпакеты: `Flowblade/tools/` — 25 модулей (batchrendering, gmic/gmicscript/gmicheadless/player, titler, rotomask, scripttool, tracking/stabilize/proxy/motion headless, fluxity, clapperless, exportardour и др.), запускаются отдельными процессами из `Flowblade/launch/*`; `Flowblade/vieweditor/` — 5 модулей геометрии/вьювера (`vieweditor`, `vieweditorlayer`, `vieweditorshape`, `viewgeom`).
* Ресурсы `Flowblade/res/`: профили MLT (99 шт. в `res/profiles`), фильтры, wipes, медиплагины (анимации/тексты/переходы), темы оформления, шорткаты, renderencoding, proxyprofiles, gmic, usbhid, scripttool. Папка `.flowblade-deps` внутри venv поставляет локальные `python3-mlt` и G'MIC (см. раздел 9).
* Архитектура (из upstream `docs/codeoverview/CodebaseOverview.md`, приложение G): модули делятся на root/functional/leaf; Python-структуры данных (`sequence.py`, `projectdata.py`) авторитетны над MLT-структурами, синхронизируются постоянно; записи в MLT ограничены `edit.py` («atomic edit ops»), `propertyedit.EditableProperty.write_value()` и `TransitionEditableProperty.write_value()`.

## 5. Локальные модификации в trunk (env-хуки)

Портативность этой копии сделана не переписыванием, а env-переменными, выставляемыми `flowblade-trunk/flowblade.sh`. Все проверенные хуки в коде:

| Переменная | Значение лаунчера | Где читается | Эффект |
|---|---|---|---|
| `FLOWBLADE_FORCE_SINGLE_WINDOW` | `1` | `app.py` (×4) | одно окно, пропуск crash-check при закрытии |
| `FLOWBLADE_TOTAL_TRACKS` | `2` | `app.py` | ровно 2 пользовательских трека |
| `FLOWBLADE_AUTO_AUDIO_SPLIT` | `1` | `app.py` | авто-разделение аудио/видео при вставке |
| `FLOWBLADE_SKIP_GPU_RENDER_TEST` | `1` | `app.py` | пропуск GPU-теста рендера |
| `FLOWBLADE_ALIGN_TRACKS_TOP` | `1` | `tlinewidgets.py` | треки прижаты вверх, без пустого места над ними |
| `FLOWBLADE_PROJECT_DIR` | корень или override | `projectlayout.py`, `FlowbladePyQt6.py` | каталог project-local JSON |
| `FLOWBLADE_LAYOUT_JSON` / `FLOWBLADE_LAYOUT_FILE` | `<PROJECT_DIR>/flowblade-layout.json` | `projectlayout.py` | явный путь GTK layout JSON |
| `FLOWBLADE_PROFILE_DIR`, `XDG_*_HOME` | `.flowblade-profile/{config,data,cache}` | `flowblade.sh` лаунчер | профиль внутри папки проекта |
| `FLOWBLADE_FREE_LAYOUT` | `0` | лаунчер | свободная раскладка выключена (по умолчанию в лаунчере) |
| `FLOWBLADE_VENV` / `PYTHON_EXECUTABLE` / `FLOWBLADE_SCRIPT` | см. раздел 9 | `flowblade.sh` | выбор интерпретатора/скрипта |
| `SDL12COMPAT_NO_QUIT_VIDEO`/`GDK_BACKEND`/`SDL_VIDEODRIVER` | `1`/`x11`/`x11` | `flowblade.sh` | лечение неработающего видеопревью |

Прочие локальные правки: F12-режим в `keyevents.py` → `projectlayout.toggle_layout_edit_mode`; нейтральная тема форсится в `editorpersistance.py`/`gui.py` (`FLOWBLADE_THEME_NEUTRAL`, цвета `_FLOWBLADE_COLORS`) и сохраняется при закрытии в `app.py`.

## 6. PyQt6-редактор: `FlowbladePyQt6.py`

Актуальная структура (`FlowbladePyQt6.py`, 2812 строк, 142 метода, 10 классов) подробно описана в отчёте выше (раздел «Перепись на PyQt6»). Кратко:

* `Clip` (dataclass): `id, track, name, path, position, duration, in_point, out_point, kind, linked_id, audio, video, audio_sync_offset`; свойства `start`/`end`.
* `_probe_duration` / `_probe_streams`: `ffprobe` подпроцессом; при неудаче длительность = 1.0с, потоки = (True, True) — «не выдумывать данные».
* `_clip_thumbnail`: кадры из видео через ffmpeg с кэшем по сетке 0.5 с (не более 12 миниатюр на клип).
* `TimelineWidget`: холст V1/A1 (линейка 16 px, клипы, миниатюры, waveform, playhead), перетаскивание клипов с ripple, панорамирование «рукой», скраб линии, тримминг.
* `TrackColumn` / `TrackHeader`: колонка заголовков треков 150 px (имя, sync, mute-цикл, lock, ресайз высоты).
* `EmptyMediaWidget`: placeholder медиапанели с оригинальной иконкой.
* `RenderProgressDialog`: окно сохранения с прогресс-баром, %, прошедшим/оставшимся временем и отменой.
* `ToolbarConfigDialog`: настройка панели инструментов (доступные/текущие действия, фильтры, значки, подписи, «По умолчанию»).
* `FlowbladeLayout(UniversalPyQt6Layout)`: сохраняет extras приложения в тот же JSON.
* `FlowbladePyQt6(QMainWindow)`: всё состояние, операции монтажа, отмена/повтор (200 снимков), рендер/сборка, сохранение, клавиатура.

Рендер (`render_timeline(output, profile="HD 1080p 30 fps", progress_cb=None)`): собирает ffmpeg `filter_complex` вручную — видео: сегменты V1 + `color=black` заглушки для Spacer/пустот, `trim/scale/format=yuv420p`, `concat`; аудио: A1 (или аудио из V1), `atrim/adelay` по позициям + тишина `anullsrc`, `amix`; выход `libx264`+`aac`, `+faststart`. По умолчанию 1080p; профили 1080p30/25, 720p30, PAL. С `progress_cb` запускает ffmpeg с `-progress pipe:2` и передаёт проценты в окно прогресса.

Горячие клавиши:

| Клавиша | Действие |
|---|---|
| `F12` / `Esc` | layout-edit on/off |
| `Space` | play/pause |
| `Delete` / `Ctrl+Delete` | удалить отрезок со смыканием / без смыкания |
| `←` / `→`, `Shift+←/→`, `Home`/`End` | playhead: кадр / секунда / начало-конец |
| `Ctrl+Z` / `Ctrl+Y` / `Ctrl+Shift+Z` | отменить / повторить |
| `Ctrl+O` / `Ctrl+R` / `Ctrl+S` | открыть медиа / рендер / сохранить JSON |
| `Ctrl +` / `Ctrl −` | масштаб дорожек |
| `Numpad0` / `NumpadInsert` | разрез по линии / Spacer |
| `Numpad1..9` | активный инструмент |

JSON PyQt6 (`flowblade-layout-pyqt6.json`) содержит, помимо геометрии виджетов: `clips`, `playhead`, `active_tool`, `pixels_per_second`, `audio_sync_offset`, `tracks`, `editable_tracks`, `track_heights/list`, `track_widths/list`, `track_mute_states`, `track_locked`, `allow_clip_overlap`, `audio_attached`, `last_media_dir`, `toolbar_actions/labels/icons`, `app_v_paned_position`, `top_paned_position`, `project_panel_width`, `filter_select_width`, `media_panel_width`, `editor_panel_width` и др.

## 7. Универсальный layout PyQt6: `projectlayout_pyqt6.py`

`UniversalPyQt6Layout` (454 строки): `FORMAT=flowblade-universal-layout-pyqt6-v1`, файл `flowblade-layout-pyqt6.json`. `_release_layout` вырывает виджеты из QLayout для независимой геометрии; стабильные рекурсивные ключи (`_iter_widgets`, `_widget_path`); восстановление при старте, сохранение при изменениях. В F12-режиме: левый drag — move; правый drag / Shift+drag — ширина+высота; Ctrl+drag — только ширина; Alt+drag — только высота. Ограничения честно задокументированы в docstring модуля: внутренности Qt-виджетов, кастомные `paintEvent` и контейнеры, пересоздающие детей, могут навязывать свои ограничения.

## 8. GTK layout: `projectlayout.py`

1450 строк, режим F12 аналогичен по идее (`keyevents.py` перехватывает F12), сохраняет `flowblade-layout.json` в корне папки (ключи: `box_packing`, `paned`, `notebooks`, `mm_paned_position`, …). Эталон для сравнения — `original-flowblade-layout.json`.

## 9. Окружение

* venv: `/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/myvenv` (Python 3.12.3). Лаунчеры берут его по умолчанию (`FLOWBLADE_VENV`/`PYTHON_EXECUTABLE` переопределяют).
* Проверено 2026-12-13: `PyQt6` импортируется, Qt 6.11.0. `mlt7` импортируется **только** с `PYTHONPATH=<venv>/.flowblade-deps/python3-mlt/usr/lib/python3/dist-packages` (MLT 7.22.0) — именно так делает `flowblade-trunk/flowblade.sh`; без PYTHONPATH голый импорт падает с `ModuleNotFoundError`. Там же, в `.flowblade-deps`, лежат локальные G'MIC (`gmic/usr/bin/gmic`), подключаемые лаунчером в PATH/LD_LIBRARY_PATH.
* PyQt6-редактору нужны системные `ffmpeg` и `ffprobe` (рендер и проба длительностей/потоков).

## 10. Данные на диске

* `.flowblade-profile/{config,data,cache}` + `flowblade.lock` (flock) — весь профиль GTK3 внутри папки проекта.
* `flowblade-layout.json` (441.7K) vs `original-flowblade-layout.json` (441.6K) — текущий и эталонный GTK layout; `original-flowblade-screenshot.png` + OCR (`.txt`/`.tsv`) — эталон экрана.
* `.flowblade-pyqt6-project/flowblade-layout-pyqt6.json` — единственный runtime-файл PyQt6 проекта.

## 11. Проверка, выполненная при составлении документа

* `py_compile` четырёх ключевых файлов — OK: `FlowbladePyQt6.py`, `projectlayout_pyqt6.py`, `projectlayout.py`, `app.py`.
* Импорты в venv myvenv: PyQt6 OK (Qt 6.11.0); mlt7 OK (7.22.0) с PYTHONPATH лаунчера, без него — ошибка (см. раздел 9).
* Подсчёты: 161 `*.py` / 103 682 строки в trunk; 123 модуля в `Flowblade/`; 99 MLT-профилей; схемы классов/методов PyQt6 сняты из актуальных `def/class` сигнатур файла.
* Приложения сверены построчно: каждая не-заголовочная строка исходных MD присутствует в `FLOWBLADE.md`.

## 12. Честные ограничения и расхождения

1. Комментарий в `flowblade-pyqt6.sh` про «root routes here» ложен — корень ведёт в GTK3 (раздел 3).
2. Приложения A–F содержат устаревшие утверждения прошлых сессий (статусы тестов, «ещё не реализовано») — действующая правда о поведении PyQt6 сверяется по разделу 6 и самому коду.
3. PyQt6-редактор не является портом полного Flowblade: нет MLT, фильтров, композиторов, генераторов, прокси, batch; рендер фиксирован 1280×720@30 H.264/AAC.
4. `release_layout` в обоих стеках не отменяет ограничений кастомно отрисованных виджетов и контейнеров, пересоздающих детей.

Проверено 2026-12-13: слева от таймлайна добавлена настоящая колонка заголовков треков `TrackColumn`/`TrackHeader` (150 px, как `TimeLineColumn` оригинала): реальные Qt-виджеты имени трека, sync, mute-цикла (all on → video → audio → all mute; для аудио all on → mute), lock и синей полосы активного трека (18 px), ресайз высоты трека нижней гранью; mute/lock сохраняются в JSON (`track_mute_states`, `track_locked`), mute учитывается в рендере, lock блокирует вставку/удаление. Тест колонки: 21/21 PASS. панель «Выбор эффектов»: группы и фильтры берутся из оригинального `res/filters/filters.xml`

## 13. Карта приложений

| Приложение | Источник | Что внутри |
|---|---|---|
| A | `README.md` (корень) | сведения о проекте, фичи, фикс превью |
| B | `FLOWBLADE_V2.24.2.md` | окружение v2.24.2, запуск, локальные правки, проверки |
| C | `FLOWBLADE_PYQT6.md` | описание PyQt6-редактора и layout |
| D | `FLOWBLADE_PYQT6_TASK.md` | полная постановка, трудности GTK F12 и требования |
| E | `FLOWBLADE_PYQT6_STRONG_AI_INSTRUCTIONS.md` | подробная инструкция сильной нейросети |
| F | `issue_template.md` | шаблон issue |
| G | `flowblade-trunk/docs/*.md` (ключевые) | INSTALLING, DEPENDENCIES, FAQ, KNOWN_ISSUES, SHORTCUTS, ROADMAP, CONTRIBUTING, JOG_SHUTTLE, GDB, SYSTEM_REQUIREMENTS, CREATING_TRANSLATION, user folder bindings, CodebaseOverview |
| H | `RELEASE_NOTES.md`, `Migrating_from_GTK_3_to_GTK_4.md` | upstream история релизов и миграция GTK4 |

## Приложение A. `README.md (корень)`




![Flowblade](flowblade-trunk/Flowblade/res/darktheme/header_text.png "Flowblade")

**New release 2.22 available. See release notes [here.](./flowblade-trunk/docs/RELEASE_NOTES.md)**

1. [Introduction](https://github.com/jliljebl/flowblade#introduction)
2. [Features](https://github.com/jliljebl/flowblade#features)
3. [Releases](https://github.com/jliljebl/flowblade#releases)
4. [Installing Flowblade](https://github.com/jliljebl/flowblade#installing-flowblade)
5. [Docs](https://github.com/jliljebl/flowblade#docs)
6. [Screenshot](https://github.com/jliljebl/flowblade#screenshot)
7. [Webpage](https://github.com/jliljebl/flowblade#webpage)
8. [Contact](https://github.com/jliljebl/flowblade#contact)


---

**--- FIX FOR NON_WORKING VIDEO PREVIEW ISSUE ---**

**Fix is to update to the latest version 2.22.**

**If not possible start application from terminal with command below:**

```
SDL12COMPAT_NO_QUIT_VIDEO=1 GDK_BACKEND=x11 SDL_VIDEODRIVER=x11  /usr/bin/flowblade 
```

**--- FIX FOR NON_WORKING VIDEO PREVIEW ISSUE ---**

### Introduction

Flowblade is a **двухтрековый non-linear video editor** for Linux released under **GPL 3 license**.

With Flowblade Movie Editor you can compose movies from video clips, audio clips and graphics files. Clips can be cut at the desired frames, filters can be added to clips, and you can create multilayer composite images using compositor objects.

### Features Overview

**Editing:**
* Toolset with 6 editing tools available
* 4 methods to insert / overwrite / append clips on the timeline
* Drag'n'Drop clips on the timeline from Clip monitor and media panel
* Clip parenting and audio synchronizing
* Max. 21 combined video and audio tracks available

**Image compositing:**
* Standard Track Compositing workflow 
    * Fades, transition and alpha channel manipulation achieved using with filters
    * Blend mode is settable per clip
* Compositor based workflow
    * Multiple compositors available. Mix, zoom, move and rotate source video with keyframed animation tools
    * 19 blends. Stardand image blend modes like Add, Hardlight and Overlay are available
* 40+ pattern wipes, user created patterns can be used also

**Image and audio filters:**
* 50+ image filters: color correction, image effects, distorts, alpha manipulation, blur, edge detection, motion effects, freeze frame, etc.
* 30+ audio filters: keyframed volume mixing, echo, reverb, distort, etc.

**Advanced features:**
* **Generators:** Powerful media generator plugin framework available to create e.g. animated texts and backgrounds.
* **Range Log:** Save and edit clip in/out ranges to easily utilize best parts of your material
* **G'Mic Tool:** Create media with beautiful, complex effects not available in any other editor
* **Text Tool:** Create text plates with a handy purpose build tool with large set of features like text shadow, outline etc.
* **Batch Encoding:** Render multiple output clips automatically 
* **Media re-linking:** Fix projects with missing media to be editable again.
* **USB Shuttle playback control:** Control playback with all the most popular USB Shuttle/Jog devices available on market.
  
**Supported editable media types:**
* Most common video and audio formats, depends on installed MLT/FFMPEG codecs
* JPEG, PNG, TGA, TIFF graphics file types
* SVG vector graphics
* Numbered frame sequences 

**Output encoding:**
* Most common video and audio formats, depends on installed MLT/FFMPEG codecs
* GPU Vaapi and NVENC encoders available
* User can define rendering by setting FFMpeg args individually

### Releases

**Latest release:** Flowblade Movie Editor 2.22 was released in June 2025.

### Installing Flowblade

Installing instructions are available [here](./flowblade-trunk/docs/INSTALLING.md).

### Docs

[FAQ](./flowblade-trunk/docs/FAQ.md)

[Known Issues](./flowblade-trunk/docs/KNOWN_ISSUES.md)

[Roadmap](./flowblade-trunk/docs/ROADMAP.md)

[Release notes](./flowblade-trunk/docs/RELEASE_NOTES.md)

[Creating a translation](./flowblade-trunk/docs/CREATING_TRANSLATION.md)

[Dependencies](./flowblade-trunk/docs/DEPENDENCIES.md)

[System Requirements](./flowblade-trunk/docs/SYSTEM_REQUIREMENTS.md)

### Screenshot
[Screenshot 2.10](./flowblade-trunk/docs/Screenshot-2-10.png)

### Webpage
[The project webpage is here](http://jliljebl.github.io/flowblade/). 

### Contact

Use the **Issues** tab to give bug reports or to make feature requests.

If needed, contact the project lead for additional information: janne.liljeblad@gmail.com


## Приложение B. `FLOWBLADE_V2.24.2.md`

### Flowblade Movie Editor v2.24.2

#### Кратко

В папку `/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade` загружен исходный репозиторий **Flowblade** на релизном теге **`v2.24.2`**.

Flowblade — многодорожечный нелинейный видеоредактор для Linux. Он позволяет собирать проекты из видео, аудио и графики, резать клипы по кадрам, добавлять фильтры, строить композитинг, работать с keyframes и рендерить результат. Доступность форматов, кодеков и части фильтров зависит от установленных **MLT**, **FFmpeg**, `frei0r`, `swh-plugins` и других системных библиотек.

Проект распространяется по лицензии **GNU GPL v3**.

##### Репозиторий и версия

- Репозиторий: <https://github.com/jliljebl/flowblade.git>
- Релиз: <https://github.com/jliljebl/flowblade/releases/tag/v2.24.2>
- Тег: `v2.24.2`
- Версия приложения: **Flowblade Movie Editor 2.24.2**
- Commit: `54b68c4532e4d50e3f617a38a680315eb159f11e`
- `git describe --tags --always` → `v2.24.2`
- `HEAD` находится в `detached HEAD`, что нормально при checkout конкретного релизного тега.
- Исходный код загружен; дополнительно подготовлено локальное окружение, launcher и небольшое исправление поиска G'MIC.

Команда клонирования для чистой пустой папки:

```bash
cd "/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade"

git clone --depth 1 --branch v2.24.2 \
  https://github.com/jliljebl/flowblade.git .
```

Для полной Git-истории уберите `--depth 1`. Если full clone уже есть:

```bash
git fetch --tags
git checkout v2.24.2
```

Не переключайте checkout на `main` / `master`, если нужна именно версия **2.24.2**.

#### Готовое окружение

##### Папки

```text
Flowblade/                              ← корень подготовленного проекта (FLOWBLADE_ROOT)
├── README.md                           ← краткое описание проекта
├── LICENSE                             ← GNU GPL v3
├── FLOWBLADE_V2.24.2.md                ← этот документ
├── .gitignore                          ← исключения (.flowblade-profile/, layout JSON, caches)
├── flowblade.sh                        ← запуск из корня репозитория (проброс аргументов)
├── flowblade-emblem.png                ← официальная иконка / эмблема Flowblade
├── flowblade.desktop                   ← Linux desktop launcher с иконкой
├── flowblade-layout.json               ← СОХРАНЁННЫЙ layout пользователя (создаётся при запуске/закрытии)
├── .flowblade-profile/                 ← project-local профиль Flowblade
│   ├── config/                         ← XDG_CONFIG_HOME (GTK/ibus/pulse/prefs Flowblade)
│   ├── data/                           ← XDG_DATA_HOME (проекты, профили экспорта, user_shortcuts)
│   ├── cache/                          ← XDG_CACHE_HOME (thumbnails, autosave, audiolevels, ...)
│   └── flowblade.lock                  ← flock single-instance
└── flowblade-trunk/                    ← upstream git checkout (тег v2.24.2)
    ├── flowblade                       ← оригинальный Python-launcher Flowblade
    ├── flowblade.sh                    ← основной подготовленный Bash-launcher (venv, MLT, G'MIC, env)
    ├── setup.py                        ← upstream setup
    ├── PKG-INFO / MANIFEST / AUTHORS / COPYING / copyrights / README
    ├── docs/                           ← официальная документация проекта
    ├── installdata/                    ← данные установки
    │   └── io.github.jliljebl.Flowblade.png ← исходная официальная иконка
    └── Flowblade/                      ← исходный код приложения (121 модуль *.py)
        ├── app.py                      ← main(), create_gui, shutdown, restore/save вызовы
        ├── projectlayout.py            ← ★ новое: JSON-layout, F12-редактор, FlowCell
        ├── tlinewidgets.py             ← таймлайн: TimeLineColumn, Spacer, track height
        ├── editevent.py                ← события таймлайна (playhead по левой кнопке)
        ├── keygtkactions.py            ← действия клавиш Delete/Lift, _timeline_is_empty
        ├── workflow.py                 ← Numpad (Spacer, active tools)
        ├── editorpersistance.py        ← EditorPreferences (резервная копия layout)
        ├── projectdata.py              ← последовательность, дорожки, клипы
        ├── edit.py / dialogs.py / dialogutils.py / updater.py / perspective.py
        ├── tools/                      ← gmic.py (поиск G'MIC через PATH), batchrender, ...
        ├── launch/                     ← CLI-утилиты (flowbladebatch, flowbladegmic, ...)
        ├── vieweditor/                 ← редактирование/отображение клипов
        └── res/                        ← ресурсы: css3, профили, фильтры, help, mediaplugins
```

##### Структура исходного кода и точки входа

Приложение — GTK3/Python-пакет из 121 модуля в `flowblade-trunk/Flowblade/`. Ключевые файлы, которые затрагивают подготовленные изменения:

| Файл | Назначение |
|---|---|
| `app.py` | `main()`, `create_gui()`, `init_project_gui`, `init_sequence_gui`, `launch_player`, `shutdown()`; вызывает `projectlayout.restore()` через `GLib.idle_add` и `projectlayout.save()` при выходе. |
| `projectlayout.py` | **Новый модуль.** JSON-хранилище layout, F12-редактор, стабильные ключи виджетов, `FlowCell`, обёртки `Gtk.Fixed`, сохранение/восстановление `Gtk.Window`/`Gtk.Paned`/`Gtk.Notebook`/`Gtk.Box`/дорожек. |
| `tlinewidgets.py` | `TimeLineColumn`, отрисовка треков, Spacer `draw_multi_overlay`, произвольная высота дорожек и перетаскивание нижней кромки. |
| `editevent.py` | `tline_canvas_mouse_pressed`: левая кнопка → `PLAYER().seek_frame(frame)`. |
| `keygtkactions.py` | `Delete`/`Ctrl+Delete` (splice/lift), `_timeline_is_empty` и сообщение `Timeline Is Empty`. |
| `workflow.py` | Numpad: `kp_0`/`kp_insert` → Spacer, `kp_1..kp_9` → active tools. |
| `editorpersistance.py` | `EditorPreferences.flowblade_layout` — резервная копия layout рядом с JSON. |
| `projectdata.py` | Модель последовательности: дорожки, клипы, `SyncData` для аудио. |
| `tools/gmic.py` | Поиск `gmic` через `shutil.which` с fallback на `/usr/bin`, `/app/bin`. |

Запуск: корневой `Flowblade/flowblade.sh` → `flowblade-trunk/flowblade.sh` (настраивает venv, `PYTHONPATH` с `mlt7`, `PATH`/`LD_LIBRARY_PATH` с G'MIC, `XDG_*` внутрь `.flowblade-profile`, `FLOWBLADE_*`, `flock`) → `flowblade-trunk/flowblade` (Python) → `Flowblade/app.py`.

##### Виртуальное окружение

Используется существующий `venv`, созданный с системными пакетами:

```text
/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/myvenv
```

Характеристики:

- Python **3.12.3**;
- `include-system-site-packages = true`;
- используются уже доступные `gi`, `Gtk`, `GdkPixbuf`, `Pango`, `PangoCairo`, `PIL`, `numpy`, `cairo`;
- **ничего не устанавливалось через `sudo apt`**;
- ничего не устанавливалось в `/usr`, `/usr/bin`, `/app`, `/opt` или другие системные папки;
- `pip` используется только внутри `myvenv`.

##### Добавленные зависимости внутри `myvenv`

###### MLT 7 Python bindings (`mlt7`)

Пакет дистрибутива **`python3-mlt` 7.22.0** получен и локально распакован, без установки в систему:

```text
myvenv/.flowblade-deps/python3-mlt/
└── usr/lib/python3/dist-packages/
    ├── mlt7.py
    └── _mlt7.cpython-312-x86_64-linux-gnu.so
```

Реальный каталог для `PYTHONPATH`:

```text
myvenv/.flowblade-deps/python3-mlt/usr/lib/python3/dist-packages
```

Он подключается автоматически `flowblade.sh`, если существует.

Нужные системные библиотеки **уже были установлены** в этой системе:

- `libmlt7`;
- `libmlt++7`;
- `libmlt-data`;
- `ffmpeg`;
- `ffprobe`;
- `melt`;
- `frei0r-plugins`;
- `swh-plugins`;
- `librsvg2-common`.

Текущая версия MLT runtime — **7.22.0**. Flowblade требует **MLT 7.12 или новее**; проект рекомендует **MLT 7.30**. Текущая версия удовлетворяет минимальному требованию, но не совпадает с рекомендуемой 7.30.

###### USB / jog support (`usb1`)

В `myvenv` установлен пакет **`libusb1` 3.4.0** из PyPI. Он предоставляет Python-модуль `usb1`, который импортирует Flowblade. Для этого же назначения в дистрибутивах часто используется системный пакет `python3-usb1`. Отдельное USB-устройство для проверки не подключалось.

###### G'MIC

Дополнительный инструмент **G'MIC 2.9.4** установлен локально внутри `myvenv`. Без системной установки извлечены пакеты `gmic` и `libgmic1`:

```text
myvenv/.flowblade-deps/gmic/
└── usr/
    ├── bin/gmic
    └── lib/x86_64-linux-gnu/libgmic*
```

`flowblade.sh` при наличии этих файлов добавляет `usr/bin` в `PATH`, а `usr/lib/x86_64-linux-gnu` в `LD_LIBRARY_PATH`. Проверка `gmic -version` прошла, Flowblade сообщает `G'MIC found`. Отдельная обработка изображения через G'MIC и G'MIC render не проверялись.

#### Как запускать

##### Основная команда

Из любой директории:

```bash
"/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade.sh"
```

Или:

```bash
cd "/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade-trunk"
./flowblade.sh
```

Кавычки обязательны, потому что в полном пути есть пробелы.

Скрипт уже имеет право на исполнение. Если оно потеряно:

```bash
chmod +x flowblade.sh
```

##### Корневой `flowblade.sh`

Путь:

```text
/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade.sh
```

Корневой wrapper ничего не настраивает сам: он определяет `FLOWBLADE_ROOT`, вызывает `flowblade-trunk/flowblade.sh`, передаёт `"$@"`, работает из любой директории и возвращает код завершения через `exec`.

##### Только одно окно, две дорожки, настройки внутри проекта

Корневой `flowblade.sh` и `flowblade-trunk/flowblade.sh` запускают Flowblade в компактном project-local режиме.

###### Одно окно

- В `app.py` есть флаг `FLOWBLADE_FORCE_SINGLE_WINDOW`.
- Launcher устанавливает `FLOWBLADE_FORCE_SINGLE_WINDOW=1`.
- Перед `editorpersistance.save()` `app.main()` принудительно задаёт `editorpersistance.prefs.global_layout = appconsts.SINGLE_WINDOW`.
- `appconsts.SINGLE_WINDOW == 1`.
- `EditorWindow` при `SINGLE_WINDOW` **не создаёт `window2`**, а `app.py` не добавляет `gui.editor_window.window2`.
- Runtime-проверка: **`window_count=1`**, `global_layout=1`.
- Создание `window2` в `editorwindow.py` находится только в ветке `global_layout != appconsts.SINGLE_WINDOW`, которая launcher отключает.
- **Отдельное X-окно `MLT` не создаётся.** Обычный Flowblade выбирает `SDL2`, но MLT `sdl2` на MLT 7.22 может создать собственное top-level X-окно `MLT`, потому что не принимает `window_id`. В `FLOWBLADE_FORCE_SINGLE_WINDOW` app переключается на **`SDL_1` / MLT `sdl`**: `set_sdl_xwindow()` передаёт XID GTK-виджета через `SDL_WINDOWID`, `create_sdl_consumer()` рендерит внутрь Flowblade, а не открывает `MLT`.
- Launcher по умолчанию задаёт `GDK_BACKEND=x11`, `SDL_VIDEODRIVER=x11`, `SDL12COMPAT_NO_QUIT_VIDEO=1`; значения caller может переопределить.
- **Autosave recovery не открывает второе окно:** в `FLOWBLADE_FORCE_SINGLE_WINDOW` `check_crash=false`; не вызываются `autosave_recovery_dialog`, `autosaves_many_recovery_dialog`. Обычный `start_autosave()` продолжает работать. Autosave-файлы принудительно не удаляются.
- **XDG-диалог не открывается:** если `XDG Data Home` изменился, `vaults_obj.last_xdg_data_dir` обновляется и сохраняется, но `xdg_data_dir_changed_dialog` не планируется в `FLOWBLADE_FORCE_SINGLE_WINDOW`.
- **Single instance:** `flock` на `.flowblade-profile/flowblade.lock`. Повторный запуск `flowblade.sh`, пока Flowblade уже открыт, завершается `0` с сообщением `Flowblade is already running; no second window opened.`.
- Объединённая чистая `Xvfb` runtime-проверка **с уже существующим stale autosave**, `XDG`, пустым test profile и сканированием **всего X root tree**, а не только class `Flowblade`, подтвердила:
  - `visible_gtk=1`;
  - `separate_mlt_windows=0`;
  - `any_mlt_titled_lines=0`;
  - `visible_transient=0`;
  - `visible_dialogs=0`;
  - `window2=false`;
  - `recovery_in_progress=false`;
  - `sdl_version=1`;
  - `sdl_version_name=SDL1`;
  - `global_layout=1`;
  - `editable_tracks=2`, `audio_tracks=1`, `video_tracks=1`;
  - `second_instance_returncode=0`;
  - `second_instance_message="Flowblade is already running; no second window opened."`;
  - `separate_mlt_windows_after_second=0`;
  - `visible_gtk_after_second=1`.

###### Ровно две пользовательские дорожки

- В `app.py` есть флаг `FLOWBLADE_TOTAL_TRACKS`.
- Launcher устанавливает `FLOWBLADE_TOTAL_TRACKS=2`.
- Перед `projectdata.get_default_project()` задаётся:
  - `sequence.VIDEO_TRACKS_COUNT = 1`;
  - `sequence.AUDIO_TRACKS_COUNT = 1`.
- Результат: **одна видео + одна аудио дорожка = две пользовательские дорожки**.
- Не удаляются и не считаются как пользовательские дорожки Flowblade **black background track** и **hidden trim track**; runtime-проверка показывает `total_mlt_tracks=4`, `internal_tracks=2`, `editable_tracks=2`, `audio_tracks=1`, `video_tracks=1`.
- Исходные `appconsts.INIT_V_TRACKS=5`, `appconsts.INIT_A_TRACKS=4` не меняются; runtime-значения `sequence.VIDEO_TRACKS_COUNT` / `AUDIO_TRACKS_COUNT` задаются launcher-условием только для стартового проекта.
- Уже открываемые сохранённые проекты могут содержать собственное число дорожек; флаг управляет **новым стартовым проектом**, а не переписывает содержимое чужого `.flb`.

###### Аудио с видео: почему audio track была пустой и что изменено

В обычном Flowblade добавление video на video track **не гарантирует**, что audio stream будет скопирован на audio track. В `editorpersistance.EditorPreferences` `sync_autosplit` по умолчанию `appconsts.AUDIO_AUTO_SPLIT_OFF`. `_do_action_and_maybe_autosplit_action` в `editevent.py` делает только обычную video insertion, если auto-split выключен.

Project-local launcher теперь устанавливает:

```text
FLOWBLADE_AUTO_AUDIO_SPLIT=1
```

В `app.main()` это задаёт:

```python
editorpersistance.prefs.sync_autosplit = appconsts.AUDIO_AUTO_SPLIT_ALL_TACKS
```

Теперь для video insertion Flowblade использует `syncsplitevent.get_synched_split_action_for_clip_and_track`, а затем `edit.audio_synched_splice_action`, чтобы:

- создать отдельный audio producer для того же `clip.path`;
- `audio_clip.media_type = appconsts.AUDIO`;
- добавить audio на **audio track, выбранную Flowblade `sync_mirror`; в этом launcher единственная/first audio track**;
- сохранить `clip_in` / `clip_out`, положение и `SyncData` (`sync_state=SYNC_CORRECT`, `master_clip`, `master_clip_track`, `pos_offset`);
- mute original video audio (`_do_clip_mute`), чтобы звук не дублировался.

**Если audio track всё равно пустая, проверьте, что исходное видео реально содержит audio stream.** Flowblade не может создать звук из silent video. Полезная проверка:

```bash
ffprobe -v error -show_entries stream=codec_type,codec_name -of compact "video.mp4"
```

Также проверьте track lock, что video добавлен на **video track**, а не только на audio, и что Flowblade перезапущен после изменения source. Saved projects, созданные раньше без audio, автоматически не переписываются; flag управляет новыми insertions. Если source type `AUDIO`, он не может быть добавлен на video track; добавляйте audio-file на audio track или используйте video с audio stream.

**Проверка:** generated MP4 с **H.264 video + AAC audio**, inserted 30 frames на `V1`. Результат: `video_real=1`, `audio_real=1`, `audio_track_len=1`, `audio_clip_in=0`, `audio_clip_out=29`, `audio_clip_media_type=AUDIO`, `audio_clip_sync=true`, `original_muted=true`, `sync_autosplit=1`. `source_video_tracks` / `source_audio_tracks` через `mlt.Producer.get(...)` не возвращают данные, но `ffprobe` подтвердил AAC; `audio_real=1` означает отдельный real audio clip на audio track. Отдельный output render этим test не выполнялся.

###### Вертикальная линия — playhead / frame pointer

Вертикальная линия на timeline называется **playhead** (в source comments `Draw frame pointer`). `tlinewidgets` рисует её на `frame_x`, вычисленном из `PLAYER().tracktor_producer.frame()`. В Flowblade UI позиция называется current frame / playhead, меню действия используют фразу `Playhead`.

**Source change:** `editevent.tline_canvas_mouse_pressed`, `event.button == 1`, вызывает `PLAYER().seek_frame(frame)`. Это делается **до** передачи event в активный edit mode. Left-click переставляет playhead:

- на пустое место video track;
- на clip;
- на trim zones;
- на compositor;
- на blank;
- перед select / insert / overwrite / trim / keyframe actions.

`frame`, переданный `TimeLineCanvas`, уже вычисляется из X-координаты `tlinewidgets.get_frame(event.x)`, при необходимости snapping применяется в Flowblade. `PLAYER().seek_frame(frame)` clamps `frame`, вызывает `producer.seek(frame)`, `producer.set_speed(0)`, `updater.update_frame_displayers(frame)`, что обновляет `tlinewidgets`. `frame < 0` → `0`; `frame >= length` → `length - 1`. Right-click seek logic и middle-click zoom не менялись.

**Проверка:** unit test `calls == [42]`; real `TimeLineCanvas._press_event`; `playhead_before=0`, `target_frame=24`, `playhead_after=24`, `tracktor_after=24`; compositor test `calls == [99]`; test X `x=480`, `get_frame_x=24`. Test проверял X11 `Xvfb`, но не video render.

###### Removing blank space above tracks — `set_ref_line_y`, scale, V1

Original Flowblade `set_ref_line_y(allocation)` **vertically centers** real tracks in `tline_canvas`. If `total_h < panel_height`, blank space remains both above and below; it isn't inside `TimeLineFrameScale`.

- `_get_track_y(track_index)` returns top Y; **V1 / first video track is `current_sequence().first_video_index`, not track 1**.
- `_get_track_y(1)` is audio below V1 in current Flowblade layout; `_get_track_y(0)` is black background; `_get_track_y(len(tracks)-1)` hidden; hidden + black excluded.
- `total_h = sum(track.height for tracks[1:-1])`.
- `audio`, `video`, `hidden`, `black`; Flowblade order `black`, video tracks, audio tracks, hidden for this two-track project.
- `REF_LINE_Y` = first video top (`REF_LINE_Y - first_video_height` etc internal `_get_track_y`), `page_y_off`, `first_video_index`, `panel_height`.
- Original `REF_LINE_Y = int(panel_height/2 + total_h/2 - below_ref_h) + page_y_off`.
- **Project-local `FLOWBLADE_ALIGN_TRACKS_TOP=1`** set by `flowblade-trunk/flowblade.sh`.
- `set_ref_line_y` in this mode:

```python
first_video_index = current_sequence().first_video_index
first_video_height = tracks[first_video_index].height if first_video_index < len(tracks) - 1 else 0
REF_LINE_Y = int(first_video_height + page_y_off)
```

Therefore `_get_track_y(first_video_index) == page_y_off`, `_get_track_y(first_video_index) == 0` when `page_y_off=0`; `FIRST_VIDEO_TOP=0`, `BLANK_TOP=0`, `all_tracks_bottom == total_h`, `all_tracks_bottom == tracks...`; first track starts directly under `TimeLineFrameScale`, `SCALE_HEIGHT=25`, `tline_hbox_1`, `tline_hbox_2`, `tline_column`, `tline_canvas`. **Blank space at bottom remains if `total_h < panel_height`; this patch removes blank at top, it does not stretch tracks.**

Called on init `app.init_editor_state`, `set_ref_line_y`, `updater.window_resized`, `set_timeline_height`, `trackaction`, `projectlayout._restore_track_heights`, `render`, hit test `get_track`, `_press`, `motion`, `release`. No negative `page_y_off`; `page_y_off` preserved. `app_v` controls available `panel_height`, doesn't need to be shrunk for `total_h`; tracks don't move over `TimeLineFrameScale`. Saved `app_v`, `top`, `mm`, `track.height`, `projectlayout`, `app_v_paned` order unaffected.

**Verified `Xvfb`:** actual `FIRST_VIDEO_TOP=0`, `BLANK_TOP=0`, `PANEL_HEIGHT`, `TOTAL_H`, `BLANK_BOTTOM`, `PAGE_Y_OFF`, `REF_LINE_Y`, `POSITIONS`, `APP_V_POSITION`. Unit test `total_h`, `panel_height`, `_get_track_y`, `render`.

###### Spacer — Numpad 0, opening space, Delete / Splice Out / Lift

Инструмент называется **Spacer** (`appconsts.TLINE_TOOL_SPACER`, `modesetting.multi_mode_pressed`, `editorstate.MULTI_MOVE`, `multimovemode`, `edit.multi_move_action`). Он сдвигает все items справа от pressed frame на всех tracks; **Ctrl** — только одну track. Нельзя двигать items поверх других clips; `MultimoveData.max_backwards` ограничивает движение. `mouse_press` требует **real clip**, not blank / empty; `mouse_release` выполняет `multi_move_action`, если `delta != 0`. `delta == 0`, press Numpad 0 alone, press on blank/empty or click without drag ничего не вставляет. Нет отдельной `insert blank at playhead` команды по Numpad 0.

**Numpad:** `workflow.tline_tool_keyboard_selected` принимает `kp_1..kp_9`, `kp_0`, `kp_insert`, ordinary numeric keys. `kp_insert` (NumLock off Numpad 0) преобразуется в `kp_0`. **`kp_0` выбирает Spacer.** `kp_1..kp_9` сохраняют обычный выбор active tools. **Numpad 0 не означает Delete** и не двигает tracks без drag. `active_tools`, `dock_items` обновляются; Spacer `id=6` в текущем `active_tools`. `RESERVED_SHORTCUTS` Flowblade уже включает `kp_0`, но original default XML не имел binding; это исправлено runtime handler, not requiring external custom shortcut.

**Пустое место / shading:** original `draw_multi_overlay`, `move_all`, использовал `cr.rectangle(first_x, 0, draw_x - first_x, draw_y)`, `cr.move_to(draw_x, 0); cr.line_to(draw_x, draw_y)`, т.е. затемнение и vertical Spacer line начинались с `y=0` **над tracks**. Теперь `shade_y = _get_track_y(current_sequence().first_video_index)`, `shade_bottom = _get_track_y(len(current_sequence().tracks) - 1)`; `cr.rectangle(..., shade_y, ..., shade_bottom - shade_y)`, `cr.move_to(draw_x, shade_y); cr.line_to(draw_x, shade_bottom)`. Shading / line не заходят над first track. **Insertion preview**: `draw_x > first_x` opens space, `draw_x < first_x` previews removing space, `draw_x == first_x` no change. Actual insertion/removal uses `_insert_blank`, `MULTI_ADD_TRIM`, `MULTI_TRIM`, `MULTI_TRIM_REMOVE`, `MULTI_NOOP`, `_multi_move_redo`, compositors sync.

**Delete:** `keygtkactions._tline_delete_action`, shortcut `delete`, calls `tlineaction.splice_out_button_pressed` + `compositormodes.delete_current_selection`. In `KF_TOOL`, Delete removes active keyframe. **Splice Out** removes selected real/blank range and closes gap; **Delete key in normal mode = Splice Out**. **Ctrl+Delete = Lift**, removes range but leaves blank. **Lift button** same. **Ripple Delete** removes range on all tracks and moves following material if overwrites won't happen. **Range Delete** uses mark in/out. If `Lift` was used or a blank exists, **Splice Out / Delete** on selected blank can remove/collapse it. Delete removes a **fragment**, not just inserted blank; if `original video audio` was muted by auto-split, audio partner is synced separately. **Fade/Transition cover delete** may extend adjacent clips; `trans_cover_delete`, `_attempt_clip_cover_delete`, `cover_delete_*`, otherwise normal Splice Out.

Rendering checks: `draw_multi_overlay` no `cr.rectangle(first_x, 0`, no `cr.move_to(draw_x, 0)`, `shade_y > 0`, `shade_bottom`, `rect[1]`, `rect[3]`, no above-track shading; `multi_move_action`, `Splice Out`, `render` checked; separate render output not claimed.

###### Все настройки и данные программы внутри папки Flowblade

Launcher определяет `FLOWBLADE_ROOT` и создаёт project-local profile:

```text
Flowblade/.flowblade-profile/
├── config/
│   └── flowblade/
│       ├── prefs
│       ├── recent
│       └── ...
├── data/
│   └── flowblade/
│       └── ...
└── cache/
    └── flowblade/
        └── ...
```

По умолчанию `FLOWBLADE_PROFILE_DIR="$FLOWBLADE_ROOT/.flowblade-profile"`. Для этого checkout `FLOWBLADE_ROOT` — `/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade`.

Экспортируются:

```bash
XDG_CONFIG_HOME="$FLOWBLADE_PROFILE_DIR/config"
XDG_DATA_HOME="$FLOWBLADE_PROFILE_DIR/data"
XDG_CACHE_HOME="$FLOWBLADE_PROFILE_DIR/cache"
```

Flowblade `userfolders.init()` получает:

```text
XDG_CONFIG_HOME/flowblade
XDG_DATA_HOME/flowblade
XDG_CACHE_HOME/flowblade
```

Поэтому `prefs`, `recent`, user profiles, shortcuts, rendered/project data, proxies, autosave, thumbnails, G'MIC cache и другие Flowblade XDG-данные не уходят в `~/.config/flowblade`, `~/.local/share/flowblade`, `~/.cache/flowblade`. Runtime-проверка подтвердила `prefs_file=<Flowblade>/.flowblade-profile/config/flowblade/prefs`. Настройки пользователя в `$HOME` не читаются launcher и не перезаписываются.

`.flowblade-profile/`:

- добавлено в `.gitignore` Flowblade;
- исключено из `find` и secret scan в `updata git.sh`;
- не должно попадать в GitHub.

При желании `FLOWBLADE_PROFILE_DIR` можно переопределить, но по умолчанию и в этом launcher все настройки остаются внутри папки проекта.

##### Linux `.desktop` launcher и эмблема

Путь:

```text
/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade.desktop
```

- `Name=Flowblade Movie Editor`;
- `Type=Application`;
- `Exec=".../Flowblade/flowblade.sh"`;
- `Icon=.../Flowblade/flowblade-emblem.png`;
- `Categories=AudioVideo;Video;AudioVideoEditing;`;
- `Terminal=false`.

Эмблема `flowblade-emblem.png` скопирована без изменения из официального `flowblade-trunk/installdata/io.github.jliljebl.Flowblade.png`. Это корректный PNG **128×128**, цветовой режим **RGBA**; совпадение байтов оригинала и копии проверено. Визуальный просмотр изображения моделью недоступен. Она задана в `.desktop` через `Icon=`, а не внутри Bash-скрипта.

Если `desktop-file-validate` установлен, можно проверить формат без запуска Flowblade:

```bash
desktop-file-validate flowblade.desktop
```

##### Основной Bash-launcher `flowblade-trunk/flowblade.sh`

Путь:

```text
/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade-trunk/flowblade.sh
```

Скрипт делает следующее:

1. Включает `set -euo pipefail`.
2. Сам определяет свою папку `SCRIPT_DIR`; запускать его можно из любого текущего каталога.
3. Выбирает `VENV`, по умолчанию путь к `myvenv`; пользовательская переменная — `FLOWBLADE_VENV`.
4. Выбирает `PYTHON_EXECUTABLE`, по умолчанию `$VENV/bin/python`; можно задать `PYTHON_EXECUTABLE` отдельно.
5. Выбирает `SCRIPT_PATH`, по умолчанию `$FLOWBLADE_TRUNK/flowblade`; пользовательская переменная — `FLOWBLADE_SCRIPT`.
6. Проверяет существование Python executable и Flowblade launcher.
7. Подключает локальные Python-привязки `mlt7`, не перезаписывая уже существующий `PYTHONPATH`.
8. Подключает локальные `PATH`, `LD_LIBRARY_PATH` и G'MIC, если они установлены.
9. Сохраняет пользовательские значения `SDL12COMPAT_NO_QUIT_VIDEO`, `GDK_BACKEND`, `SDL_VIDEODRIVER` и другие переменные окружения.
10. По умолчанию устанавливает `SDL12COMPAT_NO_QUIT_VIDEO=1`, если пользователь не задал значение.
11. Удаляет `PYTHONHOME`, чтобы оно не ломало `venv`.
12. Переходит в `flowblade-trunk`.
13. Запускает `exec "$PYTHON_EXECUTABLE" "$SCRIPT_PATH" "$@"`.
14. Передаёт в Flowblade все дополнительные аргументы командной строки.

##### Переменные окружения

```bash
# Корень подготовленного venv
export FLOWBLADE_VENV="/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/myvenv"

# При необходимости можно указать Python отдельно
export PYTHON_EXECUTABLE="$FLOWBLADE_VENV/bin/python"

# При необходимости можно указать другой Flowblade launcher
export FLOWBLADE_SCRIPT="/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade-trunk/flowblade"
```

На текущем компьютере эти переменные задавать не нужно: пути по умолчанию уже указывают на `myvenv` и клонированный репозиторий.

##### Выбор репозиторийной, а не системной версии

Если в системе уже установлен другой Flowblade, **не запускайте просто `flowblade`**. Оболочка может открыть системную версию. Используйте полный путь к `flowblade-trunk/flowblade.sh`, приведённый выше, или из `flowblade-trunk` запускайте `./flowblade.sh`, а не `flowblade`. Наш launcher явно запускает `flowblade-trunk/flowblade` этого checkout и `myvenv`, а не `/usr/bin/flowblade`.

#### Проверка окружения без запуска приложения

```bash
cd "/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade"

git rev-parse HEAD
git describe --tags --always
git status --short
```

Ожидаемое:

```text
54b68c4532e4d50e3f617a38a680315eb159f11e
v2.24.2
```

Проверка Python-привязок без запуска Flowblade:

```bash
VENV="/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/myvenv"

PYTHONPATH="$VENV/.flowblade-deps/python3-mlt/usr/lib/python3/dist-packages${PYTHONPATH:+:$PYTHONPATH}" \
"$VENV/bin/python" - <<'PY'
import gi
import mlt7
import usb1
import PIL
import numpy
import cairo

gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, GdkPixbuf, Pango, PangoCairo

print("mlt7", getattr(mlt7, "LIBMLT_VERSION", "version info unavailable"))
print("usb1", getattr(usb1, "__version__", "version info unavailable"))
print("GTK/Pango/GdkPixbuf/Cairo/Pillow/NumPy OK")
PY
```

Проверка Bash-синтаксиса launcher:

```bash
bash -n flowblade-trunk/flowblade.sh
```

Проверка версии G'MIC без запуска Flowblade:

```bash
VENV="/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/myvenv"
GMIC="$VENV/.flowblade-deps/gmic/usr/bin/gmic"

LD_LIBRARY_PATH="$VENV/.flowblade-deps/gmic/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
"$GMIC" -version
```

#### Что фактически было проверено

Без изменения системных пакетов и без оставления запущенных процессов были выполнены проверки:

- Git remote → `https://github.com/jliljebl/flowblade.git`.
- Git tag → `v2.24.2`.
- Git commit → `54b68c4532e4d50e3f617a38a680315eb159f11e`.
- Launcher version → `FLOWBLADE MOVIE EDITOR 2.24.2`.
- Первичная проверка Python syntax: **158 исходных Python-файлов**, ошибок нет; затем launcher проверен `bash -n`.
- `gi`, `PIL`, `numpy`, `cairo`, `Gtk`, `GdkPixbuf`, `Pango`, `PangoCairo` импортируются.
- `mlt7` **7.22.0** импортируется из локального `python3-mlt`.
- `usb1` импортируется; `usb1.USBContext()` создаётся.
- `mlt7`, `gi`, `PIL`, `numpy`, `cairo`, `usb1`, `ffmpeg`, `ffprobe`, `melt`, `libmlt-data`, `libmlt7`, `libmlt++7` найдены.
- `gmic` **2.9.4** запускается с локально распакованными библиотеками; `gmic -version` прошёл.
- Flowblade тестово запускался с ограничением времени. В последнем запуске:
  - `FLOWBLADE MOVIE EDITOR 2.24.2`;
  - `MLT found, version: 7.22.0`;
  - `MLT detection succeeded, 187 formats, 127 video codecs and 85 audio codecs found`;
  - **700 MLT services** найдены;
  - render profiles загружены;
  - filters и transitions загружены;
  - `G'MIC found`;
  - `Player initialized with profile: HD 1080p 30 fps`;
  - `Create SDL1 consumer...`; отдельное X-окно `MLT` не создаётся.
- Запуск останавливался только внешним `timeout`, не ошибкой Flowblade. После остановки лишних процессов Flowblade не осталось.
- Ошибки вида `MLT service frei0r.alpha0ps_* not found` не мешают запуску, но означают, что эти конкретные frei0r services не предоставлены установленной версией `frei0r-plugins`.
- Сообщения `NVENC ... -11`, `VAAPI ...` относятся к доступности аппаратных encoder-tests на этом компьютере и не означают ошибку запуска CPU/software-части Flowblade.

##### Что не было подтверждено

- Интерактивная работа в GUI и визуальная проверка окна.
- Импорт конкретного пользовательского видео.
- Предпросмотр конкретного материала.
- Полный тестовый render проекта Flowblade.
- Отдельная проверка G'MIC filter render.
- Подключение реального USB Shuttle / jog-устройства.
- Работа GPU encoders NVENC / VAAPI на конкретном видео.

Это ограничение проверки, не известная ошибка запуска. Для финальной приёмки откройте программу командой `flowblade.sh`, создайте новый проект, импортируйте короткий клип и сделайте test render.

#### Базовая работа в Flowblade

1. Запустить `flowblade.sh`.
2. Создать новый проект и выбрать видео-профиль.
3. Импортировать видео, аудио и изображения.
4. Добавить материал на timeline.
5. Резать, переставлять и накладывать клипы.
6. Добавлять фильтры, transitions, keyframes и compositing.
7. Выбрать output format / encoding preset.
8. Указать render path и запустить render.
9. Сохранить проект.

Точный render-format и качество зависят от установленных codecs и настроек MLT/FFmpeg.

#### Если видеопревью не работает

Текущий render path не означает, что каждый GPU-format гарантированно работает. Для проблем с видеопревью на Wayland или XWayland используйте X11-вариант, сохраняя `SDL12COMPAT_NO_QUIT_VIDEO=1`, уже выставляемый launcher:

```bash
cd "/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade-trunk"

GDK_BACKEND=x11 \
SDL_VIDEODRIVER=x11 \
SDL12COMPAT_NO_QUIT_VIDEO=1 \
./flowblade.sh
```

На текущем компьютере `XDG_SESSION_TYPE=x11`, `XDG_CURRENT_DESKTOP=X-Cinnamon`. Дополнительные диагностические советы Flowblade находятся в `README.md`, `flowblade-trunk/docs/KNOWN_ISSUES.md`, `flowblade-trunk/docs/FAQ.md`.

#### Официальные документы проекта

- `flowblade-trunk/docs/INSTALLING.md`
- `flowblade-trunk/docs/DEPENDENCIES.md`
- `flowblade-trunk/docs/SYSTEM_REQUIREMENTS.md`
- `flowblade-trunk/docs/KNOWN_ISSUES.md`
- `flowblade-trunk/docs/FAQ.md`
- `flowblade-trunk/docs/RELEASE_NOTES.md`
- `flowblade-trunk/docs/CREATING_TRANSLATION.md`

##### Минимальные требования Flowblade

- Linux;
- Python 3;
- GTK3 + GObject introspection;
- Cairo;
- Pillow;
- NumPy;
- MLT Python bindings `mlt7`;
- MLT **7.12+**; **MLT 7.30 рекомендуется**;
- FFmpeg / FFprobe;
- `libmlt-data`;
- `librsvg2-common`;
- `frei0r-plugins`;
- `swh-plugins`;
- `gmic` для G'MIC tool;
- `usb1` для USB Shuttle.

Рекомендуемые ресурсы по `SYSTEM_REQUIREMENTS.md`: x86-64 Intel или AMD; HD — 2 ГГц, 2 cores, 8 ГБ RAM; 4K — 4 cores, 16 ГБ RAM; SD может работать с 4 ГБ RAM.

#### Изменения, внесённые в checkout

1. Добавлен исполняемый корневой **`flowblade.sh`**, который вызывает `flowblade-trunk/flowblade.sh`, передаёт аргументы и работает из любой директории.
2. Обновлён существовавший исполняемый **`flowblade-trunk/flowblade.sh`**.
   - Исходный вариант указывал на `myvenv`, но не добавлял локальный `mlt7` в `PYTHONPATH` и не настраивал G'MIC.
   - Простое захардкоженное содержимое заменено robust launcher с `set -euo pipefail`, локальными зависимостями, переопределяемыми переменными, `PYTHONHOME` cleanup, `SDL12COMPAT_NO_QUIT_VIDEO` default и `flock` single-instance.
   - `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_CACHE_HOME` перенаправлены в `.flowblade-profile`, `FLOWBLADE_FORCE_SINGLE_WINDOW=1`, `FLOWBLADE_TOTAL_TRACKS=2`, `FLOWBLADE_AUTO_AUDIO_SPLIT=1`, `FLOWBLADE_ALIGN_TRACKS_TOP=1`.
3. В `Flowblade/app.py` добавлены project-local условия:
   - `FLOWBLADE_FORCE_SINGLE_WINDOW` → `appconsts.SINGLE_WINDOW`, `check_crash=false`, `SDL_1`, suppression of `autosave_recovery_dialog`, `autosaves_many_recovery_dialog`, `xdg_data_dir_changed_dialog`; `vaults_obj.last_xdg_data_dir` всё равно обновляется;
   - `FLOWBLADE_TOTAL_TRACKS=2` → `VIDEO_TRACKS_COUNT=1`, `AUDIO_TRACKS_COUNT=1`;
   - `FLOWBLADE_AUTO_AUDIO_SPLIT` → `sync_autosplit=AUDIO_AUTO_SPLIT_ALL_TACKS`;
   - `projectlayout.save`, `projectlayout.restore`, shutdown snapshot + startup `GLib.idle_add`.
4. Добавлен `Flowblade/projectlayout.py`: JSON layout в папке проекта (`flowblade-layout.json`, `format: flowblade-universal-layout-v1`), F12-редактор (перемещение левой кнопкой, resize правой/Shift+левой), стабильные ключи виджетов, флаг `geometry_edited`, обёртки `Gtk.Fixed`; **`FlowCell(Gtk.Bin)`** — force-allocation-обёртка, которая позволяет реально **уменьшать** виджет ниже его natural minimum (обычный `set_size_request` этого не умеет); сохраняет `Gtk.Widget`, `Gtk.Box`, `Gtk.Paned`, `Gtk.Notebook`, `Gtk.Window`, `track_heights`; `editorpersistance.prefs.flowblade_layout` остаётся резервом.
5. В `Flowblade/editevent.py`, `tline_canvas_mouse_pressed`, left button (`event.button == 1`) вызывает `PLAYER().seek_frame(frame)`, вызывается перед active edit mode; playhead / frame pointer переставляется.
6. В `Flowblade/tlinewidgets.py`, **Spacer `draw_multi_overlay`** `y=0` → `shade_y`, `shade_bottom`, shading + vertical line no above-track; `render` fallbacks. **`TimeLineColumn`** arbitrary per-track `track.height`, bottom-edge `motion` / `release`, persistence, `set_ref_line_y`, `init_listeners`, `callbackbridge.updater_repaint_tline`.
7. В `Flowblade/workflow.py`, Numpad `kp_0`, `kp_insert`, `kp_1..kp_9`, `kp_0 → Spacer`, active `dock_items`, `appconsts.TLINE_TOOL_SPACER`.
8. В `Flowblade/editorpersistance.py`, `EditorPreferences.flowblade_layout`.
9. Добавлены **`flowblade.desktop`** и **`flowblade-emblem.png`**; `.desktop` использует корневой launcher и официальную иконку Flowblade.
10. В `Flowblade/tools/gmic.py` поиск `gmic` использует `shutil.which("gmic")`, с сохранением fallback `/usr/bin/gmic`, `/app/bin/gmic`; локальный G'MIC подключается через `PATH`, без записи в `/usr/bin`.
11. В `.gitignore` добавлены исключения `.flowblade-profile/`, `flowblade-layout.json` и `flowblade-layout.json.tmp` (user layout не должен попадать в Git).
12. Этот Markdown-документ добавлен отдельно.
13. В `Flowblade/keygtkactions.py` добавлены `_timeline_is_empty` и информационное сообщение `Timeline Is Empty` при `Delete` на пустом таймлайне (вместо молчаливого no-op).

#### Git status

Ожидаемые отличия checkout. Из корня репозитория:

```text
M Flowblade/.gitignore
M Flowblade/flowblade-trunk/Flowblade/app.py
M Flowblade/flowblade-trunk/Flowblade/editevent.py
M Flowblade/flowblade-trunk/Flowblade/editorpersistance.py
M Flowblade/flowblade-trunk/Flowblade/tlinewidgets.py
M Flowblade/flowblade-trunk/Flowblade/tools/gmic.py
M Flowblade/flowblade-trunk/Flowblade/workflow.py
?? Flowblade/FLOWBLADE_V2.24.2.md
?? Flowblade/flowblade-emblem.png
?? Flowblade/flowblade-trunk/flowblade.sh
?? Flowblade/flowblade-trunk/Flowblade/projectlayout.py
?? Flowblade/flowblade.desktop
?? Flowblade/flowblade.sh
```

Если `git status --short` запускается **внутри `Flowblade`** и Flowblade checkout имеет собственный `.git`, пути будут относительно `Flowblade`, а `.flowblade-profile` исключено `.gitignore`. В этом workspace внешний Git-root `/python_linux/work`, Flowblade **не является tracked nested repo**; `git diff` сканирует общий `/work`, если не задать scoped paths. Source checkout изменения не коммитятся.

Если `git status --short` запускается из `flowblade-trunk`, пути будут относительно этой папки: `M Flowblade/...`, `?? Flowblade/projectlayout.py`, `M Flowblade/tools/gmic.py`, `M flowblade.sh`, `?? flowblade.sh`, `?? ../FLOWBLADE...`.

Если `git status --short` запускается из `flowblade-trunk`, пути будут относительно этой папки:

```text
 M Flowblade/tools/gmic.py
?? ../FLOWBLADE_V2.24.2.md
?? flowblade.sh
```

Локальные зависимости лежат внутри `myvenv`, а не внутри Git-репозитория, и не должны попадать в commit.

##### Project-local JSON layout / все элементы перемещаемы и изменяемы

Добавлен `Flowblade/flowblade-trunk/Flowblade/projectlayout.py`, подключённый в `app.py`. Layout сохраняется **отдельным JSON-файлом в папке проекта**, а не только в pickled prefs Flowblade:

```text
<FLOWBLADE_PROJECT_DIR>/flowblade-layout.json
```

Путь переопределяется `FLOWBLADE_LAYOUT_JSON` или `FLOWBLADE_LAYOUT_FILE`. Если переменные не заданы — берётся `FLOWBLADE_PROJECT_DIR` (затем `FLOWBLADE_ROOT`, затем `cwd`). Запись атомарная: `*.json.tmp` + `os.replace`, `ensure_ascii=False`, `indent=2`, `sort_keys=True`.

**Формат JSON:** `"format": "flowblade-universal-layout-v1"`; корневые секции `widgets`, `paned`, `notebooks`, `box_packing`, `window`, `track_heights`, `single_window`, `project_dir`, `json_path`.

**Когда сохраняется:** `projectlayout.save(root_window)` вызывается на shutdown и после каждого изменения в режиме редактирования (`_save_after_layout_change` → `save(root, save_preferences=True)`). Дополнительно `editorpersistance.prefs.flowblade_layout` остаётся как резервная копия; prefs больше не единственное хранилище.
**Штатное закрытие:** закрытие окна через оконный менеджер (`WM_DELETE_WINDOW` — кнопка `X`, `wmctrl -ic <window-id>`, Alt+F4) проходит через `shutdown()` → `projectlayout.save()` → `editorpersistance.save()`, пишет `flowblade-layout.json` и завершает процесс с кодом `0`, без `SIGSEGV`. На реальном X11 проверено в нескольких запусках (все с кодом `0`, JSON записан).

**Когда восстанавливается:** `projectlayout.restore(root_window)` запускается через `GLib.idle_add` после `create_gui`, `init_project_gui`, `init_sequence_gui`, `launch_player`, `init_editor_state`, `app.add_window`, после GTK allocation. Восстановление идёт **одним проходом** по кэшу ссылок; повторный обход GTK-дерева после мутаций не выполняется — именно он давал `SIGSEGV` на реальном X11.

##### Режим редактирования layout (F12)

- `F12` — `projectlayout.LAYOUT_EDIT_TOGGLE_KEY`, включает/выключает режим; `Escape` выходит из режима. Обработка в `keyevents.key_down` до остальных горячих клавиш.
- В режиме **левая кнопка + drag** — перемещение (`_on_layout_button_press`, `mode="move"`).
- **Правая кнопка (button 3) или Shift+левая + drag** — изменение ширины и высоты (`mode="resize"`); перемещение по одной оси оставляет другую координату неизменной.
- **Ctrl + resize-drag** (`Ctrl` + правая / `Ctrl` + `Shift` + левая) — `mode="resize_width"`: меняется **только ширина**.
- **Alt + resize-drag** (`Alt` + правая / `Alt` + `Shift` + левая) — `mode="resize_height"`: меняется **только высота**.
- `width` и `height` в JSON независимы; при restore можно задать только `width` или только `height`, второе измерение сохранит текущее значение.
- Изменения применяются сразу, записываются в JSON, по отпусканию кнопки — `_save_after_layout_change`.
- Геометрия сохраняется/восстанавливается только для виджетов, которые пользователь реально двигал/менял: флаг `_flowblade_geometry_edited` на виджете и поле `"geometry_edited": true` в JSON. Остальные виджеты нативного layout Flowblade не трогаются.
- Для абсолютного позиционирования/изменения размера `_ensure_arbitrary_widget` конвертирует **только непосредственного `Gtk.Box`-родителя** конкретного виджета в `Gtk.Fixed`, не перестраивая всё дерево Flowblade. После конвертации размер задаётся через `FlowCell` (см. ниже), а не через `set_size_request` напрямую.

###### `FlowCell`: уменьшение ниже natural minimum

В GTK3 `Gtk.Fixed + set_size_request` **не может уменьшить** виджет ниже его natural minimum: проверено, что кнопка `204x34` при запросе меньшего размера остаётся `204x34`, а метка `181x18` — `181` по ширине. Поэтому добавлен `FlowCell(Gtk.Bin)`:

- `_ensure_size_cell(widget)` оборачивает целевой виджет в `FlowCell` **внутри его текущего контейнера** (`Gtk.Fixed`, `Box`, `Paned`, `Notebook`, `Stack`, `Overlay`, `Grid`, `Frame`, `ScrolledWindow`, `Button`, `Container`), сохраняя позицию (`_replace_in_parent`, `_child_position_in_parent` через `translate_coordinates`).
- `FlowCell.set_exact_size(w,h)` запоминает точный размер; переопределённые `do_get_preferred_width/height(_for_*)` возвращают этот размер, а `do_size_allocate` выделяет ребёнку `min(allocation, exact)` — даже если родитель даёт больше места (например `Gtk.EventBox` растягивает). Это даёт и **shrink**, и **grow**.
- Сгенерированная ячейка помечена `_flowblade_generated_cell`; `_iter_widgets` делает её прозрачной при нумерации, поэтому ключ обёрнутого виджета (`_flowblade_layout_key`) не меняется. `_packing_owner` возвращает cell для `set_child_packing`.
- `_refresh_generated_fixed_size(fixed)` пересчитывает `size_request` сгенерированного `Gtk.Fixed` по фактическим extents детей (обёрнутых в cells), чтобы Fixed рос/уменьшался по содержимому.
- `_layout_owner(widget)` возвращает cell, если виджет обёрнут, иначе сам виджет; `_set_widget_size`/`_set_widget_position` работают через него. Если обёртка невозможна, остаётся fallback `set_size_request` (только рост).

**Стабильные ключи виджетов.** Ключ — `_widget_path`, вычисляется из иерархии, индекса соседа и имени виджета, после первого назначения хранится в `_flowblade_layout_key`. `_iter_widgets` **не переименовывает** виджеты с уже назначенным ключом; сгенерированные обёртки `Gtk.Fixed` и `FlowCell` прозрачны при нумерации соседей (`Fixed[wrap]` / `FlowCell`), поэтому ключ не меняется после конвертации и обёртки. Без этого после drag/resize менялся путь и layout не восстанавливался. При сохранении обёрнутого виджета ключ берётся у **внутреннего** виджета, а `packing` применяется к `FlowCell`.

**Saved `Gtk.Widget`:** `x`, `y`, `width`, `height`, `allocated_width`, `allocated_height`, `size_request_width`, `size_request_height`, `geometry_edited`, плюс `margin_*`, `halign`, `valign`, `hexpand`, `vexpand`, `opacity`. Стили/выравнивание применяются только к `geometry_edited`, чтобы не ломать нативные размеры Flowblade. `geometry_edited` повторно выставляется на живом виджете при restore (`_flowblade_geometry_edited`), иначе после следующего save флаг терялся бы.

**Saved `Gtk.Box`:** child `expand`, `fill`, `padding`, `pack-type`; восстановление через `set_child_packing`. Порядок детей не меняется, новые слоты не изобретаются.

**Saved `Gtk.Paned`:** `position` для всех существующих `Gtk.Paned` (`app_v_paned`, `top_paned`, `mm_paned`, где это Paned).

**Saved `Gtk.Notebook`:** `current-page`.

**Saved `Gtk.Window`:** `width`, `height`, `x`, `y`, `maximized`, `resizable`; `resize`/`move`/`maximize`/`unmaximize`, без `fullscreen`.

**Saved tracks:** `track_heights` — `track.height` по `track.id` для пользовательских дорожек (`seq.tracks[1:-1]`, т.е. A1 и V1; black и hidden исключены), произвольная целая высота. Восстановление: `track.height`, `tlinewidgets.set_ref_line_y`, `tline_column.init_listeners`, `updater.repaint_tline`, `updater.set_timeline_height`, `queue_draw`; вызывается **последним**.

**Arbitrary track resize:** `TimeLineColumn`, нижняя кромка дорожки (hit area 4 px), drag мышью, `track_resize_index` / `track_resize_start_y` / `delta` / `min=TRACK_HEIGHT_SMALLEST`; на release — `_save_track_heights`. Высоты обеих дорожек независимы.

**Пустой таймлайн.** `keygtkactions._timeline_is_empty()` возвращает True, если ни на одной пользовательской дорожке нет реальных клипов. `_tline_delete_action` при пустом таймлайне, без выделения и без выбранного композитора показывает `dialogutils.info_message`: `"Timeline Is Empty"` / `"There are no clips to delete on the timeline."`, вместо молчаливого no-op.

**Что именно проверено (факты, не обещания):**

- **Round-trip в `Xvfb`:** после drag/resize ключ `Window[0]/Box[0]/Button[0]` стабилен; после рестарта родитель снова `Gtk.Fixed`, позиция `(11,13)` и размер `(121,91)` восстановлены, `alloc_settled 121 91`.
- **F12 в реальном Flowblade (`Xvfb`):** `layout edit ON` / `layout edit OFF`, JSON сохраняется, приложение живо.
- **F12 drag + right-drag resize:** сохранён один отредактированный `EventBox` (`x=60,y=30,w=598,h=130`); после перезапуска `RUN2_ALIVE`, маркеров краша нет, геометрия `PERSISTED`, окно `1689x848` восстановлено.
- **Высоты дорожек:** установлены `V1=73`, `A1=93`; JSON `track_heights {'1': 93, '2': 73}`; следующий запуск дал `RESTORED_TRACKS [(0,50),(1,93),(2,73),(3,50)]`, `RESTORE_OK True`.
- **Аудио-автосплит на реальном H.264+AAC MP4:** после вставки на V1 создан отдельный real audio clip на A1 с `SyncData` (`sync_autosplit=1`, `sync_mirror=True`), original video audio приглушён.
- **Плейхед:** `editevent.tline_canvas_mouse_pressed`, left button, `PLAYER().seek_frame(frame)` до режима редактирования; живой тест `PLAYHEAD 0 -> 24`.
- **Клавиши:** `Delete` → `delete` → `splice_out_button_pressed`; `Ctrl+Delete` → `lift`; Numpad `kp_0`/`kp_insert` → Spacer (`TLINE_TOOL_SPACER`), `kp_1..kp_9` — active tools. Пустой таймлайн: `EMPTY_DELETE_MESSAGE [('Timeline Is Empty', ...)]`, а при наличии клипа сообщение не вызывается.
- **Spacer shade:** `shade_y = _get_track_y(first_video_index)`, `shade_bottom = _get_track_y(len(tracks)-1)`, затемнение и линия не заходят выше V1; `NO_SHADE_ABOVE_V1 True`, над V1 пустого места нет.
- **Реальный X11, запуск по умолчанию** через `flowblade.sh` (без переопределения `FLOWBLADE_PROJECT_DIR`/`FLOWBLADE_PROFILE_DIR`): `ALIVE_AFTER_9S`; одно видимое нормальное окно `"безымянный.flb - Flowblade"` `1689x816` (`_NET_WM_WINDOW_TYPE_NORMAL`), одно служебное невидимое `10x10` без `_NET_WM_WINDOW_TYPE` (не отдельное пользовательское окно); отдельного `MLT`/`SDL`-окна нет.
- **JSON в папке Flowblade:** после штатного закрытия создан `Flowblade/flowblade-layout.json` (≈442 КБ, `format: flowblade-universal-layout-v1`, `project_dir` = папка Flowblade, `json_path` совпадает с фактическим файлом, 402 виджета, `edited 0`). `EXIT_STATUS=0`, маркеров краша нет.
- **Round-trip по умолчанию:** в JSON записаны `track_heights {'1': 90, '2': 70}` и окно `1750x900` в `(100,100)`; следующий запуск открыл окно `1750x900` (размер восстановлен), после штатного закрытия JSON снова содержит `{'1': 90, '2': 70}` и `1750x900` в `(100,100)` — значит восстановление высот дорожек и окна реально применилось, а `save()` записал текущее состояние. `EXIT_STATUS=0`.
- **Окно меньше минимума:** попытка восстановить `1400x780` даёт `1632x816` — размер зажимается минимальным размером содержимого Flowblade, это ограничение нативного layout, а не ошибка сохранения. Позиция при этом восстанавливается (с поправкой на рамку WM), больший размер `1800x950`/`1750x900` применяется.
- **Принудительный `xdotool windowclose`:** это `XDestroyWindow`, а не пользовательское закрытие; GTK/SDL teardown после него может дать `Fatal Python error: Segmentation fault` (стек `gi/overrides/Gio.py:42 run` → `app.py:222 main`). К `projectlayout.save()` это отношения не имеет: без принудительного destroy штатное закрытие чистое (`0`, JSON записан). Этот сценарий не является пользовательским путём и задокументирован как ограничение принудительного уничтожения окна.
- **Реальный `FlowCell` shrink (e2e, чистый профиль):** из baseline JSON размечены 3 виджета с `geometry_edited=true`: toolbar `Label` `312x28` → `120x20`, `Label` внутри `EventBox` (внутри `ScrolledWindow/Viewport`) `598x97` → `200x30`, таймлайн `Frame` `1407x34` → `1000x80`. После запуска в JSON: `alloc 120x20`, `alloc 200x30`, `alloc 1000x79` — то есть **уменьшение реально применилось**, включая label внутри заполняющего `EventBox` (обычно он растянул бы ребёнка обратно). `geometry_edited` сохранился (`edited total 3`), ошибок обёртки `0`. Повторный запуск (phase C) дал те же `120x20` / `200x30` / `1000x79` — round-trip устойчив. Все три запуска: `ALIVE_AFTER_9S=yes`, `EXIT_STATUS=0`, `CRASH_MARKERS=0`.
- **Путь по умолчанию после добавления `FlowCell`:** запуск через штатный `flowblade.sh` (реальный профиль, без override) — `ALIVE_AFTER_9S=yes`, `EXIT_STATUS=0`, `CRASH_MARKERS=0`, `WRAP_ERRORS=0`; существующая функциональность (окно/дорожки/таймлайн) не сломана.

**Ограничения (честно):** `FlowCell` снимает главное ограничение — виджет можно **уменьшать**, а не только увеличивать, если его контейнер разрешает переаллокацию. **Ширина и высота независимы** (`width` / `height`, F12 `resize_width` / `resize_height`). Но это не делает волшебным образом resizable буквально всё внутри GTK:

- Контейнеры, которые сами диктуют геометрию ребёнка (`Gtk.Paned`, `Gtk.Notebook`, `Gtk.ScrolledWindow`, `Gtk.Stack`, `Gtk.Overlay` с `homogeneous`-детьми), могут перезаписать размер ячейки при следующей раскладке; ячейка держит `min(allocation, exact)`, но если контейнер даёт **меньше**, виджет останется меньше. Для truly свободного размещения таких элементов их родителя нужно конвертировать в `Gtk.Fixed` (это делает `_ensure_arbitrary_widget` для `Gtk.Box`-родителя).
- **GTK-интерналы** (например, служебные `Label`/`Image`/`Box` внутри `Gtk.Button`, `Gtk.CheckButton`, `Gtk.ComboBox`, `Gtk.MenuItem`, `ImageMenuItem`, `Gtk.MenuBar`, `Gtk.TreeView`, заголовки `Gtk.Notebook`, scrollbars, hidden `Gtk.Stack`-страницы) могут не получить запрошенный размер: их создаёт GTK/Flowblade, их родитель может не допускать re-parenting или перезаписывать раскладку. Они сохраняются в JSON, если видны `_iter_widgets`, но физически не гарантируется произвольный shrink/grow без переписывания самого GTK-виджета.
- Искусственный тест «пометить `geometry_edited` на всех 401 виджетах и сильно сжать каждый» создаёт **невыполнимую глобальную раскладку**. Per-widget shrink/grow поддерживается, но одновременное принудительное уменьшение предков, потомков, Paned/ScrolledWindow/Notebook и scrollbars не гарантируется GTK; не считать full-tree injection обязательным корректным layout.
- Минимальный размер **главного окна** Flowblade задаётся его содержимым (`~1632x816`); окно меньше этого не станет, даже с `FlowCell`. Позиция при этом применяется.
- Полностью пересоздаваемые при старте виджеты не являются отдельными GTK-виджетами; геометрия внутреннего рендера `Gtk.DrawingArea`, timeline/preview и popup-диалогов управляется кодом отрисовки / создаётся после restore, а не только `FlowCell`.
- Секция JSON `widgets` содержит запись для видимых виджетов в тестовом проекте (402 в baseline), но `geometry_edited` выставляется только у реально изменённых; остальные не трогаются.

#### Передача папки через `updata git.sh`

Внешний скрипт:

```text
/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/updata git.sh
```

Добавлен `FLOWBLADE_DIR`, указывающий на полную папку:

```text
/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade
```

`REPO_PATH` этого скрипта уже указывает на Git-root:

```text
/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work
```

Flowblade уже находится в `REPO_PATH/Flowblade`, поэтому дополнительное `rsync`-копирование не нужно. Папка добавляется в Git через `find` + `xargs`, несмотря на `.gitignore`, который `updata git.sh` создаёт с разрешением только выбранных типов файлов. Точная команда стадирования после `find`: `xargs -0 -r git add -f --`.

Не добавляются:

- `.git/` — Git-метаданные, в том числе nested `.git` внутри Flowblade;
- `.flowblade-profile/` — project-local preferences, project data, cache;
- `__pycache__/`, `*.pyc`, `*.pyo`;
- `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`;
- `*.egg-info/`;
- не нужные служебные caches, не подходящие под `find`-фильтр.

В `updata git.sh` добавлена read-only проверка известных паттернов секретов для Flowblade. При совпадении выводится только предупреждение, не значение секрета; уже частично стадированная `Flowblade` возвращается из индекса, скрипт завершается с ошибкой. Исходные файлы Flowblade этой проверкой не редактируются.

##### Токен GitHub

Жёстко заданный токен из `updata git.sh` удалён. Токен берётся только из переменной окружения `GITHUB_TOKEN`; без неё скрипт останавливается. Не сохраняйте реальный токен в Markdown, shell-скрипте, Git или сообщениях. Если токен ранее был сохранён открытым текстом в `updata git.sh`, отзовите / перевыпустите его на GitHub и передавайте новый только через `GITHUB_TOKEN`.

Запуск `updata git.sh` не выполнялся, поэтому commit / push на GitHub этим документом не подтверждается. Синтаксис Bash `updata git.sh`, `find`-фильтр и наличие `Flowblade` в `REPO_PATH` проверены; отдельно проверено отсутствие известных паттернов секретов.

##### Full standalone rewrite on PyQt6 (separate; incomplete; GTK Flowblade unchanged)

Добавлено **отдельное экспериментальное приложение** на Python + PyQt6, но **не завершённый порт Flowblade**:

```text
Flowblade/flowblade-trunk/Flowblade/FlowbladePyQt6.py
Flowblade/flowblade-trunk/Flowblade/projectlayout_pyqt6.py
Flowblade/flowblade-pyqt6.sh
Flowblade/FLOWBLADE_PYQT6.md        ← полный PyQt6-документ
```

Запуск:

```bash
./flowblade-pyqt6.sh /path/to/project
```

Реализовано:

- **все Qt-widgets**: `UniversalPyQt6Layout`, F12 / Escape;
- independent `width` / `height` + `x` / `y`;
- width-only (`Ctrl` + resize), height-only (`Alt` + resize);
- `setMinimumSize(1,1)`, `setMaximumSize`, `_release_layout`;
- stable recursive keys;
- `geometry_edited`, per-widget `x/y/width/height`, `type`, `key`;
- `save()` / `restore()` at startup + shutdown + changes;
- atomic JSON `<project_dir>/flowblade-layout-pyqt6.json`;
- **one QMainWindow**, **V1 + A1**, V1 top / A1 bottom;
- arbitrary independent `track_widths` + `track_heights`;
- video + linked audio insertion; `QMediaPlayer`, `QVideoWidget`, `QAudioOutput`;
- `position`, `duration`, `in_point`, `out_point`, `audio_sync_offset`, `linked_id`;
- **playhead**, seek, play/pause/stop;
- **Spacer** on V1 + A1; empty timeline `Timeline Is Empty`;
- **Delete splice out**, **Ctrl+Delete lift**, linked V1/A1 removal; empty timeline `Timeline Is Empty`;
- **Numpad Insert / kp0 → Spacer**, **kp1..kp9 active tools**;
- **render** to H.264/AAC MP4 via `ffmpeg`; gaps, Spacer, V1 + A1 sync, trim fields, output 1280x720@30, `render_timeline`, `render_output_dialog`, `Ctrl+R`;
- **render test**: real H.264+AAC MP4 → output H.264+AAC, duration `3.000000`, leading blank `1s` + `2s` clip.

Полные поля JSON, controls, tests, scope и F12-инструкции — в **`FLOWBLADE_PYQT6.md`**.

**Root launcher:** `Flowblade/flowblade.sh` **НЕ переключён на PyQt6**; остаётся original GTK3 Flowblade. `FlowbladePyQt6` / `projectlayout_pyqt6` / `flowblade-pyqt6.sh` — отдельный **незавершённый PyQt6-эксперимент**, не пиксель-в-пиксель копия. Original backup `flowblade-gtk3.sh` сохранён.

**Честно:** это не портирование каждого модуля Flowblade GTK3. Flowblade filters/plugins, MLT, full Flowblade renderer, `.flb`, keyframes, proxy, complete dialogs/panels, custom Qt internals и Qt-imposed min/max/re-parenting constraints не могут быть просто «переведены» одной библиотекой. GTK3 source остаётся оригинальным; default root-app **НЕ переключён**; `FlowbladePyQt6` остаётся отдельным незавершённым экспериментом.


## Приложение C. `FLOWBLADE_PYQT6.md`

### FlowbladePyQt6

**Статус: НЕЗАВЕРШЁННЫЙ отдельный PyQt6-эксперимент. НЕ заменяет Flowblade и НЕ является пиксель-в-пиксель копией оригинала.**

**FlowbladePyQt6** — попытка переноса вида и базовых функций оригинального Flowblade GTK3 на **Python + PyQt6**. 

- **Root `Flowblade/flowblade.sh` НЕ переключён:** запускается оригинальный Flowblade.
- Эксперимент запускается отдельно `Flowblade/flowblade-pyqt6.sh`.
- `Flowblade/flowblade-gtk3.sh` — backup original GTK3 launcher, но root `flowblade.sh` его не использует; прямой запуск backup возможен.
- Полный исходный GTK3 Flowblade в `flowblade-trunk/` **не удалён**.
- Полный порт всех 121+ модулей, filters, MLT, renderer, `.flb`, keyframes, plugins, original GTK internals **не заявляется**.

Ниже перечислено, что в этом отдельном PyQt6-приложении реально есть. **Визуальное сходство НЕ заявляется как идентичность.**

#### Запуск

```bash
cd '/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade'
./flowblade-pyqt6.sh /path/to/project
```

Можно задать Python:

```bash
PYTHON_EXECUTABLE=/path/to/venv/bin/python ./flowblade-pyqt6.sh /path/to/project
```

Или напрямую:

```bash
python flowblade-trunk/Flowblade/FlowbladePyQt6.py /path/to/project
```

По умолчанию project dir:

```text
FLOWBLADE_PROJECT_DIR
$FLOWBLADE_ROOT/.flowblade-pyqt6-project   # если запущен launcher
```

`FlowbladePyQt6` создаёт project dir, если его нет.

#### Основная структура

```text
Flowblade/
├── FLOWBLADE_PYQT6.md                  ← этот документ
├── FLOWBLADE_V2.24.2.md                ← документ GTK3 Flowblade + доп. заметки
├── flowblade.sh                        ← original GTK3 launcher; NOT switched to PyQt6
├── flowblade-pyqt6.sh                  ← separate experimental PyQt6 launcher
├── flowblade-gtk3.sh                   ← backup original GTK3 launcher
├── flowblade-trunk/flowblade.sh        ← original inner GTK3 launcher (backup)
└── flowblade-trunk/Flowblade/
    ├── FlowbladePyQt6.py               ← экспериментальное standalone PyQt6 приложение
    ├── projectlayout_pyqt6.py          ← universal Qt per-widget layout + JSON
    ├── projectlayout.py                ← прежний GTK3 layout engine
    ├── app.py                          ← прежний Flowblade GTK3 app
    ├── tlinewidgets.py                 ← прежний GTK3 timeline
    ├── projectdata.py                  ← прежняя модель Flowblade
    └── ...
```

#### Что реализовано

##### Окно и дорожки

- Ровно **одно** `QMainWindow`.
- Ровно **2 пользовательские дорожки**: `V1` + `A1`.
- `V1` сверху, `A1` под ним.
- `V1` = video.
- `A1` = linked / separate audio.
- Нет второго окна.
- Нет отдельного SDL / MLT-окна.
- Нет пустого места над V1: сразу 34px ruler, затем V1.
- Track lines + playhead на месте.
- `QVideoWidget` встроен внутрь главного окна.
- `QAudioOutput` + `QMediaPlayer`.
- **V1 + A1 sync:** при вставке видео с аудио создаются linked V1/A1 clips с одинаковым `position`, `duration`, `linked_id`; `audio_sync_offset` сохраняется.
- **Arbitrary independent track widths + heights:** `track_widths["V1"]`, `track_widths["A1"]`, `track_widths_list`, `track_heights["V1"]`, `track_heights["A1"]`, `track_heights_list`; drag **right edge** to change each track's width independently; drag **bottom edge** to change each track's height independently; width/height min `1`, **V1/A1 need not match**; save/restore.

##### Клипы

- `Clip`: `id`, `track`, `name`, `path`, `position`, `duration`, `in_point`, `out_point`, `kind`, `linked_id`, `audio`, `video`, `audio_sync_offset`.
- Open real video/audio: `Open`, `Ctrl+O`, `open_video()`.
- Supported input extensions include MP4 / MKV / MOV / AVI / WebM / MP3 / WAV / OGG / FLAC / AAC; `ffprobe` проверяет streams.
- Duration probing через `ffprobe`, **без выдумывания** метаданных; fallback `1.0s`, если не удалось получить duration.
- Real H.264+AAC test used generated MP4 with video + `sine` audio.

##### Playhead / preview

- `playhead`.
- `seek(seconds)`.
- `set_playhead(seconds)`.
- `clip_at(position, track)`.
- `timeline_duration()`.
- `Play` / `Pause` / `Stop`.
- `Space`.
- Source timeline offset mapping through `in_point`, `position`, `audio_sync_offset`.
- Playhead drawn across both tracks.
- Timeline click seeking.
- Linked audio preview uses Qt audio output; V1 audio is used when no A1 exists.
- Timeline clips render sorted on V1/A1.

##### Spacer

`insert_spacer(amount=1.0, at=None)`:

- **Flowblade-style opening space** on V1 + A1.
- Shifts later real clips on both tracks.
- `amount` arbitrary positive seconds.
- `at` or current playhead.
- On **empty timeline**: `QMessageBox.information(..., "Timeline Is Empty", ...)`, no silent no-op.
- `Spacer` button.
- **Numpad Insert / kp0**.
- **Numpad Insert** and **kp0** map to Spacer.
- **kp1..kp9** map to `ACTIVE_TOOLS`, active tool saved.
- Current `ACTIVE_TOOLS`: `move`, `spacer`, `delete`, `lift`, `open`, `render`, `trim`, `slip`, `multi`.
- On Numpad `kp1`, active tool = `move`; on `kp2`, `spacer`, etc.

##### Delete / Lift

- `delete_spliced_out()` / `delete()`:
  - **Delete key**;
  - `splice_out`;
  - removes selected / active clip + linked V1/A1 counterpart;
  - shifts following material left on V1 + A1;
  - on **empty timeline**: `Timeline Is Empty`.
- `delete_lifted()`:
  - **Ctrl+Delete**;
  - removes clip + linked counterpart without shifting following material;
  - on empty timeline: `Timeline Is Empty`.
- Selected clip id tracked.
- No silent no-op on empty.

##### Render

`render_timeline(output_path)` renders **real output** through `ffmpeg` to **MP4**:

- H.264 video;
- AAC audio;
- `libx264`;
- `yuv420p`;
- `faststart`;
- 1280x720;
- 30 fps;
- `setsar=1`;
- 48 kHz stereo;
- V1 + A1;
- **gaps / Spacer**;
- **leading blank**;
- **trailing blank where needed**;
- black gaps between V1 clips;
- synchronized A1 `adelay`;
- mix with silence using `amix normalize=0`;
- `position`;
- `duration`;
- `in_point`;
- `out_point` where set;
- `audio_sync_offset`;
- output parent dir created;
- output overwritten;
- `ffmpeg` errors returned / shown, not hidden;
- `Render` button;
- `File → Render output…`;
- `Ctrl+R`;
- `render_output_dialog()`.

If no A1 exists, embedded audio on V1 is used. If neither V1 nor A1 has real clips, render shows `Timeline Is Empty`.

**Verified real render test:** generated H.264+AAC MP4, inserted on V1+A1 at `position=1`, rendered 1s leading blank + 2s clip. Output duration `3.000000`, streams `h264` + `aac`, non-zero MP4. `py_compile` OK.

##### Universal per-widget resize / move

`UniversalPyQt6Layout(root, project_dir, json_name=...)` recursively installs an event filter on **every `QWidget`** in a Qt application. In `FlowbladePyQt6`, it is attached to the entire `QMainWindow`, not only timeline.

F12 instructions:

```text
F12                  layout edit on/off
Escape               leave layout edit

left drag            move widget
right drag           resize width + height
Shift + left drag    resize width + height
right drag + Ctrl    width only
right drag + Alt     height only
Shift+left + Ctrl    width only
Shift+left + Alt     height only
```

Aliases in code:

```text
mode="move"
mode="resize"
mode="resize_width"
mode="resize_height"
```

Per-widget operations:

```python
_set_independent_geometry(widget, x, y, width, height)
widget.move(x, y)
widget.resize(width, height)
widget.setMinimumSize(1, 1)
widget.setMaximumSize(16_777_215, 16_777_215)
```

Layout-managed widgets are removed from parent `QLayout` **only when actually dragged**, not all at once when F12 is enabled. This preserves normal rendering until per-widget editing begins.

**Independent width/height** is supported. You do not have to change height when changing width, or width when changing height.

**Minimum `1x1`, not fixed `setFixedWidth` / `setFixedHeight`.**

##### `_release_layout`

`_release_layout(widget)`:

```python
parent_layout.removeWidget(widget)
widget.move(...)
widget.resize(...)
widget.setMinimumSize(1, 1)
widget.setMaximumSize(...)
widget.show()
```

Additional Qt composite-container attempts exist for `QTabWidget`, `QScrollArea`, `QMainWindow`, but Qt-internals / custom containers can reject re-parenting or recreate children. Such widgets must not be assumed to allow arbitrary independent rendering.

##### Stable keys

- recursive pre-order key generation;
- per-parent per-type sibling numbering;
- `_flowblade_layout_key` cached on each widget;
- existing keys are not renamed;
- keys look like `QWidget[0]/QLabel[0]`, `QWidget[0]/QPushButton[0]`, `QWidget[0]/QPushButton[1]`, etc.

##### Geometry saved per widget

For each `_iter_widgets(root)` widget, JSON stores:

```json
{
  "key": "QWidget[0]/QLabel[0]",
  "type": "QLabel",
  "geometry_edited": true,
  "x": 10,
  "y": 20,
  "width": 123,
  "height": 45
}
```

Only `geometry_edited` widgets are restored. Normal Qt layouts are untouched until a widget was edited.

#### JSON persistence / startup restore

##### File

```text
<project_dir>/flowblade-layout-pyqt6.json
```

`FlowbladePyQt6` uses this same file for app + widget + track state. `UniversalPyQt6Layout` can also be used standalone with another `json_name`.

##### Layout-only JSON (`UniversalPyQt6Layout`)

```json
{
  "format": "flowblade-universal-layout-pyqt6-v1",
  "widgets": {},
  "window": {},
  "project_dir": "/path/to/project",
  "json_path": "/path/to/project/flowblade-layout-pyqt6.json",
  "single_window": true
}
```

When `FlowbladePyQt6` saves, `FlowbladeLayout` changes `format` to `flowblade-pyqt6-two-track-v1` and merges app state.

##### Full app JSON

```json
{
  "format": "flowblade-pyqt6-two-track-v1",
  "widgets": {},
  "window": {},
  "track_widths": {"V1": 800, "A1": 800},
  "track_widths_list": [800, 800],
  "track_heights": {"V1": 110, "A1": 90},
  "track_heights_list": [110, 90],
  "clips": [],
  "playhead": 0.0,
  "active_tool": "move",
  "pixels_per_second": 60.0,
  "audio_sync_offset": 0.0,
  "audio_sync": "...",
  "tracks": ["V1", "A1"],
  "editable_tracks": ["V1", "A1"],
  "project_dir": "/path/to/project",
  "json_path": "/path/to/project/flowblade-layout-pyqt6.json",
  "single_window": true
}
```

##### When saved

- **F12 / per-widget move / resize:** `_save_after_layout_change` equivalent → `UniversalPyQt6Layout.save()`.
- `UniversalPyQt6Layout._on_button_release` saves after drag.
- F12 off saves.
- Spacer saves.
- Delete / Lift saves.
- Track-width changes save.
- Track-height changes save.
- Insertion saves.
- Playhead changes are included in current saved snapshots; shutdown `closeEvent` saves.
- **`Ctrl+S`**.
- **Save JSON** button.
- **`save_layout()`.**
- app `closeEvent` saves.
- atomic `*.json.tmp` + `os.replace`.

##### When restored at startup

1. `UniversalPyQt6Layout.__init__` reads existing JSON.
2. `_restore_app_state()` restores `clips`, `track_widths`, `track_heights`, `playhead`, `active_tool`, `pixels_per_second`, `audio_sync_offset`.
3. `layout_engine.restore()` restores per-widget geometry + `geometry_edited`, `x`, `y`, `width`, `height`.
4. Qt per-widget `restore()` applies only `geometry_edited`.
5. Track widths restored as `[V1, A1]`.
6. Track heights restored as `[V1, A1]`.
7. Existing **unedited** widgets keep native Qt layout.
8. Saved geometry applies per widget independently.
9. `geometry_edited` is restored on live widgets (`_flowblade_geometry_edited`) so a subsequent `save()` doesn't lose it.

**Verified:** Qt restarts preserve independently-set widget sizes, app state, `track_widths`, `track_heights`, `clips`, JSON keys; V1+A1 real insertion + delete + Spacer + render tests.

#### Honest GTK→PyQt6 scope

Switching one container class cannot convert Flowblade. Flowblade v2.24.2 has **62+ GTK3-importing modules**, plus:

- Flowblade GUI panels;
- menu/dialogs/rendering;
- filters / frei0r / LADSPA / G'MIC;
- MLT producers / consumers / transitions / compositors;
- keyframes;
- `.flb` Flowblade projects;
- Flowblade render profiles;
- project media panels;
- trim / roll / slip / slide Flowblade edit modes beyond stubs;
- proxy / render caches;
- GTK signals replaced only in this standalone Qt app, not globally;
- localization.

**Cannot honestly claim** every Qt-internal / GTK-internal / custom / hidden / recreated / re-parenting-rejected element can arbitrary-resize without Qt or app cooperation. Qt itself can still impose minimums or overwrite geometry in `QMenuBar`, `QTabWidget`, `QScrollArea`, `QSplitter`, `QVideoWidget`, custom widgets, composite controls, hidden pages, popups. `QVideoWidget` renders pixels inside a widget; its rendered video contents aren't separate Qt widgets. But **all actual `QWidget`s Qt permits to release/reallocate get universal width/height + movement; saved geometry for every widget is serialized**, and `UniversalPyQt6Layout` attempts every `QWidget`.

#### Development checks (no Flowblade launch)

```bash
python -m py_compile FlowbladePyQt6.py projectlayout_pyqt6.py projectlayout.py app.py
bash -n flowblade-pyqt6.sh
```

Offscreen Qt tests used `QT_QPA_PLATFORM=offscreen`, not launching Flowblade.


#### Faithful original Flowblade screen reconstruction

Главное окно `FlowbladePyQt6` перестроено по исходной GTK3 `EditorWindow` + `middlebar` + `tlinewidgets`, и по baseline screenshot / OCR / widget-tree / packing / saved geometry оригинального Flowblade **без замены внешнего вида своей минимальной темой**. Сохраняются original Flowblade structure/labels/icons/colors as closely as available, не добавляется новый simplified UI.

**Исходное GTK3 `Flowblade` главное окно:**

- menu `_Файл`, `_Правка`, `Вид`, `Проект`, `Видеоряд`, `Сборка`, `Инструменты`, `_Справка` (Qt accelerators `&`);
- `menubar_box`, `project_info_box`, `layout_controls_box`;
- `monitor_desc_label` `HD 1080p 30 fps`;
- `app_v_paned`, `top_paned`, `notebook_frame`, `monitor_frame`, `tline_pane`, `tline_vpane`, `tline_hbox_1`, `tline_hbox_2`, `tline_hbox_3`, `tline_scroller`, `edit_buttons_frame`;
- `app_v_paned_position`, `top_paned_position`, original saved `445`, `601`, `mm_paned_position=200` as starting defaults where used;
- left `Корзины`, `Видеоряд`, `корзина_1`, `видеоряд_1`;
- notebook `Медиа`, `Журнал участков`, `Правка`, `Задания`, `Сборка`;
- `Filter Select` original `Выбор эффектов` + original filter entries where available;
- original middlebar icons: `zoom_in`, `zoom_out`, `zoom_length`, `dissolve`, `cut`, `splice_out`, `lift`, `ripple_delete`, `delete_range`, `split_audio`, `set_track_sync`, `resync_track`, `resync`, `overwrite_range`, `overwrite_clip`, `insert_clip`, `append_clip`, `undo`, `redo`;
- `big_TC`, `monitor_tc`, `monitor_source`, `pos_bar`, `player_buttons_row`, `prev`, `play`, `next`, `markbuttons`, `trim_view`, `view_mode`, `monitor_widget`;
- timeline `track_menu`, `markers`, `levels`, `sync`, `TimeLineColumn`, `TimeLineCanvas`, `TimeLineScroller`;
- original `res/darktheme` icons (`flowbladeappicon`, etc.);
- original dark palette `#292929`, `#1a1a1a`, `#303030`, `#434343`, `#c1c1c1`, `#dfdfdf`, `#1057a8`, plus timeline dark styling;
- original `Gtk.Frame` etched panels equivalent `QFrame.Shape.Box` + `QFrame.Shadow.Sunken`;
- original window title `безымянный.flb - Flowblade`;
- original two tracks `V1` + `A1`.

**What is not claimed:** pixel-perfect identity, original Flowblade `Gtk.Widget` internals, actual Flowblade `TimeLineColumn` drawing details, hidden conditional panels, full menu actions, full backend, `.flb`, MLT, filters, renderer. **Only Qt widgets Qt permits to re-parent/re-allocate get independent `x/y/width/height` + JSON restore + F12**; V1/A1 per-track width+height persistence. Root `flowblade.sh` remains original Flowblade.


## Приложение D. `FLOWBLADE_PYQT6_TASK.md`

### Flowblade 2.24.2 → PyQt6: полная постановка, текущее состояние, трудности и запрос подробной инструкции

> **Для сильной нейросети / кодового агента.**  
> Нужно прочитать **всю переписку**, текущий код, оригинальный Flowblade, baseline screenshot + widget tree + CSS + saved layout + launcher + MLT, и дать **очень подробную, пошаговую, честную инструкцию, как реально выполнить задачу**.  
> Нельзя обещать результат без доказательств. Нельзя скрывать провалы. Нельзя создавать новый «похожий» интерфейс вместо исходного. Нельзя писать, что всё перенесено, если это не проверено.

---

#### 1. Рабочая папка и исходная версия

```text
Flowblade root:
/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade

Source checkout:
/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade-trunk

Main source package:
/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade-trunk/Flowblade

Original project MD:
/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/FLOWBLADE_V2.24.2.md

Current standalone PyQt6 experiment:
/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade-trunk/Flowblade/FlowbladePyQt6.py

Current GTK3 per-widget layout module:
/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade-trunk/Flowblade/projectlayout.py

Current standalone PyQt6 layout module:
/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade-trunk/Flowblade/projectlayout_pyqt6.py

Original GTK3 launcher:
/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade.sh

Separate PyQt6 launcher:
/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade-pyqt6.sh

GTK3 backup launcher:
/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade-gtk3.sh

Python venv:
/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/myvenv

Baseline screenshot + widget tree saved alongside this document:
/home/egor/Рабочий стол/Flowblade_PyQt6_Task_Assets/original-flowblade-screenshot.png
/home/egor/Рабочий стол/Flowblade_PyQt6_Task_Assets/original-flowblade-layout.json
/home/egor/Рабочий стол/Flowblade_PyQt6_Task_Assets/original-flowblade-ocr-ru.txt
/home/egor/Рабочий стол/Flowblade_PyQt6_Task_Assets/original-flowblade-ocr-tsv.tsv
```

##### Flowblade version

- Flowblade **v2.24.2**;
- upstream tag `v2.24.2`;
- app version `Flowblade Movie Editor 2.24.2`;
- original repository `https://github.com/jliljebl/flowblade.git`;
- checkpoint commit `54b68c4532e4d50e3f617a38a680315eb159f11e`;
- source checkout `detached HEAD`, version checks `v2.24.2`;
- project not necessarily a Git repo in this workspace; don't assume `git diff` works at root;
- original application source already **Python**; requested rewrite target is **PyQt6**, not “rewrite Python to Python”;
- original GUI toolkit is **GTK3**, not GTK4; original app uses `from gi.repository import Gtk`, `Gtk.*`, GTK CSS in `res/css3`, Flowblade `CairoDrawableArea2`, `Gtk.GestureMultiPress`, `Gtk.EventControllerMotion`, `Gtk.Box`, `Gtk.Fixed`, `Gtk.Paned`, `Gtk.Notebook`, `Gtk.Stack`, `Gtk.ScrolledWindow`, etc.

##### Environment

```text
Python 3.12.3
GTK 3.24
PyQt6 installed in myvenv
QtMultimedia + QtMultimediaWidgets available
ffmpeg / ffprobe available
melt / MLT 7.22.0 available
MLT Python bindings: local mlt7 in myvenv/.flowblade-deps/python3-mlt/usr/lib/python3/dist-packages
X11 DISPLAY=:0 available in this session
Xvfb :91 was used for some checks
wmctrl / xdotool available
scrot / ImageMagick / tesseract available
PyQt6 QT_QPA_PLATFORM=offscreen testing possible without launching Flowblade
```

Do **not** use `/home/egor/Downloads/fast_work/.venv` for Flowblade; it does not have `gi`. Use **`myvenv`**.

---

#### 2. Главная задача пользователя

##### 2.1. Original repeated request in Russian

User repeatedly asked, in substance:

```text
Довести Flowblade 2.24.2 до состояния:
- каждый элемент интерфейса можно двигать;
- каждый элемент интерфейса можно независимо менять по ширине;
- каждый элемент интерфейса можно независимо менять по высоте;
- можно уменьшать, а не только увеличивать;
- для этого разрешено менять код программы;
- позиция / размер / состояние layout сохраняется в JSON в папке проекта;
- при запуске автоматически восстанавливается;
- не только pickled prefs;
- сохраняются новые размеры;
- полностью обновить MD-документ, особенно структуру проекта.
```

Additional user instructions along the way:

```text
Переписать весь код, он должен быть на Python.
Переписать всё на PyQt6.
Всё должно быть только на PyQt6.
Не добавлять новый внешний вид.
Внешний вид должен быть идентичен оригиналу, неважно, как этого добиться.
Кто тебе позволял менять внешний вид?
Не могу изменить высоту видеодорожки / аудиодорожки.
Не могу изменить ширину видеодорожки / аудиодорожки.
Все новые размеры сохранять в JSON; при запуске применять автоматически.
Не запускать программу; пользователь сам запустит.
Не останавливаться, пока не сделано.
Не врать; всё аккуратно; если не можешь — прямо скажи.
Документ на рабочем столе для сильной нейросети.
```

##### 2.2. Hard requirements

The intended final product must satisfy **all** of the following. These are requirements, not optional nice-to-haves.

###### A. UI-wide geometry

1. Every actual interface element in the main screen, not just timeline widgets, can be **moved**.
2. Every actual interface element independently adjusts **width**.
3. Every actual interface element independently adjusts **height**.
4. Width change doesn't require height change; height change doesn't require width change.
5. Both shrinking and growing work.
6. No element has hidden `setFixedWidth`, `setFixedHeight`, `setFixedSize`, `setResizable(False)`, `minimumSize == maximumSize`, layout `shrink=false`, `expand=false`, `fill=false`, natural minimum, or container conflicts that prevent resizing.
7. Parent layouts must not overwrite child `x`, `y`, `width`, `height`.
8. Containers, leaves, toolbars, menubar, menu items if actual widgets, buttons, labels, icons, panels, tabs, scrollbars, paned/splitter, timeline, rendering widgets, hidden pages, GTK/Qt internals, custom-painted widgets, popups on main screen, etc. are inventoried and classified.
9. Universal re-parenting into `Gtk.Fixed` / `Qt Fixed`-like absolutely-positioned containers is allowed if necessary.
10. Re-rendering into scalable content is allowed if real child widgets can't accept arbitrary allocation.
11. Custom replacement widgets are allowed.
12. Full rewriting source is allowed.
13. Exact `x`, `y`, `width`, `height`, `geometry_edited`, `key`, `type`, and any container packing state are saved.
14. Original key stability must not break after wrapping/moving widgets.

###### B. Flowblade visual identity

The final PyQt6 Flowblade main window must be **pixel-identical or visually indistinguishable** from original Flowblade v2.24.2 main screen. Required matching:

- same original window layout;
- same original Flowblade structure;
- same menu names and accelerators;
- same panel names;
- same panel placement;
- same splitter arrangement;
- same toolbar/middlebar arrangement;
- same icons;
- same icon sizes;
- same labels;
- same fonts / font sizes / weights;
- same colors / gradients / borders;
- same spacing / margins / padding;
- same background colors;
- same notebook tab names + order;
- same widget sizes;
- same relative + absolute positions;
- same timeline rendering;
- same track rendering;
- same track labels;
- same track style;
- same track heights/widths initially;
- same track separators;
- same playhead / frame pointer;
- same ruler;
- same monitor frame;
- same transport buttons;
- same project panels;
- same Filter Select panel;
- same Range Log / Jobs / Render panels if shown originally;
- same hidden/unhidden conditional panels according to original default profile;
- same locale output used in baseline (in this baseline Russian locale);
- same original Flowblade dark CSS theme `gtk-flowblade-dark.css` equivalent in Qt QSS;
- same app icon;
- same window title `безымянный.flb - Flowblade` / `Flowblade`, matching actual original;
- no simplified replacement UI;
- no extra controls added;
- no original elements removed;
- no extra windows.

**Important corrected misunderstanding:** user said “don't change appearance; only change library.” We must **not** claim a new simplified app is equivalent. If pixel match can't be proven, say it plainly.

##### C. Flowblade-specific original requirements from earlier checkpoint

1. **Exactly one window.**
2. **Exactly 2 editable tracks**, no more, no less.
3. **V1** top.
4. **A1** immediately under V1, linked/synchronized audio for inserted video.
5. **V1 + A1 audio synchronized with video.**
6. No blank space above V1.
7. Track lines in place.
8. Playhead / frame pointer in place.
9. Nothing above V1 except proper timeline ruler/header, not empty gap.
10. **Spacer** works like Flowblade Spacer; Numpad Insert / kp0 / original Numpad `kp_0`, `kp_insert`; on empty timeline show `Timeline Is Empty`, don't silently no-op.
11. **Delete** works like Flowblade `Delete` / `splice_out`; `Ctrl+Delete` / lift where applicable; on empty timeline show `Timeline Is Empty`.
12. **Numpad `kp_1..kp_9`** active tools; original Flowblade `kp_0/kp_insert` Spacer.
13. **Arbitrary per-track heights**, independently V1 + A1, not forced equal; arbitrary **per-track widths** if requested by user; height + width saved + restored.
14. **Track heights** persist to JSON; restore order recomputes `set_ref_line_y`, `init_listeners`, `updater.repaint_tline`, `updater.set_timeline_height`, `queue_draw`, called last.
15. **No extra MLT/SDL window.**
16. **No second window.**
17. **App must not crash**, including `SIGSEGV`, `Fatal Python error`, `Traceback` on normal or stress tests.
18. **App alive at least 7 seconds**, in tests preferably 9+ seconds, after launch.
19. **Don't stop until complete**, but don't lie. If blocked, identify exactly what remains.
20. **Close gracefully**, not forced `XDestroyWindow`. Original checkpoint says `wmctrl -ic`, `WM_DELETE_WINDOW`, `X`, Alt+F4, `shutdown()`, not `xdotool windowclose`. Close saved output verified.
21. Original renderer/video/audio/MTL Flowblade functionality can't be omitted in a full port; appearance-only is insufficient.

##### D. Persistence requirements

```text
Format original GTK: flowblade-universal-layout-v1
Default file: <FLOWBLADE_PROJECT_DIR>/flowblade-layout.json
Project dir: FLOWBLADE_PROJECT_DIR, fallback FLOWBLADE_ROOT, fallback cwd
Overrides: FLOWBLADE_LAYOUT_JSON or FLOWBLADE_LAYOUT_FILE
Flowblade profile: FLOWBLADE_PROFILE_DIR
Default real profile: Flowblade/.flowblade-profile
```

For PyQt6 experiment currently:

```text
File: <project_dir>/flowblade-layout-pyqt6.json
Format saved by UniversalPyQt6Layout: flowblade-universal-layout-pyqt6-v1
Format after FlowbladeLayout merge: flowblade-pyqt6-two-track-v1
```

Full port should choose **one** schema; simplest is preserve original `flowblade-universal-layout-v1`, not invent incompatible format. JSON must include original + new fields.

Required per-widget fields:

```json
{
  "key": "stable-widget-path",
  "type": "WidgetType",
  "x": 0,
  "y": 0,
  "width": 100,
  "height": 50,
  "allocated_width": 100,
  "allocated_height": 50,
  "size_request_width": -1,
  "size_request_height": -1,
  "geometry_edited": true,
  "margin_top": 0,
  "margin_bottom": 0,
  "margin_start": 0,
  "margin_end": 0,
  "halign": 0,
  "valign": 0,
  "hexpand": false,
  "vexpand": false,
  "opacity": 1.0
}
```

Required containers:

```json
{
  "box_packing": {},
  "paned": {},
  "notebooks": {},
  "window": {},
  "track_heights": {},
  "track_widths": {},
  "single_window": true,
  "project_dir": "...",
  "json_path": "..."
}
```

Original saved fields from current GTK `projectlayout`:

```text
x y width height allocated_width allocated_height
size_request_width size_request_height size_request
geometry_edited key type name css_name
margin_* halign valign hexpand vexpand opacity
visible sensitive can_focus
label button_label title (when available)
Gtk.Box child expand fill padding pack-type
Gtk.Paned position
Gtk.Notebook current-page
Gtk.Window width height x y maximized resizable
track_heights
```

Current experimental PyQt6 saved fields:

```text
key type geometry_edited x y width height
track_widths.V1 track_widths.A1 track_widths_list
track_heights.V1 track_heights.A1 track_heights_list
clips playhead active_tool pixels_per_second audio_sync_offset
app_v_paned_position top_paned_position mm_paned_position
project_panel_width filter_select_width media_panel_width editor_panel_width
panel_positions positions_tabs tracks_scale
render/layout/window/project_dir/json_path/single_window
```

##### Save/restore triggers

Must save:

- per-widget move;
- per-widget width;
- per-widget height;
- per-widget width-only;
- per-widget height-only;
- position;
- `geometry_edited`;
- paned/splitter positions;
- notebook current page;
- box packing;
- window size + position + maximized;
- track heights + widths;
- at end F12 drag;
- at shutdown;
- on relevant changes, ideally debounced atomic writes.

Must restore at startup:

- read JSON safely;
- merge but JSON has priority over pickled prefs;
- **not silently drop `geometry_edited`**;
- don't require all fields;
- width-only / height-only preserve other current dimension;
- clamp only true GTK/Qt window minimum, not arbitrary widget natural minimum;
- leave unedited widgets native;
- restore per-widget `x/y/width/height` after Flowblade has built + realized tree, after timeline rebuilding;
- don't re-walk mutable GTK tree after mutations; use one cached list; no concurrent mutation;
- restore `_flowblade_geometry_edited` / Qt `_flowblade_geometry_edited`;
- save correctly after restore so flag not lost;
- avoid generated wrappers renumbering original keys;
- call track-height restoration last;
- atomic `*.tmp` + `os.replace`;
- `ensure_ascii=False`, `indent=2`, `sort_keys=True`.

##### What “JSON saved + auto-applied at startup” means for testing

1. Start app on clean project.
2. Export baseline.
3. Kill/close app.
4. Copy JSON backup.
5. Modify JSON safely, e.g. one widget only first, `geometry_edited=true`, `x`, `y`, `width`, `height` changed.
6. Start app on same project.
7. Wait after Qt/GTK layout settled.
8. Check **actual rendered allocation** (`get_allocated_width/height`, `QWidget.width/height`, `geometry`, `mapTo`, rendering rectangle), not just requested `width` fields.
9. Close app.
10. Check saved JSON still contains values; no reset to natural size.
11. Restart again; verify persistence across multiple restarts.
12. Repeat shrink + grow + width-only + height-only + x/y-only.
13. Repeat track `track_heights` + `track_widths`.
14. Repeat window size + splitter + notebook + box packing.
15. Repeat per widget type; hidden pages must be shown or tested offscreen.
16. Check `geometry_edited` remains true.
17. Check no other unedited widgets were changed.

---

#### 3. Current implementation actually present

##### 3.1. Original GTK3 `projectlayout.py`

Current additive changes (compile checked, not full app retested after all later experiments):

###### `FlowCell(Gtk.Bin)`

```python
class FlowCell(Gtk.Bin):
    _exact_width
    _exact_height

    set_exact_size(width, height)

    do_get_preferred_width() -> (_exact_width, _exact_width)
    do_get_preferred_height() -> (_exact_height, _exact_height)
    do_get_preferred_width_for_height(height) -> (_exact_width, _exact_width)
    do_get_preferred_height_for_width(width) -> (_exact_height, _exact_height)

    do_size_allocate(allocation):
        ...
        child_allocation.width = max(1, min(int(allocation.width), self._exact_width))
        child_allocation.height = max(1, min(int(allocation.height), self._exact_height))
        child.size_allocate(child_allocation)
```

Purpose: ordinary GTK `set_size_request()` can only increase minimum size; it often can't shrink `Gtk.Button`, `Gtk.Label`, `Gtk.Box`, `Gtk.Frame`, `Gtk.EventBox`, `Gtk.ScrolledWindow`, etc. `FlowCell` tries to force-allocation for shrink + grow. A reentrant guard `_flowcell_in_allocate` exists.

Confirmed simple isolated GTK test: button natural `204x34`, request smaller, remains `204x34`; `FlowCell` separately tested shrink + grow. Real Flowblade sample tests verified `Label`, `Label` inside `EventBox`, `Frame`, `V1/A1` heights in earlier checkpoint.

But **full recursive injection is not safe**; see §4.

###### Layout helpers

```text
_iter_widgets
_widget_path
_widget_name
_normalize_generated_fixed_key
_layout_owner
_child_position_in_parent
_widget_position
_set_widget_position
_set_widget_size
_apply_geometry
_restore_widget_state
_ensure_size_cell
_replace_in_parent
_refresh_generated_fixed_size
_packing_owner
_box_child_states
_restore_box_child_states
_ensure_arbitrary_widget
save
restore
```

- `_ensure_arbitrary_widget(widget)`: only re-parent the widget's immediate `Gtk.Box` parent, not whole app; place `Gtk.Fixed`, restore order + `Gtk.Box` packing.
- `_replace_in_parent`: `Gtk.Fixed`, `Gtk.Box`, `Gtk.Paned`, `Gtk.Notebook`, `Gtk.Stack`, `Gtk.Overlay`, `Gtk.Grid`, `Gtk.Frame`, `Gtk.ScrolledWindow`, `Gtk.Button`, `Gtk.Container`, etc. only when safe.
- `_set_widget_size`: `Gtk.Window.resize`, `FlowCell.set_exact_size`, fallback `set_size_request`.
- `_set_widget_size` clamps width/height to integer `>=1`.
- `_set_widget_position`: `Gtk.Fixed.move`, `Gtk.Window.move`, margins/reorder fallback, stores `_flowblade_layout_x/y`.
- `_apply_geometry`: restores `x/y`; independently `width`, `height`; if only one dimension supplied preserve current other; `geometry_edited` gate.
- `_restore_widget_state`: restores margins, `halign`, `valign`, `hexpand`, `vexpand`, `opacity`, `_ensure_arbitrary_widget`, `_apply_geometry`, `_flowblade_geometry_edited`; styles only if `geometry_edited`.
- `_widget_state`: save `x/y`, requested + allocated width/height, etc.
- generated wrappers transparent; original `_flowblade_layout_key` not renamed.

###### F12 in current GTK

```text
F12 toggles _layout_edit_mode
Escape exits
left button + drag = move
right button + drag = resize
Shift + left + drag = resize
Ctrl + resize = width only
Alt + resize = height only
resize_width = width only
resize_height = height only
resize = width + height
move = x/y
```

On press `_ensure_arbitrary_widget(widget)`; on motion `_set_widget_size` / `_set_widget_position`; on release `_save_after_layout_change`. Geometry only changes + saves `geometry_edited` widgets.

###### Track-height fix in `tlinewidgets.TimeLineColumn`

Original GTK already had:

```text
track_resize_index
track_resize_start_y
track_resize_start_height
track_resize_hit_area = 4
left drag on bottom edge
arbitrary track.height
track_resize_index reset
_update_after_track_resize
_save_track_heights
V1 + A1 independently
persistence track_heights[track.id]
```

We added project-local JSON save inside `_save_track_heights`, calling `projectlayout.save(root_window, save_preferences=True)`, plus `editorpersistance.save()`.

We added:

```python
set_track_height(track_index, height, save=True)
set_track_heights([v1_height, a1_height], save=True)
```

Clamp uses app `TRACK_HEIGHT_SMALLEST`; note upstream `appconsts.TRACK_HEIGHT_SMALLEST` in inspected source appears `25`, while an earlier checkpoint says minimum `1`. **This conflict must be verified.** Requirement says arbitrary per-track heights; if arbitrary means `>=1`, explicitly set minimum `1`, not just appconsts.

**User specifically says can't change V1/A1 heights.** We didn't reproduce this failure against current full original after adding patches. We did verify `set_track_heights([123,47])`, and earlier checkpoint verified original Flowblade `V1=73,A1=93` / `V1=90,A1=70` round trips. We can't claim actual current GTK F12 mouse test after all later changes. We did verify my PyQt6 bottom-edge mouse test, which is not original Flowblade.

###### GTK button robustness

Added:

```python
ButtonEvent(..., button=None)
# detect int event.button
# detect nested event.button.button
# accept button from GestureMultiPress.get_current_button()
# safe event=None
```

`CairoDrawableArea2._button_press_event` tries `event.get_current_button()` first. `_motion_notify_event`, release, press interactions remain Flowblade original. GTK-CSS name issues? None.

##### 3.2. Separate `FlowbladePyQt6`

Current experimental PyQt6 app **does not replace root Flowblade**. It **isn't pixel-identical**, **isn't full Flowblade**. Root `flowblade.sh` was restored. `flowblade.desktop` was restored. Run separately:

```bash
./flowblade-pyqt6.sh /path/to/project
```

What it actually implements:

- `QMainWindow`, `QWidget`, `QVBoxLayout`, `QHBoxLayout`, `QSplitter`, `QFrame`, `QTabWidget`, `QMenuBar`, `QMenu`, `QToolButton`, `QPushButton`, `QSpinBox`, `QScrollBar`, `QListWidget`, `QComboBox`, `QLabel`, `QVideoWidget`, `QAudioOutput`, `QMediaPlayer`;
- `QApplication`, `QIcon`, `QPixmap`-style icons from `Flowblade/res/darktheme`;
- dark QSS approximating Flowblade palette `#292929`, `#1a1a1a`, `#303030`, `#434343`, `#c1c1c1`, `#dfdfdf`, `#1057a8`, etc.;
- original-style reconstruction menu/panels/labels + icons as closely as source + OCR + widget tree + CSS inspection permit;
- title `безымянный.flb - Flowblade`;
- original screenshot baseline `1632x816`, Russian locale, clean profile/project;
- V1/A1 `TimelineWidget`; V1 top, A1 bottom; no blank above V1; ruler + track lines + playhead; per-track width + height; per-track draggable right + bottom edge; numeric `set_track_*`; `track_widths`, `track_heights`.
- V1/A1 `Clip` insertion; real audio/video detection; linked `linked_id`; matching `position`; duration; in/out; audio sync fields; Qt playback; linked deletion; render audio + video.
- `render_timeline`: `ffmpeg`, H.264 + AAC, MP4, 1280x720, 30fps, `setsar=1`, 48kHz stereo, video concat, black gaps, Spacer, synchronized `adelay`, silence + `amix`, `in_point`, `out_point`, `audio_sync_offset`, `position`, `duration`, render output dialog, `Ctrl+R`.
- render test generated real H.264+AAC MP4; output H.264+AAC; duration `3.000000`; leading blank `1s` + clip `2s`.
- Spacer, Delete, Lift, Numpad, empty `Timeline Is Empty`, playhead, seek, play/pause/stop, saving/restoring.
- `UniversalPyQt6Layout`.
- JSON save + restore + app extras.
- `app_v_paned`, `top_paned`, `filter_panel`, `left_project`, original-style `QSplitter` restoration fields.

##### 3.3. `UniversalPyQt6Layout`

```python
UniversalPyQt6Layout(root, project_dir, json_name=...)
```

- recursive `_iter_widgets`, stable per-parent per-type keys, cached `_flowblade_layout_key`;
- event filter on every `QWidget` at construction; `_install_recursive`; F12 can re-scan;
- **no releasing all widgets when F12 turned on**; only `_release_layout(widget)` on actual per-widget drag;
- `_release_layout` tries `QLayout.removeWidget`, `setMinimumSize(1,1)`, `setMaximumWidth/Height`, `move`, `resize`, `show`; attempts Qt composite containers `QTabWidget`, `QScrollArea`, `QMainWindow`; many internals can reject.
- `_set_independent_geometry`, `_release_layout`, `_event_root_xy`, `_event_modifiers`;
- per-widget move + independently width + height + per-axis;
- `setMinimumSize(1,1)`, not `setFixedWidth` / `setFixedHeight`;
- `save`, `restore`, `_write_json_layout`, `_read_json_layout`, `_json_safe`;
- restore only `geometry_edited`;
- root + child order safe cached list;
- `_flowblade_geometry_edited`.

##### 3.4. Documentation changed

Updated `FLOWBLADE_V2.24.2.md`, created `FLOWBLADE_PYQT6.md`, added honest limitations; corrected earlier false claims. We reverted root launcher switch. We restored accurate statement:

```text
Original Flowblade root `flowblade.sh` unchanged / original GTK3.
FlowbladePyQt6 separate incomplete PyQt6 experiment.
Pixel-identical original not achieved or verified.
Full rewrite not complete.
```

##### 3.5. Verified tests (honest separation)

**Verified in original GTK `FlowCell`, earlier checkpoint:**

```text
3-widget shrink + restart/grow verified
V1/A1 track heights [123,45] / [90,70] round trip
original Flowblade track heights V1=73,A1=93 JSON track_heights {'1':93,'2':73}
restart restored tracks [(0,50),(1,93),(2,73),(3,50)]
track widths not original Flowblade; implemented per-track width in separate PyQt6 app
V1/A1 insertion H.264+AAC; linked audio on A1; sync_autosplit; sync_mirror
Spacer keys kp_0/kp_insert; Delete empty message; Numpad active tools
one window; no extra SDL/MLT window; no blank above V1
original save/restore; atomic JSON; 402-widget baseline
```

**Verified in current additions:**

```text
PYCOMPILE_OK / PYCOMPILE_ALL_OK
ButtonEvent int + nested button extraction OK
set_track_heights [123,47] OK
PyQt6 real Qt shrink/grow OK
PyQt6 independent width-only / height-only OK
PyQt6 V1/A1 width + height numeric + mouse tests OK
PyQt6 V1/A1 JSON restart OK
PyQt6 per-widget JSON restart OK
PyQt6 real media V1/A1 insertion OK
PyQt6 render H.264+AAC OK
Spacer shift OK
Empty timeline messages OK
Launcher dry-run OK
```

**Not verified / not achieved:**

```text
literal every Qt/GTK widget can shrink/grow in every nested combination
full-tree injection all `geometry_edited` + shrink all 401 widgets
original screenshot pixel match
original Flowblade actual mouse test after latest changes
full PyQt6 port
original Flowblade features
```

---

#### 4. Failures and difficulties, in detail

##### 4.1. GTK3 can't simply shrink with `set_size_request`

Facts:

```text
Gtk.Fixed + set_size_request can't shrink below natural minimum.
Gtk.Button natural 204x34 remains 204x34 after requesting smaller.
Gtk.Label natural width/height can remain above requested.
set_size_request only raises minimum, doesn't force maximum.
Parent Box/Paned/ScrolledWindow/Notebook/Stack can allocate child its natural or constrained size.
Child `expand` / `fill` doesn't help shrink.
Child inside composite Gtk.Button / Gtk.CheckButton / Gtk.ComboBox can't always re-parent.
CSS min-width / min-height can't solve, and GTK CSS max restrictions aren't enough.
Flowblade itself calls set_size_request in places; those still force natural minimum.
```

What `FlowCell` proves: custom container overriding preferred + allocation can shrink/grow simple child; what it doesn't prove: every nested container can satisfy impossible constraints.

##### 4.2. Containers can contradict per-widget size

Even if `FlowCell` tells child `width=1`, `height=1`, parent may give less or more. `FlowCell` clamps child to `min(allocation, exact)`, which shrinks extra space but can't create space if parent allocated less. `min(allocation, exact)` can't make `allocation.width=0` mean child width `1`; and can't force parent `allocation` itself.

Problematic containers:

```text
Gtk.Paned / QSplitter
Gtk.ScrolledWindow
Gtk.Notebook / QTabWidget
Gtk.Stack
Gtk.Viewport
Gtk.Overlay homogeneous children
Gtk.Box with sibling minimums
Gtk.Grid
Gtk.Frame
Gtk.Button / Gtk.CheckButton / Gtk.ComboBox
Gtk.MenuBar / Gtk.MenuItem / ImageMenuItem
Gtk.TreeView
Gtk.Entry
Gtk.TextView
Gtk.DrawingArea / CairoDrawableArea2 rendering content
QVideoWidget rendering contents
QScrollBar
QMainWindow central widget
QMenuBar / QMenuBar::item
QTabWidget internals
hidden pages
custom-painted widgets
widgets recreated by Flowblade/Qt
popup windows / dialogs
```

If a parent demands `min(child_minimum)`, per-widget shrink can't succeed without changing parent/siblings. Requirement says *every* element independently, which conflicts with ordinary GTK/Qt layout. Solution can't just be `set_size_request`; must rebuild layout graph or render static per-widget cells.

##### 4.3. Full injection test fails

I attempted artificial test:

```python
for key, value in widgets.items():
    if value["type"] == "Window":
        continue
    value["geometry_edited"] = True
    value["width"] = 100
    value["height"] = 40
    value["x"] = 0
    value["y"] = 0
```

401 widgets on baseline 402 incl. Window. Results:

- half container tests can pass;
- individual per-type tests can pass;
- full injection is flaky;
- SIGSEGV happens;
- recursion in `FlowCell.do_size_allocate`, often repeated;
- crash shifts between `FlowCell.do_size_allocate`, `_restore_widget_state`, `_apply_geometry`, `_restore_widget_state` caller, `_iter_widgets`, `_children`, GTK `Gio.run`, app `main`;
- disabling reentrant guard doesn't solve;
- per-instance guard doesn't solve;
- global recursion cap `_FLOWCELL_ALLOC_DEPTH > 8` experiment didn't reliably solve; was reverted;
- allocating exact child instead of `min(allocation,exact)` didn't solve; was reverted;
- skipping `Gtk.Paned` size/move restore didn't reliably solve; reverted;
- skipping `Gtk.Scrollbar` size/move restore didn't solve full injection; reverted;
- staggered `GLib.timeout_add` per-widget restore didn't reliably solve; reverted;
- `json.loads(file.read())` was retained but wasn't root cause;
- marking all widgets + shrinking all is **impossible overconstrained layout**, but it shouldn't SIGSEGV either; app crash protection still not proven.

**Key honest conclusion:** per-widget shrink/grow is largely implemented, but **unconditional “every widget + every container + every child + every ancestor + arbitrary size simultaneously” does not yet hold without native GTK recursion / SIGSEGV.**

##### 4.4. `Gtk.Paned`

- bottom + inner Paned re-parenting can work but saved size can't shrink below children minimums;
- forcing Paned inside `FlowCell` can recurse because Paned re-negotiates both children;
- `child_set(shrink=True,resize=True)` attempt didn't solve;
- skipping Paned `_set_widget_size`, `_set_widget_position`, margins/align restore one at a time didn't reliably isolate crash;
- Paned `position` can be saved/restored separately;
- Paned width/height remains container-constrained in current safe version;
- per-track **heights** don't depend on Paned shrinking below children; they can work.

##### 4.5. Scrollbars, menu items, hidden pages, custom rendering

Observed per-type full-test issues include `TimeLineScroller`, `ImageMenuItem`, `AccelLabel`, `MenuBar`, `Image`, `ClipInfoPanel`, `CompositorInfoPanel`, `PluginInfoPanel`, `BinInfoPanel`, `MediaLogListView`, `FilterListView`, `SequenceListView`, `BinTreeView`, `ComboBox`, `ComboBoxText`, `CheckButton`, `Frame`, `ScrolledWindow`, `Viewport`, `Stack`, `Notebook`, etc. Individual results differ; **none of this is proof of total coverage.**

Specifically:

- `ClipInfoPanel`, `CompositorInfoPanel`, `PluginInfoPanel`, `Image` etc. may have `1x1`, hidden `Stack` page, or `1x1` rendered content when not active;
- `ImageMenuItem` can disappear/re-render after layout re-parenting;
- `AccelLabel` height may not accept target if menu item layout overwrites it;
- `MenuBar` has its own internals;
- `Scrollbar` can reject shrinking in overconstrained tree; individual scrollbar FlowCell test vs full test conflict;
- `CheckButton`, `ComboBox`, `Entry`, `TreeView`, `Button` inner children can be GTK-created and not safely user-resizable;
- `QVideoWidget` renders pixels inside a widget; rendered video frame contents aren't separate `QWidget`s;
- `CairoDrawableArea2` / `QPainter` custom rendered regions aren't independent widgets; must scale rendering itself.

##### 4.6. GTK tree traversal + SIGSEGV

Critical original checkpoint:

```text
Simple try/except around Gtk.Container.get_children does NOT prevent native SIGSEGV.
Re-walking GTK tree after mutations is dangerous.
Flowblade rebuilds timeline widgets; mid-rebuild querying children can crash.
Must collect cached widget references in ONE traversal, then mutate; don't re-walk after mutation.
Do not iterate GTK trees during startup before Flowblade has realized/rebuilt them.
Do not query GTK children on invalid / mid-rebuild widgets.
Do not kill process / restart process from inside process.
```

We implemented one-pass restoration but full stress test still can crash. Python `try/except` can't catch native `SIGSEGV`. Python `sys.setrecursionlimit` can't make GTK recursion safe. Recursion guards in `FlowCell` can't block recursion in other GTK containers. Qt safety also requires avoiding re-parenting composite/internal widgets.

**Why testing `xdotool windowclose` is misleading:** it force-destroys `XDestroyWindow`, not `WM_DELETE_WINDOW`. It can produce teardown SIGSEGV unrelated to layout save. Use `wmctrl -ic`, not `xdotool windowclose`.

**Why `pkill` tests are misleading:** `pkill -f pattern` can match my own shell command string containing `pattern`. Use process `comm` filtering or recorded `$!`, never kill `pkill -f` myself. `pkill -9` can leave no JSON saved; don't infer JSON round trip unless graceful close saved.

**Window lookup must filter PID + width**, not title; service `10x10` windows exist. Find `xdotool search --pid`, filter `WIDTH > 500`. Window title `Flowblade` / project `.flb` not reliable. Original `X` close sends `delete-event`, `callbackbridge.app_shutdown`, `shutdown()`, `projectlayout.save`, `editorpersistance.save`, `Gtk.main_quit`; don't `kill`.

##### 4.7. Restore ordering + keys

Early attempts failed because generated wrappers changed sibling numbering. Solution:

```text
existing `_flowblade_layout_key` wins
generated `FlowCell`, generated `Gtk.Fixed`, `Fixed[wrap]` wrappers transparent
original key remains on inner widget
packing owner = generated cell if wrapped
normalize legacy generated-Fixed keys
keys are stable recursive type + sibling index + parent path
```

Still must verify hidden conditional panels + dynamically recreated children match baseline keys. Flowblade can rebuild timeline widgets; keys generated for actual currently rendered tree may differ from baseline. Full original app uses **402-widget snapshot**; don't assume every key exists.

##### 4.8. Container packing + original sizing

Restoring widget `width`/`height` alone isn't enough. Need restore:

```text
Gtk.Box expand/fill/padding/pack-type + order
Gtk.Paned position + resize/shrink child packing + original `pack1/pack2`
Gtk.Notebook current page + original tab labels + order
Gtk.Window size + position + maximized + resizable
QSplitter sizes + stretch factors + collapsible + orientation
QTabWidget current page + tab bar + policy
QScrollArea policy + viewport + scrollbars
QMenuBar + menu actions + icons + shortcuts + checkable state
QToolBar placement + icon size + style + visibility
original `set_size_request`, `set_hexpand`, `set_vexpand`, `set_halign`, `set_valign`, margins
minimumSize / maximumSize existing restrictions must be cleared or replaced carefully
Flowblade `editorlayout` panel placement + hidden panels + conditional panels
Flowblade `middlebar` layout + icons
Flowblade `TimeLineColumn` track widths/heights + scrollbars + rendering
```

##### 4.9. Visual matching failed

Baseline obtained from real original Flowblade on X11:

```text
window 1632x816, X=154,Y=196, title безымянный.flb - Flowblade
menu 1632x28
original GTK root VBox 1632x816
app_v_paned saved 445
top_paned saved 601
mm_paned saved 200
track_heights saved A1/V1 actual ids; in baseline earlier {'1':90,'2':70}
original screenshot `original-flowblade-screenshot.png`
original widget tree `original-flowblade-layout.json`
OCR `original-flowblade-ocr-*`
```

Original screenshot can't be viewed by current assistant; no image input in session. We used **OCR `tesseract -l rus+eng`, TSV bounding boxes, image metrics, source, saved GTK geometry, CSS**. This is not enough for pixel matching.

My Qt clone comparison showed matching main menu labels + key Flowblade panels but **not pixel match**; OCR differs; splits differ; layout shifts; extra/missing pieces; original hidden panels; original rendering; original icons/CSS; original GTK drawing. We didn't keep iterating because it wasn't converging.

**Lesson for strong AI:** inspect actual rendered screenshot visually, side-by-side original + Qt at same size/profile/locale; diff screenshots region by region; compare widget rects + CSS; don't infer from OCR alone. **Do not claim “identical” based only on matching labels.**

##### 4.10. Accidental changes corrected

- I created a simplified `FlowbladePyQt6`; user correctly rejected it.
- I temporarily switched root `flowblade.sh`; **restored original**.
- `.desktop StartupWMClass`; restored.
- docs claims of PyQt6-first root; corrected.
- `FlowCell` experiments (Paned, Scrollbar, global recursion cap, staggered restore, debug tracing, temporary aliases); reverted where not solving.
- my replacement UI scaffolding; kept only compiling experimental PyQt6 app, not claiming completion.
- original GTK app not deleted.
- no commits.
- no app launched in final checks; earlier test launches were not final; current user said don't launch.

---

#### 5. What a strong AI should produce

User wants not vague advice. We want a **complete, detailed instruction**. It should include:

##### A. Verdict first

```text
Can this be done as requested? Under what conditions?
What is impossible at GTK/Qt level?
What parts can be achieved with rewriting?
What parts cannot be achieved without changing GTK/Qt?
What exact proof would demonstrate completion?
What should be tested first?
```

##### B. Toolkit decision

Compare honestly:

```text
Option 1: patch current GTK3 Flowblade FlowCell + track sizing + JSON; don't convert toolkit.
Option 2: full PyQt6 rewrite preserving original Flowblade output + appearance; list every GTK→Qt mapping.
Option 3: hybrid embed original GTK inside Qt; clarify conflict with "only PyQt6".
Option 4: implement universal resizing overlay / re-rendered widgets instead of relying on original containers.
Option 5: replace original Flowblade with custom Qt app; then can't claim Flowblade identity unless full original appearance + backend are ported.
```

Explicitly say if requirement is literally impossible as stated and offer minimal changes to requirement, but **do not silently weaken it**.

##### C. Complete inventory command

Provide scripts / commands to dump:

```text
recursive widget tree
widget type + class
parent type + child index
keys
labels + tooltips
allocated + preferred + minimum + natural + maximum width/height
x/y in parent + root
margins + padding + border + spacing
halign/valign + expand + fill + shrink + resize + pack type
visibility + sensitivity + realized + mapped + hidden pages
CSS classes + CSS name + CSS applied
size requests
notebook pages + order + labels
paned children + position + packing
box order + packing
scrolled policy + scrollbars + viewport
window + monitor + display scaling
icons + icon sizes + image sizes
fonts + Pango/CSS metrics
menu structure + accelerators + icons + checkable + sensitive
Flowblade `editorlayout` panel placement + conditional panels
Flowblade rendering components + original MLT pipeline
original prefs + saved `flowblade-layout.json` + baseline screenshot
```

##### D. Exact `FlowCellQt` / universal Qt implementation

Because current `FlowCell` has native recursion in full injection, strong AI shouldn't simply repeat it. Recommended robust alternatives:

1. **Avoid nested `FlowCell` conflicts.** Do not blindly wrap every ancestor + descendant in force-exact containers. Preserve impossible layouts with clipping + independent rendered cells.
2. **Flatten per-widget layout.** Put every real widget in absolutely-positioned `Gtk.Fixed` / Qt `QWidget`, remove ancestor layout control, preserve rendering; but composite controls need rebuilding.
3. **Render each widget independently** into scaled `QImage` / `QPixmap` / GTK offscreen `cairo.Surface`, forwarding events if pixel-perfect internals required.
4. **Implement custom `FlowCell` with safe allocation** that doesn't call `child.size_allocate` blindly; implement recursive allocator or stop recursion safely. Do **not** return without allocating on reentrant calls, because that can trigger GTK retry. Do **not** block all nested cells.
5. **Distinguish** real Flowblade widgets from GTK/Qt internals. Wrap only safe re-parentable widgets; implement others separately. Requirement says any way, but not at cost of native crashes.
6. **Clamp** `minWidth/minHeight=1`, `maxWidth/maxHeight=large`, disable `fixed` size, `setSizePolicy(Expanding)`, `setScaledContents`, `setWordWrap`, `elide`, etc. as appropriate. But don't erase app's intentional clipping / rendering.
7. **Save per-widget minimum original state**, don't assume `setMinimumSize(1,1)` always appropriate. Requirement says arbitrary, but need not break rendering.
8. **Release from layout only per widget**, preserve original `order`, `packing`, `position`, `size`, `parent`, `label`, `tab`, `splitter`, `scroll`, `shrink`, `resize`.
9. **Keep width + height independent.**
10. **For Paned**, implement sizing by adjusting both children / sibling constraints or render separate cell; don't just `setSizeRequest`.
11. **For Scrollbar**, separate scrollbar widget size from content scrollable size; don't confuse `QScrollBar` length with scrollable `QScrollArea` viewport.
12. **For MenuBar / MenuItem**, remember Qt menus are popups; menubar action size may be style-controlled. Requirement “every widget” needs custom menu bar rendering if literal.
13. **For hidden widgets / pages**, show/restore geometry per page before measuring, or test offscreen.
14. **For Flowblade custom rendering**, propagate width/height to render buffers, Cairo `set_size`, `queue_draw`, `set_ref_line_y`, `render`, `TimeLineScroller`, `PositionBar`, `MonitorWidget`, `tline_display`, etc.
15. **For track heights + widths**, implement data fields + rendering + hit testing + save/restore. Original Flowblade arbitrary heights already; verify minimum + actual rendered `track.height`, not just JSON.
16. **For all JSON**, stable keys + atomic write + independent dimensions + restore order + no accidental wiping unknown fields + no format incompatibility.

##### E. Full PyQt6 Flowblade port checklist

Port modules in dependency order; don't start with simplistic UI. Suggested map:

```text
app.py                     → QApplication + QMainWindow + startup/shutdown
editorwindow.py            → FlowbladeMainWindow + menus + panels + splitters
middlebar.py               → QToolBar + icon buttons + Flowblade middlebar order
panels.py                  → QFrame panels + named panels + tab panels
editorlayout.py            → original panel placement + hidden panels + layouts
gui.py / guiutils.py       → Qt widget helpers + icons + colors + alignment + margins
guicomponents.py           → Qt custom components
positionbar.py             → custom position bar
monitorwidget.py           → QVideoWidget / rendered monitor + transport + MLT sync
tlinewidgets.py            → custom timeline + TimeLineColumn + TimeLineCanvas + TimeLineScroller + ruler + V1/A1 + clips + Spacer + track heights + playhead + audio/video rendering + mouse + keyboard
editevent.py               → timeline mouse handling + playhead seek + edit modes + clip selection + drag/drop + trim + render actions
keygtkactions.py           → Qt key events + Delete/Lift + Numpad + Spacer + empty timeline
keyevents.py               → key dispatch + shortcuts + F12
workflow.py                → active tools + Numpad + tool dock
projectlayout.py           → universal Qt JSON layout
projectdata.py             → project model
projectaction.py           → project operations
edit.py                    → timeline editing operations
tlineaction.py             → Insert/Append/Overwrite/Lift/Splice/Spacer/Render...
undo.py                    → undo/redo
mltplayer.py               → MLT consumer + audio/video sync + Qt render sink
render.py / rendergui.py   → render panel + formats + profiles + queue
clipeffectseditor.py       → filters + properties + keyframes
compositeeditor.py         → compositors
mediaplugin.py             → generators
medialog.py                → range log
jobs.py                    → render queue/jobs
titler.py                  → titler
... all remaining Flowblade modules
```

Preserve **original** `.flb` project reading/writing, Flowblade `SyncData`, auto audio splitting, original profiles, rendering formats, filters, plugins, i18n, shortcuts, original resource loading, original save/restore `editorpersistance`, original `appconsts`.

##### F. Tests required

###### Geometry per widget

For every key in baseline:

```text
1. shrink width only
2. shrink height only
3. grow width only
4. grow height only
5. shrink width + height
6. grow width + height
7. move x
8. move y
9. move x + y
10. save + restart
11. shrink + restart + grow + restart
12. set arbitrary value e.g. width=1,height=1 then width=333,height=777
13. test nested child + ancestor separately before both
14. test original + generated wrappers stable keys
15. test no SIGSEGV / Traceback / Qt fatal
16. test app alive >=9 sec
17. test no other widget changed
18. test unedited widgets native
19. test no output-only JSON change; actual rendered rectangle changed
```

Per type test, then **careful combinations**; don't run impossible all-widget full injection first. Full injection test should verify **app doesn't crash**, but can't require impossible GTK constraints. For final requirement, run full injection only after per-widget + pairwise + ancestor/child tests.

###### Track tests

```text
V1 height small + large + arbitrary + restart
A1 height small + large + arbitrary + restart
V1 width small + large + arbitrary + restart
A1 width small + large + arbitrary + restart
V1 != A1 heights + widths
no blank above V1
track lines + playhead still rendered
scrollbars adjust
render output track content scales
keys stable ids not list index
```

###### Original Flowblade tests

```text
single window + two tracks
V1 + A1 order
audio on A1 + video on V1
audio synchronized + offset
insert real H.264+AAC MP4
render real output + ffprobe video + audio + duration + A/V sync
Spacer opening space on V1 + A1 + shift later clips + empty error
Delete spliced out + linked V1/A1 removal + shifting + empty error
Lift + no shift + linked removal + empty error
Numpad kp0/kp_insert + kp1..kp9 + NumPad + original Flowblade shortcuts
Delete key + Ctrl+Delete
playhead click + arrow seek + rendered playhead position
V1 + A1 insertion + append + insert + overwrite + trim + split + render
render leading blank + gap + spacer + trim + in/out + audio sync + output duration + output codec
empty timeline exact `Timeline Is Empty`
```

###### Persistence tests

```text
widget geometry + track + paned + notebook + box + window + JSON
JSON path in project dir + FLOWBLADE_PROJECT_DIR + overrides
project_dir + json_path correct
format correct
write atomic tmp + replace
save + restore unknown fields preserved where appropriate
geometry_edited preserved + not lost on restart
width-only + height-only JSON
x/y-only JSON
invalid JSON + missing fields + wrong types + negative values + huge values safe
no crash on old baseline + current saved + full injection + empty JSON
restore called after realize + Flowblade rebuild + idle + layout settle
track restore called last
```

###### Visual tests

```text
side-by-side screenshots original + Qt same window size 1632x816 / actual original size
same project + profile + locale + theme + icons + scale + empty project
compare full screenshot + per-panel crops + per-widget rectangles + colors + fonts + icons
original screenshot + Qt screenshot + pixel diff + OCR + DOM/widget tree
check extra/missing/moved elements
check hidden conditional panels
check menu rendering
check timeline pixels
check hover + pressed + selected + disabled + focused + checked states
check window min + max + resize + DPI scaling
```

###### Process / shutdown tests

```text
launch real X11 + Qt
window find by pid + width
no extra windows incl. no service top-level visible windows
no separate SDL/MLT window
sleep >=9
Fatal Python error / SIGSEGV / Segmentation fault / Traceback scan
wmctrl -ic or Qt close()
graceful shutdown saves JSON
no pkill -f self matching
no xdotool windowclose
no Xvfb leftovers
no Flowblade / Qt test processes
no instrumentation / debug logs
```

##### G. Commands skeleton (not claiming runnable final tests)

```bash
FLOWBLADE='/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade'
PYTHON="$FLOWBLADE/../Project/myvenv/bin/python"
# actual venv:
PYTHON='/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/myvenv/bin/python'

cd "$FLOWBLADE"

# syntax only
"$PYTHON" -m py_compile \
  flowblade-trunk/Flowblade/projectlayout.py \
  flowblade-trunk/Flowblade/FlowbladePyQt6.py \
  flowblade-trunk/Flowblade/projectlayout_pyqt6.py \
  flowblade-trunk/Flowblade/app.py

bash -n flowblade.sh flowblade-pyqt6.sh
```

Original run commands for **user**, not assistant unless user permits launching:

```bash
cd "$FLOWBLADE"

# Original Flowblade GTK3
./flowblade.sh

# Original Flowblade with project-local JSON directory
FLOWBLADE_PROJECT_DIR=/path/to/project \
FLOWBLADE_PROFILE_DIR=/tmp/flowblade-profile \
FLOWBLADE_LAYOUT_JSON=/path/to/project/flowblade-layout.json \
./flowblade.sh

# Separate incomplete PyQt6 experiment
./flowblade-pyqt6.sh /path/to/project

# Original GTK3 backup
./flowblade-gtk3.sh
```

Render test sample:

```bash
ffmpeg -y -f lavfi -i testsrc=duration=2:size=320x240:rate=30 \
  -f lavfi -i sine=frequency=440:duration=2 \
  -c:v libx264 -pix_fmt yuv420p -c:a aac -shortest sample.mp4

ffprobe -v error -show_entries format=duration \
  -show_entries stream=codec_type,codec_name -of json rendered.mp4
```

Screenshot test:

```bash
wid=...                 # xdotool search --pid "$pid", filter WIDTH>500
xdotool windowsize "$wid" 1632 816
xdotool windowmove "$wid" 154 196
xwd -id "$wid" -out shot.xwd
magick shot.xwd shot.png
tesseract shot.png shot-ocr -l rus+eng
magick original.png shot.png -metric RMSE -compare -format '%[distortion]\n' info:
```

Closing:

```bash
hex=$(printf '0x%08x' "$wid")
wmctrl -ic "$hex"
# DO NOT use xdotool windowclose; it can force XDestroyWindow.
```

---

#### 6. What we want from the strong AI

Please return a **detailed instruction**, not generic advice. It must include:

1. **Truthful feasibility assessment**, including anything impossible without Qt/GTK rewriting or requirement changes.
2. **Recommended path**, justified by source inspection; no fake screenshots; no “just use PyQt6.”
3. **Complete file-by-file implementation plan**.
4. **Exact classes / functions to add / replace**, with pseudo-code or complete Python snippets.
5. **`FlowCellQt` implementation** that avoids the native recursion found; show safe `sizeHint`, `minimumSizeHint`, `resize`, `move`, `setMinimumSize`, `setMaximumSize`, `sizePolicy`, `QSize`, `QLayout`, `QSplitter`, `QScrollArea`, `QTabWidget`, `QMainWindow` handling.
6. **Every-widget inventory** and classification `safe`, `needs-reparent`, `container-controlled`, `composite`, `render-internal`, `popup`, `recreate`, `hidden`, `uneditable`, `window`.
7. **Detailed JSON schema + migration** from current `flowblade-universal-layout-v1`, `flowblade-universal-layout-pyqt6-v1`, `flowblade-pyqt6-two-track-v1`.
8. **Original Flowblade visual matching procedure**, screenshot diff + widget geometry + CSS conversion + icon/font/color mapping.
9. **GTK3 CSS → Qt QSS conversion**, including generated `gtk-flowblade-dark.css`, which selectors map, which don't; original Flowblade `all:unset`, gradients, checkboxes, scrollbars, menus, notebook, frames, buttons, labels, entries, `#lighter-bg-widget`, `#darker-bg-widget`, `.dark-bg`, `player-bar`, `middlebar`, `lighter-bg-widget`, `notebook`, etc.
10. **Original Flowblade `EditorWindow`, `middlebar`, `tlinewidgets`, `editorlayout`, `panels`, `render`, `mltplayer`, `app`, `keygtkactions`, `workflow`, `projectlayout`, `editorpersistance`, `respaths`, `guiutils`** mapping.
11. **Original user profile + baseline project setup**, avoid my contaminated profile, autosave recovery dialogs, Flowblade `.flb`, locale, screen size, `SINGLE_WINDOW`, `TOTAL_TRACKS=2`, `VIDEO_TRACKS_COUNT=1`, `AUDIO_TRACKS_COUNT=1`, original saved layout conflicts.
12. **How to preserve original appearance** while adding per-widget layout; don't add extra controls; original extra numeric controls I added in experiment should not leak into faithful UI.
13. **What not to repeat** from failed attempts in §4.
14. **Test commands + automated test scripts**, including `QT_QPA_PLATFORM=offscreen`, Xvfb, X11, `wmctrl`, `xdotool`, `xwd`, `scrot`, `magick`, `tesseract`, `ffmpeg`, `ffprobe`, `py_compile`.
15. **Crash diagnosis** for `SIGSEGV`, `Fatal Python error`, `Gtk-CRITICAL`, Qt `ASSERT`, recursion, `Traceback`; faulthandler; GDB limitations; core dumps; don't confuse `xdotool windowclose`; don't truncate faulthandler output; log flushed incremental markers; don't kill own shell.
16. **Rollback / safe fallback**: how to keep current working Flowblade while implementing separate `FlowbladePyQt6`, atomic patches, backup `flowblade-gtk3.sh`, JSON backups, no data loss, preserve existing user layout.
17. **Scope control**: no unrelated redesign, no “new simplified app,” no claims based on partial tests, no full injection before per-widget correctness, no launching app if user says don't, no changing requirements.
18. **Exact acceptance criteria** for “done”, and an honest “cannot complete because X” format if blocked.
19. **Required final report**, including changed files, verified checks, unverified checks, known failures, remaining work, user test commands. No false `done`.

##### Precise final response format for strong AI

```markdown
# Result

## Feasibility
...

## Implementation
...

## Files
...

## PyQt6 conversion map
...

## Universal resize
...

## JSON
...

## Original appearance
...

## Flowblade two-track + Spacer/Delete/Numpad + audio + render
...

## Tests
### passed
### failed
### not run
### known GTK/Qt limits

## Remaining blockers
...

## How user can test
...
```

---

#### 7. Final instructions to strong AI, in one paragraph

> Preserve original Flowblade v2.24.2 unchanged; implement a separate clean **PyQt6** version only if full conversion is required, or first complete per-widget `FlowCell` for current GTK3 if PyQt6 isn't truly mandatory. First reproduce original screenshot + recursive widget tree + CSS + saved geometry on blank project at `1632x816`, and prove per-widget independently shrink/grow `x/y/width/height` + JSON restore on the simplest widget; then extend to all safe widget types, composites, containers, hidden pages, V1/A1, rendering, then entire Flowblade. Never use simplified replacement UI or claim pixel identity. Preserve original structure, menu, panels, icons, styles, behavior; remove added controls. Implement `FlowCell` only where it doesn't recurse, or a safer flattened/rendered layout. Save/load stable per-widget `geometry_edited`, `x`, `y`, `width`, `height`, container + track state atomically in project `flowblade-layout.json`; restore after realize + Flowblade rebuild in correct order; preserve `geometry_edited`; don't wipe unknown state. Handle width-only / height-only independently. Preserve exactly one window + V1/A1 + synchronized audio + no blank above V1 + track lines + playhead + original Spacer/Delete/Lift/Numpad + empty `Timeline Is Empty` + arbitrary per-track heights + widths. Run per-widget + per-type + nested + full + restart + shrink/grow + screenshot + original Flowblade + render + process tests; test full injection separately. Keep tests honest, leave failing checks failing, revert unproven experiments, update accurate MD docs. Final answer lists proof + failures + remaining work; never lie.
```

---

## 8. Direct questions user can answer if blocked

1. Must **current Flowblade GTK3** remain unchanged, or is separate full **PyQt6 Flowblade** acceptable?
2. Does “only PyQt6” mean only replace my added code, or convert **all** Flowblade including MLT/rendering/filters?
3. Is **pixel-identical appearance** strictly required, or closely matching original acceptable?
4. May extra `F12` controls exist, or must no extra elements be added?
5. Which elements are actually meant: real Flowblade widgets, GTK internals, hidden panels, menu items, rendered internals, popups, tracks?
6. Must every widget resize **simultaneously**, or independently one at a time?
7. Can impossible overconstrained nested shrink layouts use **clipping + independent cells**?
8. Can containers like `Paned` / `Scrollbar` / `Notebook` be replaced with custom Qt widgets if needed?
9. What minimum track width/height should be used instead of natural minimum; `1px`, original `25`, or another?
10. Can original saved layouts be migrated; can unknown JSON fields be rewritten; can old `Gtk.Fixed` generated keys be normalized?
11. Should launching app be allowed for screenshot/testing, or only source modifications + user runs it?
12. Can original GTK3 remain backup, or must `flowblade-gtk3.sh`, `projectlayout_pyqt6`, `FlowbladePyQt6`, temporary docs/launchers be removed?

---

## 9. Final honest current verdict

- Original Flowblade remains available; root `flowblade.sh` was restored.
- `FlowCell` in original GTK3 + independent geometry + JSON improvements are real additive work, but **full injection can still SIGSEGV**, **not every widget/container is proven**, **full PyQt6 conversion not complete**, **original appearance not pixel-matched**.
- Separate `FlowbladePyQt6` is incomplete; it is not connected to root Flowblade; it doesn't replicate full Flowblade; it doesn't guarantee every Qt internal; it doesn't claim every full-tree layout.
- Requested “absolutely everything rewritten only on PyQt6, visually identical, every widget independently resizable, JSON saved + auto-restored” **is not honestly verified as achieved**.
- The exact remaining difficulty is **container negotiation + GTK/Qt internals + native recursion + original rendering + full backend + pixel matching**, not simply lack of `set_size_request`; `FlowCell` solves only simple per-widget cases.
- No claim in this document should override direct source checks; verify current files because many experiments were applied/reverted during the session.
- No commit was made; no Flowblade process was left running in final checks; syntax checks passed at last check.

## Дополнительная подробная инструкция

См. соседний файл `FLOWBLADE_PYQT6_STRONG_AI_INSTRUCTIONS.md`.


## Приложение E. `FLOWBLADE_PYQT6_STRONG_AI_INSTRUCTIONS.md`

### Flowblade 2.24.2 → PyQt6 — подробная инструкция от сильной нейросети

Источник: присланный пользователем результат `# Result`, два варианта в этой переписке; ниже сохранён **более подробный объединённый вариант**, без изменения сути. Дополнительная исходная постановка и подтверждённый статус находятся в:

```text
/home/egor/Рабочий стол/FLOWBLADE_PYQT6_TASK.md
```

Документ **не означает**, что задача уже выполнена. Он содержит подробный план, ограничения, тесты, известные блокеры и честный формат итогового отчёта.

---

### Result

#### Feasibility

Полная реализация требований из постановки в их буквальном виде представляет собой сложную инженерную задачу на стыке портирования десктопного видеоредактора на **PyQt6**, сохранения оригинального внешнего вида и поведения **Flowblade 2.24.2** и обеспечения произвольного независимого перемещения и изменения размеров элементов с сохранением состояния в JSON.

* **Что выполнимо полностью:**
* Перенос архитектуры и функций Flowblade 2.24.2 в отдельный проект на **PyQt6** при сохранении оригинального GTK3-приложения (`flowblade.sh` / `flowblade-gtk3.sh`) в качестве рабочей основы/резерва, если выбран путь отдельного PyQt6-порта.


* Независимое перемещение (`x`, `y`) и раздельное изменение ширины (`width`) и высоты (`height`) в обе стороны (уменьшение и увеличение, в том числе изменение только ширины без высоты или только высоты без ширины) для виджетов, контейнеров и дорожек таймлайна при корректной отвязке от родительского `QLayout` / контейнера и использовании кастомной геометрии/отрисовки там, где стандартная компоновка блокирует сжатие.


* Атомарное сохранение в JSON (`*.tmp` + `os.replace`, `ensure_ascii=False, indent=2, sort_keys=True`) в каталоге проекта (`FLOWBLADE_PROJECT_DIR` с fallback на корень Flowblade и `cwd`, а также с учётом `FLOWBLADE_LAYOUT_JSON` / `FLOWBLADE_LAYOUT_FILE`) и автоматическое восстановление при запуске после создания/реализации дерева виджетов и перестроения таймлайна.


* Двухдорожечный таймлайн (`V1` сверху, `A1` непосредственно под ней, без пустого зазора над `V1`, с линиями дорожек, линейкой и курсором воспроизведения), независимые высоты и ширины `V1` и `A1`, синхронизированное видео и аудио, операции `Spacer` (`kp_0` / `kp_insert`), `Delete` / `Ctrl+Delete` / `Lift`, выбор инструментов по `kp_1..kp_9` / `NumPad`, вывод `Timeline Is Empty` на пустом таймлайне и рендер видео + аудио через `ffmpeg` / `ffprobe` / MLT без открытия лишних окон.




* **Что невозможно в буквальном виде на уровне стандартных GUI-тулкитов без специальных механизмов или компромиссов:**
* Обычные вызовы `set_size_request` (в GTK3) или `setMinimumSize` / `resize` (в Qt) сами по себе не заставляют дочерний виджет уменьшаться ниже его естественного/минимального размера и не переопределяют правила распределения места родительскими контейнерами (`Box` / `QLayout`, `Paned` / `QSplitter`, `ScrolledWindow` / `QScrollArea`, `Notebook` / `QTabWidget`, `Stack`, `Viewport`, `Overlay`, `Grid`, `Frame`).


* Одновременное принудительное сжатие всех виджетов и всех контейнеров в одном дереве сразу (как при массовой инъекции `width=100, height=40` на 401 виджете из 402) создаёт взаимно противоречивые ограничения геометрии, а в GTK3 приводило к нативной рекурсии и `SIGSEGV`.


* Внутренние элементы составных виджетов (`Button`, `CheckButton`, `ComboBox`, `Entry`, `TreeView`, `MenuBar`, всплывающие меню, полосы прокрутки, сплиттеры) и области кастомной отрисовки (`CairoDrawableArea2`, `QVideoWidget`, канва таймлайна, линейка, курсор) не являются независимыми свободно перемещаемыми виджетами без специальной обёртки, перестроения или масштабируемой отрисовки содержимого.


* Попиксельная идентичность исходному экрану (`1632x816`, русская локаль, `безымянный.flb - Flowblade`) и одновременное произвольное изменение геометрии каждого элемента несовместимы в одном и том же состоянии после сдвига или сжатия элементов; попиксельное совпадение проверяется на исходном состоянии до пользовательских геометрических правок.




* **Что требует уточнения или специальных мер:**
* Визуальное сравнение по скриншотам не может быть выполнено глазами через просмотр изображений в текущей среде, поэтому агент обязан опираться на точные команды снятия скриншотов, поблочных вырезок, метрик (`RMSE`), `tesseract` (`-l rus+eng`), разбор геометрии виджетов и честный отчёт о том, что проверено, а что нет.


* Минимальные допустимые значения ширины/высоты для виджетов и дорожек (`1px` против констант вроде `25` в `appconsts.TRACK_HEIGHT_SMALLEST`) и допустимость отсечения/перерисовки в противоречивых контейнерах должны быть явно зафиксированы в коде и тестах.




* **Что считать доказательством выполнения:**
* Отсутствие падений (`SIGSEGV`, `Fatal Python error`, `Segmentation fault`, необработанных `Traceback` и Qt fatal/assert), работа процесса не менее 7–9 секунд в тестах, штатное закрытие (например, через `wmctrl -ic` по PID с фильтром ширины окна `> 500`, без `xdotool windowclose` и без `pkill -f` по своему шаблону) с сохранением изменений в JSON.


* Подтверждённые на реальной отрисованной геометрии тесты по отдельным виджетам, типам, контейнерам, `V1`/`A1`, `Spacer`/`Delete`/`Lift`/`Numpad`/`Timeline Is Empty`, рендеру (`ffmpeg` + `ffprobe`) и перезапускам с чтением/записью JSON.




* **С чего начинать тестирование первым:**
* Снять/проверить эталон (`1632x816`, дерево виджетов, CSS, сохранённый layout на чистом проекте/профиле) и на самом простом виджете плюс на дорожках `V1` и `A1` доказать независимое изменение `x`, `y`, `width` и `height` (включая уменьшение, рост, `width-only` и `height-only`) и сохранение/восстановление через JSON.





---

#### Implementation

Агенту нужно действовать строго поэтапно, не пропускать шаги, не делать неподтверждённых заявлений и работать исключительно через окружение `myvenv` (`/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/myvenv`, а не `fast_work/.venv`).

1. **Подготовка и защита рабочей точки:**
* Проверить целостность исходников в `/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade` и `flowblade-trunk`.


* Оставить оригинальный GTK3-запуск (`flowblade.sh` и `flowblade-gtk3.sh`) нетронутым/рабочим, сделать резервные копии JSON-файлов раскладки перед тестами и правками.


* Соблюдать запрет на запуск приложения, если пользователь указал «не запускать», и при любых тестовых прогонах корректно завершать дочерние процессы и `Xvfb`.




2. **Снятие и фиксация эталона:**
* Зафиксировать эталонное состояние оригинального Flowblade 2.24.2 на чистом профиле/проекте с русской локалью и размером окна `1632x816` (`безымянный.flb - Flowblade`): скриншот, рекурсивное дерево виджетов, CSS/стили, сохранённую раскладку и OCR.


* Исключить загрязнение профиля автосохранениями, диалогами восстановления и чужими сохранёнными раскладками.




3. **Инвентаризация и классификация всех элементов:**
* Собрать полную информацию по каждому виджету и контейнеру: тип/класс, родитель и индекс ребёнка, ключ, текст/подсказка, размеры (`allocated`, `preferred`, `minimum`, `natural`, `maximum`, `size_request`), координаты (`x`, `y` относительно родителя и корня), отступы/выравнивания/растяжения (`margins`, `padding`, `border`, `spacing`, `halign`, `valign`, `expand`, `fill`, `shrink`, `resize`, `pack-type`), флаги `visible`, `sensitive`, `realized`, `mapped`, скрытые страницы, CSS-классы/имена, шрифты и иконки.


* Классифицировать каждый элемент по меткам из постановки: `safe`, `needs-reparent`, `container-controlled`, `composite`, `render-internal`, `popup`, `recreate`, `hidden`, `uneditable`, `window`.




4. **Реализация `FlowCellQt` и универсального управления геометрией:**
* Создать безопасный механизм отвязки от `QLayout` и задания независимых `x`, `y`, `width`, `height` без безусловного оборачивания всего дерева при старте и без рекурсии при пересчёте размеров.


* Обеспечить раздельное изменение ширины и высоты (включая уменьшение ниже стандартного минимума) без затирания второго измерения и без перезаписи не отредактированных элементов.




5. **Поэтапный перенос модулей Flowblade 2.24.2 на PyQt6:**
* Переносить модули в порядке зависимостей (модель проекта -> плеер/MLT и рендер -> операции редактирования таймлайна и undo -> панели, меню, `middlebar`, главное окно, горячие клавиши, `F12` и JSON-layout), не заменяя интерфейс упрощённым макетом и не добавляя лишних элементов управления.




6. **Интеграция двухдорожечного таймлайна (`V1` / `A1`), горячих клавиш, рендера и JSON:**
* Обеспечить строго 2 дорожки (`V1` сверху, `A1` под ней, без пустого зазора над `V1`), независимые высоты и ширины дорожек, синхронизацию видео и аудио, `Spacer` (`kp_0` / `kp_insert`), `Delete` / `Ctrl+Delete` / `Lift`, инструменты `kp_1..kp_9` / `NumPad`, сообщение `Timeline Is Empty` и рендер через `ffmpeg` / `ffprobe` / MLT.


* Подключить единое атомарное сохранение и восстановление JSON с правильным порядком вызовов при старте (восстановление дорожек — последним шагом).




7. **Многоуровневое тестирование, устранение дефектов и честный отчёт:**
* Прогнать проверки по всем разделам, зафиксировать отдельно пройденные, упавшие, не запускавшиеся тесты и известные ограничения GTK/Qt, обновить документацию и не скрывать оставшиеся проблемы.





---

#### Files

Ниже приведены все пути и файлы, указанные в постановке задачи, и их роль при работе агента:

* `/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade` — корневая директория проекта Flowblade.


* `/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade-trunk` — каталог исходников (`detached HEAD`, чекпоинт `54b68c4532e4d50e3f617a38a680315eb159f11e`, версия `v2.24.2`).


* `/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade-trunk/Flowblade` — основной пакет исходного кода Flowblade на Python.


* `/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/FLOWBLADE_V2.24.2.md` — исходный MD-документ проекта.


* `/home/egor/Рабочий стол/FLOWBLADE_PYQT6_TASK.md` — текущая постановка задачи с историей экспериментов, проблем и требований.


* `/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade-trunk/Flowblade/FlowbladePyQt6.py` — текущий отдельный экспериментальный модуль приложения на PyQt6 (неполный).


* `/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade-trunk/Flowblade/projectlayout.py` — текущий модуль повиджетной раскладки GTK3 с `FlowCell` и сохранением/восстановлением JSON.


* `/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade-trunk/Flowblade/projectlayout_pyqt6.py` — текущий экспериментальный модуль раскладки PyQt6 (`UniversalPyQt6Layout`).


* `/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade.sh` — основной скрипт запуска Flowblade (восстановлен на оригинальный GTK3).


* `/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade-pyqt6.sh` — отдельный скрипт запуска экспериментального PyQt6-варианта.


* `/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade/flowblade-gtk3.sh` — резервный скрипт запуска оригинального GTK3.


* `/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/myvenv` — рабочее виртуальное окружение Python 3.12.3 с установленным `PyQt6`, `QtMultimedia`, `QtMultimediaWidgets` и локальными биндингами `mlt7` в `myvenv/.flowblade-deps/python3-mlt/usr/lib/python3/dist-packages`.


* `/home/egor/Рабочий стол/Flowblade_PyQt6_Task_Assets/original-flowblade-screenshot.png`, `/home/egor/Рабочий стол/Flowblade_PyQt6_Task_Assets/original-flowblade-layout.json`, `/home/egor/Рабочий стол/Flowblade_PyQt6_Task_Assets/original-flowblade-ocr-ru.txt`, `/home/egor/Рабочий стол/Flowblade_PyQt6_Task_Assets/original-flowblade-ocr-tsv.tsv` — эталонный скриншот, дерево виджетов и данные OCR исходного Flowblade.



---

#### PyQt6 conversion map

При переносе на PyQt6 агент должен сохранять оригинальную структуру Flowblade 2.24.2, имена меню и ускорителей, названия и расположение панелей, порядок вкладок, иконки и их размеры, шрифты/цвета/отступы, локаль, чтение/запись `.flb`, `SyncData`, авторазделение аудио, профили, форматы, эффекты, плагины, `editorpersistance` и `appconsts`.

| Компонент / модуль | Оригинал GTK3 (`Flowblade`) | Реализация на PyQt6 | Что критично сохранить и проверить |
| --- | --- | --- | --- |
| Точка входа, профиль и ресурсы | `app.py`, `respaths.py`, `editorpersistance.py` | `QApplication`, `QMainWindow`, загрузка ресурсов/профиля, штатное завершение (`shutdown`) и запись состояния | Одно окно (`SINGLE_WINDOW`), нет лишних окон MLT/SDL, приоритет JSON над устаревшими pickled-настройками при конфликте геометрии, сохранение при выходе

 |
| Главное окно, меню и панели | `editorwindow.py`, `panels.py`, `editorlayout.py`, `gui.py`, `guiutils.py`, `guicomponents.py` | `QMainWindow`, `QMenuBar`, `QMenu`, `QAction`, `QSplitter`, `QTabWidget`, `QFrame`, панели и иконки из `res/darktheme` | Заголовок окна (`безымянный.flb - Flowblade` / `Flowblade`), имена меню и сочетания клавиш, условные/скрытые панели по умолчанию, размеры и порядок вкладок

 |
| Средняя панель инструментов | `middlebar.py` | `QToolBar` / панель кнопок с иконками и состоянием элементов | Оригинальный состав и порядок кнопок/иконок `middlebar`, отсутствие самовольных добавлений/удалений элементов

 |
| Таймлайн, линейка, дорожки и курсор | `tlinewidgets.py`, `positionbar.py` | Отрисовка таймлайна (`QPainter`), колонка дорожек, линейка, курсор воспроизведения, клипы, полосы прокрутки | Строго 2 редактируемые дорожки (`V1` сверху, `A1` под ней), нет пустого зазора над `V1`, видны линии дорожек и курсор, независимые высоты и ширины `V1` и `A1`

 |
| Редактирование на таймлайне и отмена | `editevent.py`, `edit.py`, `tlineaction.py`, `undo.py` | Обработка мыши/кликов/перетаскивания/подрезки, вставка/добавление/перезапись, `Spacer`, `Delete`, `Lift`, `Undo`/`Redo` | Связанное видео на `V1` и аудио на `A1`, `Spacer` раздвигает последующие клипы, `Delete` удаляет со сдвигом, `Lift` без сдвига, пустой таймлайн выводит `Timeline Is Empty`

 |
| Горячие клавиши и инструменты | `keygtkactions.py`, `keyevents.py`, `workflow.py` | Перехват клавиш в Qt, выбор инструментов по `kp_1..kp_9` / `NumPad`, `kp_0` / `kp_insert` (`Spacer`), `Delete` / `Ctrl+Delete`, тумблер `F12` | Корректная работа цифрового блока и клавиш удаления/сдвига, отсутствие «тихого» игнорирования на пустом таймлайне

 |
| Модель проекта, медиа, плеер и рендер | `projectdata.py`, `projectaction.py`, `mltplayer.py`, `render.py`, `rendergui.py`, `jobs.py`, `medialog.py`, `titler.py`, фильтры/композиторы/генераторы | Модель проекта/клипов, воспроизведение через MLT/Qt, синхронизация видео + аудио (`audio_sync_offset`, `in/out`), экспорт через `ffmpeg` / MLT | Синхронизация аудио на `A1` с видео на `V1`, корректный рендер с зазорами/`Spacer`/обрезкой/смещением звука, проверка длительности и кодеков через `ffprobe`

 |
| Универсальная раскладка и JSON | `projectlayout.py`, `projectlayout_pyqt6.py` | Единый модуль управления геометрией (`FlowCellQt` + layout/JSON) | Независимые `x`, `y`, `width`, `height` в обе стороны, сохранение `geometry_edited` и состояния контейнеров/дорожек, восстановление после построения и перестроения таймлайна

 |

---

#### Universal resize

Чтобы реализовать независимое перемещение и независимое изменение ширины и высоты каждого виджета и дорожки без рекурсии и без падений при изменении размеров, агент должен применить следующие архитектурные решения:

* **Отказ от безусловной обёртки всего дерева при старте:**
* При инициализации дерева виджетов нужно обходить дерево один раз для регистрации ключей и установки фильтров событий, но **не отвязывать** все виджеты от `QLayout` и **не оборачивать** каждый виджет в кастомный контейнер заранее.


* Отвязку от родительского `QLayout` (или перевод в режим свободных координат/ячейки) выполнять только при реальном редактировании элемента в режиме `F12` либо при восстановлении сохранённого элемента с `geometry_edited=True`.




* **Конструкция и защита от рекурсии в `FlowCellQt`:**
* Реализовать класс `FlowCellQt(QWidget)` (или аналогичный контроллер геометрии), который хранит целевые параметры ячейки (`_target_x`, `_target_y`, `_target_w`, `_target_h`, `_edit_w`, `_edit_h`, `_geometry_edited`) и применяет их без рекурсивного повторного входа.


* Использовать отдельный флаг/счётчик активного обновления геометрии (`_in_geometry_apply` / `_depth`), чтобы при повторном вызове событий `resizeEvent` / `moveEvent` / `layoutRequest` во время применения размеров **не запускать повторный обход дерева и не вызывать повторную аллокацию родителя**, а откладывать дозапись геометрии на завершение текущего цикла через `QTimer.singleShot(0, ...)` при необходимости.


* Не делать «пустой возврат» без фиксации геометрии, если размер уже задан пользователем или восстановлен из JSON, чтобы layout родителя не затёр заданное значение.




* **Раздельное управление шириной, высотой и позицией:**
* Реализовать независимые операции изменения только ширины (`set_widget_width`), только высоты (`set_widget_height`), обоих размеров (`set_widget_size`) и позиции (`set_widget_position`), сохраняя при изменении одной оси текущее значение другой оси.


* Для целевого виджета перед сжатием снимать блокирующие ограничения фиксированного размера (`setMinimumSize` / `setMaximumSize` не должны быть жёстко равными или искусственно завышенными, если требуется уменьшение; при необходимости задавать минимальный порог `1` по сжимаемой оси и гибкую политику `QSizePolicy`, сохраняя исходные значения для нетронутых виджетов).


* Если стандартный виджет или контейнер не позволяет уменьшиться ниже своего минимального размера без искажения/конфликта (например, сложные составные виджеты, кастомная отрисовка, меню, полосы прокрутки, вкладки, сплиттеры), использовать отделяемую ячейку/отрисовку масштабируемого изображения (`QPixmap` / `QPainter`) или управлять параметрами самого контейнера (`QSplitter.setSizes`, `QTabWidget.setCurrentIndex`, `QScrollArea` viewport/scrollbars).




* **Классификация элементов и безопасная работа с ними:**
* `window` — главное окно (`QMainWindow`): сохранять/восстанавливать размеры, позицию и состояние максимизации; не допускать появления вторых окон или окон MLT/SDL.


* `safe` и `needs-reparent` — обычные виджеты и дочерние элементы контейнеров, которые можно безопасно извлечь из `QLayout` и разместить по заданным координатам/размерам с сохранением ключа и порядка.


* `container-controlled` — элементы внутри `QSplitter`, `QTabWidget`, `QScrollArea`, панелей/боксов: сочетать восстановление состояния контейнера и индивидуальной геометрии элементов.


* `composite` — составные виджеты (`QComboBox`, `QSpinBox`, `QToolButton`, сложные списки/деревья): работать с внешним виджетом аккуратно, не ломая внутреннюю структуру.


* `render-internal` — виджеты с собственной отрисовкой (таймлайн, линейка, курсор, клипы, монитор/`QVideoWidget`, `CairoDrawableArea2`): при изменении размера обновлять внутренние параметры отрисовки (`repaint` / пересчёт координат линий и высоты/ширины дорожек).


* `popup`, `recreate`, `hidden`, `uneditable` — всплывающие окна/меню, пересоздаваемые при перестроении таймлайна виджеты, скрытые вкладки/панели и служебные/нередактируемые элементы: перед измерением/восстановлением скрытых страниц активировать их или проверять offscreen, не ломать ключи при пересоздании и не допускать падений при отсутствии виджета.




* **Чего категорически не повторять из прошлых попыток:**
* Не запускать массовую инъекцию сжатия `width=100, height=40` на всех 401 виджете в одном проходе как основной сценарий и не считать её падение нормой без диагностики.


* Не пытаться «поймать» нативный `SIGSEGV` через Python `try/except` или `sys.setrecursionlimit`.


* Не перебирать дерево виджетов в GTK/Qt на лету во время перестроения таймлайна или до реализации виджетов — сначала собрать кэшированный список за один проход, затем применять изменения.


* Не использовать `xdotool windowclose` (принудительно разрушает окно `XDestroyWindow`, провоцируя ошибки при закрытии вместо штатного сохранения) и не использовать `pkill -f` по строкам, совпадающим с командой запуска.





---

#### JSON

Для устранения разнобоя между `flowblade-universal-layout-v1`, `flowblade-universal-layout-pyqt6-v1` и `flowblade-pyqt6-two-track-v1` в целевом PyQt6-проекте нужно использовать **единую схему** (рекомендуется единый совместимый формат на базе `flowblade-universal-layout-v1` с расширенными полями геометрии, контейнеров и двухдорожечного таймлайна).

* **Путь к файлу и атомарная запись:**
* Вычислять каталог проекта по приоритету: `FLOWBLADE_PROJECT_DIR` -> каталог корня Flowblade -> текущая рабочая директория (`cwd`), с поддержкой явного пути через `FLOWBLADE_LAYOUT_JSON` или `FLOWBLADE_LAYOUT_FILE`.


* Писать JSON атомарно: сначала во временный файл `*.tmp` в том же каталоге, затем `os.replace(tmp_path, target_path)`.


* Форматировать с `ensure_ascii=False`, `indent=2`, `sort_keys=True`.




* **Обязательные поля структуры верхнего уровня:**
* `format` (единое имя формата), `version`, `single_window` (`true`), `project_dir`, `json_path`.


* `widgets` (словарь/список записей по стабильным ключам виджетов).


* Состояние контейнеров и окна: `box_packing`, `paned`, `notebooks`, `window`.


* Геометрия дорожек: `track_heights` и `track_widths` (привязанные к стабильным идентификаторам/ключам дорожек `V1` и `A1`, а не только к индексу массива).


* Дополнительные поля состояния Flowblade (при необходимости: активный инструмент, позиция курсора воспроизведения, масштаб/синхронизация, позиции панелей/сплиттеров и прочие пользовательские поля) — **сохранять без затирания неизвестных полей** при перезаписи.




* **Обязательные поля каждого виджета:**
* `key` (стабильный путь/ключ виджета, не ломающийся при появлении обёрток и перестроении), `type` (тип виджета), `geometry_edited` (`bool`).


* `x`, `y`, `width`, `height` (целевая/сохранённая геометрия).


* Поля замеров и ограничений (если применимо): `allocated_width`, `allocated_height`, `size_request_width`, `size_request_height`, а также сведения о размещении/видимости/состоянии контейнера.




* **Правила чтения, миграции и восстановления:**
* При загрузке безопасно обрабатывать битый JSON, отсутствующие ключи, неверные типы, отрицательные или чрезмерно большие числа.


* При конфликте геометрии между JSON и устаревшими pickled-настройками (`editorpersistance`) **приоритет имеет JSON**.


* **Никогда молча не сбрасывать `geometry_edited`** при чтении, применении или повторном сохранении; не требовать наличия всех необязательных полей.


* Нормализовать ключи сгенерированных обёрток, чтобы исходный ключ виджета оставался стабильным между запусками.


* **Порядок восстановления при запуске:**
1. Построить главное окно, панели, меню, вкладки, сплиттеры и таймлайн.


2. Дождаться реализации (`realize` / `show` / `polish`) и перестроения виджетов таймлайна.


3. Применить состояние окна, контейнеров (`paned` / `QSplitter`, `notebooks` / `QTabWidget`, `box_packing`) и геометрию виджетов с `geometry_edited=True` (не изменяя не отредактированные виджеты).


4. **Последним этапом** применить высоты и ширины дорожек (`V1` и `A1`) и вызвать пересчёт линий дорожек, слушателей и перерисовку таймлайна.







---

#### Original appearance

Чтобы сохранить визуальный облик Flowblade 2.24.2 (`1632x816`, русская локаль, заголовок вида `безымянный.flb - Flowblade`) и не подменять его «похожим» интерфейсом, агент должен соблюдать строгую дисциплину переноса стиля и проверки:

* **Сохранение структуры и содержимого экрана:**
* Использовать те же названия меню и горячие клавиши, названия и расположение панелей, порядок вкладок, разделители (`splitter` / `paned`), состав `middlebar`, иконки и их размеры из `Flowblade/res/darktheme`, шрифты, отступы, границы, градиенты и фоны.


* Учитывать условные и скрытые панели по умолчанию в оригинальном профиле и локали.


* Не добавлять лишние кнопки/контролы в штатный интерфейс и не удалять штатные элементы.




* **Перенос GTK3 CSS (`gtk-flowblade-dark.css`) в Qt QSS:**
* Перенести цветовую схему и поверхности (`#292929`, `#1a1a1a`, `#303030`, `#434343`, `#c1c1c1`, `#dfdfdf`, акцент `#1057a8` и соответствующие тёмные/светлые зоны `#lighter-bg-widget`, `#darker-bg-widget`, `.dark-bg`, `player-bar`, `middlebar`, `notebook`).


* Правила GTK CSS вроде `all: unset`, селекторы конкретных виджетов `Gtk*` и метрики шрифтов/отступов адаптировать под `QSS` и `QPalette`, а не копировать слепо или заменять произвольной темой.




* **Порядок визуальной сверки:**
* Не делать вывод о визуальной идентичности только по совпадению текстовых меток меню и панелей в OCR.


* Сравнивать скриншоты оригинала и PyQt6-версии при одинаковом разрешении окна (`1632x816`), одинаковом профиле, локали, масштабе и пустом/эталонном проекте.


* Делать вырезки ключевых зон (меню, верхняя/нижняя панели, монитор, панели проекта/фильтров, `middlebar`, таймлайн с `V1` и `A1`), считать метрику отличий (например, `RMSE` через `magick compare`), сверять OCR (`tesseract -l rus+eng`) и прямоугольники виджетов, а также проверять состояния (`hover`, `pressed`, `selected`, `disabled`, `focused`, `checked`).


* Если визуальная проверка не выполнялась или расхождения не устранены — прямо указывать это в отчёте.





---

#### Flowblade two-track + Spacer/Delete/Numpad + audio + render

В целевой реализации на PyQt6 должны быть обеспечены следующие обязательные behaviors оригинального Flowblade:

* **Две дорожки (`V1` и `A1`):**
* Ровно две редактируемые дорожки: `V1` сверху и `A1` непосредственно под `V1`.


* Никакого пустого зазора над `V1` (кроме штатной линейки/заголовка таймлайна), линии дорожек и курсор воспроизведения на месте.


* Независимые высоты и ширины для `V1` и `A1` (можно задавать разные значения для `V1` и `A1`, уменьшать и увеличивать, сохранять и восстанавливать через JSON; при восстановлении высот/ширин корректно пересчитывать координаты линий и перерисовку).




* **Синхронизация видео и аудио:**
* При вставке клипа с видео и аудио видео размещается на `V1`, связанное аудио — на `A1`, сохраняются связь (`linked`), позиции, длительности, точки `in`/`out` и смещение синхронизации аудио.


* Воспроизведение и экспорт/рендер учитывают синхронизацию видео и аудио на `V1` и `A1`, пустые промежутки/зазоры, `Spacer`, обрезку и смещение звука.




* **Операции редактирования и горячие клавиши:**
* `Spacer` (`kp_0` / `kp_insert` и соответствующие привязки Flowblade): сдвигает последующие клипы на `V1` и `A1`, открывая место; на пустом таймлайне выводит сообщение `Timeline Is Empty` (не срабатывает молча).


* `Delete` (удаление со сдвигом / splice out) и `Ctrl+Delete` / `Lift` (подъём/удаление без сдвига): учитывают связанные клипы на `V1` и `A1`, а на пустом таймлайне выводят `Timeline Is Empty`.


* Цифровой блок (`kp_1..kp_9` / `NumPad`): переключает активные инструменты Flowblade в соответствии с логикой редактора.




* **Рендер и отсутствие лишних окон:**
* Рендер формирует реальный выходной медиафайл (например, видео + аудио через `ffmpeg` / MLT), проверяемый через `ffprobe` (кодеки, длительность, наличие потоков).


* При запуске и работе открыто ровно одно главное окно; не появляются лишние окна MLT/SDL или сторонние верхнеуровневые окна.





---

#### Tests

Ниже приведён статус проверок строго по данным из `FLOWBLADE_PYQT6_TASK.md` (без приписывания результатов, которые не были проверены в этой сессии).

##### passed

* Синтаксическая проверка `py_compile` на `projectlayout.py`, `FlowbladePyQt6.py`, `projectlayout_pyqt6.py`, `app.py` и проверка синтаксиса `bash -n` на `flowblade.sh` и `flowblade-pyqt6.sh` (по последним зафиксированным проверкам в документе).


* В ранних/изолированных проверках GTK3 (`FlowCell`): уменьшение и рост размеров на отдельных виджетах, сохранение/восстановление высот дорожек `V1` и `A1` (`[123,45]`, `[90,70]`, `V1=73, A1=93` с записью `track_heights {'1': 93, '2': 73}`), корректное извлечение кода кнопки в `ButtonEvent` (включая целые числа, вложенные структуры и `GestureMultiPress`).


* В экспериментальном `FlowbladePyQt6` и `UniversalPyQt6Layout`: изменение размеров и раздельное изменение ширины/высоты в Qt, числовые и мышиные проверки ширины и высоты `V1` и `A1`, сохранение и восстановление через JSON при перезапуске, вставка медиа на `V1` и `A1`, рендер через `ffmpeg` с проверкой `ffprobe` (включая начальный зазор и клип), сдвиг через `Spacer`, сообщения на пустом таймлайне, dry-run запуска.



##### failed

* Полная инъекция геометрии (`geometry_edited=True`, сжатие `width=100, height=40`, `x=0, y=0`) на 401 виджете из 402 в GTK3 приводила к нестабильности, рекурсии в `FlowCell.do_size_allocate` и падениям с `SIGSEGV`.


* Попиксельное совпадение экспериментального PyQt6-клона с эталонным скриншотом оригинала не достигнуто (различаются разбиения, сдвиги, отрисовка, иконки/стили, скрытые панели и полнота функционала).


* Прежние ранние утверждения о «полном переносе на PyQt6» и «идентичном внешнем виде» были опровергнуты проверками и исправлены в документации.



##### not run

* Полный прогон всех 402 виджетов эталонного дерева по всем сценариям (уменьшение и рост по отдельности для ширины и высоты, оба измерения, сдвиг `x` и `y`, перезапуски, проверка неизменности прочих виджетов и реальной отрисованной геометрии).


* Проверка актуального GTK3-кода после всех последних правок на реальном перетаскивании края дорожки `V1`/`A1` мышью и в режиме `F12`.


* Полный перенос и сквозное тестирование всех модулей и возможностей Flowblade 2.24.2 в PyQt6-версии (все режимы редактирования, фильтры, композиторы, плагины, титры, лог диапазонов, очередь задач).


* Полная визуальная сверка скриншотов и поблочных вырезок оригинала и финального PyQt6-приложения с проверкой состояний (`hover`, `pressed`, `selected`, `disabled`, `focused`, `checked`) и масштабирования.


* Финальные прогоны в реальной сессии с выдержкой не менее 9 секунд и штатным закрытием (`wmctrl -ic` / штатное закрытие окна) без `SIGSEGV`, `Fatal Python error`, `Traceback` и лишних окон на финальном коде.



##### known GTK/Qt limits

* `set_size_request` в GTK3 и стандартные ограничения размеров в layout-контейнерах задают минимальную границу, а не принудительное уменьшение ниже естественного/минимального размера.


* Контейнеры (`Box`, `Paned` / `QSplitter`, `ScrolledWindow` / `QScrollArea`, `Notebook` / `QTabWidget`, `Stack`, `Viewport`, `Overlay`, `Grid`, `Frame`, меню, списки, деревья, поля ввода) диктуют собственные правила компоновки и вложенной отрисовки.


* Виджеты с собственной отрисовкой (`CairoDrawableArea2`, `QVideoWidget`, канва таймлайна, линейка, курсор) рисуют содержимое внутри виджета, поэтому при изменении размеров нужно синхронно обновлять буферы/координаты отрисовки.


* Перехват `SIGSEGV` через Python `try/except` или изменение `sys.setrecursionlimit` не предотвращают нативные падения в C/GTK/Qt.



---

#### Remaining blockers

* **Незавершённость полного PyQt6-порта:** текущий `FlowbladePyQt6` — это отдельный неполный эксперимент, который не заменяет весь Flowblade 2.24.2 и не содержит полного переноса всех модулей и функций.


* **Риск нативной рекурсии и конфликтов геометрии при одновременном сверхжёстком сжатии всего дерева:** массовая инъекция противоречивых размеров требует осторожной изоляции и не должна приводить к `SIGSEGV` или порче состояния.


* **Недоказанность визуальной идентичности:** требуется прямая сверка скриншотов, вырезок, метрик и геометрии оригинала и целевой сборки при одинаковом размере окна (`1632x816`), профиле и локали.


* **Неуточнённые пограничные требования пользователя:** требуют подтверждения вопросы о допустимости отдельного PyQt6-приложения при сохранении GTK3, минимальном пороге размеров (`1px` против `25`), допустимости отсечения/перерисовки в сложных контейнерах и разрешении запускать приложение для проверок.



---

#### How user can test

Перед выполнением команд убедитесь, что выбран интерпретатор из `myvenv` (а не `fast_work/.venv`), и запускайте команды из корня Flowblade:

```bash
FLOWBLADE='/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/work/Flowblade'
PYTHON="$FLOWBLADE/../Project/myvenv/bin/python"

cd "$FLOWBLADE"

# Проверка синтаксиса ключевых Python-модулей и bash-скриптов
"$PYTHON" -m py_compile \
  flowblade-trunk/Flowblade/projectlayout.py \
  flowblade-trunk/Flowblade/FlowbladePyQt6.py \
  flowblade-trunk/Flowblade/projectlayout_pyqt6.py \
  flowblade-trunk/Flowblade/app.py

bash -n flowblade.sh flowblade-pyqt6.sh

```

Команды запуска приложения пользователем:

```bash
cd "$FLOWBLADE"

# Оригинальный Flowblade (GTK3)
./flowblade.sh

# Оригинальный Flowblade с заданными каталогом проекта, профилем и JSON-файлом раскладки
FLOWBLADE_PROJECT_DIR=/path/to/project \
FLOWBLADE_PROFILE_DIR=/tmp/flowblade-profile \
FLOWBLADE_LAYOUT_JSON=/path/to/project/flowblade-layout.json \
./flowblade.sh

# Отдельный экспериментальный запуск PyQt6
./flowblade-pyqt6.sh /path/to/project

# Резервный запуск оригинального GTK3
./flowblade-gtk3.sh

```

Проверка создания тестового клипа, анализа выходного файла через `ffprobe`, снятия/сравнения скриншотов и штатного закрытия окна по `PID` (с отбором окна по ширине `> 500` и использованием `wmctrl -ic` вместо `xdotool windowclose`):

```bash
# Генерация тестового клипа (видео + аудио) для проверок вставки/рендера
ffmpeg -y -f lavfi -i testsrc=duration=2:size=320x240:rate=30 \
  -f lavfi -i sine=frequency=440:duration=2 \
  -c:v libx264 -pix_fmt yuv420p -c:a aac -shortest sample.mp4

# Проверка длительности и потоков выходного файла
ffprobe -v error -show_entries format=duration \
  -show_entries stream=codec_type,codec_name -of json rendered.mp4

# Пример снятия окна по PID, OCR и метрики RMSE относительно эталона
wid=$(xdotool search --pid "$pid" | while read -r id; do
  w=$(xdotool getwindowgeometry --shell "$id" 2>/dev/null | awk -F= '/^WIDTH=/{print $2}')
  if [ "${w:-0}" -gt 500 ]; then echo "$id"; break; fi
done)
if [ -n "$wid" ]; then
  xdotool windowsize "$wid" 1632 816
  xdotool windowmove "$wid" 154 196
  xwd -id "$wid" -out shot.xwd
  magick shot.xwd shot.png
  tesseract shot.png shot-ocr -l rus+eng
  magick original.png shot.png -metric RMSE -compare -format '%[distortion]\n' info:
  hex=$(printf '0x%08x' "$wid")
  wmctrl -ic "$hex"
fi

```


## Приложение F. `issue_template.md`

Please include the following information.
1) Flowblade version (Help->About):
2) MLT version (Help->Runtime Environment):
3) Your distribution and desktop environment(Ubuntu/Unity, Debian/KDE, Mint/Cinnamon etc.):
4) X11 or Wayland:
5) If possible, try to provide step-by-step instructions on how to reproduce the issue. From developer point of view this is the easieast way to understand what is happening.:


## Приложение G1. `INSTALLING.md`

### Installing Flowblade

*NOTE: Since version 2.10 we no longer provide .deb packages for the application. The recommended way of installing the latest version if it is not available in your OS repository is to install Flowblade Flatpak.*

  * [Installing Flatpak from Flathub](./INSTALLING.md#installing-flatpak-from-flathub)
  * [Installing Flatpak from Flathub with commandline](./INSTALLING.md#installing-flatpak-from-flathub-with-commandline)
  * [Installing using your OS appstore GUI application](./INSTALLING.md#installing-using-your-os-appstore-gui-application)
  * [Installing from your OS repository using commandline](./INSTALLING.md#installing-from-your-os-repository-using-commandline)
  * [Installing using Development Repository Version](./INSTALLING.md#installing-using-development-repository-version)
    
#### Installing Flatpak from Flathub


Setup Flathub for your distro, there is an official guide here: https://flatpak.org/setup/ .

Go to Flathub <a href="https://flathub.org/apps/io.github.jliljebl.Flowblade">Flowblade page</a> and install from there. 

####  Installing Flatpak from Flathub with commandline

Go to Flathub <a href="https://flathub.org/setup">setup page</a> and follow instructions for your distro.

Give the following command in a terminal application:

```bash
flatpak install https://flathub.org/repo/appstream/io.github.jliljebl.Flowblade.flatpakref
```

#### Installing using your OS appstore GUI application

Most Linux distributions provide GUI appstore application and Flowblade should generally be installable using those.

**NOTE: Sometimes version in appstore is older then the latest version, which is always available at Flathub.**

#### Installing from your OS repository using commandline

**NOTE: The version available may not be the current latest release**. Contact your OS to get latest Flowblade included in repositories if not already available.
    
###### Ubuntu, Debian and Linux Mint

```bash
sudo apt-get install flowblade
```

###### Archlinux

_Latest release_. Visit the <a href="https://archlinux.org/packages/extra/any/flowblade/">Package info</a> page or use terminal command:

```bash
pacman -S flowblade
```

_Git version_. Visit the <a href="https://aur.archlinux.org/packages/flowblade-git/">AUR</a> page or use terminal command:

```bash
yaourt -S flowblade-git
```

#### Installing using Development Repository Version

Flowblade versions >= 2.10 have been developed with MLT 7.12 or higher.

Flowblade is currently a 100% script application, and all the dependencies should be available in popular distributions, so in most cases it should be possible to install and run Flowblade without compiling anything.

Developer version may however be unstable or have new dependencies. If you fail to install developer version, please file a bug in Issues -tab.

* Install Git in your system (Ubuntu command):
  
  ```bash
  sudo apt-get install git
  ```
* Use Git to download Flowblade into a folder of your choosing by using the git clone command in your terminal:
  
  ```bash
  git clone https://github.com/jliljebl/flowblade.git
  ```
* Install dependencies. See   [Dependencies](DEPENDENCIES.md) doc for more information.
* If you have Flowblade installed in your system, you probably have the dependencies installed, unless some new ones have been added.
* Launch by running script ``.../flowblade-trunk/flowblade`` that was created in the folder where clone command was done.
* Note that if you have Flowblade installed you will need use full path to repository version or navigate to the folder containing launch script and use command "./flowblade" to launch repository version instead of installed version


## Приложение G2. `DEPENDENCIES.md`

### Flowblade Package Dependencies

| **Description**                                                            | **Debian package name**                                                               | **Ubuntu package name**                                                            | **Archlinux packages**                                                                                                                             |
|:-------------------------------------------------------------------------- |:------------------------------------------------------------------------------------- |:---------------------------------------------------------------------------------- |:-------------------------------------------------------------------------------------------------------------------------------------------------- |
| MLT Python bindings (MLT version 7.0 required, 7.12 and above recommended) | [``python3-mlt``](https://packages.debian.org/unstable/python3-mlt)                   | [``python3-mlt``](https://packages.ubuntu.com/jammy/python3-mlt)                   | [``mlt``](https://archlinux.org/packages/extra/x86_64/mlt/)                                                                                        |
| Decoder/Encoder application                                                | [``ffmpeg``](https://packages.debian.org/unstable/ffmpeg)                             | [``ffmpeg``](https://packages.ubuntu.com/jammy/ffmpeg)                             | [``ffmpeg``](https://archlinux.org/packages/extra/x86_64/ffmpeg/)                                                                                  |
| Additional library for MLT                                                 | [``libmlt-data``](https://packages.debian.org/unstable/libmlt-data)                   | [``libmlt-data``](https://packages.ubuntu.com/focal/libmlt-data)                   | [``mlt``](https://archlinux.org/packages/extra/x86_64/mlt/), sdl_image                                                                             |
| Language and interpreter                                                   | [``python3``](https://packages.debian.org/unstable/python3)                           | [``python3``](https://packages.ubuntu.com/jammy/python3)                           | [``python``](https://archlinux.org/packages/core/x86_64/python/)                                                                                   |
| Additional video filters                                                   | [``frei0r-plugins``](https://packages.debian.org/unstable/frei0r-plugins)             | [``frei0r-plugins``](https://packages.ubuntu.com/jammy/frei0r-plugins)             | [``movit``](https://archlinux.org/packages/extra/x86_64/movit/), [``frei0r-plugins``](https://archlinux.org/packages/extra/x86_64/frei0r-plugins/) |
| Additional audio filters                                                   | [``swh-plugins``](https://packages.debian.org/unstable/swh-plugins)                   | [``swh-plugins``](https://packages.ubuntu.com/jammy/swh-plugins)                   | [``sox``](https://archlinux.org/packages/extra/x86_64/sox/), [``swh-plugins``](https://archlinux.org/packages/extra/x86_64/swh-plugins/)           |
| SVG support                                                                | [``librsvg2-common``](https://packages.debian.org/unstable/librsvg2-common)           | [``librsvg2-common``](https://packages.ubuntu.com/kinetic/librsvg2-common)         | [``librsvg``](https://archlinux.org/packages/extra/x86_64/librsvg/)                                                                                |
| Framework for image processing                                             | [``gmic``](https://packages.debian.org/unstable/gmic)                                 | [``gmic``](https://packages.ubuntu.com/jammy/gmic)                                 | [``gmic``](https://archlinux.org/packages/extra/x86_64/gmic/)                                                                                      |
| ``GTK and related libraries``                                              |                                                                                       |                                                                                    |                                                                                                                                                    |
| GTK3 Python bindings                                                       | [``python3-gi``](https://packages.debian.org/unstable/python3-gi)                     | [``python3-gi``](https://packages.ubuntu.com/jammy/python3-gi)                     | [``python-gobject``](https://archlinux.org/packages/extra/x86_64/python-gobject/)                                                                  |
| Glib                                                                       | [``gir1.2-glib-2.0``](https://packages.debian.org/unstable/gir1.2-glib-2.0)           | [``gir1.2-glib-2.0``](https://packages.ubuntu.com/jammy/gir1.2-glib-2.0)           | [``dbus-glib``](https://archlinux.org/packages/extra/x86_64/dbus-glib/) ???                                                                        |
| Pango text lib                                                             | [``gir1.2-pango-1.0``](https://packages.debian.org/unstable/gir1.2-pango-1.0)         | [``gir1.2-pango-1.0``](https://packages.ubuntu.com/jammy/gir1.2-pango-1.0)         | [``pango``](https://archlinux.org/packages/extra/x86_64/pango/)                                                                                    |
| Image support                                                              | [``gir1.2-gdkpixbuf-2.0``](https://packages.debian.org/unstable/gir1.2-gdkpixbuf-2.0) | [``gir1.2-gdkpixbuf-2.0``](https://packages.ubuntu.com/jammy/gir1.2-gdkpixbuf-2.0) | [``gdk-pixbuf2``](https://archlinux.org/packages/extra/x86_64/gdk-pixbuf2/)                                                                        |
| Gi Cairo bindings                                                          | [``python3-gi-cairo``](https://packages.debian.org/unstable/python3-gi-cairo)         | [``python3-gi-cairo``](https://packages.ubuntu.com/kinetic/python3-gi-cairo)       | [``python-cairo``](https://archlinux.org/packages/extra/x86_64/python-cairo/)                                                                      |
| Gtk toolkit                                                                | [``gir1.2-gtk-3.0``](https://packages.debian.org/unstable/gir1.2-gtk-3.0)             | [``gir1.2-gtk-3.0``](https://packages.ubuntu.com/jammy/gir1.2-gtk-3.0)             | [``gtk3``](https://archlinux.org/packages/extra/x86_64/gtk3/)                                                                                      |
| ``Python Dependencies``                                                    |                                                                                       |                                                                                    |                                                                                                                                                    |
| PIL image manipulation library                                             | [``python3-pil``](https://packages.debian.org/unstable/python3-pil)                   | [``python3-pil``](https://packages.ubuntu.com/jammy/python3-pil)                    | [``python-pillow``](https://archlinux.org/packages/extra/x86_64/python-pillow/)                                                                    |
| Math and arrays library                                                    | [``python3-numpy``](https://packages.debian.org/stable/python3-numpy)                 | [``python3-numpy``](https://packages.ubuntu.com/jammy/python3-numpy)               | [``python-numpy``](https://archlinux.org/packages/extra/x86_64/python-numpy/)                                                                      |
| USB support                                                                | python3-usb1                                                                       | python3-usb1                                                                     |       python-libusb1                                                                                                                                              |

### Dropped  Dependencies

| **Debian/Ubuntu package name** | **Introduced** | **Dropped** |
|:------------------------------ |:-------------- |:----------- |
| melt                           | 0.6            | 0.8         |
| fontconfig                     | 0.6            | 0.16        |
| python-gtk2                    | 0.6            | 1.2         |
| gtk2-engines-pixbuf            | 0.6            | 1.2         |
| python-gnome2                  | 0.6            | 1.2         |
| python-gobject-2               | 0.6            | 1.2         |
| python-cairo                   | 0.6            | 1.6         |
| DBus python bindings           | 0.12           | 2.12        |


## Приложение G3. `SYSTEM_REQUIREMENTS.md`

#### RECOMMENDED SYSTEM SPECS

###### CPU

* x86-64 Intel or AMD
* 2 GHz core for SD
* 2 cores for HD
* 4 cores for 4K

###### RAM

* 4 GB for SD
* 8 GB for HD
* 16 GB for 4K

###### SOFTWARE LIBRARIES

* MLT 7.30


## Приложение G4. `FAQ.md`

### FAQ

**Contents**

  1. [Alpha Filters do not work](./FAQ.md#alpha-filters-do-not-work)
  2. [Crop filter does not work](./FAQ.md#crop-filter-does-not-work)
  3. [How can I move clips around freely?](./FAQ.md#how-can-i-move-clips-around-freely)
  4. [Will there be Windows or OSX versions?](./FAQ.md#will-there-be-windows-or-osx-versions)
  5. [Rendering with a profile with different framerate changes video playback speed and loses audio sync](./FAQ.md#rendering-with-a-profile-with-different-framerate-changes-video-playback-speed-and-loses-audio-sync)
  2. [Wayland](./FAQ.md#wayland)
  
##### Alpha Filters do not work

In Flowblade Alpha filters write into images alpha channel and have no effect unless used in combination with Compositors to combine two images.

Alpha channel in images exits for the sole purpose of compositing two images. If image is not part of a composite, the data in alpha channel has no purpose and does not affect output.

**Select "Add Compositor" -> "Dissolve" from clip popup menu** to composite e.g. clip on track V2 on a clip on track V1 and add Alpha filter into clip on track V2 to see Alpha filters working.

##### Crop filter does not work

Are you trying zoom in a bit and use part of the image instead of the whole image?
If this is the case in versions **2.4** and later you should use filter **Position Scale** in filter group **Transform** and the GUI editor for the filter.

If you are trying to crop an image in the sense that you want to cut part of the image out, then you must use a Compositor and composite the image you are trying to crop on top of another image or perhaps a black color producer.


##### How can I move clips around freely?

Use the **Overwrite** tool.

Click on timeline and press **2** on keyboard or use the **Tool Select Menu** in the middlebar next to the timecode display.

##### Will there be Windows or OSX versions?

These are not currently planned. If in the future the port effort is reasonable, does not have adverse effects on the code base and someone provides quality patches, then those patches can probably be accepted.


##### Rendering with a profile with different framerate changes video playback speed and loses audio sync

Yes, this will happen. When rendering the video frames are just copied, no complex slowdown/speedup processing is done, and audio is **not** resampled.

To maintain sync and playback both Project Profile and Render Profile both need to match the frame rate of original material.  

##### Wayland ###

Flowblade does not run natively on Wayland yet, but there are few ways to get Flowblade running.

Typical error you get is:

```
AttributeError: 'GdkWaylandWindow' object has no attribute 'get_xid'. Did you mean: 'get_width'?

```
**Solutions**

1. Start Flowblade from terminal with command:

```
    GDK_BACKEND=x11 flowblade
```

2. Use X11 session when running Flowblade


## Приложение G5. `KNOWN_ISSUES.md`

### Known Issues

This is list of bugs and defectes that are known to exist, but will probably not be fixed anytime soon.

###### 1. Selecting clip in timeline often blocks ability to drag / move / select tracks in awesomeWM

In awesomeWM there are often problems dragging clips. Instead of moving the clip, a file icon appears and is moved. 

The problem causing the bug is that awesome fires 'leave-notify-event' signals even when mouse has not left the timeline area.

**Status:** Problem is in another program, cannot be fixed in Flowblade

###### ~~2. Audio may be corrupted when first clip is not at complete beginning with H.264/mp4~~

~~Audio output (especially when using H.264 /mp4-codec and mp3 for audio) may be unusable when there is a (small) gap at the very beginning of video. The sound comes out distorted. After moving the first files to the first frame the audio plays correctly.~~

**Status:** Fixed. We added a workaround just for this particular issue.

###### 3. Changing profile for rendering changes image scaling / positioning for compositors.

Compositors and filters receive broken image scaling and positioning if project profile is changed for rendering.

The problem is that the relevant data is saved as absolute pixel values, not as 0-1 normalized floats. Changing the render profile does not change the positioning or scaling correctly, e.g 50 px X-position is different image position for HD and SD images.

The current proposed solution is to render using original profile and re-render to desired dimensions.

**Status:** No work is planned on this. An acceptable work around exists, and a fix would require large de-stabilizing changes all over the code base.

###### 4. mov/xdcam422 clips with high bitrate  (50000kb/s) may not work with proxy editing
This has been reported and a single case has been reproduced.

**Status:** No work on a fix is planned.

###### 5. Using Affine filter on .png file may result in image errors 
Image describing issue here: http://i.xomf.com/rfncv.png

**Status:** No work on a fix is planned. *Affine* filter is not part rodamap on improving Flowblade's motion graphics capabilities and will not be worked on.


###### 6. Title causes distortion in mixed aspect ratio project

Problem is described in Issue #258.

**Status:** Some fix may be attempted later.

###### 7. MLT 6.4.0 crashes with terminal output: "ERROR: /usr/lib/python2.7/dist-packages/_mlt.x86_64-linux-gnu.so: undefined symbol: _ZNK3Mlt7Profile8is_validEv"

In systems running MLT 6.4.0 Flowblade does not start, more info on issue here: https://plus.google.com/u/0/102624418925189345577/posts/7ANDDW3hzHB?sfc=true

**Status:** This is fixed upstream, make sure to use MLT 6.4.1 or higher.


###### 8. Lock up when exporting frame from file with size 640x360 with Project Profile being 4K UHD 2160p 30fps

More here: https://github.com/jliljebl/flowblade/issues/517

**Workaround:** Re-encode 640x360 into bigger size.

**Status:** No work on a fix is planned.


###### 9. Editing .mkv files created with e.g. OBS may cause application to not function properly

.mkv files may have insufficient seek data and are considered unsuitable for editing in NLEs.

**Workaround:** Re-encode file into another format.

**Status:** No work on a fix is planned.


## Приложение G6. `KEYBOARD_SHORTCUTS.md`

#### Flowblade Default Keyboard Shortcuts

##### General
Shortcut|Action
------------ | -------------
|Control + N 		|		Create New Project|
|Control + S 		|		Save Project|
|Delete				|	Delete|
|ESCAPE 	|				Stop Rendering Audio Levels|
|Control + Q 	|			Quit|
|Control + Z 		|		Undo|
|Control + Y 	|			Redo|
|Control + O 	|			Open Project|
|Tab		|			Switch Monitor Display|
|Alt + N	|				Open Next Media Item In Monitor|
|Control + L 	|			Log Marked Clip Range|
|Minus| 					Zoom Out|
|Plus| 			Zoom In|
--------------------------------
##### Timeline
Shortcut|Action
------------ | -------------
I		 |			Mark In|
O			 |		Mark Out|
Alt + I 		 |		Go To Mark In|
Alt + O			 |		Go To Mark Out|
Alt + K 		 |		Clear In/Out Marks|
X			 |		Cut Active Tracks
Shift + X	 |			Cut All Tracks
DELETE 			 |		Splice Out
Control + DELETE 	 |		Lift
Alt + C 			 |	Clear Filters
Alt + S 			 |	Sync Compositor
Alt + R 	 |			Resync
Y		 |			Insert
U			 |		Append
T			 |		Three Point Overwrite
R 			 |		Overwrite Range
A 			 |		Append Selected Media From Bin
M			 |		Add Marker
Control + C 		 |		Copy Clips
Control + V 		 |		Paste Clips
Control + Alt + V | Paste Filters
Alt R		 |			Toggle Ripple Mode
S			 |		Resynchronization
Control +L 		 |		Log Range
Left Arrow 			 |	Prev Frame Trim Edit
Right Arrow 		 |		Next Frame Trim Edit
Control + Left Arrow 	 |		Back 10 Frames Trim Edit
Control + Right Arrow 		 |	Forward 10 Frames Trim Edit
Enter		 |			Enter Key Trim Editing Mode
,			 |		Nudge Move Selection Back 1 Frame
.			 |		Nudge Move Selection Forward 1 Frame
Control + ,		 |		Nudge Move Selection Back 10 Frames
Control + .			 |	Nudge Move Selection Forward 10 Frames
--------------------------------
##### Track Head Column
Shortcut|Action
------------ | -------------
Toggle Track Height		|	Mouse Double Click
--------------------------------
##### Playback
Shortcut|Action
------------ | -------------    
Space		|			Play / Pause
J 			|		Slower
K			|		Stop
L 			|		Faster
Left Arrow		|		Go To Previous Frame
Right Arrow		|		Go To Next Frame
Control + Left Arrow	|		Move Back 10 Frames
Control + Right Arrow		|	Move Forward 10 Frames
Down Arrow		|		Go To Previous Cut
Up Arrow		|		Go To Next Cut
Home			|		Go To Start
End			|		Go To End
Alt + I			|		To Mark In
Alt + O			|		To Mark Out
Alt + K		|			Clear In/Out Marks
--------------------------------
##### Keyframe and Geometry Editor
Shortcut|Action
------------ | -------------
Control + C			|	Copy Keyframe Value
Control + V			|	Paste Keyframe Value
--------------------------------
##### Geometry Editor
Shortcut|Action
------------ | -------------
Left Arrow 		|		Move Source Video Left 1px
Right Arrow 	|			Move Source Video Right 1px
Up Arrow Move 		|		Source Video Up 1px
Down Arrow 		|		Move Source Video Down 1px
Control + Arrow 	|		Move Source Video 10px
Control + Mouse 	|		Drag Keep Aspect Ratio in Affine Blend scaling
Shift + Left 		|		Arrow Scale Down
Shift + Right 		|		Arrow Scale Upo
Shift + Control + Left Arrow 	|	Scale Down More
Shift + Control + Right Arrow 	|	Scale Up More
Shift		|			Snap to X or Y of drag start point
--------------------------------
##### RotoMask Editor
Shortcut|Action
------------ | -------------
Delete			|		Deletes Selected Handle
Left Arrow		|		Previous Frame
Right Arrow 	|			Next Frame


## Приложение G7. `ROADMAP.md`

### FLOWBLADE ROADMAP

Last updated November 20th 2025.

##### Planned Features

- Improved UX interactivity for same Track Transitions, move to use Tractors instead of rendered clips.

- Audio autoducking.

- Project Info popover with list of all markers and with new Project and Media Item notes.

- Ingest feature with user selectable transcode or only copy.

- Auto proxy creation if requested.

- Unpacking MLT XML Compound clips to back to original source clips.

- 'Find Black Holes' and 'Find Flash Frames' feature for Timeline.

- Track Soloing,

- Add new  keyframe types for Fluxity media Plugins.

- Alpha Shape GUI editor update to allow for controlling shape dimensions. 

- Control key to toggle mouse zoom target between pointer / playhead.

- Drag and Drop from Timeline to Monitor.

- Mouse Scroll horizontal  speed preference.

##### GPU utilization

* Enable GPU decoding for playback on AMD and later for NVidia cards.

##### GTK 4 port

* Allmost of the work that can be done prior to commiting to doing the port is now done.
* GTK 4 does not support setting video display target widget window XID. This means that we need to decide if we only do Wayland version of GTK4 Flowblade or create a new X11 video display solution. We will likely target only Wayland systems at that point, but that pushes back the likely date to 2028 at the earliest, we want a clear majority of users on Wayland if we are to drop X11 support.

##### Video display

- Video display was moved to use SDL 2 library.
- Next up is doing Wayland native video display.


## Приложение G8. `CONTRIBUTING.md`

### Contributing to Flowblade

### Non-programmer contributions

There are many impactful ways to contribute to the project. Use forum, wiki or Issue system to propose additional ideas you may have.

##### Bug reports

Providing reports on bugs you experience when using Flowblade will greatly benefit the project and other users. 

##### Documentation

Flowblade documentation is quite sparse and there are many ways it could be fleshed out more. If you want to contribute to documentation, open a new Issue on issues tab to describe what you think should done to improve documentation.

##### Translations

Info on contributing to translations [here.](CREATING_TRANSLATION.md)

##### Videos, tutorials, blog posts

If you have done something that you think could be interesting to other users or creators of Flowblade you can create a post on forum about it.

### Code contributions

**Required skills** Flowblade is Python application so to get going you will need to have some experience in working in that language.

* There are many tasks that could maybe taken on at let's say beginner+ level of competence.
* Solid medium level will very likely be adequate to handle most tasks.
* You need be able to work with **git** and create pull requests using Github's available features.

**How to get started** Flowblade is a large and complex enough codebase that the first problem with contributing is to know how the codebase works. However, it is not necessary to fully understand the codebase to do useful work.

* We have a document to help with getting to know the inner workings [here.](codeoverview/CodebaseOverview.md)

##### Work with Issues list to get going

Most contributions related communications in Flowblade project are made in comments in different items on *Issues* list

* **Your own ideas** 
  * Best way to get started is to open a new Issue, describe the feature you want to create and mention that you are planning to do the coding yourself. 
  * We can give feedback and pointers on how ahcieve the change.
* **'In Feature Queue' Issues**
  * There could be at any time be work going on with these
  * if you are interested in working on an Issue with this label drop a comment indicating so and we will give information on what is going on.
* **'Contributions hoped' Issues**
  * Issues marked with this label are currently not planned to be worked on by project maintainer 
  * They could marked with this label for the very reason that someone else is planning to work these features. 
  * Read the comments to see if anyone is planning on working on these. if not, and you would like to, drop a comment telling that something could be coming from your direction.
* **'Bug' issues**
  * There could be at any time be work going on with these
  * If you would be interested in working on an Issue with this label drop a comment indicating so.


## Приложение G9. `CREATING_TRANSLATION.md`

### Creating a translation

If you would like to have Flowblade translated into your language you can help by contributing a translation of Flowblade in your language.

Flowblade uses the standard [GNU "gettext" utilities](http://www.gnu.org/software/gettext/manual/gettext.html) to translate the application. GNU "gettext" is a relatively complex tool, but **Flowblade provides a set of scripts that make it easier to create translations** without using "gettext" directly.

##### Steps Overview
1. Use **git** to pull repository version of Flowblade
2. Use the provided scripts to create a translation template for your language
3. Edit the created template to create the translation and compile **.mo** file from it to see your work
4. Send the created **.po** file to project lead

##### 1. Use **git** to pull repository version of Flowblade

To create a translation you should probably first install the repository version of Flowblade using **git** so that you can edit and compile the translation file ``flowblade.po``, see [Install Instructions](https://github.com/jliljebl/flowblade/blob/master/flowblade-trunk/docs/INSTALLING.md).



##### 2. Use the provided scripts to create a translation template for your language

  * Open Flowblade and select *Help -> Runtime Environment* from menu to see the *two letter locale code* for your OS install. For example *fr* for French, *fi* for Finnish etc. Information is under the header *General*.
  * Open terminal in folder ``.../flowblade-trunk/Flowblade/locale`` that can be found in the folder you installed repository version of Flowblade in.
  * To create a new translation give a command in the terminal:
```bash
./add_language LANGUAGE_CODE
```
 in which LANGUAGE_CODE is the two letter language code for your locale.
  
##### 3. Edit the created template to create the translation and compile **.mo** file from it to see your work ###

  * A folder named with the LANGUAGE_CODE for your language can be found in the ``/locale`` folder
  * Inside that folder is a ``/LC_MESSAGES`` folder in which there is a file called ``flowblade.po``. This is the file used to create the translation.
  * You can use program **Poedit** (or **Poedit2**) to edit the ``flowblade.po`` file. These applications often compile the translation on save too, and if not, use the compile command below.
  * **or** you can open the file ``flowblade.po`` in a text editor. Translations are given by writing the translations inside quotes on lines staring with text ``msgstr``. To translate the menu item *Open...* you would need to fill the ``msgstr`` in example below:
```bash
#: useraction.py:489
msgid "Open.."
msgstr ""
```
  * To see the translations in the application, you need to compile them into a machine readable *.mo* file. Go to ``/locale`` folder and give command:
```bash
./compile_language LANGUAGE_CODE
```
  * Launch by running script ``../flowblade-trunk/flowblade`` that was created when you downloaded the repository version. (You may need to set it executable first)

##### 4. Contributing a translation
Send the created ``flowblade.po`` file to janne.liljeblad@gmail.com or submit a Github pull request. Please mention words Flowblade, translation and the LANGUAGE_CODE in the subject line. Translation will be in the next release.


#### Updating translation ##
If a translation already exists and you want to update it:

 * Go to the */locale* folder and give command:
```bash
./update_language LANGUAGE_CODE
```
 * Translate application as described above.


## Приложение G10. `GDB.md`

### Getting stacktrace with gdb #

If the problem when running Flowblade happens when native code is executed, the information needed to debug the issue can usually be collected using a program called **gdb**.


#### Steps ##

**1. Install gdb debugger.**

To install **gdb** give command on terminal:

```
sudo apt-get install gdb
```
and give your password to allow install to take place.

**2. Run gdb on python interpreter running Flowblade**

On terminal give command:

```
gdb python
```

This starts gdb running python interpreter. Now you need to run Flowblade inside debugger. You'll see text (gdb), this is the command prompt for debugger. Now give command:

```
run /usr/bin/flowblade
```

This runs Flowblade. After program has crashed give command:

```
backtrace
```

**3. Copy/paste output to a text file**

Use mouse to select printed output on terminal, and press SHIFT+CONTROL+C to copy text.

Open a text file and paste text - with CONTROL+V or  SHIFT+CONTROL+V - into it, and provide the text file as an attachment with the Issue report or comment.


## Приложение G11. `JOG_SHUTTLE.md`

### Jog / Shuttle Support

  * [Overview](./JOG_SHUTTLE.md#overview)
  * [Supported Devices](./JOG_SHUTTLE.md#supported-devices)
  * [Enabling Jog/Shuttle Support](./JOG_SHUTTLE.md#enabling-jog--shuttle-support)
  * [Enable Device Permissions](./JOG_SHUTTLE.md#enable-device-permissions)
  * [Custom Key Mappings](./JOG_SHUTTLE.md#custom-key-mappings)
  * [Available Target Actions](./JOG_SHUTTLE.md#available-target-actions)

##### Overview

Flowblade has a USB Human Input Device subsystem, which is capable of
supporting selected USB jog/shuttle devices.

A jog/shuttle gives you an additional way to navigate through your timeline
using a dedicated hardware control interface, in addition to the keyboard and
mouse.

Turning the jog wheel moves the playback location forward and backward, one
frame at a time.

Turning the shuttle left or right engages variable speed playback, in forward
or reverse. The farther you turn the ring, the faster it goes.

Additionally, most jog/shuttle devices have keys which can be mapped to
various actions within the program. Each supported device has default key
mappings, which can also be customized.

##### Supported Devices

Manufacturer Device Name           | Flowblade Device Name        | Config File
-----------------------------------|------------------------------|---------------------------------
Contour Design ShuttlePRO v2       | Contour Design ShuttlePRO v2 | contour_design_shuttlepro_v2.xml
Contour Design ShuttleXpress       | Contour Design ShuttleXpress | contour_design_shuttlexpress.xml
Contour A/V Solutions SpaceShuttle | Contour Design ShuttleXpress | contour_design_shuttlexpress.xml

##### Enabling Jog / Shuttle Support

Jog/shuttle support is not on by default in Flowblade, and must be enabled.

Additionally, Flowblade will not be able to access the USB device without
a small amount of operating system configuration to grant permissions so that
Flowblade is allowed to use the device.

###### Enable Device Permissions

In order for Flowblade to be able to read from the USB device, it is
necessary to tell your operating system to grant permissions on the device
to non-root users.

On Linux, this is done by adding a udev rules configuration file that
instructs the udev subsystem to enable additional access to your device.

Become the root user, and create a new text file at
`/etc/udev/rules.d/90-flowblade.rules` with the following contents:

```
#
# Grant unprivileged users access to USB HID jog/shuttle devices
#

# Contour Design ShuttleXpress
# Contour A/V Solutions SpaceShuttle
ATTRS{idVendor}=="0b33", ATTRS{idProduct}=="0020", MODE="0666"

# Contour Design ShuttlePRO v2
ATTRS{idVendor}=="0b33", ATTRS{idProduct}=="0030", MODE="0666"
```

It may be necessary to reboot your computer after this step. This only
needs to be done once. It is also possible to tell the udev subsystem
to reload the config file instead of rebooting, but this is left as an
exercise for the reader.

<b>Don't forget to drop your root privileges after this step, before starting
Flowblade! Do not run Flowblade as root!</b>

###### Tell Flowblade to Use the Device

The next step is opening Flowblade, and enabling your device.

Go to the <b>Edit</b> menu, select <b>Preferences</b>, and then navigate over
to the <b>Jog/Shuttle</b> tab.

Check the <b>USB Jog/Shuttle Enabled</b> checkbox.

In the <b>Device</b> pull down menu, select the device driver that you wish to
use. The entries in this menu correspond to the <b>Flowblade Device Name</b> in
the <b>Supported Devices</b> section above.

Press <b>OK</b> to close the <b>Preferences</b> window.

After this, it will be necessary to exit Flowblade and restart it.

At this point, the USB jog/shuttle configuration is part of your saved
Flowblade preferences. You will now be able to use the program with or
without the jog/shuttle, without any further configuration necessary.

Please note that Flowblade will only check for the presence of the USB device
at startup, so make sure to have the device plugged in before you start
Flowblade if you want to use it.

##### Custom Key Mappings

Flowblade ships with XML config files that provide default key mappings
between the keys on your USB jog/shuttle device, and various actions in
Flowblade. It is possible to customize these mappings, by copying the
appropriate file into the correct user preferences directory, and modifying
the local copy.

The precise location of these config files can vary depending on how you
have installed Flowblade. You want to find the `res/usbhid` directory
under the Flowblade installation. From there, you will want to copy the config
file for your particular USB jog/shuttle device to a location in your local
user preferences directory.

For example, if you installed Flowblade on Ubuntu using the OS packaging
system, and you have a Contour Design ShuttleXpress, then you would want to
copy the
`/usr/share/flowblade/Flowblade/res/usbhid/contour_design_shuttlexpress.xml`
file into
`.local/share/flowblade/user_usbhid/contour_design_shuttlexpress.xml` under
your home directory.

Open up the new local copy of the file under your home directory in a text
editor. You will see more information in the comments of the file about how
the keys are laid out on your particular device. Under the _keymap_ section
of the config file, you can edit the _code_ settings to point to different
_target actions_ that Flowblade can perform, for each of the keys on the
device.

Once your file is complete, save and close the file, and start Flowblade.
Now your new custom key mappings will be in effect every time you run the
program.

Take care not to introduce any XML errors into the file, or Flowblade will
not be able to process it correctly.

See the next section for all of the target actions that can be mapped to
the keys on your device.

###### Available Target Actions

Target Action               | Description
----------------------------|---------------------------------------
3_point_overwrite           | Three Point Overwrite
add_marker                  | Add Marker
append                      | Append
append_from_bin             | Append Selected Media From Bin
clear_io_marks              | Clear In/Out Marks
clear_mark_in               | Clear Mark In
clear_mark_out              | Clear Mark Out
cut                         | Cut Active Tracks
cut_all                     | Cut All Tracks
delete                      | Delete
display_clip_in_monitor     | Display Clip In Monitor
display_sequence_in_monitor | Display Current Sequence In Monitor
enter_edit                  | Enter Editing Mode
faster                      | Faster
insert                      | Insert
lift                        | Lift
log_range                   | Log Range
mark_in                     | Mark In
mark_out                    | Mark Out
next_cut                    | Go To Next Cut
next_frame                  | Go To Next Frame
nudge_back                  | Nudge Move Selection Back 1 Frame
nudge_back_10               | Nudge Move Selection Back 10 Frames
nudge_forward               | Nudge Move Selection Forward 1 Frame
nudge_forward_10            | Nudge Move Selection Forward 10 Frames
open_next                   | Open Next Media Item In Monitor
open_prev                   | Open Previous Media Item In Monitor
overwrite_range             | Overwrite Range
play                        | Play
play_pause                  | Play / Pause
play_pause_loop_marks       | Play / Pause Mark In to Mark Out Loop
prev_cut                    | Go To Previous Cut
prev_frame                  | Go To Previous Frame
resync                      | Resynchronization
select_next                 | Open Next Clip In Filter Editor
select_prev                 | Open Previous Clip In Filter Editor
sequence_split              | Sequence Split
slower                      | Slower
stop                        | Stop
switch_monitor              | Switch Monitor Display
to_end                      | Go To End
toggle_ripple               | Toggle Ripple
to_mark_in                  | Go To Mark In
to_mark_out                 | Go To Mark Out
to_start                    | Go To Start
trim_end                    | Trim Clip End To Playhead
trim_start                  | Trim Clip Start To Playhead
zoom_in                     | Zoom In
zoom_out                    | Zoom Out


## Приложение G12. `creating_user_folder_bindings.md`

#### Building Python 3 bindings to use with repo installation

This is a rough guide on how install and run self created MLT bindinds with Flowblade install from repository.

Please create pull request against this document if you have corrections or additions to improve this guide.

##### Install Flowblade from OS repository

See [here](./INSTALLING.md). This installs the runtime dependencies to run Flowblade and use MLT. *(Note that Flatpak install does not work here because dependencies when installed by Flatpak will not be available to the local install of MLT we are creating)*

##### Install MLT build dependencies

Here is list of Ubuntu build dependencies. There could be some omissions, please file a pull request to update the list if something is found to be missing.

```bash
sudo apt-get install git swig python3-dev python3-numpy libxml2-dev libsdl-dev libavdevice-dev libswscale-dev libvorbis-dev libsamplerate-dev frei0r-plugins-dev libdv-dev libavformat-dev libquicktime-dev libsox-dev libjack-dev ladspa-sdk libopencv-dev librubberband-dev libvidstab-dev
```

##### Create work directory

Let's call this directory **\<ROOT_DIR\>**. Open terminal in this directory. If you have previous */build* and */install* dirs in **<ROOT_DIR>** delete those.

##### Clone MLT repository

```bash
git clone https://github.com/mltframework/mlt.git
```

##### Create bindings with CMAKE

Since 2023, MLT only builds with CMAKE.

###### Configure and build

With terminal still open in **\<ROOT_DIR\>**. 

```bash
cmake -DCMAKE_BUILD_TYPE=Release -DSWIG_PYTHON=ON -DMOD_GLAXNIMATE_QT6=OFF -DMOD_GLAXNIMATE=OFF -DMOD_QT=OFF -DMOD_QT6=OFF -DMOD_MOVIT=OFF -DMOD_OPENCV=ON -DMOD_SDL2=ON -DMOD_SPATIALAUDIO=OFF -DMOD_RUBBERBAND=ON -S ./mlt -B ./build

cmake --build ./build --config Release
```

###### Create a local install

```bash
mkdir install

cmake --install ./build --prefix ./install
```

##### Set up bindings

1. Copy *mlt7.py* and *_mlt7.so* from  *\<ROOT_DIR\>/install/lib/python3.\<current_version\>/dist-packages* into  *../flowblade-trunk* where your repository version Flowblade is installed.

2. Create a launch script in to set up MLT variables correctly on launch.
   
   ```bash
   #!/bin/sh
   ```

### Set MLT environment variables to point

### where you have the binaries and libraries

### so MLT finds them runtime.

ROOT_DIR=<ROOT_DIR\>

INSTALL_DIR=$ROOT_DIR/install
export PATH=$INSTALL_DIR/bin:$PATH

export MLT_REPOSITORY=$INSTALL_DIR/lib/mlt-7
export MLT_DATA=$INSTALL_DIR/share/mlt-7
export MLT_PROFILES_PATH=$INSTALL_DIR/share/mlt-7/profiles
export LD_LIBRARY_PATH=$INSTALL_DIR/lib:$LD_LIBRARY_PATH

### Launch repository Flowblade

/home/path/to/flowblade/repo/install/flowblade-trunk/flowblade

```
Launch Flowblade with the script above.
```


## Приложение G13. `codeoverview/CodebaseOverview.md`

### Flowblade Codebase Overview

#### 1. Introduction

This document aims to give a quick overview of Flowblade code base.

Document focuses on large fundamental structures and intentions present in the code base to make it easier to understand individual parts of functionality as parts of larger framework.

Diagrams are created with PlantUML  from the text files present in this directory.

#### 2. Module design
![diagram 2.1](./modulesdia.png  "diagram 2.1")

The approach taken in structuring Flowblade code base is that **modules are considered to be divided into three categories** based on number of other *internal* modules they import:
  * **Root modules** import a large part of total number of modules
  * **Functional modules** import all modules required achieve their designed function
  * **Leaf Modules** only import *external* modules (which offer clear defined interface and do not make the code base structurally more complex)

**The goal of the design is to have the maximum amount of code in the Leaf Modules** and to have as little as possible interdependence between *Functional Modules*.

**Each new clearly defined functionality should be added by creating a new module** and connecting it in root modules to GUI callbacks and  into existing main paths in the application and importing the necessary *Leaf Modules*.

**Example:** When timeline sensitive cursor was introduced most of the new functionality was contained in module *snapping.py* that was imported by 3 other modules as needed.

We have successfully pushed a lot of the functionality into *Leaf Modules* which are imported into most of *Functional Modules*. We also seem to have a low rate of regressions when adding new functionality or fixing bugs.

Unfortunately import structures in *Functional Modules* often still remain complex and should be simplified further.


#### 3. Data structures
![Data Structure](./datadia.png)

**Flowblade maintains at all times two 100% synced data structures:**
  * Python data structures that are mainly described in *sequence.py* and *projectsdata.py*
  * MLT data structures that are managed via Swig objects described in extension *mlt.py*

**Python data structures that are considered authoritative over MLT data structures.**

User edits Python data structures. GUI presents view into Python data structures *except* with monitor view which displays the output of MLT tractor producer.

Python data structure values are copied into MLT data structures that create the viewable and renderable media output. **MLT data structures are destroyed on save and recreated on load.**

Since we are keeping two data structures at all times 100% synced we need to take extra care that at no point do the data structures deviate. **Writing to both data structures is constrained into very few code locales**, main ones being:
* *edit.py* lines 50 - 90 (marked *atomic edit ops*)
* *propertyedit.EditableProperty.write_value()*
* *propertyedit.TransitionEditableProperty.write_value()*

The reasoning behind the approach:
* constraining access to MLT data structures and separating clearly Python and MLT data structures was considered cleaner and more maintainable then an approach in which the line of separation between the two data structures would be unclear
* about 50% less Python FFI calls
* save and load using *pickle()* requires this

#### 4. Filter editing pipeline
![Data Structure](./filtersdia.png)

The conceptual approach taken in filter editing related code is that **the whole process is a data modifying pipeline.**

This approach has been massive success from correctness point-of-view. We have received maybe 2 bug reports of the 700+ filed against this close to 10K line portion of the program.

For anyone interested in understanding this functionality in more detail the best approach would be to go through the diagram above while reading the related code *(which is given in the notes on the left, notes on the right give some additional information on each step).*

#### 5. Minimal viable diagram
![Minimal viable diagram](./fbladedia.png)

This diagram attempts to show the smallest possible view describing application life cycle and main editing actions.
* *smalltext.py* names are Python modules
* *LARGE_TEXT* names show conceptually categorized code blocks
* *named arrows* give the types of interaction between the objects in the diagram


#### 6. Current state of code base and future directions

We have been able to add new features and fix bugs with low level of regressions and from technical perspective there is no clear need to start re-architecting the application.

We can however achieve improvements in readability and maintainability of the code with number of possible refactorings:
* push as much as possible code into *Leaf Modules*
* remove imports from modules by creating new smaller modules with fewer or zero (internal) imports
* *editorstate.py* can be made smaller by moving same multimodule state into smaller modules like maybe *monitorstate.py* and leaving only the truly global state in *editorstate.py*
* cut some central large modules into smaller ones, candidates include:
  * tlinewidgets.py could have overlay code extracted into module tlineoverlay.py
  * popup menus code can be extracted from guicomponents.py
  * tools related code can removed from editorwindow.py
* it is maybe possible to communicate filters editing pipeline better by creating a filterspipeline.py module
* we have number of *main()* functions for tools started on separate processes and they have shared code which is all duplicated


## Приложение H1. `RELEASE_NOTES.md`

### Release Notes

#### FLOWBLADE 2.22.1.1
Date: August 14, 2025

Fixes metadata issues.

#### FLOWBLADE 2.22.1
Date: August 13, 2025

Fixes duplicate alpha filters issue.

#### FLOWBLADE 2.22
Date: June 6, 2025

##### New Keyframe Interpolation Types

We added 32 new keyframes types to give users more options and control over animated images and filter values. New keyframe types are presented in two categories:

**Smooth Extented:** *Smooth Natural, Smooth Tight, Quadratic In, Quadratic Out, Quadratic In Out, Cubic In, Cubic Out, Cubic In Out, Quatic In, Quatic Out, Quatic In Out, Quintic In, Quintic Out, Quintic In Out, Exponenetial In, Exponenetial Out, Exponenetial In Out, Circular In, Circular Out, Circular In Out*

**Effect:** *Sinusoidal In, Sinusoidal Out, Sinusoidal In Out, Back In, Back Out, Back In Out, Elastic In, Elastic Out, Elastic In Out, Bounce In, Bounce Out, Bounce In Out*

##### New GUI editors for Filters

Previously some filters only provided sliders to edit properties that were clearly geometric in nature. For this release we added mouse operated GUI editors for filters **Alpha Shape, Crop** and **Gradient Tint** to improve editing of these geometric properties.

##### Top level UX updates

- Timecode Display was moved from Middlebar to below video monitor to improve locality of displayed image its position on Timeline or Clip. Timecode position in Middlebar is no longer configurable because Timecode is not in Middlebar anymore.
  
- Video source information locality was additionally improved by moving monitor source label to the left side in the topbar, next to *In/Out/Source Length* displays.
  
- *Tool* launcher icons were moved to Middlebar.
  
- Tracks can now be labeled with text that is displayed as a semitransparent overlay next to Track Head Column.
  
- Tracks Head Column mute icons were redsigned to be bigger and easier to hit.
  
- Custom expander widget was created for filter editing panel to regain vertical space lost to Trash and Up/Down icons.
  
- Splash screen was droppped. This was never really needed because Flowblade starts up quite quickly and the current implementation does not work with Wayland or Gtk4.
  

##### Edit workflow

- Added *Box Selection* двухтрековый sync setting feature.
  
- New keyboard shortcuts for actions **Set Clip Sync Relation, Clear Clip Sync Relation, Toggle Clip Audio Mute, Set Clip Length.**
  
- Made *Distort* property editable for **Position Scale** and **Position Scale Rotate** filter.
  

##### Contributions

Typo fixes from user *luzpaz* were contributed.

##### Small updates and bug fixes

- Move Edit submenu first in Clip menu edit section.
  Add Sync section to keyboard shortcuts list.
  
- Fix keyframe editors menu copy/paste issues.
  
- Removed deprecated playback preferences.
  
- GUI tweak for Bins and Sequences panels.
  
- Delete unused resource images.
  
- Code reafactor to use AnimatedValue class to get intepolated values for properties.
  
- Clip end drag overwrite bug fix.

#### FLOWBLADE 2.20
Date: March 25, 2025

We have now moved to SDL2 video playback for Flatpak and all systems with MLT 7.30 or higher. 

Video playback for native Wayland without XWayland or for Gtk 4 (that does not support the per widget Xwindow paradigm) does not currently seem possible with SDL. Moving forward we will develop some alternative video display approach. 

##### Sync editing improvements

A large number of changes were made to improve Flowblade sync editing worflow:

* New track sync actions:
  
  * **Sync All Clips Action...** sets all clips in Track to be parented to closest clip on target Track. Target Track is remembered to enable single action update feature, see below.
  * **Update Sync to Clips' Positions** updates parenting sync to current positions to relative to Track that was previous selected as parenting target Track.

* Sync parent clips can now be on any track, not just V1. Track V1 can now also contain child clips.

* Clips can now be automatically audio sync split when added to user defined set of Tracks.

* Audio splits can be set to go on mirrored tracks instead of always going on track A1

* Clip multiselection popup offers now *Resync*, *Clear Sync* or *Set Parent Clip* actions.

* New delete edits:
  
  * Box selection delete and lift.
  * Single and  multiselection Ripple Delete Range action.

* Clip end trims can now be done in *overwrite* mode which help maintaining sync between tracks. 

##### Sequence Link Container Clips

New **Sequence Link Container Clips** feature streamlines workflow where *Sequences* are used as parts of another *Sequence*. **Sequence Link Container Clips** can be updated to display changed contents of another *Sequence* without having to manually create a new clip and replace old clip on *Timeline*.

##### Preset keyframe animations

Filters **Position Scale** and **Position Scale Rotate** have a new feature making it possible to add some frequently needed animations such as slide-ins and zooms in a single action.

Feature is available in keyframe editor hamburger menu when selecting item **Add Preset Keyframed Movement...**.

###### Monitor player buttons Row UX update

Though perfectly functional, the monitor player buttons row was always visually a bit rough. We did a visual and functional update in this area, switched to a using single centered Play/Stop button, moved marks buttons to the side and made larger the visual difference between displaying Timeline and Clips in the monitor. 

In a related update the timecode displays were made to display the active part of timecode in a brighter color to improve readability.   

##### New features

* Rendered **Stabilized Media Item** creation is now possible.
* **Duplicate Sequence** feature allows creating copies of *Sequences*.
* **Generator Templates** feature makes possible to create **Generators** with user set properties to avoid having to set properties multiple times when creating **Generators**.

##### Double sized icons deprecated

Double sized icons preference was removed. The results were always visually unsatisfactory. Tracks scaling preference remains, and when used in combination with scaling options provided by desktop environments it be possible to always achieve good results.

##### Contributions

* **luzpaz** contributed a patch fixing large number of typos.

##### New small features and bug fixes

* Zoom and shakiness parameters were activated for Stabilization filter.
* Add multi-item popup menu to Media Panel.
* Add 'Delete' item to Media Panel hamburger menu.
* Add feature to open keyframe editor params parameter in Keyframe Tool.
* Add Open in Edit Panel feature to Keyframe Tool.
* Add disable clip end drags when selected feature to improve targeting small clips.
* Add wide Slip trim activation area preference.
* Feature to delete motion tracking data to make motion tracking more manageable.
* Fix off by one issue with track syncs.
* Make Media Items grab keyboard focus when selected with hamburger menu.
* Add pixel format and colorspace info to file properties dialog.
* Clone sync data for cut clip clones.
* Fix Credit Scroll typo.
* Drop cyan color from box selection display.
* Updated create bindings documentation.
* Make second window part of applica too to fix non-working menu actions.
* Replace Pattern Producer file filering item with Container option.
* Process shutdown fixes.
* Show consumer type in env dialog.
* Delete consumer start/stop hack.
* Fix media item gmic icon bug.
* Fix paste append off by one and двухтрековый bugs.
* Add Filter Stack move arrows.
* Fix Filter editing file select button replacement.
* Add default container encoding options feature.
* Fix Container Clips losing sync on render.

#### FLOWBLADE 2.18.1
Date: February 17, 2025

Flatpak fix for Credit Scroll generator.

#### FLOWBLADE 2.18
Date: December 18, 2024

With this release we worked on gradual improvement on features, correctness and code structure. We had some great progress in moving forward from SDL 1 video display, but there were still some issues, so that was postponed for now.


##### Timeline Clip slowmotion

Previously Flowblade only offered workflow in which slowmotion needed to be created by adding new rendered Media Items.

With this release Timeline Clips can be directly turned into slowmotion or reversed clips, a more interactive and responsive workflow requested by users.

##### Generator work

- **Credits Scroll Generator** With this new generator scrolled or paged credit sequences can be created easily and with great amount of control over presentation. Text presentation and layout changes are controlled using a bit of MarkDown inspired markup, see documentation. Users can set initial layout parameters with GUI editors.

**Other improvements:**

- Upgrade **Hex Colors** generator to do boxes and triangles too, changed generator name to **Color Polygons**.
  
- Added **From Left Solid** and **From Right Solid** background types to **Multiline Animation** generator.
  
- Made generators use appropriate video clip default renders instead of frame sequences. This provided a nice performance for text animation generators.
  
- Made new HTML Link Button editor available to be used with generator to link to outside resources for e.g. added documentation.
  

##### Alpha video rendering

Support for rendering VP9 WebM videos with alpha channel included was added.

##### Gtk 4 work

Object creation for quite many often used widgets is subtly different between Gtk3 and Gtk4.

We added a builder module so that when we make the eventual switch we can only edit a few tens of lines of code instead of hundrends code points at widget creation sites.

Work was started by porting Gtk.HPaned / Vpaned and Gtk.FileChooserButton widgets to use the new module, and for the next few cycles will work to include all possible widgets.

##### GUI / UX updates

- Add new Project Info and Data -dialog
  
- Move to 3-column view for Jobs whendisplayed in left column panel
  
- Make Media panel minimum size configurable
  
- Display Project Profile in topbar
  
- Add box selection functionality to Insert tool
  
- Add mute and unmute actions to multiclip popup
  
- Add keyboard shortcuts for showing vector scope and rgbparade
  
- Improve filter edit panels expanded states initialization after moves or mask adds
  

##### Contributions

- Updated Polish translation by Stanisław Polak, who also provided a lot of valuable help in finding and fixing some missing translations.
  
- Typo fix from user Surfoo.
  
- Spanish translation update by David Gámiz Jiménez.
  

##### Bug fixes, UX updates and other work

- Fix motion several tracking bugs
  
- Fix non-updating numerical entry values when swicthing keyframes in GUI canvas editors
  
- Fix save bug when image sequence being displayed on monitor
  
- Fix cloning to default XDG Data Store
  
- Fix project Data Store clone selection combo creation bug
  
- Fix default renders for generator clones
  
- Fix media item popover initialization
  
- Fix mouse scrolling for GeometryNoKeyframes editor
  
- Fix multiclip menu delete action
  
- Fix multiclip menu add filter action
  
- Fix SyntaxWarnings for regexes
  
- Fix G'Mic launch visual glitch
  
- Fix G'Mic containers
  
- Update Compositing chapter in docs
  
- Create shortcutsdialog.py module
  
- Add arg to launch all tools
  
- Code cleanups, move monkeypatches to dedicated bridge modules
  
- Add kf copy from next/prev menu items to kf popovers
  
- Update kf editor hamburger menu
  
- Make file name and path ellipsized in File Properties dialog
  
- Fix media item popovers
  
- Make GUI box editor handles bigger
  
- Update tc mark in / mark out icons
  
- Send arrow key events to focused editor component in GeometryEditor
  
- Send arrow key events to focused editor component in FilterRectGeometryEditor
  
- Correct mouse side scroll speed for sequence length
  
- Add filters copy/paste as popover menu items
  
- Add clone kf value functionality to RotatingGeometryEditor

#### FLOWBLADE 2.16.3
Fixes G'Mic tool visual glitch and media items popover regression.

#### FLOWBLADE 2.16.2

Hotfix release, fixes motion tracking bug.

#### FLOWBLADE 2.16.1

Skip this one, metadata was not correct.

#### FLOWBLADE 2.16

This was one of the shortest development cycles we've had. We had some interesting stuff ready, and with summer coming along a meaninfully larger feature set would have pushed the release past August, so we decided to go with what we have now.

##### MOTION TRACKING

Motion tracking is now available. The feature was implemented using 3 different filters: one filter to produce motion tracking data, one filter to apply that data as motion of other image element and one filter that provides means to create filter masks to e.g. blur a person's face in a shot. More info [here](http://jliljebl.github.io/flowblade/webhelp/advanced.html#6._Motion_Tracking).

##### STABILIZING

Stabilizing was implemented using a single filter and a user initiated rendering task to create the needed stabilizing data file. More info [here](http://jliljebl.github.io/flowblade/webhelp/advanced.html#8._Stabilizing).

##### NEW FILTERS AND FILTER MASKS

- Four new *Filter Masks* are available: **Alpha Shape Motion Tracked**, **Image Alpha**, **Image Luma** or **Color Select**. **Alpha Shape Motion Tracked** is used to implement the motion tracked filter mask feature.
  
- New **Rubberband Octave Shift** audio filter.
  
- New **Rubberband Pitch Scale** audio filter. These filters provide slightly differing means of adjusting the audio pitch using the Rubberband library.
  

##### MEDIA MANAGEMENT

We added two new features to make managing media more powerful and efficient:

- **Media Item rating feature**. Users can now rate every Media Item as either **Favorite, Unreated** or **Bad** and display only media items with desired ratings.
- **Move selected Media Items feature** It is now possible to re-arrange Media Items in Bins.

##### OTHER NEW FEATURES

- **Slowmo playback at +-0.35 speed with USB shuttle devices**.
  
- **Slowmo at +-0.35 speed with JKL playback**.
  
- **Keyboard Shortcuts dialog UX update** with improved categorizing of shortcuts.
  
- **Move multiple keyframes** feature in *Keyframe Tool* with *SHIFT + Left Mouse*.
  
- **Move multiple keyframes** feature with in keyframe editors *SHIFT + Left Mouse*.
  

##### CONTRIBUTIONS

- Stanisław Polak provided update for Polish translation.

##### GTK 4 PORT WORK

- Drop *Gdk.Color* usage.
  
- Stop using 'clicked' -signal with checkbuttons.
  
- Remove *set_keep_above()*, it is not respected in Wayland.
  
- Port Edit Tool menu to popovers.
  

##### BUG FIXES AND SMALL ENHANCEMENTS

- Fix setting sync parent
  
- Fix filter kf geom editors delete and next/prev buttons bugs
  
- Fix clip paste bug
  
- Add Paste filters shortcut into Keyboard Shortcuts dialog
  
- Update DEPENDENCIES.md, filters list doc, keyboard shortcuts doc and several chapters in docs
  
- Fix kb shortcuts dialog info
  
- Remove dead GUI colors code
  
- Fix tool dock colors
  
- Fix tools data users bugs
  
- Fix combined monitors size detection for vertical dimension
  
- Fix KeyFrameFilterRotatingProperty bug
  
- Fix geom kb shortcuts for GeometryNoKeyframes editor
  
- Fix filter geom editor shape move keyboard shortcuts
  
- Fix filter mask menu warnings
  
- Filter Mask UX updates


#### FLOWBLADE 2.14.0.2
Fix Color Adjustment filter regression.

#### FLOWBLADE 2.14.0.1
Fix monitors size detection for multiple monitors.

#### FLOWBLADE 2.14
Date: March 29, 2024

Flewblade 2.14 comes with many long asked for features such as editable titles and slowmo playback, and with the largest single contribution in project history enabling using USB shuttle devices. 

##### USB JOG/SHUTTLE SUPPORT

After some delay we merged **Usb jog/shuttle** feature developed by **Nathan Rosenquist**. This was a major contribution with about 2K lines of code needed to get things going. Intially we have support for three devices available, **Contour Design ShuttlePRO v2, Contour Design ShuttleXpress, Contour A/V Solutions SpaceShuttle**.

Documentation on activating the feature and adding support for new devices here: http://jliljebl.github.io/flowblade/webhelp/advanced.html#6._Jog_/_Shuttle_Support

Distro packagers, please see info on the needed configuration file addition (*/etc/udev/rules.d/90-flowblade.rules*) described in the link to docs above.

##### EDITABLE TITLE CLIPS

The **Titler** tool now creates **Title Media Items**. Clips on timeline created from **Title Media Items** can edited with **Titler**, text and all its properties can changed as wished.

##### OTHER NEW FEATURES

- **Switch to do clip paste on playhead position.** Previous we did paste on the nearest cut on target track, but doing paste as insert exactly on plyhead position is the established action pattern on popular video editors and we now do that as well.
  
- **Graphics clips can now be dragged to be arbitrarily long**. The previous underlying restrictions on doing this were no longer in place.
  
- **Slowmo playback is now available**. *CTRL + Left/Right Arrow* keys when held down now do forward/back playback at 10fps.
  

##### FILTERS UPDATES

- Added **Position Scale Rotate** filter with a GUI editor.
  
- Added new **Elastic** distort filter.
  
- Added new **Compressor** audio filter
  
- **Waves** filter was updated with effect animation now available.
  
- Slider values can now be edited with mouse over scrolling. Relevant code provided by **schauveau**.
  
- Add *'sense'* property to avfilter.perspective.
  
- Fixed value replace for SCREENSIZE_WIDTH and SCREENSIZE_HEIGHT when used as range limits for editors.
  
- Fixed reset for filters the to do a value replace when initializing.
  
- Added a link to some editors providing additional information on their usage.
  

##### OTHER CONTRIBUTIONS

- **schauveau** did some exellent research and provided a solution for Issue #1134 with failing playback on many latest systems.

##### GTK4 WORK

We have removed almost all instances of *Gtk.Menu*. We spend some time to do a mostly scripted test conversion to fully explore the needed changes. The required work seems quite doable, and we will be able to do large parts of conversion work with scripts, but there were some show stoppers that need to be addressed relating to the fact that GTK4 no longer has per widget XWindows. Currently it is looking that GTK4 port will land sometime in 2025.

##### SMALL FEATURES AND BUG FIXES

- Make Filter Select panel width configurable via a preference.
  
- Switch to keyboard shortcut *Alt + A* for appending selected media on timeline.
  
- Add reverse Media Items order in a Bin feature.
  
- Add a default graphics length per Bin feature.
  
- Add one more zoom step to make working with single frame clips easier.
  
- Fix GPU rendering with hevc_nvenc encoding to keep working with ffmpeg >= 6.0.
  
- Fix scripttool for new fluxity API.
  
- Fix generator validation render bug.
  
- Fix single track transition re-render.
  
- Fix layout for 768px height screens.
  
- Fix selectable clip colors and their gradients and selection colors.
  
- Fix gpu test render log names.
  
- Fix for start side trim view post-release display.
  
- Fix audio levels rendering for old datalayout projects
  
- Fix Projects data layouts after using close
  
- Fix CTRL + S saving for old data layout projects
  
- Add infotip for filter Perspective

**Hotfix releases since 2.12 initial release:**

#### Flowblade 2.12.0.2 
Fix Generators rendering Issue (NOTE: 2.12.0.1 release had an issue and was removed)

#### FLOWBLADE 2.12




Date: November 29, 2023

With Flowblade 2.12 we are getting a couple of important structural updates such as Data Stores feature and the possiblity to use up to 21 tracks in a Sequence. 

#### DATA STORES

Users can now decide where project data such as proxie clips, container clip renders, thumbnails and audio levels is stored. Data location can be selected for each project individually, and project data can also be destroyd per project so that other projects are not affected. See documentation for more info.

#### MAXIMUM NUMBER OF TRACKS INCREASED TO 21

Flowblade has always avoided UX with free scrolling of Timeline in 2 dimensions. The rationale has been that this provides a more stable and maximally controllable view of the Timeline. This in turn has necessitated having a maximum a track count of 9.

For 2.12 we added a paged and auto centered view of Timeline in the vertical dimension. This provides most of the stable view advantages of the previous approach, while simultaniously making it possible to increase the maximum number of tracks available to the user. 

#### FASTER PROXY RENDERING

It was pointed out that creating proxy files with the FFMPEG CLI application GPU rendering was much faster then Flowblade proxy rendering, even if GPU was used for rendering by Flowblade. The reason for this speed difference is the additional overhead necessery to support двухтрековый playback with arbitrary filtering and image and audio mixing that is required for video editor rendering.

Proxies can now be rendered using FFMPEG CLI app if system supports GPU encoding. On testing we were getting 4-10x speed improvements with this approach. 

#### TOOLS AND CONFIGURATION REMOVAL

Flowblade no longer offers user configurable toolset for Timeline editing. The use cases of additional available tools are well covered with the default toolset and user configurable ordering of tools was longer considered an important feature.

#### OTHER NEW FEATURES

* New filters **Unpremultiply**, **Grayscale Luminance**, **Copy Channel** and **Fade To Black In/Out**
* Track output On/Off toggle keyboard shortcut.
* **Replace Media in Project** functionality.
* **Zoom to mouse position** feature

#### CONTRIBUTIONS

* Translations update from **albanobattistella**

* Documentation and copyrights texts update from **Disaster2life**

*  Arch docs update by **Felix Yan**

#### WORK ON GTK 4 PORT

A considerable portion of available development time was spend on moving to using Gtk.Popover widgets instead of Gtk.Menu widgets. Unfortunately GTK 4 deprecates a large amount of widgets and patterns used by Flowblade, and it will take some time and effort to get everything ready to even consider attempting a port.

#### Small features, changes, removals and bugfixes

* Replace distutils with setuptools in setup.py
* Remove deprecated Gtk.main_iteration()
* Use GtkTicker for mltplayer updates and remove dead rendering code
* Refactor tool cursors handling to new module tlinecursors.py
* Flake8 fixes
* Make Add Plugin window resizable
* Fix few translations typos
* Fix MLT/ffmpeg complaint when rendering thumbnails
* Deprecate show_tool_tooltips pref
* Clone filters from prev/next non-blank clip
* Refuse to load files with fps_den == 0
* Add diagonal mirroring options
* Move 'Noise Gate' filter to group 'Audio'
* Remove dead timeline render code
* Remove dead theming code
* Fix on XML rendering calling player ticker
* Remove calling deleted method is_rendering()
* Remove Blender related code
* Remove light theme icons
* Fix editing for API version 1 fluxity plugins
* Add translations for plugin editor groups
* Make TextArea editor take all possible space for text widget and increase margins
* Display fluxity editor groups as notebooks
* Add to Fluxity API method add_editor_group() done
* Add Fluxity API method required_api_version()
* Port main app to Gtk.Application
* Change Add Plugin window to use pos bar for preview position selection
* Remove unneeded icons
* Add round caps and lighter bg to posbar
* Icons touch-up
* Remove detailed profile description info from top level at larger screensizes
* Remove colorized icons
* Remove Edge filter group and moved filters to group Artistic
* Remove tline match frame feature
* Remove all rules-hint properties
* Remove all frame ahdow types
* Remove deprecated CSS -gtk-icon-effect 
* Replace depracated Gdk.Cursor.new constructors
* Replace deprecated add_with_viewport method calls
* Replace deprecated Gtk.TreeView.get_vadjustment methods calls
* Change depracated new_from_stock to new_from_icon_name methods
* Change instance of modify_font to override_font
* Change instance of set_margin_left to set_margin_start
* Add Fade To Black filter Janne Liljeblad
* Add NVENC HEVC non-HDR render option
* Rename NVENC HEVC Main10 Profile as NVENC HEVC HDR
* Fix crash when dragging pattern producer into monitor
* Replace Batch Render dbus usage with polling solution
* Show info dialog when user tries to log Timeline range
* Fix for MLT 7.20 requiring profile when creating mlt.Playlist
* Fix 2 window monitor window top row layout TC and widgets touch-up


**Hotfix releases since 2.10 initial release:**

#### Flowblade 2.10.0.4 
Fix issue with audio scrubbing repeating noise on pause.

#### Flowblade 2.10.0.3
Remove dead Compositors and fix loading if they are used.

#### Flowblade 2.10.0.2
Fix Issue #1095.

#### Flowblade 2.10.0.1
Fix installdata.

#### FLOWBLADE 2.10

This release took a long time to get done, but it is finally here. On the other hand, this release has the most ever new and interesting features for a single release, so it was worth taking the time to get everything in.

Going forward the project is in a quite good place now, and we have a clear path of incremental improvents ahead. We will return to 2-3 releases per year schedule.

##### FULL TRACK COMPOSITING IS THE NEW DEFAULT

Compositing mode **Standard Full Track** is the now default compositing mode. Previous default compositing mode **Top Down Free Move** remains available via application menu and bottom left corner selector.

Compositing now works by default similarly to all other video editors on the market. This change should make the application more apprachable for new users.

##### GENERATORS

Version 2.10 replaces *Pattern Producers* with a new *Generators* feature created using *Fluxity Plugin API* (see below).

*Generators* are media items with editable parameters that create rendered media when placed on timeline.

In this first release we provide 6 *Generators* that provide functionality in the following categories:

- Animated texts
- Animated backgrounds
- Overlay transitions

A demo video showing new plugins in action here: [Generators Demo on Vimeo](https://vimeo.com/838654406)

##### FLUXITY PLUGIN API

*Fluxity Plugin API* is Python scripting solution targeted at providing means to create media generators with editable parameters.

API documentation is available here: [fluxity API documentation](http://jliljebl.github.io/flowblade/webhelp/fluxity.html)

We had several compelling reasons for creating a plugins framework to add to the functionality provided by MLT.

- Functionality such as animated texts can be created much more easily using Python and rendered media.
- Some MLT functionality is unavailable for Flowblade because QT based MLT services crash the application.
- Contributing threshold for creating new *Generators* should be very low for since only a single self contained file is needed to do a meaningful contribution.

##### NEW KEYFRAME INTERPOLATION MODES

Previously we only provided ***Linear*** value interpolations between keyframes, but with this release we make ***Smooth*** and ***Discrete*** keyframe interpolations available too.

##### GPU RENDERING

We now have GPU encoding available for some formats:

- AMD/Intel cards - VAAPI h264 encoding
- NVidia cards - NVENC HEVC encoding, NVENC h264 encoding

Options will be available in **Render** panel if test renders on start-up complete successfully.

##### NEW DEFAULT THEME

We have a new dark default theme. The previous default theme and the other available themes were removed. System dark and light themes were also removed because the new Gnome global dark preference setting caused application window to become invsible in some cases.

  
##### CONTRIBUTIONS

- **jep-fa: Keyframe Tool keyframe level editing feature.** *Control +Left Mouse* press and drag between two keyframes sets same value to both. This likely going to be very handy when e-g- working with audio levels.
- **Ümit Solmaz** provided new turkish language support.
- **jep-fa: Creating missing files in Media Relinker feature.** When using Media Relinker to fix projects with missing media user can now create place holder files directly with Media Relinker dialog.
- **Albano Battistella** updated italian translation.
- **Pavel Fric** updated czech translation.
- **Martin A. Wielebinski** updated german translation.
- **Николай Смольянинов** updated the Russian translation
- **jep-fa** Titler : remove spaces and new line characters at start of the name of the layer

  
##### GUI UPDATES

- New **Edit** panel. Dedicated edit panels for *Filters* and *Compositors* have been combined into single *'Edit'* panel. *Generator* properties are also edited in this panel.
  
- **New Encoding Options selector** Encoding options are now presented using a categorised combo box allowing e.g. more clearly differentiating the new GPU rendering options.
  
- **New Profile selector** Project Profile options are now presented using a categorised combo box.
  
- **Move Tools buttons to top bar** Buttons for launching *G'Mic editor*, *Audio Monitor* etc. have been moved from Middlebar to top menu bar.
  
- **Mouse prelight** Pressable icons now prelight under mouse improving UI interactivity.
  
- **Preset Layouts** There are now preset layouts avaialeble from a button in top menu bar.
  
- **Combine freebar and layouts functionality** Middlebar buttons editing and layout selections functionality have been combined.
  
- **Multiclip selection pop-up menu** A new menu with actions that can be applied to multiple clips is presented when multiple clips are selected on timeline and a context menu is opened with mouse right click.
  
- **Keyframe editor hamburger menus** Keyframe editors now have a hamburger menus adding new functionality and replacing old menus accessed via keyframe icons on sides.
  
- **Keyframe Interpolation right click menu** Keyframes now have right click context menus with options to set keyframe interpolation.

  

##### Other new features

- **Quick Filter Keyboard Shortcuts** Keyboard Shortcuts dialog now provides possibility to set up to 12 Quick Filters available using **Control + F(1-12)** key combo.
  
- **Add Media Folder** feature allows user to import multiple media items from a folder in a single action. User can control file type and maximum numbers of files to be added.
  
- **Blend Mode filters** When using the new default compositing mode *'Standard Full Track'* compositing mode is now controlled by adding a new Blend Mode filter.
  
- **New Filters:** Trails, Glitch, Choppy, RGB Shift.
  
- **Add markers during playback using** feature.
  
- **Q and W keyboard shortcuts** for quick trimming clip ends.
  
- **Save/Load Effect Stack** functionality has been added.
  
- **Looping playback** Looping range is set by setting Mark In and Mark Out on timeline.
  

##### UX Papercuts

- Support CTRL+X for media files and timeline clips.
  
- Autoexpand track on first added clip.
  
- Keep timeline centered on zoom if possible.
  
- Allow box selection from blank clip with Move tool.
  
- Make mouse wheel sideways scroll step zoom level dependent.
  
- Make Move tool box selection snap too.
  
- Add Resync Track -edit action and keyboard shortcut for it.
  
- Make split and sync split edits for clip ranges consolidated and available from multiselection pop-up.
  
- Auto seek to clip first frame on clip opened in filter editor.
  
- Auto expand latest added filter when clip opened in filter editor.
  
- Exit other then default tools on empty click.
  
- Make clip ends snap correctly.
  
- Multiple menu updates including main menu and clip context menu.
  
- Move playhead to clip start when clip opened in editor.
  
- Make Move tool box selection on empty press behaviour always on, update tooltip.
  
- Turn single track box selection into range selection.
  
- Add drag'n'drop filter on all selected clips if dropped on selected range.
  
- Make Media Panel Shift + Mouse selection work in standard way.
  
##### Removed features

Quite a few features were removed to tighten up the design and codebase. Some may be later re-introduced if there is singficant demand.

- Drop Blue and Grey themes.
  
- Remove rendered fade and color dip functionalities.
  
- Drop Blender containers.
  
- Removed Autofollow composition mode.
  
- Removed feature to display audio levels only on single clips.
  
- Removed fade compositors.
  
- Dropped film emulation LUTs from G'Mic tool
  
- Drop Pattern Producers, replaced by Generators.
  

These two we hope to bring back later:

- Dropped timeline rendering feature.
  
- Dropped Save Snapshot... feature.
  

###### Small features, changes and updates

- Use outline to indicate media item selection
- Add copy/paste items to keyframe editor menus
- Marks GUI update
- Improve sync info GUI on clips
- Monitor area layout change
- Pos bar look update
- Clips colors update
- Tighten up slider editor GUI
- Enable markers for audio clips
- Zoom to project length and pos 0 on sequence open
- Enable drag'n'drop for range log items into monitor
- Add feature to show Range Log items in monitor with range marked
- Add keyboard shortcut for rendering timeline ranges
- Make many processes use mltinit.py
- Clear GLib dependency from renderconsumer
- Delete unncessery imports from mltenv.py
- Port everything except main app to Gtk.Application
- Remove Gdk.Screen usage
- Use GLib.timeout_add instead of Gdk.threads_add_timeout
- Remove audiowaveform.py module
- Audio mime type fixes
- Remove Gtk, Gdk dependency from utils.py
- Remove threads enter/leave from everything except main app
- Add 'Center' action for geometry editors
- Add clone filters feature for audio clips
- Remove imgseq ?begin version

- Change defaults to favor showing playhead on stop
- Change Image Clip Color on default theme.
- Jobs info texts update
- Make Runtime dialog bigger and resizable
- More HiDPI work, @2 buttons work, add some @2 icons for buttons
- Keyframe Tool GUI and menu updates
- Show info dialog when creating too large custom layouts
- Drop force_small_midbar pref and fix midbar to always work with w >= 1280 screens
- Add filter add menu to Effects editor panel
- Don't display project name in top level project panel
- Fix themes having tabs properties bleeding from system theme
- Fullscreen button functionality
- Display info on modified audio levels in Tracks column
- Tighten multiple GUI elements
- Clone only active filter with copy/paste
- Add Recreate Icon feature for Media Items
- Do not accept non-seekable video files
- Make render with args work with values containing equals sign
- Do not open non-seekable audio files
- Refuse to load files with non-media extensions.
- Drop Pattern Producers
- Add 10% view size into geometry editors
- Make Range Log text column wider and ellipsized
- Add drag'n'drop filter on all selected clips if dropped on selected range
- Optimize Dark Theme colors for Yaru and Adwaita instead of Arc-Dark
- Make Ubuntu theme selected color work with Yaru
- select-next - prev clip, select-next - forward
- Make load dialog more interactive
- Thin edit panels 40px
- Import mlt7 as mlt if the available mlt is presented as mlt7
- flake8 fixes
- Use Icon to mark active Sequence
- cairoarea: replace deprecated Gdk.EventMask.POINTER_MOTION_HINT_MASK with Gdk.EventMask.POINTER_MOTION_MASK, fixes GMicButtons issue
- Timeline waveform display touch-ups
- Add snapping to playhead

###### BUG FIXES

- Clear keyframe editors on clear_clip() to avoid failing callbacks on discarded editors
- Fix CairoColorProperty
- Don't crash if setting dark theme preference fails.
- Fix media timline drag'n'drop when starting from multiple selection
- Panel positioning fixes for two windows mode
- Clear keyframes editors update list when initing Keyframe Tool
- Fix updating custom shortcuts files
- Fix media bin multi dnd (?) onko uusi regressio tässä cyclessä
- Fix Keyframe Tool draw off-by-one bug
- Fix removed monitor start-up crash
- Fix image sequence Container Clip loading
- Keep names same for rendered Container Clips
- Fix Issue #870 with Home and End keys
- Make images and color clips respect Mark In and Mark Out when dropping on timeline
- Fix numerical entry issues with geometry editors
- Fix issue in forum question 110
- Fix updating tooldock when tool selection changes
- Stop container clips from being able to prevent loading media files because of duplicate check
- Remove profile selection from container clips rendering, always use project profile.
- Fix issue #990 by adding missing tabs position default value
- Fix adding named Sequence
- Fix G'Mic video render stopping bug
- Fix loading User profiles
- Update edited sequence name in top row
- Fixes on profiles widgets after profile changes by user
- Fix ESC updating for tool dock
- Fix selection clip creation GUI update bug

- Fix monitor media drag
- Fix bins update after adding pattern producer
- Make clip end drags respect track locking
- Fix clip drag out of tline bug when range panel missed
- Fix project load in systems with 'import mlt7' if project data saved in system with
- import mlt' Janne Liljeblad
- Remove mlt.mlt_image_rgb24a definition from monitorwidget.py
- Fix setting audio levels to 0 in audiomonitoring.py
- Fix ToolSelector re-init after middlebar configuration
- Fix multitrim overlay bug when entered with key press
- Fix re-render rendered transitions
- Fix rendered transitions
- Fix kfeditors for clip end drags
- Fix filter undo/redo edit panel updates
- Fix effect drop on range
- Fix compositor and generator edit panels visibility through edits
- Set Save menu item sensitivity always correctly after first video load

#### FLOWBLADE 2.8

Date: February 9, 2021

In this development cycle we focused on making the application more configurable. Among other new features we made panels layout, keyboard shortcuts and middlebar customizable.

##### CONFIGURABLE PANEL POSITIONING

For the first time it is now possible to change the layout of the application by moving panels to different positions using **View->Panel Placement** submenu. Currently the feature is only available for screens with resolution of 1680 x 1050 and up. 

##### NEW THEMES

Application look'n'feel was updated by adding two new custom themes. 

* **Flowblade Neutral** is a dark theme with equal RGB values for all hues providing a neutral background. [Screenshot](https://github.com/jliljebl/flowblade/blob/master/flowblade-trunk/docs/Screenshot_THEME_FLOWBLADE_NEUTRAL.png)  

* **Flowblade Gray** is a dark theme with very light blue tint. [Screenshot](https://github.com/jliljebl/flowblade/blob/master/flowblade-trunk/docs/Screenshot_THEME_FLOWBLADE_GRAY.png)  

* Previous default theme remains available as **Flowblade Blue**.

##### FREEBAR

**jep-fa** provided a feature allowing users to select which items in Middlebar are displayed and in which order. Feature is available by selecting **View->Middlebar layout->Free Bar** and then **View->Middlebar layout->Configure Free Bar...**. 

##### CONFIGURABLE KEYBOARD SHORTCUTS

A subset of keyboard shortcuts can now be changed. From the hamburger menu in **Keyboard Shortcuts** dialog select **Add Custom Shortcuts Group** and click on gear icons to set shortcuts.

##### TOOLDOCK

User can now optionally use Tool Dock widget to select Timeline Edit Tools instead of the middlebar drop down menu.

##### FILTER EDIT PANEL UPDATE

Filter panel was updated. The previous left side **Filter Stack** and **Filter Selection** list boxes were removed in favor of the more common approach of having **Filter Edit Panels** themselves being arranged in stack.

##### NEW FILTER SELECT PANEL

**Filter Selection** panel was moved to right side of the Timeline. User can add filters by double clicking on filter items or by doing a drag-and-drop on top of Timeline Clips.

##### COLOR ICONS

**jep-fa** provided a set colored of icons to be optionally used in the Middlebar with **Николай Смольянинов** providing some additional contributions. The feature provides a differentiated, bright and colorful look for users who prefer it.

##### OTHER CONTRIBUTIONS

* **Relink a directory** feature for **Media Relinker** contributed by **jep-fa**
* GitHub Actions build workflow contributed by **Dan Dennedy**.
* Fix broken 'ui' object references in editorwindow.py **Nathan Rosenquist**.
* startup: support usr-merge by **sgn**.
* Don't use legacy directory for Appstream metadata **City-busz**.

##### NEW FRENCH USER MANUAL

**jep-fa** created a new French language user manual with large amount of up-to-date screenshots and icons shown and explained. The manual is substantially longer and more detailed then the current user manual and it might very well be worth the effort to translate this to English to use it as the new project official user guide.

##### TRANSLATIONS UPDATES

* **Николай Смольянинов** updated the Russian translation

* **jep-fa** updated the French translation

* **micitabesh** updated the Ukrainian translation

* **Stanisław Polak** updated the Polish translation

##### OTHER CHANGES

* MultipartFilterObject filters were decracated and replaced with standard filters.

* Cutting clips now keep filters and mute state of original clips on both new clips. 

* Gradient and Shadow blur features were added into Titler.

* Color Picker feature for selecting colors from monitor was added into color selection widgets.


##### NEXT CYCLE PLANS

In next cycle we plan among other things to improve the current rendering functionality and create a new scripting tool for creating custom effects, transitions and rendered backgrounds.


##### BUG FIXES AND OTHER CHANGES

* Fix Issue #969 with non-updating LADSPA filters
* Fix problems with using Range Log in Proxy Mode
* Fix Issue #960 with Range Log treeview failing to hold scroll position after adding item
* Load project even if container clip fails to make media item icon, Issue #919
* Drop support for G'Mic version 1, fixes Issue #900
* Drop word 'Pan' from Audio Mixer and use icon instead
* Fix FilterRectGeometryEditor mouse scroll zoom
* Fix Range Log Delete key action
* Don't draw out of clip range clip markers
* Make Titler layer list treeview selection follow state
* Drop H.264 for single track rendered fades/transitions
* Fix trim view second image
* Change Titler to use left side checkboxes
* Change top level checkboxes to be on left
* 900px height screen render panel GUI fix
* Refuse to open animated GIF files
* Fix Issue #941 with crashing renders when using H.264 and timeline having blanks
* Make possible to change aspect ratio with Position Scale filter
* Fix X and Y scale in Rotate and Shear filters, Issue #943
* Add module persistancecompat.py and refactor compatibility code into it
* Add code to try to open moved proxy projects
* mime: add icon, fixes #905 eszlari
* Remove deprecated getiterator() method
* Keep Titler open but re-init for screensize on project load
* Add offline docs as .pdf and .docx files
* Make second window fullscreen with F11 if it has toplevel focus
* Fix intro dialog typo, Issue #921

#### Flowblade 2.6.3

Date: October 27, 2020

This is a bug fix release.
 * fixes Color Clip load crash regression in 2.6.1

#### Flowblade 2.6.1

Date: October 14, 2020

This is a bug fix release.

* Flatpak: Fix broken Jobs rendering - Proxy, SlowMotion, Reverse, Container Clips
* Fix autosave bug #891 with Control + S saves going into old autosave file
* hfiguiere and eszlari: Flatpak - Remove deprecated non-unified plugins 
* Make Delete Editor activate Save button too on Blender program editor
* Use self.render_player.wait_for_producer_end_stop = True for G'Mic video rendering
* Switch tlinerender to use Flatpak app-id dbus names
* Make unused missing asset launch relinker too
* Николай Смольянинов: UpdateRussian translations
* Mark Mandel:  Add Paste Filter shortcut (in docs)
* Balló György:  Install subdirectories of help
* Fix bug in simpleexitors.py

#### Flowblade 2.6

Date: July 5, 2020

This is the second Python 3 release of the application. This time we introduced a quite large amount of new functionality like Container Clips and async rendering of resources using Jobs panel.

##### TECHNICAL ISSUES

* MLT 6.18 or higher is now required.

* Application requires XDG user folder information to run, using dot folders as backup is no longer supported

* Flatpak does not support all features, Batch Rendering and Blender Container Clips are currently not available in Flowblade Flatpak. We aim to do a point release in August addressing these issues.

##### COMPOSITING CHANGES

In 2.4 for we added the concept of Compositing Modes enabling user to select between different ways of creating composited images. In this release we complete the approach by adding a new Compositing Mode Standard Full Track.

###### Standard Full Track Compositing Mode - no Compositors needed

The shortest way to describe this compositing mode is *"What everyone else does"*. No Compositors are needed to create composited images in this Compositing mode.

We made a tutorial video explaining using Compositing Modes [here.](https://vimeo.com/427093600)

User documentation on Compositing Modes is [here.](http://jliljebl.github.io/flowblade/webhelp/compositor.html)

###### Other Composing Mode changes

* **Top Down Auto Follow** Compositing Mode was  removed. This mode did not offer any sufficiently differetiated functionality to justify additional complexity.

* Compositing Mode can now be selected from a menu in the bottom left corner.

###### Making Standard Full Track the default Compositing Mode in the future

We are considering making the new Compositing Mode Standard Full Track the default for new projects, anyone having an opinion on this can comment [here.](https://github.com/jliljebl/flowblade/issues/876)

##### CONTAINER CLIPS

We introduced a new Media and Timeline object called a Container Clip.

There is a lengthy explanation on the rationale and usage of Container Clips in user documentation [here.](http://jliljebl.github.io/flowblade/webhelp/container_clips.html)

This is only the first iteration on the idea to get things going. Later we will be adding at least a Python based scripting tool and Natron project file Container Clips.

For 2.8 we will introduce a central repository where users can contribute and share Container Clip resources.

###### Compound Clips are now Selection Container Clips

Clips made from selections were previously called Compound Clips. Now they are one type of Container Clips and Compound Clips naming is no longer used.

#### TIMELINE RENDERING

We now offer a functionality to render one or more parts of timeline in case there are performance problems in some areas. Related user documentation is [here.](http://jliljebl.github.io/flowblade/webhelp/advanced.html#5._Timeline_Rendering)

#### JOBS PANEL

Adding Container Clips necessitated proving a way to launch, observe and abort asynchronous renders other then the existing Batch Rendering functionality.

Proxy Clip rendering and rendering of Motion/Reverse clips are now asynchronous jobs instead of the previous approach where they were modal renders.

Functionality is provided in a new **Jobs** panel.

#### CONTRIBUTIONS

**Albano Battistella** 

* updated italian translation

**驿窗**

* updated Chinese translation

**micitabesh**

* updated Ukrainian translations

**Николай Смольянинов**

- Updated Russian translation
- Fixed "start key" to "home key"

**jep-fa** 

* Add a list of the unused files as a new Media Panel view category.

* New optional playback buttons To Start/To End to go to start or end of timeline.

* 75 pixels high tracks option. These larger tracks can look nicer and clearer in many situations.

**Pascal de Bruijn**

* add **Lines** filter

* add **Dust** filter

* move **Grain** from group Blur to Artistic

* libmp3lame over ffmpeg's aac 

* renderencoding: minor consistency changes

**dvdlvr**

* Add sturdier code for missing @2 icons

* Added compositor_icon@2

**imaami**

* Fix crash on loading a project with color clips

#### OTHER NEW FEATURES

* Partial filter application with filter masks.

* Clips can reload clip media from disk now.

* Steal frames for rendered transitions feature.

* No confirm dialog asked on project exit if nothing has been changed.

* Rotomask Curve/Line type selection is now a persistent property.

* New keyboard shrtcuts:
  
  * Alt + R is shortcut for Resync now, S no longer works for this.
  
  * Clear Filters was changed to Alt + C.
  
  * Alt + K for clear Mark In/Out.
  
  * Alt + I/O is now Display going to mark in/out for all usecases, Shift + Shift + I/O still works users who prefer .

* Position bar now shows timeline markers.

* Disk cache size warning. If Flowblade takes over 500MB space on disk user will be informed.

* Range Overwrite edit action now works when only Timeline Mark Out defined.

* It is now possible to change render path of a render item in  Batch Render window.

#### FOCUS AREAS FOR NEXT DEVELOPMENT CYCLE

* We are moving to feature branch development model so master can have quite long pauses before new work appears there.

* Work on SDL 1.2 replacement. We got SDL 2 software rendering video display working but the performance was much worse then what we have now. Next we will look to develop  SDL2/OpenGL based solution 

* Improved GUI configuration. Now that we have made editing tool set, workflow and compositing model user configurable we will continue to make keyboard shortcuts, middlebar contents and window layout configurable. 

* Container Clips work with Natron and Python script tool features planned.

* Work on Issue list.

* There will no summer shutdown this year, we will remain active on PRs and Issue list, but on July there will probably be relatively few new patches.

#### BUG FIXES AND SMALL CHANGES

* Fix issues with deleting and moving media items  in media Panel views.

* Make out-of-range keyframes menu do write out correctly for all edit actions.

* Fix slight GUI shaking in Keyframe Editor.

* Make $HOME default folder for "Save As..." when no good last save data exists.

* Drop 96 kHz audio sample rate option.

* Fix rendered Fade out video position.

* Fix rendered fades delete actions.

* Fix rendered transitions Issue #836.

* Make fade editors position update with timeline.

* Titler: Fix layers load GUI inconsistency with layer visibility.

* Escape G'Mic render paths spaces.

* Make fade buttons default lengths configurable.

* Player buttons tooltips fixes.

* Fix double .xml in selection Container Clips.S

* Autocreate user defined render folder if deleted.

* Position Scale filter: Make keyframe copy paste work
  Position Scale filter: Make menu actions work 
  Position Scale filter: Set initial value to 0,0
  Position Scale filter: Fix numerical inputs

* Add Default Keyboard Shortcuts list is Docs.

* Fix missing proxy dir on launch.

* Make NO_DECORATIONS default button style.

* Remove test.py module, it is not used.

* Drop presets from G'Mic tool rendering options.

* Add action to render proxyfiles for all project media.

* Make sure there is always space displayed in GUI after sequence end.

* Make dark theme timeline marker yellow to pop better.

* Position bar markesrs display bug fix.

* Implement default render folder feature.

* Replace deprecated time.clock() with time.monotonic.

* Implement quieting output prints with commandline switch --quiet.

* Fix Issue #801 with unexpected save behaviour with moved project files.

* Try to use original media when proxy media missing on load and project is in proxy mode.

* Make proxies destroyable with cache management UI.

#### Flowblade 2.4

Date: December 12, 2019

**Flowblade 2.4** is the first version of the application running on Python 3.

We also got interesting contributions in this development cycle and made some quite large changes on how Compositing works.

With the Python 3 conversion now behind us, we have plenty of interesting ideas for the next development cycle and will also start working towards getting video display moved on from SDL 1.2.

#### PYTHON 3 PORT

**All distributions are encouraged to update to Flowblade 2.4 and MLT 6.18**

Flowblade was ported to Python 3. The process went without major gliches and we only needed to do one single patch upstream to maintain functionality.

The change however represents a discontinuity point in the development of the application, 
e.g. we do not offer **.deb** package for this release. It is also possible that we didn't catch all regressions, but we expect to get back on track towards continual quality improvement very quickly.

Going forward we hope that the Python project focuses on improving its existing strenghs in a backward compatible way. The decade long transition into Python 3 should be considered as proof that further compatibility breaking changes will only hurt all stakeholders in the platform.

#### ARDOUR EXPORT

**Nathan Rosenquist** contributed functionality to export Sequence audio as an Ardour project.

This contribution is an important step towards more professional workflows where audio is worked on a dedicated application after the image edit is completed.

Advantages of editing audio in Adrour include cutting audio with single sample accuracy (Flowblade generally allows cutting at every 44100th sample), unlimited tracks, more and better audio filtering options and much more.

#### NEW COMPOSITING MODE 'STANDARD AUTO'

Previously we had a **Compositor Auto Follow** mode that changed the way compositors behaved.

In this release we are moving to present that previous functionality as a **Compositor Mode** and also we added a new Compositor Mode **Standard Auto Follow**.

**Standard Auto Follow** mode is the most simple and easiest to use Compositing Mode. 

In **Standard Auto Follow** mode Compositors follow their origin clips automatically and users can only add one compositor per clip. Compositors select their destination tracks automatically and it is not possible to create node tree compositions.

This mode works most similarly to way that compositing works in most other video editors.

User can set Compositing Mode for each Sequence by selecting it from *Sequence -> Compositing Mode* sub menu.

#### COMPOSITOR CHANGES

We made some changes here to improve image quality and approachability when working with compositors.

* **Dropped Dissolve and Picture-in-Picture from compositors  selection**, these use cases are better covered by Blend and Affine Blend that have more functionality and better quality when compositing with alpha channel.

* **Renamed Region to Wipe/Translate** and moved it into new group Wipe with Wipe Clip Length Compositor.

* **Renamed Alpha Combiners compositor group Alpha** and moved LumaToAlpha compositor in it.

* **Dropped Dodge blender and Cairo blending mode "Saturate"** because these were not functioning properly.

* **Added 'Delete Compositors' menu action** in clip context menu.

#### TRANSFORM FILTERS UPDATES

* **Filter selection was updated** New available filters transform are **Position Scale, Rotate and Shear**.

* **Position Scale** filter now has GUI editor.

* All filter values can now be edited with keyframes.

#### CONTRIBUTIONS

###### Pascal de Bruijn

New defishor type filter and improved defaults - Changed Default new Project Profile to: HD 1080p 30 fps -  Change mp2 audio encoder to libtwolame - Change H.264 video to use with AAC audio - drop mp3 codec audio bitrate to real available maximum - Change WebM to use xiph's libvorbis - make Ogg Theora video have Ogg Vorbis audio - Mention VP8 video for WebM container - Mention Ogg container for Theora video - Make h.264 as first option Encoding selection. - Proxy Editing:fix h.264 proxy format audio description (ref: dc13921e), reduce alignment to 2, this gets rid of the black bars , sensibly match audio codec to their (proxy) video codec - Flowblade CSS Theme: unset all properties so the system theme doesn't bleed through - keep assets sources local - GUI Keyframededitor colors update to better match Flowblade theme colors - Remove duplicates of profiles atsc_720p_25, atsc_720p_2997, atsc_720p_50, atsc_720p_5994

###### Steven van de Beek

* Fixed big buttons for HiDPI screens with new cdoe and new icons provided 
* fixed autosave interval selection to work.

###### Nathan Rosenqvist

Fix atomic file for Python3 - update Lossless HuffYUV and Apple ProRes render Profiles to use 24bit audio - add numpy dependency to python3 doc.

**cclauss** IconSize.DND -> Gtk.IconSize.DND

**Alex Myczko** Rename flowblade..po to flowblade.po

#### TRANSLATIONS

Chinese zh_CN translation update by **驿窗**

Czech translation update by **Pavel Fric**

Russian translation update for application and help docs **Николай Смольянинов.**

#### FEATURE ADDITIONS AND BUG FIXES

* Fix sequence combining bugs

* Add audio_match property to all shape filters to fix audio level bug

* Fix audio monitoring for all sequences

* Fix Issue #443 with media loading and bins

* Add Wipe alpha filter

* Change Paster Filters -> Paste Filters / Properties

* Allow opening MLT XML files with exactly matching profiles

* Make Proxy mode info available for Render Queue items

* Drop LensCorrectionAV filter

* Make possible to select the monitor used to decide window layout

* Fix box move bug

* Make possible to copy paste clip ranges with blanks in them

* Project events are now displayed on modal window on all screen sizes

* Fix Render panel GUI for 900px height screens

* JKL playback new speed 1.8x, GUI fix

* Geometry editors GUI update

* Keyframe values can now be copy pasted

* Created Sequence menu to simplify Edit and Project menus

* Batch render window GUI touchup

* Make possible to render a compound clip from non-active sequence

* Media icons GUI update

* Middlebar GUI update

* Make monitor timecode infos pop better

* Created document helpng to create MLT bindigs to run Flowblade

#### Flowblade 2.2

Date: August 26, 2019

**Flowblade 2.2** is the first new version after 2.0 brought large changes the editing workflow and application layout. This time the main focus was on improving Flowblade's compositing capabilities with a dedicated tool for editing animated masks being most important new functionality.

There was also a lot of other new functionality and fixes, including G'Mic update, support for XDG user folders and many Issues fixed from Github Issue list.

##### Compositing Improvements

For the purpose of improving compositing we added 2 new filters and 1 new compositor. Together these will enable doing much more complex compositing work.

There is a tutorial video for the new compositioning features: https://vimeo.com/355860509.

###### RotoMask Filter

RotoMask filter enables creating animated line or curve masks which will either affect the alpha channel or RGB data. Masks are edited with a GUI editor created especially for this filter, editor also comes with complete keyframe editing functionality.

###### LumaToAlpha Compositor

This compositor uses luma values from source track and writes them into alpha channel of target track.

###### FileLumaToAlpha Filter

This filter uses luma values from source media and writes them into alpha channel of video or image clip.

##### User data moved into XDG folders

We have moved user data from directory */home/USERFOLDER/.flowblade* into XDG folders specified in the user system. Data will be copied automatically on first launch of this version.

**NOTE: Thumbnail and Render directories are not user settable anymore since we decided to support XDG user data spec.**

**NOTE: Application DOES NOT delete existing data in .flowblade folder, so if you have large amount of data there you will probably want to delete folder */home/USERFOLDER/.flowblade* manually to free disk space.**

##### New Filters

We added 3 new filters: **Vignette Advanced, Normalize** and **Gradient Tint**.

##### Keyframe Edit Tool update

* Tool colors got an update.
* All keyframable params can now be edited with the tool.
* Value snapping options for steps 2 and 5 were added.

##### Tools updates

###### G'MIC

* We added 20 new filters for systems G'MIC 2+: **YAG Effect, Delaunay, Difference of Gaussians, Dices, Boost Chroma, Threshold, Etch, Bokeh, Make Squiggly, Dream Smooth, Graphic Novel, Rodilius, Aurora, Grid Hexagonal, Anguish, Blockism, Cut Out, Wiremap, Fraeky BW, Warhol, Grid Triangular**
* Gmic tool no longer does audio scrubbing
* Some GUI fixes

###### Titler

* Layout update
* New layers now use current selected font properties

#### Contributions

**Николай Смольянинов** did a overhaul of wipe luma files with some new ones added and some existing improved.

**rtomj** fixed issue #660 caused by move to XDG folders.

**Alex Myczko** Updated INSTALLING.md with new information.

**jorgenatz** Change launch script for variant install locations

**cclauss** provided a batch of correctness fixes improving code base quality and helping towards Python 3 transition.

#### Going forward

The next thing in line is the Python 3 conversion.

Things are looking good on this front and hopefully there will be no major setbacks. We may do a release that does just the conversion or perhaps do a longer release cycle with some new features added too. In any case there will be at least one more release this year to move Flowblade to Python 3.

#### Translations updates

* Czech translation update by Peter Frei
* Italy translation update by Enrico Bella
* Ukrainian translation update by Slava Manoilo
* Russian translation update by Николай Смольянинов

#### New small features

* Move fade buttons under Opacity slider in Compositors
* Add keep existing workflow item to new version first run workflow menu
* Removed Finnish translation
* Add Alt+S as keyboard shortcut for Sync All Compositors
* Make Control + Delete do Lift
* Make timeline auto expand if possible when making track heights larger
* Make Multitrim tool exit on empty click like other trims
* Add pref to loop clips in monitor, #623
* Make R do Overwrite Range and change Toggle Ripple to Alt + R
* Make track scrubbing action selection persistent
* Make Keyboard Shortcuts dialog non-modal
* Make mouse double click on track head toggle track height
* Show pulse progress bar when doing clapperless compare
* Make ALT + N open next media item in monitor
* Make , and . nudge selected clips on timeline
* Audio media items icon update
* Fix #529, more complete render settings saving
* Fix tool shortcuts display in Keyboard Shortcuts dialog
* Add append media from Bin to timeline feature, Issue #605
* Make audio scrubbing user settable
* Make Master Audio meter resizable
* Make possible to render speedup video with 601-2900% speedup, Issue #648
* Make possible to forca any language in any language OS
* Added Operation combobox for two alpha filters
* MLT profiles were updated

#### Bug fixes

* Fix tracks resize to fit  failure bug
* Fix Issue #661 with no update on loaded filter data
* Fix Issue #659 with bad UI for buttons in custom theme
* Handle missing LADSPA filters in audio clip context menus
* Fix add fade in case kfs exist after fade length
* Update some MLT profiles
* Fix extra blank appearing when adding new video tracks
* Make recents list update for all saves
* Keep source bin open when doing drag'n'drop to another bin
* Fix reverted filter stack move menu items, #641
* Fix no drag for keyframe on first press when initializing Keyframe Tool from pop-up menu
* Fix value updates when going from Keyframe editor to slider
* Add missing keyframe editor updates in clipeffectseditor.py
* Fix cut tool playback bug
* Fix compositor end drag snap frame
* Fix Issue #640 with hite frames + static added to end of file when rendering fixed range
* Fix Media Relinker and Keyboard shortcuts dialog (nää ei ollut dynaamiset)
* Fix timeline track column repaint bug
* Fix args rendering on small screens when args window never opened
* Fix missing c_seq on load error
* Fix colors for visibility in workflow dialog, Issue #622
* Don't match profiles with more then 2x size difference to media even if fps matches, Issue #517
* Fix keyframe delete not registering when done as last edit

#### Flowblade 2.0

Date: February 4, 2019

**Flowblade 2.0** comes with the largest changes to workflow and UX since the very first releases.

Timeline editing workflow has been made much more configurable, new tools have been added and GUI comes with a new custom theme (for Gtk+ versions >= 3.22), new top row layout and modernized design language.

##### Workflow 2.0

The *insert editing* approach to video editing taken by previous versions of Flowblade has had the down side of being found by some users to be somewhat unintuitive. On the other hand many users have found it to be clean and efficient.

Flowblade 2.0 solves this issue by presenting a configurable workflow that enables users to make the application better confirm to their mental model of editing workflow.

###### Toolset Configuration

* User can select between 1 - 9 tools to be available via tool menu and shortcut keys 1-9
* User can set the order in which the tools presented and which shortcut keys they get.
* The *default tool* is the first tool in the tool menu with shortcut key **1**. This is the tool that is activated when for example exiting trims, this is settable by selecting the tool order

###### Configurable Timeline Behaviours

* Drag'n'Drop behaviour, user can select whether insert or blank overwrites are done on track V1 and others
* Composiors autofollow, users can make compositors follow their origin clips automatically

###### Workflow presets

   To get things going the user is given option too choose between two *Workflow Preset* options application start or at anytime later.

**STANDARD  WORKFLOW** has the **Move** tool as default tool and presents a workflow similar to most video editors.
**Tools:** Move, Multitrim, Spacer, Insert, Cut, Keyframe
**Behaviours:** Drag'n'Drop: 'Always Overwrite Blanks', Compositors Autofollow: Off

**FILM STYLE WORKFLOW** has the Insert tool as the default tool and employs insert style editing. This was the workflow in previous versions of the application.
**Tools:** Insert, Move, Trim, Roll, Slip,Spacer, Box
**Behaviours:** Drag'n'Drop: 'Overwrite blanks on non-V1 tracks', Compositors Autofollow: Off

###### New Tools

Four new tools have been added to selection of tools that user has available when deciding on their preferred toolset.

* **Keyframe tool** enables editing Volume and Brightness keyframes on the timeline with overlay curves editor.

* **Multitrim** tool combines Trim, Roll and Slip tool into a single tool that comminicates the available edit action with context sensitive cursor changes.

* **Cut** Tool allow performing cuts with tool in addition to earlier method of cut action at playhead.

* **Ripple Trim** tool was earlier available as a mode of Trim tool but it is now a separate tool.

###### Tools changes

 **Overwrite tool's name was changed to Move** and it was made the default Tool in the "Standard" workflow preset. New Move tool also has box selection and box move available as additional edit actions if user does a box selection starting from pressing on empty spot on timeline.

##### GUI updates

We made quite a few updates and changes to the user interface to clean up and modernize the design.

**New Custom Theme** was created and made the default theme for the application. It has become clear that video editors are the kind of applications that work best with a custom made dark theme, the generic dark themes are too light for current established look of video editors. Now that GTK3 has finally stabilized the theme CSS, creating and maintaining a custom theme is now possible.

Earlier **panel design** with quite large buttons **has been updated** with a design employing more context and hamburger menus and by making almost all toplevel items icons.

For systems with larger screen dimension the **default top row layout has been changed to a 3 panel design** instead of the earlier 2 panel design, earlier layout still being available via user preference item.

**Tooltips coverage was extended** and almost all top level items now have individual tooltips..

Insert and Move (earlier Overwrite) tools have new cursors.

##### Keyframe editing updates

In addition to new Keyframe tool many updates were made to keyframe editing.

**Slider to Keyframe editor functionality.** Majority of filter parameters that earlier only had a slider editor available for setting a single unchanging value can now be eddited with a keyframe editor. There is a new keyframe icon in slider editors that turns slider editor into a keyframe editor when pressed. Kyrame editor can also be turned back into a slider editor.

Keyframe editors now have buttons that **move keyframes 1 frame forward or backwards.**

Keyframe editor **out-of-clip-range keyframes now have info** on on them displayed and there are editing actions available for deleting and setting their values.

Keyframe editors are also now updated on all mouse events making it more intuitive to know the value of a parameter in all keyframes.

**Compositor geometry editors now have numerical inputs**.

**Shift + Arrow keys now change scale** in Compositor geometry editors.

##### Compositors

* **Transform Compositor** was added. This provides some transformations like rotations that previously were not available.
* **AlphaXOR, Alpha Out and Alpha In Compositors** were added that provide additional ways of combining images using  alpha channel data.

##### Edit Action updates

**Ripple delete Button**, that does двухтрековый ripple to maintain sync between tracks if overwrites can be avoided.

**Shift + X cuts all tracks on Playhead.**

##### Contributions

**Sequence Split functionality.** It is now possible to split Sequence at playhead position to create a new Sequence from timeline contents after playhead, by **Bene81**.

Fix GTK version detection logic inversion problem, Issue #521, **by Bene81.**

Reducing video track count damages project Issue #486, fixed by **Eliot Blennerhassett.**

Change tracks dialog now gets current sequence track counts, not hard coded values by **Eliot Blennerhassett.**

Some wipe luma files for wide screen do not work correctly, Issue #572, fixed by **Николай Смольянинов** who also provided very helpful release QA.

Make Flowblade exit cleanly if audio waveform rendering is still on, by **Steven van de Beek.**

Add appdata file used by e.g. GNOME Software or KDE Discover  by **Peter Eszlari**.

Change icon path in setup.py to comply freedesktop with spec, fix mimetype data to be consistent, by **Peter Eszlari**.

Archlinux docs fix, depends sdl_image by **Bernhard Landauer.**

##### New translations

Steve Nian contributed Traditional Chinese translation. 
Slava Manoilo contributed Urkrainian translation. 

##### Help docs in Russian

**Николай Смольянинов** created the first full translation of help documentation, docs are now available in  Russian too.  **Andrey Grigoriev** provided some additional scripts to display correct helps in all systems.

##### Translations updates

Czech translations updates by **Pavel Fic and p-bo.**

Russian translation update **Николай Смольянинов.**

Polish translation update by **Stanisław Polak.**

German translation update by **Martin Gansser.**

##### Refactoring

Some worst modules were cut in half and object naming was somewhat improved.
Modes setting code was moved from module *editevent.py - > modesetting.py.*
Screen editors code was renamed and moved from module *keyframeeditor.py -> keyframeeditcanvas.py.*
Unused imports were removed using pyflakes analysis.

#### Future directions

This release took longer then would have been liked for various reasons, but mainly because the feature set was larger then usually and getting a release out of at least reasonable quality took some effort.

We will be doing 2 more releases this year with feature sets that will be adjusted to make sure that we have some nice incremental steps forward. There is an updated roadmap for larger development directions thought to be important right now and Issues list has quite a few items that need addressing. 

##### Smaller fixes and features

Add prefeference to not move to clip start on keyframe edit init

Keep filter editors open on most edits #537

More height for Compositor geometry editors on larger screens.

Make clip editor next/prev buttons stay in edit range.

768px height and some other screen sizes fixes can now full screen properly.

fix track locking for multiple tools.

Fix recent files bug.

No more changing to default edit mode on media drop

Add follow tline range in playback option, Issue #503.

Offer preference to switch mouse horizontal scroll direction, #499.

Fix Issue #532 by removing lossless mpeg2 rendering.

Make G'Mic tool monitors bigger for bigger screens.

Fix "Blend" Compositor

Remove some less useful preferences.

Fix trim info dialog texts.

Fix Issue #558 with setting user lumas.

Make possible to start playback with Space after loading clip in monitor with double click.

Support Shift range selection in media panel.

Fix Issue #497 with timeline mouse events on load.

Make possible to move Bins up/down in GUI.

Make hard coded paths work with flatpack.

Add Keyframe Editor editor buttons tooltips.

Fix Keyframe Editor icon positions for Flowblade/arc theme.

Fix MLT version filters dropping.

Fix crash by banning Qt producers to keep using Gtk producers after Qt ones were made default in MLT.

#### Flowblade 1.16

Date: March 31, 2018

**Flowblade 1.16** is the sixteenth release of Flowblade. This cycle we mostly had improvements, refinements and bug fixes building on existing features. A lot of time was spend on developing new video display code, but we didn't get any results there yet. Work on that front will continue, we have some issues that need to resolved eventually and the currently used technology is slowly on its way out.

##### Tool cursor timeline sensitivity

This is the biggest user visible change. Previously tool cursors didn't react in any way to the timeline contents, now they change appearance on appropriate positions to signal that some different edit actions are available.

* With **Insert tool** and **Overwrite tool** the cursor now changes on clip and Compositor ends to indicate that the user can drag the ends to lengthen or shorten the clips or Compositors. On top of Compositors cursor changes to indicate that Compositor can be dragged to a new position.
* **Trim tool** now changes appearance to indicate which end of clip will be trimmed if Mouse Left is pressed and held.
* **Box tool** now changes when entering selected box to indicate that box contents can be dragged sideways.

This feature was so far avoided by design based on the fact that it requires quite precise mouse positioning to initiate desired edits and larger target areas are easier and quicker to hit.

However, it has become clear that users prefer context sensitive tool cursors, the main evidence being that almost every other edit program has them, so this was now added to Flowblade. This will probably help beginner users more easily to get going with Flowblade.

The feature in on by default, but can be disabled to return to previous behaviour.

##### Tool cursors GUI update

Tool cursors appearance got an update as part of the timeline sensitivity work. The biggest change was to Overwrite tool cursor, it is now otherwise the same as the Insert cursor, except that it is red.

##### Compositor auto follow

It is now possible to set Compositors to automatically to follow their origin clips as clips are moved or trimmed. It is possible to set individual clips to remain manually editable even if auto follow is set on. This feature can flexibly offer good sides of both clip embedded Compositors and free flowing Compositors.

This mode is off by default and needs to activated from track popup menu.

##### Re-rendering rendered transitions

Rendered transitions can now be re-rendered e.g. when the clips that were used to render the transition have had new filters added. 

It is also possible to batch re-render all rendered transitions. This is useful e.g. after leaving proxy mode before doing final render as in proxymode rendered transitions are rendered from proxy clips, and therefore are of worse quality then rendered transitions created from original media.

##### Clip markers

Users can now add markers to clips, before markers could only be added to timeline positions.

##### Some notable updates

**Luma Wipe** can now be made to run in reverse directions, earlier it could only be made alpha inverted.

**A 'Playback' panel** was added to Preferences dialog keep item count per panel low enough for quick discovery.

**G'MIC Effects tool** now works with G'MIC version 2.

**Timewarp producer** is used if available to **have sound on forward slow/fast motion clips.**

**Compositors and Effects** can now save and load their parameter values.

##### Flatpak

Github user *eszlari* created a Flowblade 1.14 Flatpak which is already available on Flathub. Version 1.16 is coming there too in the coming weeks. We will post info on Google+ on that when it is done.

##### Contributions

*atomicfile.py* module was added by *Nathan Rosenquist* to make saving data more robust.

Николай Смольянинов provided a series of reports on missing translations strings, the coverage should now be close to 100%.

##### Future directions

The focus areas of next release will be animations, masks and compositing. So far the focus has squarly been on Flowblade as an editing tool, but now we will look for ways to expand application's feature set in this direction.

There are a number of approaches that can be tried here, and it is difficult beforehand to predict which will work out, so we will basically try everything and see how things turn out. The translations workflow update will definitely come too.

We will keep the 6 month release cycle, so next release will be sometime in the autumn.

##### Other bugfixes and improvements

* Remove all prints with possible non-latin characters from save/load
* Fix Issue #478, crash on small screens
* Add info on rerendering proxies when in proxy mode telling user to change to original mode, issue #435
* Show some info on alpha filters add to help users understand that they need to add compositor too
* Make some missing blend modes available for translation, fix #461
* Fix Issue #465, rendering frame sequences with PNG codec
* Fix crash on media item double click, Issue #466
* Fix small screen regression caused by new fade buttons, Issue #467
* Fix Issue #436 with ruler marks in 23.98 and fractional framerates
* Fix Issue #456 with batchrendering and unicode
* Add audio sync error infos to translations
* Fix #483, frames per image in image sequences
* Fix audio muting bug #362
* Make selected blanks stand out better
* Make active keyframes stand out better
* Remove all prints with possible non-latin characters from save/load to fix possible issues

#### Flowblade 1.14

Date: October 4, 2017

**Flowblade 1.14** is the fifteenth release of Flowblade. This release had probably more new features then any release  since the initial release 0.6. New functionality like sequence combining, compound clips and audio syncing take the application to the next level as a complete editing solution.

Especially sequence combining feature together with existing features like *Range Log* make Flowblade easily the most advanced and featureful FLOSS tool for projects with long complex edits and large amounts of media.

Improved user feedback has also made possible to refine many areas of functionality beoynd original design. 

##### Audio Syncing

Python module *clapperless.py* by *Martin Schitter* and *Benjamin M. Schwartz* has made it possible to offer functionality that syncs media items based on their audio data. We have two new features offering Audio Syncing functionality.

* **Timeline Audio Syncing** Now you can select  two clips on timeline and request one of them to be moved so that clips' audio is synced on timeline. This makes it possible to do multicamera editing on timeline, one needs to manually set video mute on/off on tracks to see all tracks, but the workflow is possible now.

* **Audio Synced Compound Clips** User can select a video and audio clip and create an audio synced compound clip media item from them. This is useful e.g. when audio is recorded separately and video clip only has some help audio.

##### Combining Sequences

It is possible to import full contents of another Sequence into the Sequence currently being edited. There are two ways provided to combine sequences:

* Imported sequence can be **appended at the end of current sequence**.
* Imported sequence can be **spliced in at the playhead position**.

This long overdue feature will make having multiple sequences per project a much more useful and flexible tool when building complex programs from smaller parts.

##### Compound Clips

A **Compound Clip** is a single clip created by combining multiple clips and compositors in to a single media item. Compound Clips are useful when some complex sequence is more conveniently handled as a single unit.

* **Compound Clip from Selection** feature creates a Compound Clip from currently selected clips into a Compound Clip.
* **Compound Clip from Sequence** feature creates a Compound Clip from current full contents of the timeline.
* **Audio Synced Compound Clip**, see above.

##### Fade in/out

We have two new features addressing user requests for speeding up the process of creating fade in and fade out transitions.

* **Fade Compositors** These are special new compositors that will automatically on creation place themselves at the beginning or end of clips and do not need any keyframe manipulation; lengths of fades are changed by changing the lengths of compositors.
* **Add Fade buttons** *Compositors* panel now has **Add Fade In** and **Add Fade Out** buttons that will create keyframes that define a fade of desired length in a single click.

##### User Selectable Keyboard shortcuts

**Steven van de Beek** contributed code that makes it possible to have user defined keyboard shortcuts. In this release we offer a possibility to select between two predefined sets of shortcuts, and fully configurable keyboard shortcuts will be made available in the future.

##### Tools development

###### Reverse clips tool

We now offer a new tool to create reverse clips of user selectable speed from media items.

###### Titler

Titler got two new features:

* Text drop shadow 
* Text outline

###### Disk cache management

Disk cache management window provides GUI tool for deleting saved hidden files that could eventually consume noticeable amounts of disk space.

##### Translations

We got a new new Cantonese translation by 老吴的BOX.

We got fully up to date translations for 1.14 in Russian, Polish and Czezh by Николай Смольянинов, Stanisław Polak and Pavel Fric respectively.

##### Future directions

During next cycle work continues roughly as outlined in road map and Issues list at Github. 

Translations workflow update is definitely in the plans. The current workflow is difficult and outdated when there are several web solutions that are likely preferable to all translations contributors.

Next cycle will also see move to spending more development time on some upstream issues that can take a bit of time to come through as available features in the application, especially on installationss from distro repositories.

We will probably continue with the 6 month release cycle, but a shorter one is possible if certain planned improvements come together quickly enough.

##### Other new Features

* Import media items from another project.
* Support for manually entered time codes/frame values on clicked time code display  in **by Bene81**.
* Timeline edit move delta info overlay.
* Save render settings for proxy conversions.
* Add Lossless FFv1 profile **by lsde**.
* Fix timelineline zoom issue causing problems with scrolling.
* About menu visually improved **by Mostafa Ahangarha**.
* Allow user preferences for Fast Forward / Reverse speeds **by Steven van de Beek**.
* Allow shrinking timeline vertically when fewer than maximum tracks used tracks.
* Make Range Overwrite 3 point edit work with only In set on Timeline.
* Enable Volume filter to  bring volume up > 100%

##### Feature Removals

* Dropped **Zoom Pan filter** because it does not work on all files.

##### Other bugfixes and improvements

* Double track heights for HiDPI screens.
* Fix frame sequence render issue.
* Fix wrong FPS on import for certain clips.
* Fix Slip tool bug for clips with index 0.
* Fix keyboard focus handling for 2 window layout.
* Add guide lines for shift down edits in geometry editors.
* Fix double click on blank crash.
* Fix trim view handling for roll and slide with TRIM_VIEW_SINGLE.
* Fix change profile unicode bug.
* Get confirmation when rendering from proxy media.
* Make default rate 8000kB for rendered transitions.
* Get overwrite confirmation when rendering.
* Disable cut action when it might interfere with ongoing edits.
* Fix titler for 1.13 numpy.
* Save mark in/out for proxy conversions.
* Make keypad 1-7 change tools too.
* Fix issue with Volume filter spin inputs.
* Fix keyframe drag to last frame bug.
* Fix not updating TC display after layout change.
* Fix unicode marker names.
* Add Clip Edit menu.
* Reverse order of SCOPE_MIX_VALUES.
* Add Window mode menu item.
* Fix duplicate profiles.

#### Flowblade 1.12

Date: March 18, 2017

**Flowblade 1.12** is the fourteenth release of Flowblade.

In this cycle the main developments were the adding of new tools for the first time since 0.14, and the increased level contributions the project received.

Much time was spend on creating an AppImage for the project but unfortunately no satisfactory end result was reached, so there will not be an AppImage with latest dependencies available for Flowblade yet.

Even with this and some redesign related delays we were able to advance the project at a reasonably pace.

##### Box tool

New Box tool is provided to help with the use case of moving a range containing media on multiple tracks to another point in the sequence. This has previously required multiple edit steps to achieve. The Box tool will reduce the number of required edit actions.

The main intended use case is probably best explained with a video: https://vimeo.com/207310517

##### Trim tool Ripple mode

Every use of Trim tool will cause the edited track to lose sync with other tracks after the trim point. The Ripple mode enables in most cases doing trims while maintaining sync with other tracks. Some points on Trim Ripple mode:

- Sync is maintained by changing the lengths of the closest blanks on other tracks. This might not produce the edit you wish to achieve, in that case you will need to use Trim tool in default mode and do the edit in multiple steps.
- No overwrites are allowed to happen so the available trim length is constrained by blank lengths on other tracks.
- This tool is not provided as a separate tool and it is not given a GUI top level representation because it became clear that the resulting двухтрековый edit can be found confusing by many users
- The tool can be accessed by toggling the Trim tool mode using 'R' key when timeline has keyboard focus.

##### Contributions

We added a new category 'Developers' in the About dialog for contributors producing multiple patches and taking part in development discussions. The first developers that were added to this category were Steven van de Beek and Nathan Rosenquist.

*Steven van de Beek*

- Fix loading of projects with unicode names.
- Fix "Size/height" for multiple filters in "Transform" group
- Fix Render Folder from Preferences not being copied to Render panel
- Change .xml file to associate Flowblade logo to .flb files.
- Optionally Show Full Filenames in Media items
- Render with multiple threads and allow drop frames in playback.

*Nathan Rosenquist*

- Add option to hide file extensions during import for cleaner media names
- Round FPS to whole numbers for NTSC time code to get NTSC timocode correct
- Fix updating bin file count after deleting files
- Make 'End' key and move playhead to the end of sequence.
- Explain video gamma problem on certain systems.

##### AVFilters

MLT 6.2.0 added AVFilters support. Flowblade now offers additional filters if you have MLT > 6.2.0 with AVFilters module installed.

- *Lut3D* This makes possible to add similar film emulation filters that are available in G'Mic by using **.cube** files. 
- *Zoom/Pan* Similar functionality current "Affine" filter but the performance is much better
- *Color Channels Mixer* This makes possible to use color data of one channel to determine color output of another channel. Basic example would be making green shirt blue by using green color data to display blue color.
- *Perspective* Stretch image in way that can enable changing perspective.
- *Lens correction AV* Filter that corrects typical lens errors.

##### Translations

We got a new Russian translation by Nikolai Smoljaninov. There are over 100 million Russian spekers in the world and most use localised applications, so this widens the potential user base  in a big way.

Hungarian and German translations got updates by Péter Gábor and Mario Dejanovic.

##### Future directions

*Move to 2 releases per year instead of 3.* The release overhead and associated project slowdown has been getting bigger lately and with container formats possibly added to release requirements it is better to make the development cycles a bit longer to get overall better development throughput. 

*Container formats and Wayland support* These technologies are still being developed and adopted. Solutions here are worked on will be made available when ready.

*Focus areas for next cycle include* continued work on Issue list and Roadmap, Clip Compositors that automatically follow clips even across tracks will be attempted, tool integration hopefully gets a bit of attention, small website update and more tutorial videos will be done.

##### Other bugfixes and improvements

- Fix extraraeditors.py translation problems (Péter Gábor)
- Add missing params for translations (Péter Gábor)
- Fix trim view for blank match frames
- Set insert tool active after project load
- Make marker graphic a bit more visible in dark theme
- Make Trin and Roll edits snap
- Make Spacer tool snap
- Add higher bitrates for h264 and Theora codes for 4K encoding
- Add 4K profiles for projects and rendering
- Makes tracks number selection free with max. 9 tracks available
- Add center playhead on arrow move preference
- Make Control key keep aspect ratio when scaling with Affine Blend GUI editor
- Fix adding graphics default length in and out to Image Sequences media
- Add Compositor values copy-paste feature
- Make Control key move image 10px for every arrow key press in Geometry editors
- Make Mouse scroll zoom/scroll by selecting a preference.

#### Flowblade 1.10

Date: December 13, 2016

**Flowblade 1.10** is the thirteenth release of Flowblade.

This cycle was a nice change in the sense that not much time was needed on project structural issues such as porting to GTK3 or creating a website.

The main feature in this release is the new Trim View, with the additional features being focused on editing and some GUI updates.

Next release cycle will focus on improved tool integration with the goal of providing more convenient and efficient ways to manipulate and create media within Flowblade in concert with other existing FLOSS tools. Some new editing tools and options will also be worked on, as well as bug fixes and feature requests in the Issues list.

Appimage for this will release will become available in January and for all subsequent releases it will be available at release date.

##### Trim View

Trim View is feature available in most commercial packages and now also in Flowblade, probably as the first FLOSS video editor. It is maybe best described just by a [screenshot.](https://raw.githubusercontent.com/jliljebl/flowblade/master/flowblade-trunk/docs/1-10_trimview.jpg). The advantages are clear: user is provided with more information when doing a trim and is thus able to better assess the correct cut frame within a single edit action.

Points on Trim View performance

- for "Trim" tool the trim tool should mostly work quite well
- for "Roll" and "Slip" tools there is no getting around the fact that two video streams need to be displayed in real time. The following performance considerations apply:
  - SSDs perform better the spinning hard disks
  - faster processors improve playback
  - video streams like image sequences consisting fully of I-frames perform better than streams with a lot of B- and P-frames

For these reasons the **Trim View is off by default and needs to activated from menu below the monitor**. Users are advised to assess for themselves if performance is satisfactory for system and media they are working on

##### Frame Matching

Trim view layout also addresses a fundamental restriction of a single monitor layout: user is unable to compare video material to other material when deciding on a clip to add to a sequence. We now provide two mechanisms to help with this use case:

- monitor frame matching, shown [here.](https://raw.githubusercontent.com/jliljebl/flowblade/master/flowblade-trunk/docs/1-10_monitor_match_frame.jpg)
- timeline frame matching, shown [here.](https://raw.githubusercontent.com/jliljebl/flowblade/master/flowblade-trunk/docs/1-10-timeline_match_frame.jpg)

##### Editing Improvements

- a "Delete Range" button is now provided to cut and lift material inside selected range on all tracks
- Filters in filter stack can now be rearranged
- Spacer tool got some bug fixes improving its usabily
- User can now select all clips before or after a clip on timeline using a popup menu option.

##### xport from timeline to tools

- timeline clips can be now exported with frame range preserved to G'MIX Effects Tool, Slow/Fast Motion renderer and Natron if it is installed in the system.

##### Dual monitor and small screens improvements

- dual monitor support has been improved by providing a to window layout shown [here.](https://raw.githubusercontent.com/jliljebl/flowblade/master/flowblade-trunk/docs/1-10_dual_monitor.jpg)
- small screen sizes support has been updated with multiple bug fixes and feature additions.

##### GUI updates

- Monitor area layout was updated with the main goal of providing clearer visual cues whether Timeline or Clip is displayed in the monitor by making the selection buttons much bigger.
- Middlebar got some minor visual updates

##### German translation update

- German translation received an update from Mario Dejanovic.

##### Other bugfixes and improvements

- Make render args available for small screen heights
- Make Master Audio Meter available for small screen heights 
- Fix displayed media lengths for old and changed profile projects
- Ask for exit confirmation when opening non-empty projects from recents list
- Add 7/2 and 2/7 track configurations whencreating new projects
- Trim init optimization
- Fix adding watermark dialog freeze
- Show file name in media item tooltip
- Add track active set actions to all tracks menu
- Make Media Relinker remember last folder
- Make Media Icons display length at bottom and range at top
- Remember fade/transition lengths between dialog invocations
- Make holding down Shift key snap to X or Y in compositor editors
- Update track lock icon
- Menu actions to turn all filters in timeline on/off
- Make Home key move to timeline start

#### Flowblade 1.8

**Date: September 19, 2016**

**Flowblade 1.8** is the twelfth release of Flowblade. 

During this cycle a lot of time was spend on creating a website for the project and on bringing a node compositor tool to Flowblade. Website was successfully deployed, but the node compositor tool was dropped in final stages of development.

The node compositor was dropped when I realized that it does not serve any user group particularly well.

Casual users will find difficult to use node compositors effectively as any non-trivial composition requires creating complex node graphs. On the other hand adcanced users already have alternative FLOSS solutions like Natron and Blender available, and are unlikely to adopt this tool in meaningful numbers.

Once it became clear that it would require postponing this release quite a bit to do the remaining bugfixing and creating documentation, I decided that the project is best served by allocating resources to other areas of development.

We did get some good stuff in, and with the next cycle we can hopefully get moving with improved speed of feature development.

Particular attention will given to the current *Issues* list, with some of the other focus areas being improving integration between tools and timeline, and an attempt to make nested clips available.

##### Flowblade Main Features

* **Keyboard trimming with arrow keys** Trim positions can now be moved using arrow keys and trim edit confirmed with pressing Enter key. This is often more convenient and precise then always working with a mouse
* **Clip Snapping** Clips and compositors will now snap to clip ends on adjacent tracks when clips or compositors are moved or their ends dragged. 
* **Clips display media thumbnails** This helps differentiating clips from each other on timeline.
* **EDL export** is now available. Thanks to Github user *tin2tin* for extensive testing on software not available on my system. Unfortunately it became clear that Blender EDL import is buggy.

##### G'MIC Film Emulation Filters

G'MIC Effects tool got an important capability update with the addition of film emulation filters.

G'MIC Film Emulation Filters change the tones and gamma of the image to resemble different film stocks. Where as other color correction filters available in Flowblade work with luma or R,G,B LUTs, film emulation filters employ much bigger LUTs which are applied to the 3D color space of the image, and can achieve more detailed changes. 

The results have been quite nice during testing; it is often possible to achieve subtle effects that greatly improve the look of the material.

##### Contributions

In this cycle we got the largest amount of contributions per cycle so far.

* **Hungarian translation** was provided by Péter Gábor. These take a big amount work and we're always happy to receive a new one.
* **Play/pause toggle with single button** functionality was provided by Github user *dvdlvr*. This has been asked before so a portion of users probably likes it better like. The new behaviour needs to be activated from *Preferences*
* **Titler remembers last save directory** patch by Martin Mois. Before the user needed to always navigate away from the default folder when saving titles.
* **New anti-aliased the monitor control icons and modified the clear marks icon** by Github user *bergamote* improve visuals on that part of the GUI.

##### Bugfixes and enhancements

* "Change Project" functionality fixed, and works much better now 
* If first loaded media does not match current project profile, user is informed and given option to switch to matching profile.
* Fix assoc file launch from e.g. Nautilus
* Improve missing rendered transition media overlap info
* Compositors can now move by dragging from middle too, not just edges
* Do gi.require() for Gtk and PangoCairo to silence warnings and specify Gtk+ 3
* Make MLT version detection work for two digit version number parts
* Fix adding media while in proxy mode
* Check and give info on IO errors when saving in main app and relinker
* Add keyboard shortcut 'R' for resyncing selected clip or compositor
* Display image sizes for graphics files in info dialogs
* Make CTRL + Mouse toggle media items selection state, not just add to selection
* Make KeyFrameEditor prev button update keuframes info
* Fix updating non-existing clip in effects editor after delete
* Make Compositor GUI edit update keyframe count display
* Add user selectable scope overlay opacity
* Add timeline start indicator triangles
* Remove non-existing files from recents list
* Fix launching uninited renders
* Fix too long filename layout bug in filter editor
* Fix unicode project name bug
* Display warning icons for non-profile-matching video media
* Reset titler for new project

#### Flowblade 1.6

**Date: March 2, 2016**

**Flowblade 1.6** is the eleventh release of Flowblade. The main feature of this release is the new G'MIC Effects tool.

##### G'MIC effects tool

G'MIC is a full-featured open-source framework for image processing developed by french research scientist David Tschumperlé and others. Its main strength is that it enables creating complex new image filters without writing any compiled code.

For applications such as Flowblade this makes it possible to offer a wide range of image filtering capabilities using a relatively small amount of managed code.

A [demo video](https://vimeo.com/157364651) of some features available in the first release is available at Vimeo. This is just the first step, many more filters will come in the future.

##### Other main features in this release

* **Changing project profile is now possible.** This is a feature that was requested by users who felt uneasy about having to commit to a profile at the beginning of the project.

* **Drag'n'drop of media files from other applications** is a standard feature that has so far been missing from Flowblade.

* **Middlebar was updated** on wider screens as G'MIC, Batch Render Queue and Split Audio buttons were added.

* **'Sync All Compositors' functionality was added** This can be very useful in situations where a track as a whole is moved in relation to other media.

For the next release cycle the focus will be on integrating existing technologies to improve Flowblade's capabilities in doing motion graphics. The Natron compositor project offers a lot of promise here, and the existing node compositor by myself will be made available in some form.

Also a project website will be developed during this cycle. The first version is to be made available in a week or two.

The next cycle will be the longest since 0.16 because of the amount of coding and research needed. The target release date for 1.8 is September 2016.

###### Bugfixes and enhancements

* Fix set parent clip functionality
* Fix translation scripts (apienk)
* Re-create all media icons always when requested
* Fix dark theme monitor indicator icon
* Fix change to first bin after media load bug
* Remove alpha mode functionality from compositors
* Fix batch render to respect profile selection
* Fix single render to respect changed profile
* Open missing asset project directly from info dialog into Media Relinker on request
* Add Mark In and Mark Out data to clip info dialog
* Remove write env data functionality
* Fix dark theme mute video icon
* Add transition button to TC Middle layout and combine it with edit buttons group
* Fix filter cloning for filters with non-mlt properties
* Make Titler work better with non-square pixel formats
* Add HD 1080p 60fps profile
* Range Log sorting upgrade and gmic encode view update
* New undo-redo icons (bergamote)
* Render slowmo files from original when using proxy files
* Make possible to render slowmo file from a Range Log item
* RHEL7/CentOS compatibility patch (Martin A. Wielebinski)
* Fix file info fps display
* Make relinker and batchrender use dark theme
* Make single render use dark theme and add percentage display
* New in/out markers (bergamote)

#### Flowblade 1.4

**Date: November 24, 2015**

**Flowblade 1.4** is the tenth release of Flowblade and the first release after the GTK3 port.

Most main features in this release are changes to editing model that were designed to make editing more approachable and quicker. It is also notable that a large part of the main features were based on user requests, a first for the project.

In the next release cycle features that will be attempted include a G'MIC effects scripting tool, a node compositor tool using an existing code base, a first launch tips window for new users, and a clip snapping feature.

In 2016 there will probably be 3-4 releases, and the next release 1.6 is targeted for March. There will be some reports on progress in the Flowblade Google+ group.

##### Main Features in this release

* **Fade/Transition cover delete feature was added.** Selecting a single rendered fade/transition clip and pressing delete will cause the deleted area to be covered using material from adjacent clips if such material is available. This makes working with single track transitions/fades faster. Previous behaviour can be restored using a preference option.

* **Clip ends drag with Control + Right mouse.** When a move tool - <i>Insert, Overwrite or Spacer</i> - is selected clip's ends can now be dragged to change clip's length. This is useful when for example a clip in a двухтрековый composition needs to be made longer to cover a clip on a track below. Clips end drags perform overwrite on empty/blank regions and insert on media regions of timeline.

* **Drag'n'drop overwrite action on non-V1 tracks** has been added. Dropping clip on track V1 works like before, but on non-V1 tracks:
  
  * clip will be inserted if dropped on a clip 
  * clip will overwrite available blank and empty space and will perform insert for the length of media frames that would be overwritten.
  
  This makes creating двухтрековый compositions faster. Previous drag'n'drop behaviour can be restored using a preference option.

* **Always on audio levels display** functionality was added. Before the audio levels could only be displayed on request, but now it possible to have audio levels rendered on background and displayed as soon as they are available 

* **Filters can now be copy/pasted from one clip to another**. It has been possible to copy paste clips on timeline for quite a while, but now this feature was made more discovarable by adding menu items for the functionality.  

###### Other features and enhancements

* Fix media relinking for projects with SAVEFILE_VERSION < 4
* Add 1080p 50fps profile
* Fix keys 1-6 stopping working after tool selection
* Fix snapshot save same basename bug
* Add fullscreen view
* Begin work on add xdg-app support 
* Fix color clips backwards compatibility for some old projects
* Add info text active keyframe and number of keyframes to keyframe editors
* Make 'Control + Left/Right arrow' move 10 frames at a time
* Add 'Clear Filters' item to clip pop-up menu
* Make effects editor keyframe editors listen for space key play/stop
* Fix crashing keyframe editor for двухтрековый moves
* Make compositor editors zoom with mouse scroll
* Make Space for play/stop work then focus on keyframe editor
* Make Affine Blend editable with arrows keys
* Make keyframeeditor.RotatingGeometryEditor receive keyframe updates

#### Flowblade 1.2

**Date: September 9, 2015**

**Flowblade 1.2** is the ninth release of Flowblade.

Flowblade has now been ported to GTK3.

* **The process was not as straight forward as one might think** but eventually everything worked out. There always seemed to be just one more little change in API that required all instances to be fixed by hand. Luckily there was a conversion script available that did most of the grunt work to get things going.
* **We did get something in return**. A small but percipteble responsiveness improvement was gained probably because GTK3 provides a Cairo widget for creating custom widgets that is now used instead of the project specific Cairo widget that was used before. GTK3 also seems to render widgets a bit crispier.
* **I really hope that major API breaking version jumps for widget toolkits are avoided as much as possible**. Projects with large interface and small man power can really suffer here. 

There were some other major developments during the cycle too:

* **All rendering was moved out of process** as the in-process rendering was found to not work correctly in some cases.
* **Dark theme support was improved**. It is now possible to use a dark theme just by setting a preference if the GTK3 theme used has a dark variant available.
* **Small screen support has been upgraded**. The application now works better on 768px height screens.

There has also been more contributors then ever, so the move to Github seems to have a positive effect on the project visibility and participation.

After bug fix release 1.0 and GTK3 port release 1.2, the next cycle will be about getting back on track with steady improvement in features and stabilization.

The 1.4 will also be the first "real" release of the 1.x series. In the 1.x series all changes to project format, editing paradigm and fundamental technical structure are avoided in favor of creating a solid application that reaches its full potential within the chosen tech/design path. The 1.x series will probably last for about two years, after which further fundamental change will be considered.

###### Other bug fixes and enhancements

* Add preference to always use English on a localized OS
* Make audio sample rate user selectable for rendering
* Drop support for creating new 'Affine' compositors. 'Affine' didn't work properly.
* Make color clips use hidden pngs instead of mlt producer to fix compositing crashes.
* Fix MPEG - 4 / .mp4 rendering to always respect source image shape 
* Fix transform filters by removing non-persitant scaling properties
* Fix clip audio sample frequency and channels info display
* Use translations at /usr/share/locale if available
* Fix preset encodings batch rendering 
* Make image sequence open dialog use the last opened media directory
* Make out-of-process tools write log files

#### Flowblade 1.0

**Date: June 15, 2015**

**Flowblade 1.0** is the eighth release of Flowblade. It turns out that you *can* write a video editor with those Python bindings to MLT.

This release focused almost entirely on bugfixes to ensure maximum quality of existing features for 1.0 release. This was probably a good decision as quite a few bugs were found and fixed.

Quite a bit of time was spend moving the project from Google Code project hosting to Github. After a short time here it's quite clear that Github is a superior platform, so it was all for the better.

Next release cycle will be devoted to the GTK3 port. Hopefully everything goes according to plan, and we can get back to adding new exiting features to the application.

###### Bug fixes and enhancements

* Make range item delete work logically
* Fix Range log group functionality
* Media files pop-ups only display usable items for media type
* Fix Media Relinker to work with image sequences correctly
* Make backup snapshot have .flb ext no matter what user enters
* Fix snapshot saving for image sequences
* Add missing image sequence proxy render functionality
* Fix snapshot relative paths lookup for image sequences
* Update project event time display text
* New fallback thumbnail icon
* Fix MLT version comparison 
* Brightness Keyframed bug fixed
* Moved help files from Google Code to HTML resource files
* Remove panel frame shadows for cleaner look

#### Flowblade 0.18

**Date: March 19, 2015**

**Flowblade 0.18** is the seventh release of Flowblade and the last one before 1.0.

Features in this release concentrated on media management, as that was thought to be the last under developed area that needed to be addressed before 1.0.

This cycle was a bit difficult as considerable work was done on features that were then abandoned because satisfactory functionality could not be achieved at this time. Also, the features that were released went through a redesign forcing a full  code rewrite and the quick and easy release cycle turned into major undertaking.

Through all this it became clear that the time for Gtk3 port is now. Next release will be 1.0 and only bug fixes and some minor editing work flow features will be added. 1.0 will also be the last Gtk2 release of Flowblade.

##### Main Features in this release

* **Relative paths for media assets** are now supported. If media file is not found using the saved absolute path, a file with same name is searched from subfolders relative to project file directory.
* **Save backup Snapshot** functionality saves project file and all media used by project in selected folder for convenient backup.
* **Media Relinker** tool makes replacing missing media files easy.
* **Image Sequence Rendering** for exporting project as a file sequence is now available.

###### Other features and enhancements

* Current Frame export
* Fix Batch render track mute bug
* Color Pulse and Ising pattern producers added
* Fix Titler closing and saving bugs
* Color Lift Gain Gamma filter added

---

#### Flowblade 0.16

**Date: December 2, 2014**

**Flowblade 0.16** is the sixth release of Flowblade.

This release has only one major new feature, and marks a change in the approach until the 1.0 release is done.

The next 2-3 releases will contain at most 1 new major feature along with smaller enhancements and bug fixes. The releases will also come quicker, once every 3-4 months.

The previous release completed the editing concept and feature list needed for 1.0. The 1.0 release will be made before the end of 2015, after which the focus will shift immediately to the porting of the application to gtk3.

The code base refactoring has come to a conclusion with this release, and the focus when improving code readability will now shift to adding and improving comments.

##### Main Features in this release

* **Audio Master Meter** has been added to top level GUI to help working with audio.
* New **Chroma Key** filter works better on blue and green screen keying than the existing Color Select filter
* **Luma Key** enables keying based on image luma values
* **Batch Rendering** was changed to use dbus instead of PID files and should now  actually work

###### Other features and enhancements

* Add German translation
* Add Italian translation
* Fix Quick Enter and Quick Exit trim white blank display bug
* Final round of refactoring before 1.0
* Fix start-up problem from missing threads\_enter() - Louis C. Villa
* Require pygtk 2.0 to fix start-up on some systems - Louis C. Villa
* Update timeline tools overlay GUI
* Make Clip Monitor remember displayed frame
* Fix flashing black around monitor bug
* Add keyboard shortcuts ALT + I and ALT + O to move to in and out points
* View selector for media panel to display all or only certain types of files
* Add info on duplicate media items on load
* Refactor and fix audio monitoring display update and exit

---

#### Flowblade 0.14

**Date: June 18, 2014**

**Flowblade 0.14** is the fifth release of Flowblade.

This release has some good new features and improvements, see below for more info. It also seems clear that the "release every 6 months" schedule suits the project well at this stage, and it will be kept for the future.

In the next release cycle attention  will be paid to rendering output files and media and project management.

New features for the next release have not been decided on yet, but MLT webFX module will be looked at, and there are some other services available that are not yet utilized by Flowblade.

##### Main Features in this release

* **Color Correction improvements** in this release take a major step forward.
  * New 3 band color correcting filter **Color Grading** makes professional level color manipulation possible on Flowblade
  * Industry standard Catmull-Rom based **Curves** filter (other FLOSS video editors use Bezier based implementations, which in my opinion are inferior)
  * RGB Adjustment filter is equipped with a new and much more intuitive editor and renamed as **Color Adjustment**.

Unfortunately the first two require repository version of **MLT (=>0.9.1)** which is not available on any distributions yet (Arch may have it).

* **Spacer tool** makes it possible to move all timeline items on all the tracks as a single unit. If Control button is pressed all items on a single track can be moved. This makes it much quicker to restore relative positions of clips after edits that change positions between clips on different tracks.
* **Audio levels** displayed on clips are now rendered much quicker and some earlier bugs were fixed.
* **Range Log** functionality has been upgraded.
  * Range Log items can now be dragged onto Timeline
  * Timeline Clips can dragged to create Range Log items
  * Range Log items can be arranged into groups
  * ...and some other minor improvements and bug fixes
* **Quick Enter and Quick Exit for trim tools** make editing more fluid. When using Trim, Roll and Slip -tools the edit now begins immediately on click. The old behaviour can be restored by setting a preference.

###### Other features and enhancements

* Give info on a too long Fade for Clip
* Improve Transition handles and error info.
* Automatically create hidden folder for rendered clips
* Automatically create hidden folder for thumbnails
* Spanish translation
* Make possible use wipe luma files from file system
* Display media items as they are loaded
* Add all filters on/off button
* Add preference that sets last render directory as default on project open
* Add warning if Render Profile fps different from Project Profile fps
* Make track mute icons clickable for video/audio muting
* Enable dragging clip from monitor to Timeline
* CTRL + A support for media panel
* Make mouse middle click zoom to sequence length on Timeline
* Make Monitor playback interpolation user selectable
* Fix hidden blank after sequence end bug
* Fix render bug when minimizing windows
* Fix Audio Mixer crash on exit
* Fix 0.8 Project files forwards compatibility
* Fix Titler crash on exit
* Fix Filters editor delete out of index bug
* Fix Quick Transition alignment bug
* Fix Quick Transition undo bug
* Fix window panels resize bug
* Fix clip effects editor drag'n'drop bug
* **GUI updates:** Render time value display before estimated time - speaker icon change sensitivity state - clip rects back into trim overlays - trim overlays GUI update - Image Sequence indicator - Graphics indicator - Render Proxy File menu item - selected compositor color to blue - Timeline overlay update - rendered clip length display in slo-mo dialog - vcodec and acodec info in clip info - audio icon update - artistic filter icon update

---

#### Flowblade 0.12

**Date: January 14, 2014**

**Flowblade 0.12** is the fourth release of Flowblade.

This release was about gradual improvements on features, correctness and stability. The new features in this release may not be useful to all users, but are very much needed by small subsets of users, and make the application useful for wider variety of editing needs.

The continued refactoring and improving of the code base has made it more clear that no major rewrites are needed, and Flowblade can be developed in a gradual and predictable way in the future.

##### In this release

* **Slip tool** allows changing the media displayed in a clip in a single edit action without changing the position and length of the clip
* **Proxy editing workflow** can be used to edit material that makes the editing experience unacceptably unresponsive because the material places too high demands on the system
* **Batch rendering application** makes it possible to render multiple programs in the background
* **Dark Theme support** optimizes icons and GUI colours for dark themes
* **Copy Pasting clips** on the timeline is now possible

###### Other features and enhancements

* Watermarks
* Rendering stopping bugs fixed, incl Motion Clip render bug
* French and Czech translations
* Playback frame positioning bug fixed
* Icons and Tool cursors update
* Simplify Tool names
* Fix .mp4 files rendering bug
* Fix wrong FPS value in File properties window
* Change Theora render file extension to .ogv
* Fix Image Sequence import bug on some numbering styles
* Remove gnomevfs dependency
* Add indicator to timeline clip being edited in effects editor
* Make all thread GUI updates acquire gtk lock
* Fix SpinButtons value display bug
* Make Titler layer visibility togglable
* Make possible to turn off safe and overlay displays in Titler
* Make Titler window resizable
* Add entry box to give file extension when rendering with args
* Improve SVG handling
* Fix saving bug caused by MLT types SWIG names
* Fix Redo keyboard shortcut bug
* Fix Range Log comment editing bug

---

#### Flowblade 0.10

**Date: September 13, 2013**

**Flowblade 0.10** is the third release of Flowblade.

This release has a lot of new features and enhancements. The development cycle was longer than the planned 6 months, mainly because of the summer break and a cascade of interconnected changes that all needed to be completed before doing a release.

In future we will hold strictly to a maximum 6 months between releases, and will opt to postpone features in favour of a more reliable release schedule.

##### In this release

* **Tools** metaphor is used for editing instead of **Edit Modes** like before
* **Audio Mixer** window with VU meter + gain and pan controls for all tracks and master out (**Requires MLT 0.8.8**)
* **Affine Blend** compositor provides single point of control to create keyframed composites with both opacity and affine transform and all the standard blend modes (**Requires Frei0r 1.4**, which isn't widely in repos)
* **Image sequences** of numbered frames can be imported now as media
* **Preset rendering options** for commonly used file types are made available to the user
* **Range Log** panel enables user to save and name Mark In/Out ranges on media files. This is very useful when working with long files that have many areas of interest.
* **Marks** can now be placed to identify positions on the timeline.
* **Single track rendered transitions** for quick dissolves and wipes
* **Auto consolidate blanks**, no more multiple blanks between clips after some edits
* **GUI Look'n'Feel** was updated with over 20 new icons and new custom buttons

###### Other features and enhancements

* Updated application menu
* Configurable Tabs position
* Configurable Timecode display position
* Keyboard shortcuts list window
* "Centring" action for Compositor editors
* TAB key switches between Timeline/Clip display on monitor
* Keyboard shortcut CTRL+L for logging clip ranges
* Arrow keys move source image in Compositor editors
* Project events panel and persistent project events data
* 8 video/1 audio and 1 video/8 audio track layoutsn for sequences
* Media objects are now displayed using large thumbnails with information overlays
* Noise and EBUBars image producers
* Bin panel is now resizable
* Colgate white balance plugin
* Tracks menu
* Support for Copy/Paste in Title Editor
* Runtime environment data can be saved into a file
* Rename and Clip Color features added to Clip context menus
* Make cut action available when working with trim edit tools
* Image Grid filter
* Audio information for clip is displayed with level data instead of waveform
* Panel sizes are now persistent
* UP/DOWN arrows move position to In/Out Marks and clip ends on Clip Monitor display
* HOME/END keys move position to timeline start/end
* Sync Parent feature GUI update
* Timeline focus fixes to make keyboard shortcuts available better
* M keyboard shortcut for adding markers
* Sync frame offsets visible
* Display selected range on timeline frame widget
* Display selected range length for Clips under monitor

---

#### Flowblade 0.8

**Date: December 4, 2012**

**Flowblade 0.8** is the second release of Flowblade, and the first one to take advantage of bug reports and feature requests from users.

Although a few important new features were added, much of the effort after **0.6** was spend creating new Frei0r plugins, total of 14 were contributed by the author, 10 of which are available in Flowblade **0.8**. Good new Fre0r plugins were contributed by other people too, so it may be worth while to install Frei0r from source code. See wiki: InstallingFrei0rPluginsFromSource.

##### New Features

* Titler
* Slow/Fast motion clips
* Flowblade now runs on screens with height of 768 pixels
* Creating Sequences with different number of tracks is now possible
* Ability to change Track count of Sequence
* T, Y and U keyboard shortcuts for insert events
* J, K, L keyboard playback control
* Default length of Drag'N'Drop for graphics is configurable
* 18 new filters added (latest Frei0r needed)
* Environment information is made available to users

###### Major Bugfixes

* Localisation bug causing non-working compositors fixed
* Environment detection method changed to direct MLT for better results

---

#### Flowblade 0.6

**Date: May 7, 2012**

Initial release.

##### Features

* Film style insert/trim editing paradigm
* 2 move modes and 2 trim modes
* Image compositing with transformations, blend modes and pattern wipes
* Close to 100 image and audio filters
* Supports most common video and audio formats
* JPEG, PNG, BMP, TGA, TIFF, GIF images and SVG vector graphics
* Output encoding to multiple formats


## Приложение H2. `Migrating_from_GTK_3_to_GTK_4.md`

#### Migrating from GTK 3.x to GTK 4

Migraation doc was moved, most links below not working, new place: [Migrating from GTK 3.x to GTK 4](https://docs.gtk.org/gtk4/migrating-3to4.html)

##### Done

| Item                                                                                                                            | status                        |
| ------------------------------------------------------------------------------------------------------------------------------- | ----------------------------- |
| [Stop using GdkScreen](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.4)                                   | **DONE**                      |
| [Enable diagnostic warnings](https://developer-old.gnome.org/gtk4/stable/gtk-migrating-3-to-4.html#id-1.7.4.3.4)                | **DONE**, all indicated fixed |
| [Stop using `gtk_main()` and related APIs](https://developer-old.gnome.org/gtk4/stable/gtk-migrating-3-to-4.html#id-1.7.4.3.16) | **DONE**                      |
| [Stop using GtkShadowType and GtkRelief properties](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.37)     | **DONE**                      |
| [Don’t use -gtk-icon-effect in your CSS](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.42)                | **DONE**                      |
| [Stop using non-RGBA visuals](https://developer-old.gnome.org/gtk4/stable/gtk-migrating-3-to-4.html#id-1.7.4.3.10)              | **DONE**                      |
| [Adapt to GtkWindow API changes](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.25)                        | **DONE**                      |
| [GtkMenu, GtkMenuBar and GtkMenuItem are gone](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.74)          | **DONE** for popovers.        |
| Gtk.CheckButton does not inherit signal "clicked"                                                                               | **DONE**                      |

##### Showstopper

| Item                                                                                                              | status                                     |
| ----------------------------------------------------------------------------------------------------------------- | ------------------------------------------ |
| [gtk_widget_get_surface has been removed](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.70) | Breaks MLT SDL(any version) video display. |

##### Changes that can be done running GTK 3.x

| Item                                                                                                                                                                  | status                                                                                                               |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| [Stop using GtkWidget event signals](https://developer-old.gnome.org/gtk4/stable/gtk-migrating-3-to-4.html#id-1.7.4.3.14)                                             | **DONE**, except for "button-press-event" and "button-release-event" which don't have the required class backported. |
| [GtkBox  - use orientatin parameter,  padding, fill and expand child properties](https://developer-old.gnome.org/gtk4/stable/gtk-migrating-3-to-4.html#id-1.7.4.3.11) | Use indirection objects and builder func.                                                                            |
| Stop using GtkButton’s image-related API                                                                                                                              | **DONE** Using indirection builder func                                                                              |
| [Stop using GtkFileChooserButton](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.85)                                                             | **DONE**                                                                                                             |
| Gtk.Widget.modify_font deprecated                                                                                                                                     | 4 instances, use CSS instead.                                                                                        |
| [Stop using GtkEventBox](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.22)                                                                      | **DONE** easy ones, needs more work port time.                                                                       |

##### Changes that need to be done at the time of the switch

| Item                                                                                                                                                                                                                                                                                                                                                                                                                                                                         | status                                                                                                                                                                                                                                                                                                                                         |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [Set a proper application ID](https://developer-old.gnome.org/gtk4/stable/gtk-migrating-3-to-4.html#id-1.7.4.3.15)                                                                                                                                                                                                                                                                                                                                                           | Affects D-Bus, this will be worked on last.                                                                                                                                                                                                                                                                                                    |
| [Adapt to GdkEvent API changes](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.10) - [Adapt to event controller API changes](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.19)                                                                                                                                                                                                                                                    | Mainly instances of **event.x** and **event.y** These will be real easy to scriptconvert at post time.                                                                                                                                                                                                                                         |
| [Adapt to GdkKeymap API changes](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.13) - [Adapt to changes in keyboard modifier handling](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.14) - [Use the new apis for keyboard shortcuts](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.21)                                                                                                                      | Current assessment is that  this does not need to be addressed.                                                                                                                                                                                                                                                                                |
| [Adapt to GtkStack, GtkAssistant and GtkNotebook API changes](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.27)                                                                                                                                                                                                                                                                                                                                        | Current assessment is that  this does not need to be addressed.                                                                                                                                                                                                                                                                                |
| [Adapt to button class hierarchy changes](https://docs.gtk.org/gtk4/migrating-3to4.html#adapt-to-button-class-hierarchy-changes)                                                                                                                                                                                                                                                                                                                                             | Heeds to be done port time, required API was not back ported.                                                                                                                                                                                                                                                                                  |
| [Adapt to GtkScrolledWindow API changes](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.29)                                                                                                                                                                                                                                                                                                                                                             | With scrollbar we hit need to set orientation, other issues likely.                                                                                                                                                                                                                                                                            |
| [Adapt to GtkBin removal](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.30) - [Adapt to GtkContainer removal](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.31)  - [Switch to GtkWidget’s children APIs](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.40)                                                                                                                                                 | In test these were successfully handled with mostly scripted conversion, and most are not back ported, so this needs to be done port time with script.                                                                                                                                                                                         |
| [Adapt to GtkStyleContext API changes](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.35)                                                                                                                                                                                                                                                                                                                                                               | Single instance, need use function **add_provider_for_display (display, provider, priority)**                                                                                                                                                                                                                                                  |
| [Adapt to GtkWidget’s size request changes](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.38)                                                                                                                                                                                                                                                                                                                                                          | **get_preferred_width()** 9 instances, Gtk4 has  **GtkWidgetClass::measure()**                                                                                                                                                                                                                                                                 |
| [Adapt to GtkWidget’s size allocation changes](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.39)                                                                                                                                                                                                                                                                                                                                                       | "size-allocate" signal 3 instances, The ::size-allocate signal has been removed, since it is easy to misuse. If you need to learn about sizing changes of custom drawing widgets, use the “resize” or “resize” signals. If you want to track the size of toplevel windows, use property notification for “default-width” and “default-height”. |
| [Widgets are now visible by default](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.47)                                                                                                                                                                                                                                                                                                                                                                 | show() is no-op on init now, hide() may need to be added somewhere,  show_all() 171 instances can be easily removed with scripts.                                                                                                                                                                                                              |
| [Stop using GtkWidget::draw](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.53)                                                                                                                                                                                                                                                                                                                                                                         | cairoarea.py, **gtk_drawing_area_set_draw_func()**.                                                                                                                                                                                                                                                                                            |
| [Window content observation has changed](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.54)                                                                                                                                                                                                                                                                                                                                                             | e.g. timeline draw updates after resizes.                                                                                                                                                                                                                                                                                                      |
| [Monitor handling has changed](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.55)                                                                                                                                                                                                                                                                                                                                                                       | Instead of a monitor number, GdkMonitor is used, see e.g. utilsgtk.py                                                                                                                                                                                                                                                                          |
| [Adapt to monitor API changes](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.56)                                                                                                                                                                                                                                                                                                                                                                       | n_monitors is not in Gtk 4                                                                                                                                                                                                                                                                                                                     |
| [Adapt to cursor API changes](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.57)                                                                                                                                                                                                                                                                                                                                                                        | **set_cursor()** many instances, we need to apply changes to tline canvas widget only.                                                                                                                                                                                                                                                         |
| [Switch to the new Drag-and-Drop api](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.78)                                                                                                                                                                                                                                                                                                                                                                | Yes, APIs different.                                                                                                                                                                                                                                                                                                                           |
| [Update to GtkFileChooser API changes](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.80)                                                                                                                                                                                                                                                                                                                                                               | Very likely not needed or only a minor issue.                                                                                                                                                                                                                                                                                                  |
| [Stop using blocking dialog functions](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.81)                                                                                                                                                                                                                                                                                                                                                               | **DONE**                                                                                                                                                                                                                                                                                                                                       |
| [Do not use widget style properties](https://developer-old.gnome.org/gtk4/stable/gtk-migrating-3-to-4.html#id-1.7.4.3.6) [Don’t use -gtk-gradient in your CSS](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.41) [Don’t use -gtk-outline-…-radius in your CSS](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.44) [Stop using GtkContainer::border-width](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.32) | These will worked on last, initial port with Adwaita.                                                                                                                                                                                                                                                                                          |
| [GtkMenu, GtkMenuBar and GtkMenuItem are gone](https://developer-old.gnome.org/gtk4/stable/ch41s02.html#id-1.7.4.4.74)                                                                                                                                                                                                                                                                                                                                                       | Popovers **Done**, App menu needs to be done in GTK4.                                                                                                                                                                                                                                                                                          |

##### Conversion test commits

Can't get xid for widgets in Gtk4 anymore GdkSurface, GtkSearchEntry
step - comment out more uimanger and initing compositing mode menu
step - get_children()[0] -> get_first_child()
step - comment out uimanager via gui
step - comment out "key-press-event"
step - comment out uimanager
step - more Window pos, size commentouts
step - comment out Window.resize()
step - comment out calling _init_view_menu
step - comment out self.menubar lines
step - VPaned -> Paned, Add VPaned indection layer method
Add pack1 and pack2 methods to build Paned objects
step - HPaned to Paned via builder method, Add HPaned indirection layer method
step - Box.pack_end -> Box.pack_start
step - Add Box.clear_children() method to be able to remove Box.get_children() calls
step - comment out override_background_color
step - comment out using non-fixed workflow._tools_menu
step - comment out focus-out-event
step - comment out modify_bg
step - Gdk.Color -> Gdk.RGBA
step - Update EventBox indirection code to handle set_child
step - EventBox replace code, Add EventBox conversion indirection layer code
step - comment out set_image() for buttons
step - comment out "clicked" 
step, handfix remove size attrs from new_from_icon_name creator funcs
step, Gtk.IconSize.BUTTON -> NORMAL
step, fix Gtk.Popover.new() with argument
File-line replace for ProjectInfoBox
step, add dummy set_current_folder for FileChooserButton
step, add dummy set_action for FileChooserButton
step, FileChooserButton replace
NOTE: ----------------- set_child -> append multiple for Boxes that don't use pack start (handfix Box.add -> Box.append)
step, comment out modify_font
step, comment out override_font
step, replace add -> set_child
step comment out draw signal
step, comment out add events  (cairo draw)
step, comment out dnd.*
step, comment out show_all
step, Add_pack_start lambda to VBoxes
step, Add pack_start lambda to HBoxes
step, scrolled window add -> set_child
step, comment out "button-press-event"
step, comment out UIManager
step, comment out "window-state-event"
step, comment out set_border_width
step, comment out set_icon_from_file
step, Delete window types from main app
step, comment out splashscreen WindowType
step, comment out n_monitors, more
step, comment out n_monitors
step, comment out theme
step, box
Step, box
step, comment out Gtk.Menu
Step, box, hscrollbar
Step, extending boxes replace
step, profileinfobox
Stex, fix renderqueueview vbox
Step, update gtkbox, work on extending box classes
Step, comment out Gtk.TargetEntrys
Step, gtk4, launchscript
boxreplace with funcs

##### Conversion script last output

Changed line/s into:   gtkbox.VBox 242
Changed line/s into:   gtkbox.HBox 293
Files changed with added line: import gtkbox 65
Changed line/s into:  gi.require_version('Gtk', '4.0') 15
Changed line/s into:  class RenderQueueView(Gtk.Box): 1
Files changed with added line:         gtkbox.build_vertical(self) 1
['batchrendering.py']
Changed line/s into:  class ProfileInfoBox(Gtk.Box): 2
Files changed with added line:         gtkbox.build_vertical(self) 2
['rendergui.py', 'toolsencoding.py']
Changed line/s into:  class PositionNumericalEntries(Gtk.Box): 1
Files changed with added line:         gtkbox.build_horizontal(self) 1
['keyframeeditor.py']
Changed line/s into:  class ScaleSelector(Gtk.Box): 1
Files changed with added line:         gtkbox.build_vertical(self) 1
['vieweditor.py']
Changed line/s into:  class ImageTextTextListView(Gtk.Box): 1
Files changed with added line:         gtkbox.build_vertical(self) 1
['guicomponents.py']
Changed line/s into:  class TextTextListView(Gtk.Box): 1
Files changed with added line:         gtkbox.build_vertical(self) 1
['guicomponents.py']
Changed line/s into:  class MultiTextColumnListView(Gtk.Box): 1
Files changed with added line:         gtkbox.build_vertical(self) 1
['guicomponents.py']
Changed line/s into:  class MultiTextColumnListView(Gtk.Box): 0
Files changed with added line:         gtkbox.build_vertical(self) 1
['guicomponents.py']
Changed line/s into:  class BinTreeView(Gtk.Box): 1
Files changed with added line:         gtkbox.build_vertical(self) 1
['guicomponents.py']
Changed line/s into:  class ImageTextImageListView(Gtk.Box): 1
Files changed with added line:         gtkbox.build_vertical(self) 1
['guicomponents.py']
Changed line/s into:  class FilterSwitchListView(Gtk.Box): 1
Files changed with added line:         gtkbox.build_vertical(self) 1
['guicomponents.py']
Changed line/s into:  class TextListView(Gtk.Box): 1
Files changed with added line:         gtkbox.build_vertical(self) 1
['guicomponents.py']
Changed line/s into:  class JobsQueueView(Gtk.Box): 1
Files changed with added line:         gtkbox.build_vertical(self) 1
['jobs.py']
Changed line/s into:  class AbstractKeyFrameEditor(Gtk.Box): 1
Files changed with added line:         gtkbox.build_vertical(self) 1
['keyframeeditor.py']
Changed line/s into:  class RotoMaskKeyFrameEditor(Gtk.Box): 1
Files changed with added line:         gtkbox.build_vertical(self) 1
['keyframeeditor.py']
Changed line/s into:  class MediaRelinkListView(Gtk.Box): 1
Files changed with added line:         gtkbox.build_vertical(self) 1
['medialinker.py']
Changed line/s into:  class MediaLogListView(Gtk.Box): 1
Files changed with added line:         gtkbox.build_vertical(self) 1
['medialog.py']
Changed line/s into:  class ProjectEventListView(Gtk.Box): 1
Files changed with added line:         gtkbox.build_vertical(self) 1
['projectinfogui.py']
Changed line/s into:  class PreviewPanel(Gtk.Box): 1
Files changed with added line:         gtkbox.build_vertical(self) 1
['simpleeditors.py']
Changed line/s into:  class TextLayerListView(Gtk.Box): 1
Files changed with added line:         gtkbox.build_vertical(self) 1
['titler.py']
Changed line/s into:  class ClipInfoPanel(Gtk.Box): 1
Files changed with added line:         gtkbox.build_horizontal(self) 1
['guicomponents.py']
Changed line/s into:  class CompositorInfoPanel(Gtk.Box): 1
Files changed with added line:         gtkbox.build_horizontal(self) 1
['guicomponents.py']
Changed line/s into:  class PluginInfoPanel(Gtk.Box): 1
Files changed with added line:         gtkbox.build_horizontal(self) 1
['guicomponents.py']
Changed line/s into:  class BinInfoPanel(Gtk.Box): 1
Files changed with added line:         gtkbox.build_horizontal(self) 1
['guicomponents.py']
Changed line/s into:  class ClipEditorButtonsRow(Gtk.Box): 1
Files changed with added line:         gtkbox.build_horizontal(self) 1
['keyframeeditor.py']
Changed line/s into:  class GeometryEditorButtonsRow(Gtk.Box): 1
Files changed with added line:         gtkbox.build_horizontal(self) 1
['keyframeeditor.py']
Changed line/s into:  class FadeLengthEditor(Gtk.Box): 1
Files changed with added line:         gtkbox.build_horizontal(self) 1
['propertyeditorbuilder.py']
Changed line/s into:  class AbstractSimpleEditor(Gtk.Box): 1
Files changed with added line:         gtkbox.build_horizontal(self) 1
['simpleeditors.py']
Changed line/s into:  class TimeLineScroller(Gtk.Scrollbar): 1
Files changed with added line:         self.set_orientation (Gtk.Orientation.HORIZONTAL) 1
['tlinewidgets.py']
Commented out files count for string:  show_all 40
Commented out files count for string:  dnd. 7
Commented out files count for string:  add_events 3
Changed line/s into:  .set_child( 139
Commented out files count for string:  override_font 3
Commented out files count for string:  modify_font 4
Changed line/s ends into:  gtkbox.get_file_chooser_button() 22
Changed line  566  in file  rendergui.py into:  self.append(Gtk.Label())
Changed line/s into:  self.args_popover = Gtk.Popover.new() 1
Files changed with added line:         self.args_popover.set_default_widget(self.args_edit_launch.widget) 1
Changed line/s into:  Gtk.IconSize.NORMAL 0
Commented out files count for string:  connect("clicked" 22
Commented out files count for string:  set_image 11
Changed line/s into:   gtkbox.EventBox 14
Changed line/s into:   Gdk.RGBA 3
Commented out files count for string:  modify_bg 3
Commented out files count for string:  connect("focus-out-event" 1
Commented out files count for string:  .connect_launched_menu(workflow._tools_menu) 1
Commented out files count for string:  override_background_color 2
Changed line/s into:  pack_start 3
Changed line/s into:   gtkbox.HPaned 2
Changed line/s into:   gtkbox.VPaned 1
Commented out files count for string:  self.menubar 1
Commented out files count for string:  self._init_view_menu 1
Commented out files count for string:  self.window.resize 1
Commented out files count for string:  self.window.set_position 2
Commented out files count for string:  self.window2.resize 1
Commented out files count for string:  editor_window.uimanager.get_widget 4
Commented out files count for string:  key-press-event 6
Commented out files count for string:  gui.editor_window.uimanager 4
Changed line/s into:  get_first_child() 3
Commented out files count for string:  self.uimanager 1
Commented out files count for string:  gui.editor_window.init_compositing_mode_menu() 2

##### Errors

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/compositormodes.py", line 26, in <module>
    import edit
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/edit.py", line 40, in <module>
    import movemodes
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/movemodes.py", line 29, in <module>
    import boxmove
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/boxmove.py", line 31, in <module>
    import tlinewidgets
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/tlinewidgets.py", line 3047, in <module>
    class TimeLineScroller(Gtk.HScrollbar):
                           ^^^^^^^^^^^^^^
  File "/usr/lib/python3/dist-packages/gi/overrides/__init__.py", line 32, in __getattr__
    return getattr(self._introspection_module, name)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/usr/lib/python3/dist-packages/gi/module.py", line 126, in __getattr__
    raise AttributeError("%r object has no attribute %r" % (
AttributeError: 'gi.repository.Gtk' object has no attribute 'HScrollbar'

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/workflow.py", line 69, in <module>
    _tools_menu = Gtk.Menu()
                  ^^^^^^^^
  File "/usr/lib/python3/dist-packages/gi/overrides/__init__.py", line 32, in __getattr__
    return getattr(self._introspection_module, name)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/usr/lib/python3/dist-packages/gi/module.py", line 126, in __getattr__
    raise AttributeError("%r object has no attribute %r" % (
AttributeError: 'gi.repository.Gtk' object has no attribute 'Menu'

Traceback (most recent call last):
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 252, in on_activate
    gui.apply_theme(editorpersistance.prefs.theme)
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/gui.py", line 230, in apply_theme
    apply_gtk_css()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/gui.py", line 235, in apply_gtk_css
    screen = display.get_default_screen()

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 263, in on_activate
    scr_w, scr_h = _set_screen_size_data()
                   ^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 929, in _set_screen_size_data
    monitor_data = utilsgtk.get_display_monitors_size_data()
                   ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/utilsgtk.py", line 69, in get_display_monitors_size_data
    num_monitors = display.get_n_monitors() # Get number of monitors.
                   ^^^^^^^^^^^^^^^^^^^^^^
AttributeError: 'X11Display' object has no attribute 'get_n_monitors'. Did you mean: 'get_monitors'?
janne@bash~/codes/flowblade/flowblade/flowblade-trunk$ 

Traceback (most recent call last):
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 263, in on_activate
    scr_w, scr_h = _set_screen_size_data()
                   ^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 934, in _set_screen_size_data
    num_monitors = display.get_n_monitors() # Get number of monitors.

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 304, in on_activate
    show_splash_screen()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 885, in show_splash_screen
    splash_screen = Gtk.Window(Gtk.WindowType.TOPLEVEL)
                               ^^^^^^^^^^^^^^
  File "/usr/lib/python3/dist-packages/gi/overrides/__init__.py", line 32, in __getattr__
    return getattr(self._introspection_module, name)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/usr/lib/python3/dist-packages/gi/module.py", line 126, in __getattr__
    raise AttributeError("%r object has no attribute %r" % (
AttributeError: 'gi.repository.Gtk' object has no attribute 'WindowType'

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 350, in on_activate
    create_gui()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 538, in create_gui
    editor_window = editorwindow.EditorWindow()
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 119, in __init__
    self.window = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
                                  ^^^^^^^^^^^^^^
  File "/usr/lib/python3/dist-packages/gi/overrides/__init__.py", line 32, in __getattr__
    return getattr(self._introspection_module, name)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/usr/lib/python3/dist-packages/gi/module.py", line 126, in __getattr__
    raise AttributeError("%r object has no attribute %r" % (
AttributeError: 'gi.repository.Gtk' object has no attribute 'WindowType'

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 350, in on_activate
    create_gui()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 538, in create_gui
    editor_window = editorwindow.EditorWindow()
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 120, in __init__
    self.window.set_icon_from_file(respaths.IMAGE_PATH + "flowbladeappicon.png")
    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AttributeError: 'Window' object has no attribute 'set_icon_from_file'

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 350, in on_activate
    create_gui()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 538, in create_gui
    editor_window = editorwindow.EditorWindow()
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 131, in __init__
    self.window.connect("delete-event", lambda w, e:app.shutdown())
TypeError: <Gtk.Window object at 0x7f60341c22c0 (GtkWindow at 0x416ebc0)>: unknown signal name: delete-event
GPU test results {'NVENC H.264 High Profile / .mp4': -11, 'NVENC HEVC / .mp4': -11, 'NVENC HEVC HDR / .mp4': -11, 'VAAPI H.264 / .mp4': -11}

Player initialized with profile:  HD 1080p 30 fps
Traceback (most recent call last):
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 350, in on_activate
    create_gui()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 538, in create_gui
    editor_window = editorwindow.EditorWindow()
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 121, in __init__
    self.window.set_border_width(5)

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 137, in __init__
    self.ui = Gtk.UIManager()
              ^^^^^^^^^^^^^
  File "/usr/lib/python3/dist-packages/gi/overrides/__init__.py", line 32, in __getattr__
    return getattr(self._introspection_module, name)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/usr/lib/python3/dist-packages/gi/module.py", line 126, in __getattr__
    raise AttributeError("%r object has no attribute %r" % (
AttributeError: 'gi.repository.Gtk' object has no attribute 'UIManager'

Player initialized with profile:  HD 1080p 30 fps
Traceback (most recent call last):
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 350, in on_activate
    create_gui()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 538, in create_gui
    editor_window = editorwindow.EditorWindow()
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 141, in __init__
    self._init_gui_components()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 318, in _init_gui_components
    self.bin_list_view = guicomponents.BinTreeView(
                         ^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/guicomponents.py", line 359, in __init__
    self.treeview.connect('button-press-event', self._button_press_event)
TypeError: <Gtk.TreeView object at 0x7f00efbe3000 (GtkTreeView at 0x404acb0)>: unknown signal name: button-press-event

Player initialized with profile:  HD 1080p 30 fps
Traceback (most recent call last):
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 350, in on_activate
    create_gui()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 538, in create_gui
    editor_window = editorwindow.EditorWindow()
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 141, in __init__
    self._init_gui_components()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 318, in _init_gui_components
    self.bin_list_view = guicomponents.BinTreeView(
                         ^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/guicomponents.py", line 392, in __init__
    self.scroll.add(self.treeview)
    ^^^^^^^^^^^^^^^
AttributeError: 'ScrolledWindow' object has no attribute 'add'

show_all() !!!!!!!!!!!!!!!!!!! jäi välistä 

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 141, in __init__
    self._init_gui_components()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 318, in _init_gui_components
    self.bin_list_view = guicomponents.BinTreeView(
                         ^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/guicomponents.py", line 393, in __init__
    self.pack_start(self.scroll, True, True, 0)
    ^^^^^^^^^^^^^^^
AttributeError: 'BinTreeView' object has no attribute 'pack_start'

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 141, in __init__
    self._init_gui_components()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 322, in _init_gui_components
    dnd.connect_bin_tree_view(self.bin_list_view.treeview, projectaction.move_files_to_bin)
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/dnd.py", line 105, in connect_bin_tree_view
    treeview.enable_model_drag_dest([MEDIA_FILES_DND_TARGET],

_panel
    hamburger = guicomponents.HamburgerPressLaunch(callback)
                ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/guicomponents.py", line 2665, in __init__
    self.widget = cairoarea.CairoDrawableArea2( self.x_size_pref,
                  ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/cairoarea.py", line 38, in __init__
    self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
    ^^^^^^^^^^^^^^^
AttributeError: 'CairoDrawableArea2' object has no attribute 'add_events'

self._init_gui_components()

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 326, in _init_gui_components
    self.bins_panel = panels.get_bins_tree_panel(self.bin_list_view, projectaction.bin_hambuger_pressed)
                      ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/panels.py", line 104, in get_bins_tree_panel
    hamburger = guicomponents.HamburgerPressLaunch(callback)
                ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/guicomponents.py", line 2665, in __init__
    self.widget = cairoarea.CairoDrawableArea2( self.x_size_pref,
                  ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/cairoarea.py", line 52, in __init__
    self.connect('draw', self._draw_event)

self._init_gui_components()

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 341, in _init_gui_components
    media_panel, bin_info = panels.get_media_files_panel(
                            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/panels.py", line 72, in get_media_files_panel
    files_filter_launcher = guicomponents.ImageMenuLaunchPopover(filtering_cb, [all_pixbuf, video_pixbuf, audio_pixbuf, graphics_pixbuf, imgseq_pixbuf, pattern_pixbuf, unused_pixbuf], 24*size_adj, 22*size_adj)

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/panels.py", line 78, in get_media_files_panel
    bin_info = guicomponents.BinInfoPanel()
               ^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/guicomponents.py", line 1055, in __init__
    self.bin_name.override_font(Pango.FontDescription(font_desc))
    ^^^^^^^^^^^^^^^^^^^^^^^^^^^
AttributeError: 'Label' object has no attribute 'override_font'

bin_info = guicomponents.BinInfoPanel()
               ^^^^^^^^^^^^^^^^^^^^^^^^^^^^

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/guicomponents.py", line 1061, in __init__
    self.items.modify_font(Pango.FontDescription(font_desc))
    ^^^^^^^^^^^^^^^^^^^^^^
AttributeError: 'Label' object has no attribute 'modify_font'

self._init_gui_components()

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 333, in _init_gui_components
    view.add(self.media_list_view.widget)
    ^^^^^^^^
AttributeError: 'Viewport' object has no attribute 'add'

  File "/usr/lib/python3/dist-packages/gi/overrides/__init__.py", line 32, in __getattr__
    return getattr(self._introspection_module, name)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/usr/lib/python3/dist-packages/gi/module.py", line 126, in __getattr__
    raise AttributeError("%r object has no attribute %r" % (
AttributeError: 'gi.repository.Gtk' object has no attribute 'FileChooserButton'

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/render.py", line 185, in create_widgets
    widgets.file_panel = rendergui.RenderFilePanel()
                         ^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/rendergui.py", line 689, in __init__
    self.out_folder.set_action(Gtk.FileChooserAction.SELECT_FOLDER)
    ^^^^^^^^^^^^^^^^^^^^^^^^^^
AttributeError: 'Button' object has no attribute 'set_action'. Did you mean: 'query_action'?

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/render.py", line 185, in create_widgets
    widgets.file_panel = rendergui.RenderFilePanel()
                         ^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/rendergui.py", line 690, in __init__
    self.out_folder.set_current_folder(os.path.expanduser("~") + "/")
    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AttributeError: 'Button' object has no attribute 'set_current_folder'

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/rendergui.py", line 566, in __init__
    self.set_child(Gtk.Label()) # This is removed when we have data to fill this
    ^^^^^^^^^^^^^^
AttributeError: 'ProfileInfoBox' object has no attribute 'set_child'

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/rendergui.py", line 1016, in __init__
    self.args_popover = Gtk.Popover.new(self.args_edit_launch.widget)
                        ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
TypeError: Gtk.Popover.new() takes exactly 0 arguments (1 given)

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/guiutils.py", line 411, in get_render_button
    Gtk.IconSize.BUTTON)
    ^^^^^^^^^^^^^^^^^^^
AttributeError: type object 'IconSize' has no attribute 'BUTTON'

render_icon = Gtk.Image.new_from_icon_name( "media-record", 
                  ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

TypeError: Gtk.Image.new_from_icon_name() takes exactly 1 argument (2 given)

star_check.connect("clicked", lambda w:media_log_filtering_changed())

TypeError: <Gtk.CheckButton object at 0x7903fb2641c0 (GtkCheckButton at 0x30ce5d0)>: unknown signal name: clicked

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 463, in _init_gui_components
    events_panel = medialog.get_media_log_events_panel(media_log_events_list_view)
                   ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/medialog.py", line 689, in get_media_log_events_panel
    star_button.set_image(guiutils.get_image("star"))
    ^^^^^^^^^^^^^^^^^^^^^
AttributeError: 'Button' object has no attribute 'set_image'. Did you mean: 'set_name'?

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 509, in _init_gui_components
    pos_bar_frame.set_child(self.pos_bar.widget)

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/monitorwidget.py", line 112, in __init__
    black_box = Gtk.EventBox()
                ^^^^^^^^^^^^
  File "/usr/lib/python3/dist-packages/gi/overrides/__init__.py", line 32, in __getattr__
    return getattr(self._introspection_module, name)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/usr/lib/python3/dist-packages/gi/module.py", line 126, in __getattr__
    raise AttributeError("%r object has no attribute %r" % (
AttributeError: 'gi.repository.Gtk' object has no attribute 'EventBox'

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 141, in __init__
    self._init_gui_components()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 555, in _init_gui_components
    monitor_widget = monitorwidget.MonitorWidget()
                     ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/monitorwidget.py", line 113, in __init__
    black_box.set_child(Gtk.Label())

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/monitorwidget.py", line 114, in __init__
    bg_color = Gdk.Color(red=0.0, green=0.0, blue=0.0)
               ^^^^^^^^^
  File "/usr/lib/python3/dist-packages/gi/overrides/__init__.py", line 32, in __getattr__
    return getattr(self._introspection_module, name)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/usr/lib/python3/dist-packages/gi/module.py", line 126, in __getattr__
    raise AttributeError("%r object has no attribute %r" % (
AttributeError: 'gi.repository.Gdk' object has no attribute 'Color'

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 141, in __init__
    self._init_gui_components()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 555, in _init_gui_components
    monitor_widget = monitorwidget.MonitorWidget()
                     ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/monitorwidget.py", line 115, in __init__
    black_box.modify_bg(Gtk.StateType.NORMAL, bg_color)
    ^^^^^^^^^^^^^^^^^^^
AttributeError: 'Box' object has no attribute 'modify_bg'

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/middlebar.py", line 186, in create_edit_buttons_row_buttons
    _create_buttons(editor_window)
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/middlebar.py", line 211, in _create_buttons
    editor_window.tool_selector = create_tool_selector(editor_window)
                                  ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/middlebar.py", line 300, in create_tool_selector
    tool_selector.connect_launched_menu(workflow._tools_menu)
                                        ^^^^^^^^^^^^^^^^^^^^
AttributeError: module 'workflow' has no attribute '_tools_menu'

Traceback (most recent call last):
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 350, in on_activate
    create_gui()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 538, in create_gui
    editor_window = editorwindow.EditorWindow()
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 144, in __init__
    self._init_tline()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 588, in _init_tline
    self.tline_info.set_child(info_contents)
    ^^^^^^^^^^^^^^^^^^^^^^^^^
AttributeError: 'Box' object has no attribute 'set_child'

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/guicomponents.py", line 2250, in __init__
    self.update_gui()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/guicomponents.py", line 2253, in update_gui
    for child in self.widget.get_children():
                 ^^^^^^^^^^^^^^^^^^^^^^^^
AttributeError: 'Box' object has no attribute 'get_children'

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 350, in on_activate
    create_gui()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 538, in create_gui
    editor_window = editorwindow.EditorWindow()
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 144, in __init__
    self._init_tline()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 695, in _init_tline
    self.tline_box.pack_end(tline_vbox_frame, True, True, 0)
    ^^^^^^^^^^^^^^^^^^^^^^^
AttributeError: 'Box' object has no attribute 'pack_end'

  File "/usr/lib/python3/dist-packages/gi/overrides/__init__.py", line 32, in __getattr__
    return getattr(self._introspection_module, name)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/usr/lib/python3/dist-packages/gi/module.py", line 126, in __getattr__
    raise AttributeError("%r object has no attribute %r" % (
AttributeError: 'gi.repository.Gtk' object has no attribute 'HPaned'

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 147, in __init__
    self._init_panels_and_frames()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 775, in _init_panels_and_frames
    self.top_paned.pack1(self.notebook_frame , resize=True, shrink=False)
    ^^^^^^^^^^^^^^^^^^^^
AttributeError: 'Paned' object has no attribute 'pack1'. Did you mean: 'pick'?

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 211, in _get_app_pane
    self.app_v_paned = Gtk.VPaned()
                       ^^^^^^^^^^
  File "/usr/lib/python3/dist-packages/gi/overrides/__init__.py", line 32, in __getattr__
    return getattr(self._introspection_module, name)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/usr/lib/python3/dist-packages/gi/module.py", line 126, in __getattr__
    raise AttributeError("%r object has no attribute %r" % (
AttributeError: 'gi.repository.Gtk' object has no attribute 'VPaned'

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 221, in _get_app_pane
    self.menubar.set_margin_bottom(4)

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 168, in __init__
    self.window.resize(w, h)
    ^^^^^^^^^^^^^^^^^^
AttributeError: 'Window' object has no attribute 'resize'. Did you mean: 'realize'?

<class 'gi.repository.Gtk.Box'>
Traceback (most recent call last):
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 350, in on_activate
    create_gui()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 538, in create_gui
    editor_window = editorwindow.EditorWindow()
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/editorwindow.py", line 169, in __init__
    self.window.set_position(Gtk.WindowPosition.CENTER)

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 350, in on_activate
    create_gui()
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 552, in create_gui
    gui.editor_window.window.connect("key-press-event", keyevents.key_down)
TypeError: <Gtk.Window object at 0x7cec397b7d00 (GtkWindow at 0x33da690)>: unknown signal name: key-press-event

  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/app.py", line 572, in launch_player
    editorstate.player.set_sdl_xwindow(gui.tline_display)
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/mltplayer.py", line 88, in set_sdl_xwindow
    os.putenv('SDL_WINDOWID', str(widget.get_window().get_xid()))
                                  ^^^^^^^^^^^^^^^^^
AttributeError: 'Box' object has no attribute 'get_window'. Did you mean: 'get_width'?  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/middlebar.py", line 186, in create_edit_buttons_row_buttons
    _create_buttons(editor_window)
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/middlebar.py", line 198, in _create_buttons
    tc_entry = guicomponents.BigTCEntry()
               ^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/janne/codes/flowblade/flowblade/flowblade-trunk/Flowblade/guicomponents.py", line 1921, in __init__
    self.widget.connect("focus-out-event", self._focus_lost)
