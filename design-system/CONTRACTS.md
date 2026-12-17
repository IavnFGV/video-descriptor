# Сохранение поведения и контрактов

## Уведомления об обработке в Windows (#21)

В «Дополнительно» (`setup-extra`) флажок `notify-completion` использует `vd-check`.
Значение приходит из `/health.notify_completion`; при сохранении флажок временно
недоступен, ошибка восстанавливает последнее подтверждённое значение и показывается
в `notify-completion-status`. Щелчок по Windows-уведомлению вызывает
`desktopOpenRecording(job)` и тот же `mayLeave`, что и переходы общего меню.
Снимок, выбор состояния и HTTP-контракт описаны в [архитектуре Windows](../docs/architecture-windows.md#ход-обработки-на-панели-задач-и-уведомления-windows).

11.12.2026, собственная основа оформления: Bootstrap 5.3.9, Sass и npm удалены
из сборки. `tokens.css` — рукописный единственный источник значений, `foundation.css`
воспроизводит прежние роли `.vd-*` (кнопки, поля, вкладки, статусы, `.card`) и
добавляет `.vd-menu`, сегментированный `.vd-mode-switch` и шеврон у `details>summary`
(кроме меню). Классы, IDs, handlers и API не менялись. Удалены неиспользуемые правила
`.video-expanded` и `.setup-steps`.

Записи: строка `#jobs .job` получает миниатюру из нового `GET /api/thumbnail?job=<id>`
(JPEG 192 px, кадр на 5-й или 0-й секунде; кэш `jobs/<id>/thumbnail.jpg` и
`thumbnail.json` с размером/mtime источника; 404 для аудио и нечитаемых файлов,
без повторного FFmpeg для того же источника). Длительность — отдельная колонка;
`#records-search` фильтрует строки по названию на клиенте; «Обновить» — icon-only
`#refresh` с прежним id. Список занимает ширину окна, как остальные страницы.

Поиск по записям (Windows и `/output/`): `#records-search` фильтрует названия.
Под списком `#transcript-search-results` показывает «Найдено в тексте» с названием,
временем и `<mark>` из текстового фрагмента; пустой ввод скрывает блок.
`library-search.js` ждёт 250 мс, отменяет предыдущий запрос и игнорирует запоздалый
ответ. Кнопка в Windows и ссылка в веб-каталоге используют прежнюю защищённую
навигацию на `/create?folder=…&stage=speech&t=…&reply=…` (см. [контракт HTTP](../docs/architecture-windows.md#поиск-по-записям)).
После запуска backend расшифровки прогреваются в фоне и сохраняются в
`output/.search-index.json`; индекс переживает перезапуск и не попадает в папки
записей. Пока прогрев идёт, ответ `/api/search` содержит `pending: true` и готовую
часть результатов; блок честно показывает «Ищем в остальных записях…» и повторяет
запрос, не скрывая уже найденное. `pending: false` означает, что обход завершён.

Расшифровка: `#delete-version` и `#delete-notes` перенесены в меню «⋯» (`details.vd-menu`)
с прежними ids, handlers и подтверждением; `paintMaterialTabs` переносит меню целиком.
`.transcript-export-tools` стал списком меню «Экспорт»; ссылки `download-*` и
`#desktop-copy-transcript` сохранили ids и href. `#speech-count` перенесён в тулбар.
`#run-title` показывает только название (имя файла — в `title` и «Сведениях»).
Реплика получает `data-tone` 1–8 из `window.speakerTones(snapshot)`. Если текущая
папка — внутренний снимок, select версии показывает её как выбранный пункт.
Браузерные проверки `file_details_checks`, `workspace_material_checks` и
`verify-recording-ui --spacing-only` открывают меню перед удалением.

Редактор конспекта/статьи: `.notes-toolbar` и `.notes-actions` обёрнуты в `.notes-bar`;
`#download-notes`, `#download-html`, `#download-draft` — пункты `details.notes-export`
с прежними ids и handlers; `#save-notes` последний. `#editor-status[data-routine]`
(«Открыт ваш …», «Открываем …») скрыт во встроенном режиме; остальные статусы видны.
`report-embed.js` пишет высоту тела в `--frame-fit` у `#report-editor` и высоту окна в
`--host-h`; внутренние ограничения не используют vh рамки. `resize:vertical` сохранён.
Текущий раздел (`.current-note`) отмечен полосой акцента слева, без рамки вокруг.
`#download-docx` («Word (.docx)») и `#download-pdf` («PDF») добавляются в то же
меню при загрузке редактора, в том числе у старых встроенных отчётов. Word
доступен через HTTP(S). Оба пункта экспортируют текущий текст и возвращают фокус
к кнопке меню; не меняют ревизию, Undo или состояние несохранённых правок.
Печатная копия показывает только материал, включая таймкоды как текст. См.
[HTTP и WebView2](../docs/architecture-windows.md#экспорт-конспекта-и-статьи-в-word-и-pdf).
«Оригинальный ответ модели» (`#recording-original-response`) — первый пункт меню «⋯»
версии материала, над «Удалить версию…»; `#recording-notes-actions` скрыт.

Вкладки записи по высоте: расшифровка ограничивает `#speech-feed` через
`--desktop-feed-height`; `#report-editor-card`, `#source-details` и
`#recording-processing-tab` получают от `desktop-shell.js` `--desktop-panel-fill`
(высота окна минус верх панели) как `min-height`, поэтому доходят до низа окна, а более
длинное содержимое растёт вместе со страницей. Пустая «Обработка» — карточка с
центрированным `.processing-empty`. Над видео нет подписи «Видео» (остаётся для
экранного диктора); «Сведения»: поле названия заполнено текущим названием (имя файла без
расширения, если своего названия нет), кнопка сохранения стоит рядом с полем.

Настройки AI: после `#ai-summary` (остаётся live status, визуально скрыт) `app.js`
строит `#ai-components` — строки «Распознавание речи», «Видео и аудио (FFmpeg)»,
«Локальный AI», «Разделение по участникам» с `data-tone` ok/warn/off/busy и действием.
«Подготовить» вызывает существующий `#prepare-speech`; остальные открывают вкладку
раздела (`<id>-tab`) или «Диагностику». Новых API и состояний нет.
«Дополнительно → Состояние компонентов» (`#component-summary`, `componentSummary()`):
состояние `installed` значит, что сохранённая проверка относится к прошлому запуску
(`component_manager` сбрасывает `ready` → `installed` при старте). Оно показывается
нейтрально: для распознавания — «Готово», если `/api/doctor` сообщает готовность, иначе
«Запускается в фоне»; для остальных — «Проверится автоматически при первой обработке» и
кнопка «Проверить сейчас» (`check` компонента). Ollama — «Сервер подключён / Не
подключён» с переходом в «Локальный AI». Предупреждение — только для ошибки, отсутствия
и обновления. В «Распознавание речи» повтор «Готово · Готово к работе» не выводится;
кнопка проверки Whisper — «Проверить модель». Строка состояния Ollama под формой видна
только во время проверки или при ошибке. Панель «Готовность AI» в диагностике ставит
состояние под названием; время «Обновлено в …» — в формате `ru-RU`.

Шапка: слева знак `.desktop-brand` — кнопка «Записи» (`data-desktop-command=records`,
общий переход с проверкой несохранённых правок); без маршрута библиотеки (сохранённый
файл-отчёт) она `disabled` и не фокусируется. Справа `.desktop-app-caption`
показывает только «vX.Y.Z»; полная строка с билдом — в `title` и в «Справка → О программе».

Заготовки строк и прогресс (14.12.2026, #30). `skeleton.js` (`/studio-assets/skeleton.js`,
в `index.html` и `create.html` после `workspace-view.js`) даёт `window.vdSkeleton.begin(контейнер,
{kind:'record'|'reply', rows, region})` и `end(контейнер)`. Библиотека (`#jobs`, регион
`#jobs-panel`) показывает строки только пока первая загрузка `/api/jobs` не завершилась;
ошибка заменяет их строкой `.jobs-error` (`role=alert`) и повторяется опросом каждые 15 с.
Лента расшифровки (`#speech-feed`) показывает строки с выбора записи до первого снимка,
ошибки или состояния «в очереди»; ошибка первой загрузки пишет «Не удалось загрузить
расшифровку.». Конспект: карточка `#notes-card` скрыта, пока заметок нет, а редактор —
отдельный iframe, поэтому заготовок у него нет. `#stage-progress` получает `value` только
при реальном знаменателе (часть «n/m», `snapshot.duration>0`, `translation.total>0`);
иначе атрибут снимается и полоса неопределённая. Подробности — MASTER, правила 10–11.

Индикатор загрузки распознавания (11.12.2026). Компиляция модели OpenVINO не сообщает
ход, поэтому процента нет. Пока `compute.preparing`, `#system-status` в шапке и
`#bootstrap-message` показывают сменяющуюся фразу и таймер: «Разминаем нейроны… · 0:24».
Фразы — массив `LOADING_PHRASES` в `windows-app/ui/app.js` (дописывать туда), смена
каждые 3,5 с; через 60 с вместо шуток спокойная фраза «Первый запуск на нейропроцессоре
бывает долгим, это нормально» (грузится не NPU — «Первый запуск модели…»; после перехода
на другое устройство — «Переключились на другое устройство, загрузка продолжается»).
Фраза устройства по `compute.preparing_device`: `DEVICE_PHRASES` («Будим нейропроцессор…»,
«Будим видеокарту…», «Будим процессор…»), при `compute.preparing_fallback` —
`FALLBACK_PHRASES` («Зовём на помощь видеокарту…», «Зовём на помощь процессор…»). Она
открывает ротацию при каждой смене устройства и повторяется каждую третью смену; фразы
устройств из `LOADING_PHRASES` в остальных ходах пропускаются. Таймер
считается от `compute.preparing_since`, иначе от первого `preparing=true` на странице;
опрос его не сбрасывает. Один `setInterval` (1 с) обновляет фразу и таймер и
очищается, когда `preparing` стал false; во время загрузки `readiness()` повторяется
через 5 с. Узел индикатора строится один раз: экранный диктор слышит постоянный
`visually-hidden` текст «Загружаем модель распознавания», фраза и таймер — `aria-hidden`.
Перед фразой `.loading-glyph` (`aria-hidden`): CSS-анимация меняет символ
(· ✢ ✳ ✶ ✻ ✽, `--vd-loop-spin` 1,2 с) и цвет по `--vd-speaker-1..8` (`--vd-loop-tone` 4,8 с); случайная отрицательная
`animation-delay` начинает каждый индикатор с разного кадра и цвета; JS-таймеров нет.
Без движения (`prefers-reduced-motion` или выключенные «Анимации», `vdMotion.allowed()`):
фраза и символ постоянные (`--vd-info`), таймер идёт. В шапке
индикатор информационного тона, символ заменяет точку (`.dot.loading` скрыта), фраза
обрезается `…`, таймер виден всегда; до 800 px — символ и таймер. Ошибка: «Не удалось загрузить модель распознавания»
и кнопка `#prepare-speech`; готово — шапка молчит, как прежде.
Видимость `#bootstrap-notice`: `placeBootstrapNotice(scope)` ставит `data-scope`.
`new` — обычная загрузка, баннер только на «Новой записи» (`#start` выключен);
`all` — ошибка, нужна подготовка, операция компонента (`componentStatus`, ход загрузки)
или перенос данных, баннер на всех страницах, кроме «Настроек AI». `showView()`
применяет правило при каждой смене страницы. Ids, обработчики, `data-state` и правило
`#bootstrap-notice:not([data-state=attention]){display:none}` прежние.

Шкала участников: `recording.js` вставляет `#speaker-timeline` (`role=slider`) сразу
после видео. У каждого участника, у которого есть реплики, своя дорожка (SVG) с именем
слева (`.speaker-timeline-names`); реплики без участника — дорожка «Без участника». При
одной дорожке имя скрыто. Цвет — `--vd-speaker-N` из `window.speakerTones`; при более
чем 8 участниках цвета повторяются, дорожки различаются по имени. Соседние реплики одного
участника с зазором меньше пикселя рисуются одной полосой; реплика без валидного конца —
штрих в точке начала, конец не придумывается. Диапазон — длительность медиа (до метаданных — время
последней реплики). Клик, ←/→ (5 с), PageUp/PageDown (30 с), Home/End вызывают общий
`seek()`. Без реплик шкала скрыта.

Подсказка шкалы (14.12.2026): при наведении мыши над `#speaker-timeline` показывается
`.speaker-timeline-tip` (в `body`, `position:fixed`, `pointer-events:none`, `aria-hidden`):
время и, для видео, ближайший кадр из кэшированного спрайта. Кадр берётся с шагом `step`
(от 2 с, не более 240 кадров на запись: 1 час — 15 с, 2 часа — 30 с), поэтому показанный
кадр может отличаться от времени под курсором до `step/2` с. Пока кадров нет, при ошибке,
для аудио и при отсутствии файла видна только отметка времени. Подсказка не выходит за
окно, скрывается при уходе курсора, касании, потере фокуса и прокрутке; при фокусе с
клавиатуры показывается у текущей позиции и обновляется после ←/→. Данные: GET
`/api/preview-frames?folder=` (`state`: `none|pending|ready|failed`, `step`, `count`,
`columns`, `width`, `height`, `version`; первый запрос запускает фоновую генерацию) и
`...&sprite=1` (JPEG, только из кэша). Описание: [architecture-windows.md](../docs/architecture-windows.md).

11.12.2026, проекты ([описание](../docs/projects.md)): `/api/jobs` добавляет `project`
(id проекта) к заданиям, чья запись входит в проект; нативный список рисует одну строку
проекта вместо его частей и дополнительно читает GET `/api/projects` (при ошибке
список записей показывается без проектов). Новые id: `new-project-open` на главной;
`recording-project*`, `source-project*` в `create.html`; страница `/project`
(`project.html`/`project.js`). POST `/api/projects` проверяет `revision` (409 при
расхождении) и меняет только `output/projects.json`. `/api/recording` дополнительно
возвращает `source`, `project`, `projects`, `project_revision`; прежние поля без изменений.

На `/project?id=…&view=lecture` (#39) «Вся лекция» лениво читает
`GET /api/project-lecture`. `#lecture-feed` сохраняет границы частей, показывает
местное время при неизвестном смещении и помечает реплики без конца. Ctrl+F
фокусирует `#lecture-query`. Таймкод передаёт плееру исходное начало реплики.
По окончании файла плеер открывает следующую часть и останавливается, если её
файл недоступен. `#lecture-edit` сохраняет текст через `/api/speech-edit` с
ревизией части. При конфликте диалог удерживает черновик, отмена грязной правки
проходит через `confirmDiscard`. Меню экспорта использует `GET /api/project-export`;
числа пропущенных реплик SRT/VTT показаны в `#lecture-export-note`.

10.12.2026, спокойный стиль интерфейса:
`/api/jobs` дополняет запись полем `duration` (секунды) из `processed_duration`
манифеста `output/<folder>/manifest.json`, только при безопасном имени папки и
положительном числе; файлы не меняются. Внутренняя навигация переведена на кнопки:
`records-open`, `setup-open`, `diagnostics-open`, `new-record-open`, строки `#jobs .job`,
`system-summary` и перекрёстные ссылки получили `<button>` с `data-route` (hash главного
окна) или `data-href` (маршруты оболочки); IDs, `data-desktop-command`,
`data-desktop-navigation`, `aria-current` и dirty guards сохранены. Загрузки, отчёт и
внешние страницы остаются `<a>`. Вкладки настроек — вертикальный tablist
(`aria-orientation=vertical`, стрелки во всех направлениях, Home/End).
`#bootstrap-notice` получает `data-state` checking/ready/attention и виден только
при attention (видимость по страницам — ниже, «Индикатор загрузки распознавания»). Экспорт конспекта использует прежние `download-notes`/`download-html`.
Native host: стартовый экран показывает индикатор хода вместо текста о backend;
smoke-проверка различает экран ошибки флагом, а не текстом метки.

15.11.2026: меню «Вид» содержит только video/speakers, side/stacked и сброс.
Checkboxes расшифровки, конспекта и статьи удалены: все пять вкладок доступны
независимо от старых flags. Без явной цели открывается расшифровка; явные
material/report/stage обрабатываются прежними route owners.
Ключ и schema v1, defaults, dataset и внутренний `setPanel` сохранены;
`technical` по-прежнему раскрывает shared-web форму речи. Чтение не пишет.
Сброс возвращает только side/video=true/speakers=true, сохраняя остальные известные
flags, активную вкладку, route target, URL, версии, черновик, Undo и позицию плеера.
Изменение preferences и storage events также не навигируют и не скрывают материал.

15.11.2026: вспомогательный prompt editor исключён из native/shared-web UI.
Исходные IDs сохранены в `hidden inert` контейнере; ссылка из запроса заменена
неактивным скрытым ID. Исходные handlers/API literals остаются за gate скрытой
панели и не инициализируются: нет GET/POST `/api/prompts` или восстановления/записи
legacy prompt drafts со страницы записи. `technical`/старый hash не раскрывают
редактор. Backend `/api/prompts`, prompt overrides, session drafts и старые задания
не удаляются; builder prompt/article_prompt, запросы/ответы и dirty guards сохранены.

15.11.2026: завершённая расшифровка больше не показывает советы проверить речь
и построить конспект; `stage-label` использует нейтральное «Распознавание завершено».
`run-message` очищается без активного задания/ошибки, без подстановки ожидания
следующего результата. Сообщения очереди, активной работы, ошибок и dirty guards,
отдельные предупреждения о пропусках и частичном охвате сохранены. API не менялись.

15.11.2026: `workspace.css` резервирует корневой scrollbar gutter только у открытой
записи. Исчезновение прокрутки на короткой вкладке больше не расширяет страницу
и не пересчитывает ширину видео/материалов. Изменение только CSS: tab controller,
DOM/editor/player, API, URL и guards не меняются.

15.11.2026: из вкладки «Обработка» убраны «Ход обработки» и `processing-overview`,
дублировавшие общий статус. Подробности/журнал сохранены; при отсутствии журнала
переход фокусирует пустое состояние или панель, не скрытый/удалённый узел.
`recording-job-status` по-прежнему управляет доступностью перехода к журналу.
Общие прогресс, ошибки, остановка и восстановление не меняются.

15.11.2026, команды списков: все три select содержат `__new__` своего типа.
Готовая версия показывается по change; отдельные Open/Create controls скрыты,
их IDs и handlers сохранены. Native `__new__` речи вызывает прежний скрытый
`rerun-speech` с dirty/busy guards, shared web раскрывает прежнюю форму.
Конспект/статья открывают настройки соответствующего kind без запуска генерации;
список восстанавливает текущую версию. Выбор готового материала скрывает настройки
нового, не очищая поля. API, payload, revisions и независимость выбора речи сохранены.

15.11.2026: расшифровка, конспект и статья используют общий `.recording-version`
с полужирной подписью и полем 40 px. Кнопка «Удалить» справа сразу открывает
подтверждение с выбранной версией и фокусом на отмене; меню действий отсутствуют.
Один `delete-notes` переносится в строку активного материала без клонирования;
`record-menu` сохраняется как обычный контейнер `delete-version`, не disclosure.
Удаление расшифровки предупреждает обо всех материалах/правках её папки;
статья/конспект — только о выбранном материале. DOM IDs, API, выбранные папки,
busy/dirty guards и общий редактор сохранены. Остановка остаётся вне вкладок.

14.11.2026: Windows скрывает форму «Настройки речи», сохраняя её legacy IDs и
единственный `whisper-local` для общих upload handlers. Кнопка повторного запуска
и её status перенесены к выбору версии. Native-список версий больше не содержит
команду раскрытия формы; запуск не включает `technical` и не меняет preferences.
Прежний обработчик `/api/speech-run`, dirty/busy guards и сохранение старых версий
остаются. Shared web сохраняет форму и список обработчиков. Последующие шаги — в
[плане очистки технических блоков](WORKSPACE-DETAILS-CLEANUP.md).

14.11.2026: четвёртая workspace-вкладка «Сведения» содержит прежний `source-details`
и форму названия, без клонирования и без зависимости от `technical`. Меню версии
перенесено к выбору версии, прежние delete handlers/подтверждение сохранены. Частичный
охват дополнительно показан возле расшифровки. Вкладка не выбирает другой материал,
не меняет URL/preferences, не выгружает iframe и не теряет черновики/Undo.
На этом шаге клавиатура общего tab controller включала четвёртую вкладку;
последующее размещение журнала описано ниже.

14.11.2026: пятая workspace-вкладка «Обработка» содержит прежние diagnostics,
request/response/thinking/log nodes и краткую сводку, без `technical` зависимости.
`diagnostics` теперь контейнер без внешнего disclosure; дублирующий
`recording-processing` — скрытый legacy-контейнер без summary. Старые translation
данные и журнал не переименовываются. Ошибки/остановка/прогресс/retry остаются в
workspace; кнопка ошибки открывает и фокусирует журнал, а без snapshot — сводку
с объяснением отсутствия подробностей. Пустые подробные разделы скрыты.
Прежний polling, lazy `/api/request`, guards, сохранённые ответы и аудит не меняются.
Переходы вкладок не пишут URL/preferences и не запускают задания. Промпты остаются
на прежнем месте, ссылка из запроса открывает форму в текущем kind материала.

Шаги 1–4 [объединения оболочки](SHELL-UNIFICATION.md): `desktop-shell.js` владеет
одним чтением `/health` для полных страниц, общей картой переходов и controls
обновлений/завершения. Windows-команды создаются после подтверждения host, с прежними
IDs/API/instance guards; `/updates.js` владеет единственным polling timer обновлений.
Сетевая ошибка обозначается как недоступность с повтором, а не shared web;
file export не делает этот запрос, embedded пропускает оболочку. Справка и `/speech`
подключают ту же шапку. Глобальные ссылки не наследуют query записи; dirty guards
применяются до закрытия меню, отказ возвращает focus на пункт. Старые сохранённые
отчёты не переписываются и сохраняют прежние assets. Edge/CDP визуальный проход
выполнен; технические результаты — в [evidence](BOOTSTRAP-REVIEW.md).

При выдаче embedded report `with_editor_control_roles` дополняет только известные
старые editor controls и переключатель режима классами адаптера. Это чистое
преобразование HTTP-разметки: ids, handlers, исходный файл и пользовательский текст
не меняются. Сохранённый HTML проверенного старого отчёта остался идентичен по SHA-256.
Статус записи использует `.vd-status`/`data-tone`, без конфликта с Bootstrap `.badge`;
skip link остаётся перед шапкой в DOM и виден только при focus.

Bootstrap steps 1–4: единый CSS-адаптер на Bootstrap 5.3.9 подключён последним слоем
app/create/editor bundles, без флага и Bootstrap JS. Тема экспортирует прежние
vd-токены; Sass и npm — только build-time. Классы записи, редактора и диалога
реплики, формы, библиотека, standalone отчёты и `/speech` перенесены без изменения
handlers/API. Статусы `data-tone` используют адаптер; браузерный визуальный проход
выполнен, технические результаты записаны в отчёте Bootstrap.
Карта классов, сборка и статус — в
[плане переноса](BOOTSTRAP-MIGRATION.md). Native dialog, один iframe и плеер,
dirty/revision guards остаются у существующего JS. Проверки отложены.

Визуальный черновик Task 10: вкладка «Все включённые панели» удалена; внутренние
запросы `all` открывают расшифровку. Ряд остаётся в одиночной компоновке и использует
Bootstrap nav-tabs. Меню «Вид» не меняется. Прежний multi-panel contract
ниже временно не выполняется; проверки и согласование логики отложены.

14.11.2026: UI перевода выведен из текущего интерфейса. Общие подключения остаются
для речи, конспекта и статьи; новые native notes payloads явно передают
`translate_after:false`, включая восстановленные старые черновики форм.
Workspace v1 сохраняет поле translation без миграции, но control отсутствует и
flag не раскрывает перевод. Legacy DOM IDs остаются скрытыми для совместимости
handlers; новые отчёты показывают только оригинал. Переводы в файлах, API, CLI,
checkpoints, revisions и обработка старых заданий сохранены. Журнал старых операций
не переименовывается. Актуальная граница — [translation-providers](../docs/translation-providers.md).

Инструкции `/help/ollama` и `/help/lmstudio` содержат обычные ссылки `/#settings`
и `/#records` в начале и конце страницы, с общими vd-* компонентами. Возврат не
зависит от history/referrer и не требует JavaScript. Markdown, маршруты и настройки
провайдеров сохранены; это навигация чтения, без мутаций API и запуска моделей.

Текущие правила навигации: [MASTER](MASTER.md) и [workspace override](pages/workspace.md).
Датированные записи сохраняют историю реализации; прежние sidebar, обязательный
setup wizard и CachedComponents не являются текущими инструкциями.

13.11.2026: меню «Вид» скрыто вне открытой записи и не участвует в Tab-порядке;
скрытие не меняет сохранённые preferences и не затрагивает состояние редактора.
Верхняя строка имеет постоянную высоту при открытии любого меню; панели
раскрываются поверх содержимого, не сдвигая команды.

12.11.2026, top-only navigation: existing native navigation links
move to File/Tools with their handlers and IDs. Legacy rail/toggle and incomplete
recording-only connections entry are hidden, not deleted. Tools always opens the
shared settings form containing Ollama/LM Studio and Gemini. workspace-view.js is
loaded on every full surface with the same storage schema/controller; embedded
reports skip it. No API, model discovery, generation or editor contract changes.

12.11.2026, cohesive desktop redesign: shared
`desktop-shell.js` builds command chrome, reparenting existing navigation links,
View disclosure, stop/update/connection actions. The legacy rail/toggle is hidden,
not restored as visible navigation. No cloned editors, media or controls.
Original IDs and app.js handler assignments remain. Native File/new-record routes
and shared navigation retain quick-edit/report dirty guards. Settings have a local
section index, not new routes; optional preparation controls collapse only on initial
verified readiness, never over focused input. Preparation status and stop remain
outside that disclosure. Existing View storage/key/version are unchanged; the menu
now belongs to the top command bar, superseding its previous sidebar placement.
Copy is user-triggered clipboard only from rendered original utterances (no gap text,
no model prompt, no API); editing blocks it. Media and transcript scroller sizing
are presentation-only. Python changes are static allowlist and HTML tags only.
Embedded reports skip shell initialization and retain their single iframe/Undo.

12.11.2026: customizable workspace. `workspace-view.js` applies
versioned localStorage preferences before rendering; shared native/View disclosure
uses real checkboxes and radios. The entry is a native disclosure in the common
top command bar, visible only for an open recording. Its panel opens over the
content without shifting the bar and stays inside the viewport. The initial
left-rail placement was superseded. Radio inputs keep their native
size. CSS visibility never changes API/job/editor state.
Original DOM ids and handlers retained; recording selection/actions/status/errors
are outside hidden regions. One video and one report iframe are retained, including
dirty state/Undo. Notes/article use the existing guarded material tabs; hiding a
selected material never auto-switches or reloads the editor. Static asset allowlist
adds only workspace-view.js; no new API or backend preference store. Legacy player
position UI now uses the same workspace layout preference, not a second owner.
The library/settings shell has no recording panels and therefore carries no View
entry.

12.11.2026: notification-only Windows release checks. Additive
`updates-*` controls/dialog on the native main page, `/updates.js` asset and
`GET /api/updates`, instance-protected `POST /api/updates/check`. Existing DOM ids,
handlers, API literals, jobs, dirty/revision guards and host restrictions remain.
The existing main-page refresh reads only local state, never GitHub. Badge is hidden
unless a comparable newer build exists; manual outcomes stay inside a user-opened
native dialog. Notes/title use textContent. External action is the fixed command
`update-release` through `/api/setup/external`, never an API-provided URL.
Only scoped release-text wrapping in native layout; no new tokens, dependencies,
install/restart controls or settings system.

08.12.2026: the update dialog adds primary `updates-download` («Скачать установщик»,
fixed command `update-installer`); `updates-open` becomes secondary «Открыть страницу
релиза». The browser downloads the installer; the app does not. A successful
download start keeps its status text across the 15-second refresh.
10.12.2026: both update actions are disabled while an external-open request is in
flight; after a successful `update-installer` start `updates-download` stays disabled
for that release until the page reloads (refresh and manual checks keep it disabled),
while `updates-open` remains available. IDs, payloads and headers are unchanged.

09.12.2026: `support-report-open` is «Связаться с разработчиком…» and the dialog
heading is «Связаться с разработчиком»; the `support-description` label is «Сообщение»
(problem, question or idea). `support-send-help` also states that a report without
log errors reaches the author's private Telegram chat. IDs and actions are unchanged.

08.12.2026: «Справка» adds `support-report-open` («Сообщить о проблеме…», Windows host
only) and native `support-dialog` with `support-description` (`vd-textarea`,
maxlength 5000), `support-status` (aria-live; `vd-error` on failure) and actions
primary `support-create` / `support-close`. An empty description sets
`aria-invalid` and focuses the field; the busy button shows «Собираем…» with
`aria-busy`. Instance-protected `POST /api/support/report` {description} writes the
zip to the Desktop and selects it in Explorer. Closing returns focus to «Справка».

08.12.2026: `support-dialog` describes the report contents in `support-help`. When
`/health` returns `report_send: true`, primary `support-send` «Отправить разработчику»
and `support-send-help` are shown and `support-create` becomes secondary «Сохранить
на диск»; otherwise `support-save-help` and primary `support-create` remain. Sending
posts {description, send: true}; busy text «Отправляем…» with `aria-busy`, all
actions disabled. A `send_error` keeps the description, shows `vd-error` status with
the archive path, reveals `support-reveal` «Показать файл» (`/api/support/reveal`) and
renames `support-send` to «Повторить отправку» (`/api/support/send` {path}); editing
the description makes the next send build a new archive. Success shows «Отправлено,
спасибо» with the archive path. Checked by `scripts/verify-support-ui.py`.

17.12.2026: `support-update` (hidden unless `updatesUI.available()` reports a newer release) names
the installed and available versions in `support-update-text`; secondary `support-update-open`
«Посмотреть обновление» closes `support-dialog` and opens `updates-dialog`. The description is kept
and sending is never blocked.

12.11.2026: счётчик нераспознанных интервалов в панели расшифровки стал навигацией. Рядом с прежним числом участков без таймкодов показывается по одной кнопке на каждый интервал с его началом; нажатие прокручивает список расшифровки к этому участку, отмечает его и переводит воспроизведение на его время. Кнопка несёт `aria-label` с точным диапазоном интервала, отмеченный участок получает отдельный общий стиль. Счётчик перерисовывается только при изменении снимка, поэтому опрос не забирает фокус. Прежние тексты счётчиков, DOM id, API, payload, revision/dirty guards и хронологический порядок интервалов сохранены.

11.11.2026: участки записи без пригодных таймкодов показываются между распознанными репликами в рабочей папке и в отчёте, помечены отдельным стилем и получают точное время и объяснение на русском. Ручной текст вводится тем же редактором реплик: POST /api/speech-edit action=resolve принимает {folder,revision,action,unresolved_id,text,speaker,translation,start,end} под прежним EDIT_LOCK, revision guard и лимитом тела; заполненный участок становится обычной репликой с прежним id участка, поэтому перевод, конспект и субтитры видят его как распознанный текст. До заполнения участок не входит в расшифровку, перевод, конспект и VTT/SRT; отмена правки возвращает его в нераспознанные. Отметка времени — абсолютное время записи. Новый endpoint не добавлен; прежние edit/split/restore, ids, обработчики и журнал сохранены.

09.11.2026: Windows 0.8.34 — успешная проверка диаризации сохраняется между запусками и UI-обновлениями. Готовность привязана к модели, Python/метаданным пакетов, lock-файлу, worker и устройству/драйверу; отсутствие proof не выдаётся за готовность. При неизменных входах не запускать повторный inference и не требовать Hugging Face, токен или ручную проверку. Доступ HF показывать только для необходимой загрузки модели. Ошибка проверки сбрасывает кеш.

Обязательное правило журналирования (09.11.2026): все изменяющие API-операции автоматически проходят общий HTTP audit; worker, взаимодействие с моделью, проверка и сохранение результата вызывают video_descriptor.action_history.record — единую точку структурированной записи. Фиксировать начало, успешный результат и ошибку; сохранять operation/job/request id, этап и статус. Не писать ключи, credentials, тела запросов, промпты и расшифровку в общий журнал. Общий журнал задаётся VIDEO_DESCRIPTOR_EVENTS (Windows: application_log_directory или runtime/logs/events.jsonl), события записи — рядом с её артефактами. Общий файл находится вне переносимой папки записей, чтобы журналирование не нарушало проверку её контрольных сумм. Новый endpoint/фоновая операция проверяются на наличие событий и видимость в UI; отдельный logger вместо общего механизма не допускается. Legacy run.log/construction.log остаются диагностическими дополнениями.

Обязательное правило UI (09.11.2026): между полем и связанными с ним кнопками, а также между кнопками одной группы — 8 px (`--vd-control-gap`); между самостоятельными группами — 16 px (`--vd-group-gap`). Поле с действиями оформлять `.vd-control-group`, кнопки — `.vd-actions`. Едино для приложения, настроек, библиотеки, диалогов и отчётов; CSS собирать из общих источников. Не компенсировать отступы пробелами в HTML или отдельными случайными margin.

09.11.2026: исправление меток пакетное: «Исправить все метки» выбирает ближайшие подтверждённые начала реплик; индивидуальные замены оставляют список и отметку ожидания проверки. Проверка всего текста выполняется явно, затем сохранение; ручные правки не теряются.

09.11.2026: post-merge ставит сборку installer в фоновую очередь, но не запускает установку приложения; отдельно может перезапустить source preview. Конфигурация/статус и два перезаписываемых лога — в Git common directory, local-dev; порт отдельный, records_directory может быть общим с установленным приложением. Guard проверяет development/instance/installation/workspace; модели и системные компоненты не устанавливаются. Текущие ограничения builder и preview: [local-build.md](../docs/local-build.md).

09.11.2026: Windows 0.8.33 — восстановление конспекта показывает все ошибки меток с разделом/строкой, точным переходом и подтверждёнными кандидатами с текстом речи. POST construction-recovery action=validate проверяет черновик без записи/запуска worker; revision guards сохранены. Замены выбирает пользователь; исходный ответ модели не меняется.

09.11.2026: Windows 0.8.32 — рядом с недоступной кнопкой генерации показана причина (активное задание, очередь, загрузка/выбор модели, отсутствие речи). Заголовок не предлагает запуск во время активного задания. Автоматическое определение контекста расположено под соответствующим полем с пояснением.

09.11.2026: Windows 0.8.31 — создание статьи открывает настройки статьи с отдельным редактируемым промптом и явной кнопкой запуска. Конспект сохраняет собственный промпт; article_prompt хранится отдельно, backend применяет его только для статьи. Выбранная расшифровка, версии и dirty guards сохранены.

08.11.2026: добавлен независимый выбор версий расшифровки, конспекта и статьи. Служебные снимки сохраняются в хранилище, но скрыты в выборе расшифровки; выбор материала не переключает речь. Новые материалы используют выбранную речь, старые не изменяются. Общий редактор показывает выбранный конспект или статью; dirty guards и синхронизация по времени сохранены. Удаление адресует выбранный материал.


08.11.2026: ручное восстановление конспекта — POST /api/construction-recovery {folder} → {text,revision,anchors}; {folder,text,revision} проверяет метки и ставит существующее ошибочное задание в очередь. Диалог сохраняет текст при ошибке, подтверждает закрытие грязного черновика; beforeunload guard. Raw model response, speech ids и обычные редакторские revisions сохранены.


22.10.2026: конспект использует одну CodeMirror history для полного редактора,
локальных разделов и действий чтения. Ctrl+Z/Ctrl+Shift+Z и ↶/↷ отменяют/повторяют;
сброс несохранённых правок подтверждается и возвращает savedText. Новый раздел —
одна операция, Escape/Отмена до применения удаляет вставленный черновик. Локальная
правка раздела учитывается notesEditorDirty и beforeunload, «Применить» не пишет на диск.
Субтитры: POST /api/speech-edit action=restore принимает segments/translations только
при совпадении актуального revision, под прежним EDIT_LOCK и в пределах прежнего
лимита тела. Проверяются ID, текст, интервалы, голоса и перевод; сохранение атомарно.
Новый backend enum job не добавлен. История клиента по folder хранит до 20 действий
edit/split (без переименования реестра голосов), очищает redo при новой правке и не
переносится между документами/перезапусками. В полях ввода Ctrl+Z остаётся локальным;
на расшифровке вне ввода отменяет сохранённую правку с revision guard.

11.12.2026: текст реплики правится на месте (`enableQuickReplyEdit(text,original,index,onSave,play)`).
Щелчок заменяет текст авторастущим textarea с кареткой в точке щелчка
(`caretRangeFromPoint`/`caretPositionFromPoint`), выделение мышью переносится.
Enter сохраняет и открывает следующую реплику, Shift+Enter — перенос строки,
Ctrl+Enter сохраняет без перехода, Tab/Shift+Tab и ↑ в начале/↓ в конце сохраняют и
переходят к соседней, Escape отменяет, уход фокуса сохраняет. Пустой или неизменённый
текст не отправляется. Сохранение — прежний POST `/api/speech-edit` `action=edit`
с `edit_revision`, speaker и translation реплики через общий `post()` (история
↶/↷, проверка revision, HTTP audit). Ошибка оставляет поле, текст и «Сохранить/Отмена»;
повторный уход фокуса сохранение не повторяет. Уход фокуса при переключении окна или открытии
вопроса о несохранённом не сохраняет. `mayLeaveQuickReply` дожидается начатого
сохранения, затем спрашивает о несохранённом тексте. Ctrl/Alt+щелчок вызывает `play`
(переход к началу реплики и воспроизведение) без правки. Фокус на тексте + Enter
открывает правку с клавиатуры. Ctrl+наведение удалено. Правка на месте подключается
только там, где раньше была быстрая правка: `/create` при `speech_edit_revision`,
нативный список при готовом задании; standalone отчёты её не подключают. Порядок соседей —
порядок видимых `[data-quick-reply]` в документе; участки без таймкодов пропускаются.
Поведение адаптировано из Vibe (MIT), см. `video_descriptor/assets/README.md`.

11.12.2026: управление воспроизведением при вычитке (`playback.js`, подключается только
в `/create` после `recording.js`; статический allowlist `serve.py` дополнен этим файлом).
Модуль управляет только общим `#process-video` и не владеет записью, расшифровкой или
редакторами. Сочетания обрабатываются в `keydown` фазы захвата на `window` по
`event.code` (раскладка не важна: в русской запятая и точка — Б и Ю), только с Ctrl без
Alt/Meta (AltGr не перехватывается), не во время IME-композиции и только при открытой
записи с источником видео: Ctrl+Space — пауза/продолжить, Ctrl+Comma/Ctrl+Period — −/+5 с,
Ctrl+Shift+Space — реплика в фокусе (в т. ч. открытое поле правки) или реплика под
позицией воспроизведения с её настоящего `start`, Ctrl+Shift+Comma/Period — медленнее/
быстрее. Сработавшее сочетание получает `preventDefault` и `stopPropagation`, поэтому
пробел не вставляется в поле и не нажимает кнопку; при открытом модальном dialog
сочетание поглощается без действия. Enter/Tab/стрелки/Escape правки на месте, Ctrl+Z,
Ctrl+S, клавиши шкалы участников, вкладок и меню не затрагиваются. Встроенный редактор
конспекта передаёт `keydown` в `parent.playbackControls.handle` из `report-embed.js`;
у EasyMDE/CodeMirror и Chromium эти сочетания не заняты, в WebView2 browser accelerator
keys и так выключены. Сочетания не меняют «Следовать обработке» иначе, чем щелчок по
видео (`#follow` снимается), и не трогают следование текста за видео: открытое поле
правки остаётся на месте. `recordingUI` дополнен `replyIndexAt(time)` (между репликами —
последняя начавшаяся) и `replyStart(index)`; новых API и записей на диск нет.
Скорость: `#playback-rate` (`vd-button vd-button--compact player-rate` — secondary с рамкой,
постоянная ширина 8ch и tabular-nums, текст «N×», `aria-label` «Скорость N×»),
первая в `.player-actions`; щелчок перебирает 0.75/1/1.25/1.5/1.75/2. Значение
хранится в `localStorage` `video-descriptor:ui:playback` = `{version:1,rate}`
(0.25–4, иначе 1), применяется к `playbackRate` и `defaultPlaybackRate` (переживает
смену источника), `preservesPitch=true`; смена скорости в меню самого плеера тоже
сохраняется. Откат: после события `pause` (не `ended`) следующее `play` в той же точке
(±0,25 с) переносит позицию на 1,5 с назад, не ниже 0; `seeking` в другую точку или
`emptied` отменяют откат. «Справка → Сочетания клавиш» (`desktop-shortcuts-open`)
открывает native `#desktop-shortcuts-dialog` (`aria-labelledby`, showModal, список
`.vd-shortcuts`, единственная кнопка «Закрыть» получает фокус без прокрутки, Escape
закрывает, фокус возвращается на «Справку»). Меню «Справка» показывается во всех
окружениях с шапкой; прямая кнопка «Справка» shared web удалена. File-отчёты не
подключают `playback.js`, а шапка file-отчёта скрыта.

11.12.2026: поиск и замена в расшифровке (`find-replace.js`, подключается только в
`/create` после `playback.js`; добавлен в статический allowlist `serve.py`). Ctrl+F /
Ctrl+H по `event.code` (KeyF/KeyH, в русской раскладке А/Р) в фазе захвата на `window`,
только с Ctrl без Shift/Alt/Meta, при `body.has-recording`, видимой секции расшифровки и
без открытого модального dialog; иначе сочетание не перехватывается. Открытие
раскрывает `#transcript-disclosure`, переносит в поле выделенный в расшифровке или в поле
правки текст (одна строка до 200 символов). `#transcript-find` (`role=search`):
`#find-query`, `#find-count` (`role=status`, «N из M» / «Нет совпадений»), ↑/↓,
`#find-case`, `#find-word`, «Замена» (`aria-expanded`, `aria-controls=find-replace-row`),
закрытие; `#find-replace-row`: `#find-replacement`, «Заменить», «Заменить все»,
`#find-result` (`role=status`). Кнопка `#transcript-find-open` «Найти» добавляется в
`.subtitle-tools`. Enter / Shift+Enter в поле поиска и F3 / Shift+F3 при открытой
панели — следующее/предыдущее с переходом по кругу; Enter в поле замены — «Заменить»;
Escape в панели закрывает её, снимает подсветку и возвращает фокус на прежний элемент
(если его перерисовали — на «Найти»). Ищется только текст реплик
(`[data-speech-index] .subtitle-original`, видимый); перевод, время, участники и
участки без таймкодов не ищутся. Без «Учитывать регистр» сравнение по символам в
нижнем регистре с ё=е (длина строки сохраняется, смещения совпадают); с ним — точное.
«Целое слово»: соседние символы не буква, цифра или `_` (`\p{L}\p{N}_`). Совпадения
не перекрываются. Подсветка — `CSS.highlights` `vd-find` и `vd-find-current`
(priority 1); список реплик не перерисовывается, `MutationObserver` на `#speech-feed`
пересчитывает диапазоны в следующем кадре после опроса, сохранения или открытия поля
правки. Текущее совпадение — первое не раньше запомненного места (реплика, смещение);
при открытии без него — первая видимая в списке реплика. Переход прокручивает
`#speech-feed` к совпадению, вызывает `recordingUI.pauseLink()` (как ручная прокрутка;
«Вернуться к текущему моменту») и снимает `#follow`. Без Highlight API текущее
совпадение выделяется selection.
Замена: `settleReplyEdit()` дожидается сохранения, начатого уходом из поля правки; если
поле правки, диалог реплики или выбор участника остаются открытыми, замена не
выполняется («Сначала сохраните или отмените правку реплики») и запрос не
отправляется. Затем `replaceReplyTexts([{element,text}])` из `speech-edit.js` сверяет,
что элементы отрисованы из одного снимка и их текст равен тексту реплики, и одним
общим `post()` отправляет POST `/api/speech-edit` `{folder,revision,action:'replace',
changes:[{index,text}]}` с `edit_revision` показанного снимка. `post()` сверяет revision
с сервером и записывает одну запись истории ↶/↷ (restore). Backend под `EDIT_LOCK`
проверяет revision, непустой список не длиннее числа реплик, уникальные целые index,
непустой текст до 100 000 символов (обрезка пробелов, как у edit) и меняет только
`text`: id, start/end (в т. ч. `end=-1`), speaker и переводы не меняются; ошибка не
пишет ничего. «Заменить все» — одна запись и один шаг отмены; реплика, которая стала
бы пустой, пропускается с указанием в итоге. Ошибка (конфликт revision и т. п.)
оставляет запрос, замену, флажки и панель. Событие — прежнее `transcript_edited`
без текста; поисковый запрос не отправляется и не пишется в журнал или storage.

14.12.2026: подсветка произносимого слова (`word-highlight.js`, подключается только в
`/create` после `find-replace.js`; добавлен в статический allowlist `serve.py`). Работает
только с таймкодами слов от модели. Поле `word_times` в `/api/progress` и `/api/job` —
непрозрачная метка сохранённых слов или `null`; при `null` модуль ничего не запрашивает и
не показывает. GET `/api/speech-words?folder=` возвращает `{words:[[start,end,text],…]}` по
возрастанию `start`; слово без корректного времени не передаётся и не исправляется. Слова
берутся из `words.json` завершённого распознавания с `timing: "word"` (для записей без
поля `timing` — по обработчику: Gemini и Whisper CPU). `words.json` при `timing`
`segment`/`mixed` содержит целые реплики и не используется. Производная версия (участники,
перевод, конспект) находит `words.json` по `version_of`, если видео то же; после удаления
исходной версии подсветки у неё нет. Слова загружаются один раз при первом
воспроизведении или перемотке; ошибка загрузки не показывается.
Сопоставление — только для реплики под позицией воспроизведения: слова, целиком лежащие в
её границах, сравниваются с показанным текстом без регистра, пунктуации и различия ё/е.
После правки подсвечиваются только слова, которые входят во все наибольшие общие
подпоследовательности (неоднозначный повтор не подсвечивается); если распознано меньше
половины показанных слов, реплика не подсвечивается. Реплика без конца (`end=-1`) не
подсвечивается. Между словами подсветка гаснет, если пауза длиннее 0,25 с.
`CSS.highlights` `vd-word` имеет priority −1: заливка совпадений поиска лежит выше,
подчёркивание слова остаётся видимым. DOM реплик, следование за видео и фокус не
меняются; перевод не подсвечивается. Поиск по времени двоичный, кадры запрашиваются только
во время воспроизведения; `MutationObserver` на `#speech-feed` сопоставляет реплику заново
после перерисовки или закрытия поля правки. Без Highlight API модуль не запускается.

22.10.2026: единая расшифровка использует существующий enableQuickReplyEdit,
createSpeakerName/createSpeakerSelect. Live snapshot добавляет speech_edit_revision
и speaker_options из editable_result; UI отправляет реальные index/revision без
пересчёта версии. Polling не заменяет DOM при speechReplyEditing. Выбор версии/конспекта
использует mayLeaveQuickReply; Ctrl+Enter сохраняет, Escape отменяет, конфликты оставляют
введённый текст (клавиши правки заменены 11.12.2026, см. выше). Голос, времена и перевод сохраняют прежний API-контракт.

21.10.2026: добавлена единая страница записи в отдельной ветке.
Native выбор job ведёт непосредственно на /create?job=; старые URL сохраняются.
GET /api/recording?folder|job возвращает только варианты той же исходной записи,
их статусы, названия моделей, точную папку снимка речи и активное задание; без ключей.
Списки результатов независимы, выбор конспекта выбирает его сохранённую речь.
В DOM один process-video: положение и выбор варианта не заменяют его и не сбрасывают
время при неизменном source. Магнитик — независимый playback-link; follow остаётся
отдельным следованием обработке. Таймкоды идут через recordingUI.seek; wheel/touch
приостанавливают прокрутку до явного возврата. Dirty guard конспекта сохраняется
также перед новым запуском. Native POST /api/speech-run закрепляет make_plan для
существующего источника, speech_only=true, отклоняет параллельный запуск той же
записи; Origin/Host и storage guards сохранены. Native notes используют прежний
postprocess с instance header, construction snapshot и cloud_confirmed, лимит JSON
расширен до 400000 байт для существующего редактируемого промпта.

Финальный перенос 19.10.2026: migrations/main.json разрешает точные UI-модули,
HTML-generators library/report и единственное дополнение static asset allowlist.
Baseline SHA не менялись. Guard теперь проверяет также исходные workspace IDs,
JS API literals и назначения обработчиков каждого мигрированного модуля.
Новые SRT-ссылки вызывают прежний /api/subtitles. HTML собирается локально из
текущего Markdown через существующий DOMPurify; серверных форматов не меняет.


Обновление 19.10.2026: новая главная внедрена. Номера строк ниже относятся к исходному baseline. `migrations/main.json` явно разрешает три UI-пути; guard проверяет сохранение ids/handlers/API literals и неизменность backend/host/assets редактора. Baseline SHA не обновлялись. Runtime-проверки: IMPLEMENTATION.md.

Baseline `9ffa842`. `baseline.json` содержит SHA256 исходников, все статические DOM ids и прямые `$('<id>')` ссылки desktop app.js, все строковые API endpoints в JS. Динамические пути и generated controls дополнены ниже. `python scripts/check-ui-audit.py` сверяет baseline с рабочим деревом. На первом этапе рабочие HTML/CSS/JS, Python API и host неизменны (нормализация только CRLF → LF). Это доказательство отсутствия регрессии от текущих изменений, **не** E2E-проверка существующего продукта.

## Desktop обработчики

| IDs / событие | Обработчик, запрос | Инвариант |
|---|---|---|
| file change; drop drag/drop | app.js:121–:124 | один File, не строка пути, одинаковые ограничения 4 GiB |
| upload submit, start | app.js:125–:133 → POST `/api/upload?filename=&title=&mode=audio&engine=whisper-local&device=&speech_only=true&language=` raw File | XMLHttpRequest upload progress; только 202 успех; ответ id; не менять engine на редакторский. Перед отправкой первый байт File читается: нечитаемый (изменённый после выбора) файл сбрасывает выбор с `file-error`; обрыв XHR даёт сообщение с процентом без ссылки на диагностику; оба случая уходят в POST `/api/native/upload-failed` |
| speech-device change | :136 → POST `/api/compute-settings` `{speech_device}` | AUTO/NPU/GPU/CPU, применяется к новым jobs; availability ≠ ready |
| jobs row; refresh | :73–:78, :138 → GET `/api/jobs`, GET `/api/speech?job=` | `selected`, `?job`, polling 2 s при active; 5 s после сети; stale-id guard |
| retry | :134 → POST `/api/retry?id=` | сохранить id/cache, не создавать повтор upload |
| start-npu | :135 → POST `/api/native/prepare` | instance header, без скачивания, capability проверки backend |
| stop | :137 → POST `/api/native/stop` | instance header; 409 при queued/running, не останавливать сервисы обходным путём |
| translate-run / notes-run | :139–:145 → POST `/api/native/postprocess` `{folder,task:translate|notes}` | instance; selected Ollama; отдельная версия из исправленной речи; не заменять `/api/notes-run` |
| setup-open / setup-toggle / setup-finish | :146, :160–:161 → POST `/api/setup/complete` | completed не означает verified; повторное открытие доступно |
| pick-model / inspect-model / setup-form | :30–:37, :149–:151 → POST `/api/setup/pick-model`, `/inspect`, `/model` | path; отмена picker не стирает поле; inspect не подключает; Windows native folder dialog |
| diagnostics-refresh | :162 → POST `/api/setup/refresh`, GET `/api/setup/diagnostics`, `/api/doctor` | обновление hardware/backend readiness, не только наличие устройства. `diagnostics-status` (role=status) показывает «Проверяем компоненты…», «Обновлено в ЧЧ:ММ» или `vd-error`; кнопка `aria-busy`/disabled на время проверки. Открытие раздела (hash `#diagnostics` или меню «Диагностика…») перечитывает diagnostics и `/api/doctor` без POST refresh |
| download-model | :163 → POST `/api/setup/download` `{confirmed:checkbox}` | источник/revision/bytes + явное согласие; без silent download |
| probe-model / probe-custom | :164–:175 → POST `/api/setup/probe` | builtin JSON или raw WAV `audio/wav`; custom до 500000 bytes; формат/длительность проверяет backend |
| ollama-refresh / ollama-form | :40–:45, :147–:148 → GET/POST `/api/setup/ollama` `{model,task}` | только установленная модель; translation и notes назначения; не обещать проверенную генерацию |
| gemini-form / gemini-check | POST `/api/setup/gemini` | save `{api_key,model,gemini_consent}` или `{check:true}`; пустой ключ сохраняет прежний, введённый очищается; check запрашивает список моделей без данных записи |
| srt/vtt/txt/ru-srt/editor/open-report | :100–:106 | оригинал/ru + format; encoded folder; downloads после job+result done; report redirect сохраняется |
| динамический time / edit | :109–:110 → `editSpeechReply(result,index,video,onSave)` | index и segment.id не смешивать; onSave перерисовывает сохранённый ответ. У реплики с `end=-1` поле конца пустое и необязательное: пустое поле отправляет `end:-1` с прежним `start`, введённый конец проверяется как обычно; «Разделить по курсору» скрыто до сохранения конца |

Запросы setup/prepare/stop/native postprocess сохраняют `X-App-Instance`, полученный `/health`. JSON и raw upload имеют разные Content-Type. Промежуточные ошибки API содержат `error`, не 200 fake success. Refresh/readiness polling не должны стирать фокус и ввод.

## Workspace /create и общие модули

Task 9b: единый ряд «Расшифровка / Конспект / Статья» и совместимый вид используют
существующие DOM/player/iframe. Материал выбирает `recordingUI.selectMaterial`;
блокировка dirty возвращает фокус на видимую активную вкладку. Hide/show того же
материала не перезагружает editor, revision или Undo. `studio.js` загружает другой
материал через iframe location.replace без добавления дочерних history entries;
material URL writer сохраняет replaceState, hash и state. Transient workspace target
не записывает v1 preferences. Transcript ResizeObserver только планирует измерение
и запись высоты на следующий animation frame; сообщения ошибок в harness не фильтруются.

Task 8b/8c: явные writers материала/stage сохраняют hash и history.state;
перерисовка material tabs не записывает URL. Speech-engine и playback-link работают
в текущем документе при недоступном localStorage. Coordinator проверяет черновики
до popstate-перехода и применяет URL target через существующих owners; отказ сохраняет
редактор и восстанавливает URL через replaceState. Полный gate — в UI/UX Epic.

Task 8a: локальные вкладки «Расшифровка» и «Все включённые панели» управляют
представлением существующих узлов без записи preferences или изменения URL.
Checkbox меню «Вид» возвращает совместимый режим. Существующие controllers сохраняют
владение маршрутом и редакторами; coordinator не создаёт новый store.

| Функция | Данные / события | Нельзя потерять |
|---|---|---|
| Навигация studio.js | query `job`, `folder`, `stage`, `report`; tabs source/speech/notes; `window.studioUI` | aria tabs и keyboard, dirty guard report iframe, reportVariant/resetReport/refreshReport |
| Источник create.js | GET `/api/speech-inventory`, `/api/runs`; POST `/api/speech-run` существующий video или POST `/api/upload` File | альтернативный источник data и версионность; media options; параметры зависят от текущего speech/construction выбора |
| Результат | GET `/api/job?id=`, `/api/progress?job|folder`, `/api/request`; construction-ready/started | selected snapshot, previous_report_url во время нового notes, video sync/follow, translation blocks |
| Правка speech-edit.js | POST `/api/speech-edit` `{folder,revision,index,action,text,speaker,translation}` + `start,end` при edit; `at,right_text,right_speaker,right_translation` при split; `{folder,revision,action:'replace',changes:[{index,text}]}` при поиске и замене; `{folder,revision,action:'merge_speakers',source,target}` при объединении участников; `restore` принимает `hidden_speakers` | optimistic concurrency; граница внутри интервала; переводы переносятся вручную; ошибки оставляют dialog или поле правки на месте открытыми с введённым текстом |
| Имена / повтор речи | POST `/api/speech-names` `{folder,speaker_names}`; `/api/speech-run` `{video,title,engine,mode:audio,speech_only:true}` | старые результаты сохраняются, speaker ids стабильны |
| Перевод / подключения | GET/POST `/api/translation-settings`; GET `/api/gemini-models` | ключ не возвращается клиенту; `gemini_consent` — одна галочка для обоих тарифов; изменения следующих блоков не переписывают готовые |
| Construction | GET/POST `/api/construction-settings`; GET `/api/construction-models?provider=`; POST `/api/construction-plan`, `/api/notes-run` `{folder,settings}` | input/material/provider/model/strategy/grouping/context_tokens/output_tokens/chunk_seconds/max_chunk_seconds/max_chunk_chars/prompt; numeric типы; plan version stale guard; construction-settings-snapshot |
| Текущий запуск Gemini (Windows) | `/api/progress` → `gemini_run`, `status.gemini_retry_wait`; POST `/api/native/gemini-run` `{folder,id,started,model,repeat}` | `X-App-Instance`, защита от смены запуска; пустая модель возвращает исходную; настройки действуют со следующего запроса. Таймер читает `until` (Unix-секунды) и `seconds` только во время паузы |
| Вспомогательные параметры | GET/POST `/api/prompts` `{task,text}`; POST `/api/thinking?folder=` | промпты и thinking применяются к следующим запросам, не текущему |
| Удаление | POST `/api/delete-version`, `/api/delete-notes` | подтверждение, busy запрет, исходный файл и другие версии сохраняются |
| Редактор notes | относительные GET/POST `editor.json` `{text,revision}` и `title.json` `{title}` | edit conflict, notes.user.md, Ctrl+S, draft key/recovery, beforeunload и `notesEditorDirty`, сохранение не равно скачивание |
| Export | `/api/subtitles?folder=&language=original|ru&format=srt|vtt`; `/api/transcript-text?folder=`; `/api/transcript-ai?folder=[&download=1]` (Markdown для больших моделей, текст собирает `video_descriptor/ai_export.py`: только оригинал, правки и имена участников, `end=-1` без времени, абзацы по участнику с таймкодом начала, не длиннее 60 с / 1500 знаков и без паузы 10 с; `#download-ai` и `#desktop-copy-ai` «Скопировать для ИИ» берут один и тот же текст); construction-download; Markdown/HTML Blob, `/api/notes-export/docx`, печать PDF | Экспорт материала не сохраняет редактор; неизвестный end_ts=-1 не выдумывать |

## Движение и переключатель «Анимации» — 11.12.2026

Политика и токены — в [MASTER](MASTER.md), раздел «Движение». `workspace-view.js`
(в `<head>` всех полных страниц, до проверки `embedded=1`, поэтому и во встроенном
отчёте) читает `localStorage` `video-descriptor:ui:motion` = `{version:1,enabled}`;
нет значения, другая версия, ошибка JSON или недоступное хранилище — включено.
Выключено — `<html data-motion="off">`, включено — атрибута нет. API
`window.vdMotion`: `enabled()` — значение переключателя, `allowed()` — переключатель
и отсутствие `prefers-reduced-motion: reduce`, `set(boolean)` — запись и применение.
Любой `input[data-motion-toggle]` синхронизируется со значением и меняет его;
`[data-motion-system-note]` виден только при системном запрете движения. Событие
`storage` и смена системной настройки применяются без перезагрузки.

Переключатели: `#view-motion` в «Вид → Интерфейс» открытой записи и `#settings-motion`
на Windows в «Настройки AI → Дополнительно → Интерфейс». «Восстановить вид по
умолчанию» пишет только `video-descriptor:ui:workspace`: «Анимации» — предпочтение
доступности, а не раскладка. Значение не пишется в записи и не уходит на сервер.

CSS: `tokens.css` обнуляет `--vd-duration-*` для `prefers-reduced-motion: reduce` и
`:root[data-motion=off]`; `foundation.css` в обоих случаях ставит `animation:none`,
`transition:none` и `scroll-behavior:auto` всем элементам, псевдоэлементам и
`::backdrop`. Правило есть во всех трёх bundles. Меню (`.desktop-menu-content`,
`.workspace-view-content`, `.vd-menu-list` при `[open]`) — `vd-enter` за fast;
`dialog:modal` — `vd-enter` за medium, `::backdrop` — `vd-fade`. Линия `.vd-tabs` —
`::after`, привязанный к `[aria-selected=true]` через `anchor-name: --vd-tab` и
`anchor-scope`; transition `left/right/top/bottom` за medium. Закрытие меню и
диалогов мгновенное. JS: `speech.js`, inline-скрипт отчёта (`report.py`) и
индикатор загрузки в `app.js` проверяют `vdMotion.allowed()`; без `workspace-view.js`
(страница `/speech`) — только системную настройку.

Проверка: `verify-recording-ui.py --motion-only` (`scripts/motion_checks.py`).

Активная реплика и новые реплики (11.12.2026, issue #17). Класс `.active` строки
`.utterance` по-прежнему ставят `recording.js` (`sync`) и `create.js` (`syncPlayback`).
В `.recording-workspace` строка изолирована (`isolation: isolate`) и без собственного
фона; подсветка — `::before` с `inset: 0`, `z-index: -1`, градиентом `accent-tint` →
прозрачный и `transition: opacity` за slow. Заливка `.utterance.active` из
`surfaces.css` остаётся для страницы `/speech`. `create.js` при перерисовке списка
сравнивает ключи реплик (`id`, без него — `@start`) с предыдущей отрисовкой той же
папки и ставит `.reply-new` только новым строкам, если снимок `running` и
`vdMotion.allowed()`. Класс снимается по `animationend`/`animationcancel`, поэтому
повторный показ вкладки анимацию не повторяет. Событие `recording-selection`
сбрасывает базу: первая отрисовка записи или версии ничего не анимирует. Пока открыто
поле правки, перерисовка пропускается, как и раньше.

Проверка: `verify-recording-ui.py --active-reply-only` (`scripts/active_reply_checks.py`).

В forced-colors (контрастная тема Windows) градиент не показывается: `::before`
активной реплики становится полосой 4 px (`--vd-space-1`) цвета `Highlight` у
начала строки (`forced-color-adjust: none`), неактивные строки остаются без полосы.

## Переходы между страницами — 11.12.2026

Политика — в [MASTER](MASTER.md), раздел «Движение», пункты 8–9.
`design-system/transitions.css` входит только в `app.css` и `create.css`; в нём
`@view-transition { navigation: auto; }` внутри `@media (prefers-reduced-motion:
no-preference)`. Поэтому переход возможен только между полными страницами оболочки
одного сервера (`/`, `/#records`, `/#settings`, `/output/`, `/create`, `/project`,
`/speech`, справка). Онлайн- и файловые отчёты и встроенный редактор (`editor.css`)
не участвуют; hash-виды главной (`#records` ↔ `#settings`) остаются переходами внутри
документа без анимации.

Имена: `.desktop-header` — `vd-header` (группа без анимации; пока новая страница не
построила шапку, держится старая, затем сразу показывается новая); `vd-media` ставит
только `workspace-view.js`, на одном элементе страницы и только на время перехода.
Корень: `::view-transition-old(root)` — `vd-leave` за fast с `--vd-ease-exit`,
`::view-transition-new(root)` — `vd-enter` за medium с `--vd-ease-enter`; прочие группы —
medium, `vd-media` — slow.

`workspace-view.js` (после раннего выхода `embedded=1`): `pageswap` и `pagereveal`
вызывают `skipTransition()`, если `vdMotion.allowed()` ложно. При уходе из библиотеки
в `/create?job=<id>` миниатюра строки `.job[data-job=<id>] .job-thumb` получает
`vd-media`; при уходе из записи в `/` или `/output/` — `#process-video` записи, открытой
по этому `job` (страница записи переписывает адрес на `folder`, поэтому `job` берётся
из адреса открытия). Прямоугольник элемента сохраняется в `sessionStorage`
`video-descriptor:ui:morph` (`{job, from:[x,y,w,h]}`) и удаляется на новой странице.
Если парный элемент виден в момент `pagereveal` (возврат из back/forward cache),
он получает то же имя, и браузер переводит один в другой. Иначе (запись и список
загружаются после первого кадра) в течение 1 с после появления элемента он вырастает
из сохранённого прямоугольника: Web Animation `transform` за `--vd-duration-slow` с
`--vd-ease-standard`, без изменения раскладки. Имя снимается по `finished`.

Переход начинается только у состоявшейся навигации: отказ dirty guard
(`mayLeave`, `mayLeaveQuickReply`) оставляет документ без `pageswap` и без перехода.

Вкладки записи: панели `#stage-speech`, `#stage-notes`, `#recording-details`,
`#recording-processing-tab` в `.recording-workspace.has-recording` получают
`vd-enter` за medium; анимация запускается при переходе панели из `display: none` в
показ, в том числе при первом показе записи. Обработчики вкладок не менялись:
`aria-selected`, `tabIndex`, фокус, Left/Right/Home/End, запись `material` в URL и
отказ при несохранённом материале работают синхронно, как раньше.
`document.startViewTransition` для вкладок не используется: он откладывает изменение
DOM до снимка, а существующие обработчики и программные `click()` ожидают выбранную
вкладку и видимую панель сразу.

Проверка: `verify-recording-ui.py --transitions-only` (`scripts/transition_checks.py`),
`tests/test_page_transitions.py`.

## Чтение расшифровки: таймкод, абзацы, размер — 11.12.2026

Таймкод реплики (`.timestamp--play`, создаётся `playStamp` в `create.js`) — кнопка
«Слушать с 00:01:30» (`aria-label`); текст кнопки — само время. При наведении и
`:focus-visible` на его месте показывается «▶» (`::after`, оба слоя в одной ячейке
grid, ширина кнопки не меняется). Щелчок, Enter и Пробел вызывают `jump(start)` и
`video.play()`: настоящее начало реплики из снимка, без расчётного конца. Кнопка
участника (`.speaker-controls`) рядом не затронута. Таймкоды кадров, конспекта и
нераспознанных участков остаются обычными кнопками перехода.
«Вид → Показ: Реплики / Абзацы» и «Размер текста: Обычный / Крупный» — поля `display`
(`replies`/`paragraphs`) и `textSize` (`normal`/`large`) в `video-descriptor:ui:workspace`
(version 1; нет поля или неизвестное значение — реплики и обычный). Они ставят
`data-transcript-display` и `data-transcript-size` на корень; «Восстановить вид по
умолчанию» возвращает оба. Это только представление: каждая реплика остаётся своим
`.utterance`, правка, подсветка поиска, активная реплика и данные не меняются.
В режиме абзацев `create.js` помечает `data-same-speaker` реплику, предыдущая реплика
которой (без нераспознанного участка между ними) принадлежит тому же участнику; у такой
реплики CSS скрывает участника и показывает время только при наведении или фокусе
(кнопка остаётся доступной с клавиатуры), верхний и нижний отступы смежных реплик
обнуляются. Чтобы сменить участника такой реплики, нужен режим «Реплики». «Крупный» —
`--vd-reading` для текста реплик.
Кнопка `#resume-playback-link` («Вернуться к текущему моменту», под видео): `recording.js`
показывает её, когда следование за воспроизведением приостановлено вручную (колесо,
касание, клавиши, перетаскивание полосы прокрутки списка, прокрутка конспекта, поиск),
запись играет, а текущая реплика не видна в списке. Пока реплика видна или запись
остановлена, кнопка скрыта; прокрутка списка до текущей реплики возвращает следование.
Щелчок возвращает к текущей реплике и включает следование.
Проверка: `verify-recording-ui.py --view-pack-only` (`scripts/view_pack_checks.py`).

## Состояния и представление

| Модель | Состояния | Представление |
|---|---|---|
| Job | queued → running → done или error; retry снова активирует обработку | «В очереди» / этап / «Готово» / ошибка + восстановление; никакого нового persisted enum |
| Speech result | absent / partial / status=done; segments может быть [] | done job **и** done result для export; no_speech отдельное корректное пустое состояние |
| Postprocess | job.mode=postprocess/notes; stage queued/notes/translation/done | неопределённый progress при active; исходник и отдельная версия |
| Setup operation | running/done/error, bytes/total/result | progress determinate только при total; ошибки отдельно от job; polling 1 s |
| Compute | available, ready, preparing, operation, error, requested/selected | capability отдельно от выбранного устройства; явный выбор без silent fallback |
| Editing | clean/dirty/saving/conflict/offline draft | конфликт не стирает ввод; переход не уничтожает черновик |

Никакие из предложенных UI-состояний empty/uploading/offline/invalid не добавляются в backend job.status. Они локальные presentation states.

## Матрица будущей приёмки

Каждый затронутый компонент проверять: mouse + keyboard; пусто/очень длинное имя; cancelled picker; 1 и несколько dropped files; invalid format/size; upload interruption; duplicate submit; queued/running/partial/done/error/no_speech; selected stale response; AUTO и недоступный явный device; setup consent + отмена папки; edit/split/409 revision; notes dirty navigation + разные варианты; SRT/VTT/TXT original/ru и Markdown draft; 409 stop busy. Запускать с подменённым HTTP в изолированной копии, затем существующие backend тесты с временными workspace. Аппаратные и Sandbox проверки отдельны и здесь не заявляются.

Остановка обработки (20.10.2026): добавлены stop-job и POST /api/native/cancel?id= с проверкой экземпляра. Исходные API и handlers сохраняются. cancelled=true отображается как «Остановлено»; сохранённые сегменты остаются доступными.

20.10.2026: new-record-open ведёт на #new. Форма upload сохраняет IDs, File и параметры в DOM при смене экрана. records-open возвращает список, выбранная запись открывается через ?job=. Обработка и polling продолжаются при открытии формы.

20.10.2026: inline speaker select использует прежний /api/speech-edit action=edit с edit_revision. Текст, времена и перевод сохраняются; busy блокирует параллельную правку, ошибка возвращает прежний выбор и показывается рядом.

20.10.2026: имя говорящего — кнопка с inline input; Enter/blur сохраняет speaker_names через существующий /api/speech-names, Escape отменяет ввод. Speaker id не меняется, новое имя применяется ко всем его репликам. Выбор speaker отдельной реплики остаётся справа рядом с карандашом, время слева.

20.10.2026: плюс с микрофоном создаёт уникальный speaker ID в speaker_names текущей записи через существующий /api/speech-names. Имена реестра доступны в speaker_options и допустимы для правки реплик. Добавление не переназначает реплики автоматически.

20.10.2026: обе части диалога правки позволяют добавить говорящего. Новые ID и имена остаются черновиком до сохранения; отмена учитывает dirty guard. Inline controls сгруппированы flex-контейнером без влияния на поток текста реплики.

20.10.2026 (Ctrl+наведение заменено правкой по щелчку 11.12.2026): Ctrl+наведение открывает локальную quick edit форму текста реплики. Существующий /api/speech-edit с edit_revision сохраняет текст без изменения speaker/timing/translation. Ctrl+Enter сохраняет, Escape/Отмена закрывает без изменений; ошибки сохраняют введённый текст, переход к другой записи учитывает dirty state.

20.10.2026: AI Component Manager adds GET/POST /api/components with existing X-App-Instance and Origin guards. POST component=whisper|ollama|diarization, action=install|check|pull|cancel|remove; install/pull/remove require confirmed=true. Existing setup endpoints/ids/handlers remain. HF links use POST /api/setup/external with fixed terms|tokens allowlist. Operations persist separately from job enums; bytes/total are real, cancellation retains verified cache. No credentials in GET responses. Standard Whisper download/probe controls now run the unified manager; custom WAV API remains.

11.11.2026, external-only Ollama: managed mode/install/pull/start controls and their
handlers removed. Existing endpoint/model/task IDs,
Whisper/Gemini/LM Studio handlers and job guards retained. `/api/setup/ollama?endpoint=`
reads live version/tags without persisting; POST with endpoint validates and saves
connection, POST model saves selection; explicit component check verifies generation.
Endpoint input invalidates inventory/selection synchronously; request counter and endpoint
comparison reject stale responses. No automatic first-model selection. `/help/ollama`
serves the packaged guide using shared CSS. No new settings subsystem or CSS tokens.


21.10.2026: однократная подготовка — top-level выбор функций/устройств и один submit после общего download consent; для community-1 отдельное HF consent. POST /api/components action=prepare_selected|cancel_selected; существующие операции/IDs сохранены. Главное окно подсвечивает настройки без принудительного перехода; общий прогресс доступен после ухода/возврата. Ошибка шага не отменяет готовые компоненты.


21.10.2026: прогресс подготовки имеет текстовую подпись и aria-describedby. Процент относится к текущему файлу/этапу с реальным знаменателем. Неопределённая полоса подписана; рядом длительность subprocess и давность фактического вывода. После 60 с тишины показывается отсутствие новых сообщений и факт запуска процесса, без заявления о зависании.


21.10.2026: хранение — GET /api/storage возвращает текущие независимые roots и прогресс; POST /api/setup/storage (instance/Origin guards) action=pick|transfer|cleanup. Перенос выполняется в фоне только без активных jobs/подготовки, с leases worker/components, в пустую непересекающуюся локальную папку. Старые данные сохраняются до явной очистки после полного перезапуска; config публикуется атомарно после SHA256 и исправления путей/venv. records_directory переопределяет workspace; стандартный runtime/workspace и LOCALAPPDATA/VideoDescriptor/ai-components сохраняются по умолчанию. Пока выполняется перенос или ожидается перезапуск, мутации HTTP заблокированы; остановка во время копирования запрещена. Внешняя Ollama не переносится и не останавливается. Очистка проверяет маркеры, набор файлов и хеши; новые/изменённые исходные файлы не удаляются.


21.10.2026: перед конспектом native dialog выбирает Ollama/Gemini, модель, strategy, context_tokens и translate_after. POST /api/native/postprocess принимает construction; cloud_confirmed=true обязателен для Gemini, API-ключ остаётся в защищённых настройках. Provider/model закрепляются в job, глобальные настройки не меняются. GET /api/translation-settings возвращает только public preferences. /api/speech дополнительно возвращает progress из progress.json: phase, completed/total, chunk, request_state, received. Последовательные части конспекта получают ограниченную выдержку предыдущей части и недавние заголовки; план учитывает резерв памяти. Cache key включает эту память, поэтому возобновление восстанавливает тот же контекст из сохранённых ответов. Объединение — отдельный этап, процент показывается только для текущего этапа.


21.10.2026: auto_context=true выбирает реальный лимит модели, false сохраняет ручной context_tokens. Старые конфигурации с явным context_tokens без флага остаются ручными. Для Gemini strategy=auto|whole планируется по countTokens полного payload (включая system prompt), с резервом ответа и 1024 токена; результат переиспользуется при генерации без повторного countTokens. Если помещается, один блок и один generateContent, без consolidation. Байтовая оценка применяется к локальным моделям и безопасному разбиению. Ручное strategy=chunks сохраняется. Локальная обработка целиком ограничивает num_ctx фактически нужным размером, не выделяя максимальный KV cache без необходимости.


21.10.2026: report-embed.js делегирует клики по button[data-time] к существующему window.seekTo общего плеера. Это восстанавливает кнопки динамического Markdown-превью после удаления inline report scripts при embedded=1, включая повторный рендер после правок. Самостоятельный отчёт и оглавление сохраняют прежние обработчики.

07.11.2026: createSpeakerSelect compact=true в unified workspace скрывает отдельное добавление и включает пункт создания с назначением текущей реплике через прежние /api/speech-names и /api/speech-edit revision. Глобальное переименование остаётся в speaker-names-form; createSpeakerName сохранён для прежних поверхностей. API и dirty guards не меняются.

07.11.2026: unified recording action устанавливает actionPending до POST /api/native/postprocess, показывает aria-busy и явный статус запуска, блокирует повтор до ответа и выводит ошибку в отдельном recording-action-status (vd-error), не перезаписываемом polling списка вариантов. Backend guard, API и состояния job сохранены.

07.11.2026: диаризация публикует diarization_progress {stage,label,completed?,total?,updated_at,stage_started_at} из реальных hooks pyannote. Parent сохраняет структуру в speech.json и live snapshot. На экране один текущий этап с SVG-кольцом: unknown total — вращение без aria-valuenow, известный положительный total — измеренный процент; при reduced-motion вращения нет. Длительность этапа и давность последнего события не объявляются ETA/heartbeat модели. Стандартная линейная полоса скрыта только на активной диаризации; завершение/ошибка убирают кольцо. Unique speaker counts до clustering не показываются.

07.11.2026: construction-model — native select с автоматическим /api/construction-models?provider=. Исходные IDs и API сохранены; construction-models datalist остаётся совместимым скрытым inventory. Refresh рядом с полем, модель не переключается молча. Список провайдера проверяется перед Save/Run; stale-response guard modelRequest, недоступная сохранённая модель показана и блокирует запуск. Черновик model сохраняется до асинхронного inventory.

07.11.2026: error/cancelled различаются в presentation и recording inventory; error alert и явный retry находятся вне disclosure. Старые notes failures используют construction-error.json через live.construction_error; новые job.error сохраняют конкретную причину из этого файла. Retry вызывает прежний /api/retry, учитывает dirty guards и не запускается автоматически. parsed_notes допускает ### [start - end] как формат заголовка, проверяя обе границы по start/end исходных реплик и прежние ограничения ссылок/хронологии. Исходный Markdown и неизвестные end_ts не изменяются.

07.11.2026: в интерфейсе используются термин «Участники» и действие «Разделить по участникам». Изменены тексты статусов и новые имена по умолчанию; speaker IDs, сохранённые имена, API и алгоритм неизменны.


07.11.2026: исправлены счётчики перевода: worker сохраняет точный translation-plan.json с source_ids и диапазонами исходных блоков; live использует этот план, для старых запусков — фактические completed/total без выдуманного разбиения. Алгоритм перевода и кэш не меняются. Панель расшифровки компактно группирует просмотр, историю и экспорт; текст можно свернуть, действие перевода находится в разделе «Перевод». Встроенный конспект занимает ширину панели и позволяет вручную менять высоту панели; прокрутка синхронизируется с видео; standalone и guards сохранены.

07.11.2026: в заголовках конспекта компактный таймкод без рамки заменяет крупную кнопку ▶; заголовок остаётся текстом, переход по времени и Ctrl-правка раздела сохранены. Встроенный конспект использует всю ширину панели без ограничения 76ch.


07.11.2026: добавлено действие «Создать статью» по полной исправленной расшифровке. Один запрос выбранной модели, отдельный результат с подписью «Статья», общий редактор и экспорт текущего текста в Markdown/HTML; существующие конспекты не заменяются. Нет выбора длины и автоматического перевода реплик. Backend закрепляет result_kind=article, input=speech, strategy=whole и инструкцию статьи; превышение контекста останавливает запуск без обрезания или скрытого разбиения. Многошаговая статья из длинной лекции отложена: https://github.com/IavnFGV/video-descriptor/issues/9.


07.11.2026: «Материал модели» убран из основной панели встроенного редактора. «Оригинальный ответ модели» находится в «Действия с конспектом» рядом с удалением; основные режимы — чтение и редактирование. Используется прежний переключатель model внутри iframe, без перезагрузки и потери несохранённых правок. Standalone отчёт сохраняет прямой доступ под новым названием.

08.11.2026: verify_release.py adds flushed progress reporting only; extraction retains the exact ZIP manifest check, SHA256 assertions and isolated smoke lifecycle. Hardware and installer tests remain explicit opt-ins. Original UI baseline is unchanged; file-specific review recorded in migrations/main.json.

08.11.2026: build/verification scratch cleans itself after success and failure. Temporary nested logs are disposable; final JSON and published packages remain outside scratch. Release version 0.8.28; no UI handler or API change.

Historical packaging decision, 08.11.2026: the CachedComponents installer was a full
offline package preserving AppId, process consent guard and settings, not an
update-only installer. Domestic/CachedComponents builders were removed on 12.11.2026;
this is retained design history, not a supported profile or restoration instruction.
Only the standard profile remains; existing private bundles must not be published.


09.11.2026: добавлен LM Studio в существующие provider selects и отдельные поля подключения (local URL/model/optional password token). Основные IDs, handlers, routes, revision/dirty guards сохранены; desktop использует существующий `/api/construction-models?provider=lmstudio`. Список моделей — только проверка доступности сервера, генерация проверяется при обработке. Контекст/устройство загружаемой модели настраиваются в LM Studio; авто-контекст требует метаданных фактически загруженного instance. Новых CSS и массовой миграции интерфейса нет.

09.11.2026: readonly footer показывает version + номер билда из BUILD. Существующие handlers, API routes, revision/dirty guards сохранены; в health/doctor добавлено числовое поле build без новых endpoints.

## Вкладки настроек — 12.11.2026

Разделы «Настройки AI» показаны вкладками, а не одной
длинной страницей. Общий `desktop-shell.js` строит tablist: `button role=tab`,
`aria-selected`/`aria-controls`, `role=tabpanel` у существующих разделов
`details/summary`, один `tabIndex=0`, Left/Right/Home/End. Одновременно виден
только один раздел; остальные скрыты через `hidden`, их ID, обработчики, формы и
API не меняются. Вкладки: «Функции и подготовка», «Распознавание речи»,
«Локальный AI», «Облачный AI (Gemini)», «Участники», «Папки хранения»,
«Дополнительно». Блок выбора функций и подготовки больше не висит отдельной
карточкой над вкладками, а является первой вкладкой; его прогресс и ошибка
дополнительно видны меткой на вкладке. Добавлены только ID панелей:
`setup-preparation`, `setup-local-models`, `setup-cloud`, `setup-participants`,
`setup-storage`, `setup-extra`. Поле неактивной вкладки перед фокусом раскрывает
свою панель (`desktopSettingsShow`), поэтому переходы из формы подготовки,
конспекта и перевода работают без ручного открытия раздела. Прогресс, ошибки,
остановка подготовки и проверка статуса остаются доступны.

## Вкладки материала — 10.11.2026

Owner-requested Конспект/Статья: additive material-tab-notes/material-tab-article и
material-panel; все прежние IDs/API остаются. Выбор версии независим от выбранной речи;
dirty editor блокирует переход и сохраняет DOM/frame/Undo/revision. Пустой explicit
independent report не подменяется snapshot report другого kind. Вкладки не вызывают
генерацию; create actions используют прежние construction handlers. Keyboard и
responsive browser regressions: scripts/verify-recording-ui.py --material-tabs-only
и --material-tabs-empty; старый release UI harness также проверяется локально.

11.11.2026 external-Ollama polish: прежние IDs/API/handlers сохранены. Test Model
показывает aria-busy и текущую проверку, блокирует endpoint/model на её время.
При cancel_requested кнопка явно сообщает ожидание ответа/таймаута и не допускает
повторной отмены; indeterminate progress и polling существующие. Генерация только
по явному действию, discovery/refresh/save её не вызывают.


11.11.2026: Milestone 1, единая форма Ollama / LM Studio в существующих
настройках. Исторические `ollama-form`, `ollama-service-url`, `ollama-model`,
`ollama-use-connection`, `ollama-refresh`, `ollama-test`, `ollama-feedback` и
`ollama-guide` теперь обслуживают оба провайдера. Отдельные LM Studio form/URL/model/
status/test handlers и панели удалены; optional password token показывается только
для LM Studio. Общая инструкция меняется вместе с провайдером. Выбор Ollama для
конспекта сохранён; конспект/статья LM Studio используют прежний отдельный выбор.
Endpoint/model и черновик токена изолированы по провайдерам; выбор модели привязан
к endpoint. Каждый новый discovery получает свежие `/api/tags` или `/v1/models`;
сохранённая модель восстанавливается только при наличии в ответе сервера. Ошибка,
пустой/неверный inventory и исчезнувшая модель не приводят к скрытой подстановке.
Счётчик запроса и provider/endpoint/model guards отсекают устаревшие результаты,
включая verification. Discovery/save не запускают генерацию. Test Model использует
существующий Ollama worker либо action=verify на `/api/translation-settings` для
LM Studio (повторный inventory перед генерацией); HTTP audit и action_history
содержат начало/результат/ошибку без токенов или текста запросов. CSS, маршруты,
очередь, revision/dirty guards и release inputs сохранены.


11.11.2026: удалены obsolete `ollama-task` и `local-task-field`
из общей формы LLM. Save и Test Model передают task=translation в прежний Ollama API,
сохраняя общий provider/model вместо legacy notes-settings. Общий выбор используется
переводом/конспектами/статьями по умолчанию; явные настройки конкретного задания,
legacy API совместимость, prompts, snapshot/revision/dirty guards сохранены.

## Объединение участников — 11.12.2026

В «Участники…» (`#speaker-settings`) у каждого участника с репликами, кроме «Участник не указан»,
есть тихая compact-кнопка «Объединить с…» (`[data-merge-speaker]`, `aria-label` с именем) рядом
с полем имени (`.speaker-name-row`). `window.mergeSpeakers` (`speech-edit.js`) открывает
native `<dialog class="vd-dialog">` (`aria-labelledby`, showModal): выбор участника-получателя
(`[data-merge-target]`, без самого участника, включая «Участник не указан»), текст о числе
переносимых реплик, «Отмена» (получает фокус; Escape закрывает) и «Объединить». Пока идёт
сохранение, диалог не закрывается; ошибка остаётся в `[data-merge-status]`. Перед открытием
действует `mayLeaveQuickReply`, при открытой правке реплики диалог не открывается.
Сохранение — один `/api/speech-edit action=merge_speakers` с `edit_revision` и одним шагом ↶/↷
(история хранит снимок до и после; `restore` передаёт `hidden_speakers`). Меняется только `speaker`
реплик: id, время (в т. ч. `end=-1`), текст и переводы остаются. После сохранения список,
шкала участников и цвета (`window.speakerTones`) считаются по `speaker_options` без
присоединённого участника, «Абзацы» (`data-same-speaker`) склеивают ставшие соседними реплики
одного участника. Имя присоединённого участника остаётся в `speaker_names`, чтобы ↶ вернула его.
Форма «Переименовать во всех репликах» отправляет `speaker_names` вместе с сохранёнными именами.

## Сомнительные фрагменты — 11.12.2026

`#suspicious-nav` (`role=group`, «Сомнительные фрагменты») находится в `.subtitle-tools` рядом со
счётчиком реплик и скрыт, пока сомнительных нет. Состав: `↑` `#suspicious-prev`, `#suspicious-count`
(`role=status`, «N сомнительных», «1 сомнительный»), `↓` `#suspicious-next`; кнопки с `aria-label`
«Предыдущий / Следующий сомнительный фрагмент». Сомнительны только: реплики снимка с `end < 0`
(настоящего конца нет, `data-suspicious` на `.utterance`), реплики из `snapshot.repeated` (сервер нашёл
повтор одной фразы; тот же `data-suspicious` и `.vd-status[data-tone=warning]` «Возможен повтор») и ожидающие участки без таймкодов
(`snapshot.unresolved`, `[data-gap-id]`). Другие эвристики не применяются. Переход идёт по порядку на
странице (по времени начала) по кругу; без текущего фрагмента начинается от позиции видео. Он прокручивает
список к строке, отмечает её классом `.current`, переводит на неё фокус (`tabindex=-1`) и вызывает
`recordingUI.pauseLink()`, как ручная прокрутка. Позиция видео, время, текст и данные не меняются,
конец не вычисляется. Перед переходом действует `mayLeaveQuickReply` (открытая правка реплики с
несохранённым текстом спрашивает подтверждение). Сочетания F8 / Shift+F8 (без Ctrl/Alt/Meta, при
закрытых модальных dialog) не пересекаются с `playback.js` (Ctrl+…) и `find-replace.js` (Ctrl+F/H, F3);
они перечислены в «Справка → Сочетания клавиш», раздел «Проверка расшифровки». `.current` у реплики —
та же мягкая заливка, что у активной (`.utterance.current::before`).

## Мои заметки к фрагментам — 14.12.2026

`fragment-notes.js` (только `/create`, после `find-replace.js`) добавляет заметки и закладки пользователя.
Это не конспект: свой файл, API и список; в расшифровку, отчёты и экспорт они не попадают.

- Действие «Заметка» (`#fragment-note-action`, `aria-keyshortcuts=F9`) появляется у выделения после
  отпускания указателя. Выделение внутри реплики по-прежнему открывает поле правки с тем же фрагментом,
  и действие стоит под полем; выделение через несколько реплик поле не открывает. В цитату входит только
  `.subtitle-original` показанных реплик: без времени, участника и перевода. Без выделения действия нет.
- F9 (без модификаторов, при видимой готовой расшифровке и без модальных dialog) работает и в поле реплики:
  выделенный фрагмент, иначе вся реплика в фокусе, иначе реплика на позиции видео.
- Открытая правка реплики сначала сохраняется, как при уходе из поля (`settleReplyEdit`). Если сохранить
  не удалось, диалог не открывается, текст правки остаётся.
- Диалог `.fragment-note-dialog`: время начала реплики, цитата, поле текста, «Сохранить» (Ctrl+Enter),
  «Отмена». Пустой текст — закладка. Несохранённый текст защищён `confirmDiscard`, `beforeunload`,
  переходами оболочки (`fragmentNotes.mayLeave()`) и Back/Forward (`fragmentNotes.dirty()`).
- `#fragment-notes-open` в `.subtitle-tools` — значок закладки с числом, имя «Мои заметки: N»,
  `aria-expanded`. Панель `#fragment-notes` стоит между тулбаром и репликами; Escape и «Закрыть»
  возвращают фокус на кнопку. Список упорядочен по времени, прокручивается внутри панели.
- Переход `recordingUI.showReply(reply,time)` ставит плеер на сохранённое начало реплики, не запуская его,
  и показывает реплику (тот же путь использует переход из поиска по записям).
- «Устарела»: цитаты нет на прежнем месте показанной расшифровки. Заметка, цитата и время остаются, переход
  идёт по времени. Список перечитывается при смене версии и `speech_edit_revision`; возврат текста снимает
  отметку. Отметку вычисляет сервер, в файл она не пишется.
- Конфликт (409): введённый текст остаётся, список обновляется; если та же заметка изменена в другом
  окне, её текущий текст показан до повторного «Сохранить». Удаление подтверждается, фокус на «Отмена».
- Текст и цитаты не пишутся в `localStorage`, `sessionStorage`, консоль и журналы.

API и хранение — в [архитектуре Windows](../docs/architecture-windows.md), раздел «Заметки к фрагментам».
