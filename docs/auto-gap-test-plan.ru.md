# План автотестов для первой группы gaps

Исходный план от 2026-10-14.

Авторизованный объём этой задачи: подготовить и сохранить план. Этот документ не разрешает реализацию, изменение утверждённой семантики, закрытие gaps, commit или push.

## Результат этапа 1

**Семантическая приёмка:** владелец проекта принял изменения 2026-11-29.

| Gap | Статус | Подтверждённая проверка |
| --- | --- | --- |
| `GAP-006` | Закрыт | `task` и `instructions` проходят проверку на непустые строки, содержимое корректного промпта сохраняется. |
| `GAP-008` | Закрыт | Обе версии settings отклоняют `proofreading_rules` с указанием пути. Строгая проверка неизвестных ключей закреплена в `spec://proofreader/DESKTOP-ASSISTANT#PR-168`. |
| `GAP-009` | Закрыт | Поля операционной настройки в профиле отклоняются с указанием поля. |
| `GAP-020` | Закрыт | Для версии 1 проверены обязательные и неизвестные ключи `settings.context`. |

Эти четыре записи уже сняты с открытого списка и baseline в [реестре проверок](../specs/verification.toml).

## Основа и объём

Исходная ревизия: `e74600e9db39c6effee053cf943ceb35a2d4f1f4`, ветка `main`. Отпечаток входов до добавления этого документа: `a90d1d784dbcfb45b6af6adcf73d37f79e9912a3f15f918694a543d5aab81aa4`.

Канонические требования находятся в `specs/modules/proofreader/DESKTOP-ASSISTANT.md`; связи, baseline и gaps — в `specs/verification.toml`. Правила связей и закрытия: `specs/SPEC-PROTOCOL.md`, раздел `atomic-requirements`; продуктовая граница тестирования: `spec://proofreader/DESKTOP-ASSISTANT#testability`.

План включает ровно 14 открытых записей с `missing = "auto"`: GAP-001, GAP-002, GAP-003, GAP-004, GAP-006, GAP-008, GAP-009, GAP-020, GAP-026, GAP-027, GAP-037, GAP-038, GAP-042, GAP-052. Остальные 49 gaps остаются вне объёма.

Для GAP-003 и GAP-004 метод требований — `mixed`: устранение отсутствующей автоматической проверки не заменяет результаты MAN-PR-011 и MAN-PR-012. Весь текущий manual backlog остаётся самостоятельной задачей.

## Общие правила реализации

- Использовать существующие uv, локальную `.venv`, pytest, PowerShell и AutoHotkey v2; новые зависимости не планируются.
- Добавлять `pytest.mark.spec` с полным адресом на функцию или соответствующий параметр. Не переносить маркировку на модуль/класс и не помечать одним требованием случаи с другими assertions.
- Проверять наблюдаемый результат, ошибки и побочные эффекты. Проверка наличия строки в исходнике не заменяет динамический сценарий, если Verification требует запуска.
- Unit/component-тесты используют временные файлы и fake provider/native API; реальный API и настоящие credential sources не вызываются.
- Windows/AHK-тесты запускаются последовательно в интерактивной сессии. Сохранить и восстановить clipboard, закрывать только созданные тестом процессы/окна, использовать тайм-ауты и handshake вместо фиксированных долгих задержек.
- `SKIP`, `NOT_RUN`, `XFAIL` и устаревший PASS не дают основания удалить gap. Недоступный AHK/desktop оставляет соответствующие записи открытыми.
- Если тест выявит несоответствие, сначала зафиксировать точное расхождение. Минимальное исправление в рамках текущего контракта потребует объёма задачи на реализацию; неоднозначность или новая семантика — решения Project owner. Не расширять baseline для обхода ошибки.

## План по каждому gap

### GAP-001 — Изоляция после сбоя или отмены

Требование: `spec://proofreader/DESKTOP-ASSISTANT#PR-006`.

Файл: расширить `tests/component/test_workflow.py`.

Изменения:

1. Создать последовательный fake provider, сохраняющий глубокую копию каждого запроса и возвращающий заранее заданные результаты/ошибки.
2. Выполнить успешную операцию A, затем другую операцию B с иными текстом, профилем и контекстом, затем повторить A с теми же объектами настроек/профиля.
3. Параметризовать B: provider failure, ошибка нормализации ответа, отмена, представленная исключением на существующей provider-границе. Не добавлять новую пользовательскую команду отмены.
4. Для отмены проверять распространение выбранного исключения и возможность следующей операции; не предполагать логирование исключений, не охваченных текущим обработчиком workflow.

Assertions: запросы A до/после совпадают целиком; данные B не появляются в последующем A; профиль, контекст и настройки не мутированы; последняя операция успешно нормализована. Сравнивать логический запрос, а не текст модели или timestamps.

Закрытие: все ветви PASS, assertions проверены на чувствительность к переносу предыдущего input; добавить адрес на каждый относящийся к нему параметр и удалить только GAP-001 с его baseline allowance.

### GAP-002 — Независимость профиля от захвата

Требование: `spec://proofreader/DESKTOP-ASSISTANT#PR-009`.

Файлы: новый `tests/component/test_capture_independence.py`; использовать реальные `load_profile` и `build_request`.

Изменения:

1. Записать временный profiles document и загрузить один и тот же профиль без AHK.
2. Получить одинаковый синтетический текст из двух тестовых источников: непосредственная строка и альтернативный fake capture adapter с методом, возвращающим текст. Не вводить production capture API.
3. Построить запросы с одинаковыми нормализованными context/settings. Сделать Windows automation недоступной на время этих вызовов.

Assertions: загруженный профиль и его инструкции идентичны; оба запроса одинаковы; выбранный способ получения текста не добавляет полей/ветвлений в профиль; ни AHK, ни clipboard не вызываются.

Закрытие: PASS обоих способов захвата и корректная связь с требованием; удалить GAP-002 и allowance.

### GAP-003 — Фактический запуск direct и #Include

Требование: `spec://proofreader/DESKTOP-ASSISTANT#PR-011`.

Файлы: новый `tests/windows/test_entry_modes.py` и общий тестовый helper для него и GAP-004/GAP-052.

Изменения:

1. В `tmp_path` собрать scratch layout с неизменёнными копиями production AHK entry point и нужных PowerShell scripts, временными settings/profiles и отдельным логом.
2. Поставить fake `uv.cmd` только в PATH дочерних тестовых процессов. Dispatcher запускает настоящий source-check и настоящий CLI через Python текущего uv-окружения; для CLI подменяет resolver и provider тестовыми реализациями. Никакого сетевого вызова или чтения credentials.
3. Для direct запустить сам `.ahk`; для included mode — внешний host с `#Include`, без дублирования внутренних глобальных переменных и bootstrap. Host и working directory разместить вне scratch project.
4. Контроллер должен дождаться готовности процесса, активировать принадлежащий тесту editor window и отправить настоящую комбинацию горячих клавиш.

Assertions: оба процесса работают без startup errors; зарегистрированная клавиша приводит к одному успешному backend invocation; конфигурация и backend разрешаются из scratch project; отсутствуют зависшие процессы/окна после cleanup. Прямой вызов `Invoke()` вместо клавиши не считается достаточным.

Закрытие: оба параметра entry mode PASS на Windows с AHK v2; удалить GAP-003/allowance. MAN-PR-011 остаётся отдельной ручной проверкой.

### GAP-004 — Эквивалентность поведения entry modes

Требование: `spec://proofreader/DESKTOP-ASSISTANT#PR-012`.

Файл: `tests/windows/test_entry_modes.py`; зависит от helper GAP-003.

Изменения:

1. Для каждого entry mode выполнить обе shipped hotkeys с Unicode/multiline выделением и clipboard sentinel.
2. Проверить успешный `show_full`, успешный `copy_final`, process exclusion, title exclusion, недоступное выделение и отказ fake backend.
3. Source-check, capture, wrapper и CLI должны исполняться реально. Fake допускается только на внешних credential/provider границах; UI создаётся production presentation-кодом.
4. Контроллер читать содержимое result fields/диалога средствами Windows/Tk/AHK, а не через проверку исходника. Для process exclusion использовать фактическое имя тестового editor process, не устанавливать KeePass.

Assertions: одинаковые action/profile и выбранный текст; по одному backend invocation на успех; одинаковые normalized поля результата; `show_full` сохраняет sentinel, `copy_final` оставляет только final_text; exclusion не запускает backend, не вызывает copy и сохраняет sentinel; видны соответствующие уведомления/ошибки. Сравнение modes исключает PID, временные пути и timestamps. Перед каждым случаем очищать только тестовые observation logs.

Закрытие: полная матрица mode × scenario PASS с фактическими assertions для всех перечисленных границ; удалить GAP-004/allowance. Читаемость UI и реальная application matrix остаются в MAN-PR-012 и связанных ручных сценариях.

### GAP-006 — Непустые task и instructions

Требование: `spec://proofreader/DESKTOP-ASSISTANT#PR-018`.

Файл: `tests/unit/test_config.py`.

Изменения: параметризовать оба поля временного valid profile значениями `""`, whitespace-only, `None`, boolean, integer, array, object. Добавить положительные случаи непустых строк, включая multiline instructions и сохранение их содержания. Отсутствующие поля относятся к другому gap и не подменяют эту матрицу.

Assertions: отрицательные случаи дают `ConfigurationError` с точным путём поля; положительные загружаются и сохраняются без изменения prompt.

Закрытие: обе матрицы PASS; удалить GAP-006/allowance.

### GAP-008 — Языковая политика вне settings

Требование: `spec://proofreader/DESKTOP-ASSISTANT#PR-021`.

Файл: `tests/unit/test_config.py`; возможный затронутый код после обнаружения дефекта — `src/proofread_it/config/loader.py`.

Изменения:

1. Параметризовать settings schema versions 1/2. Проверить valid settings и отрицательные примеры языковой политики на корневом уровне: instructions, editing/output policy, tone/register guidance. Названия тестовых полей — примеры нарушения обязанности, а не утверждённое расширение схемы.
2. Для положительного случая оставить языковую политику в profile; operational document должен успешно загружаться независимо от её содержания.
3. Наблюдение на момент составления плана: `load_settings` проверяет вложенные схемы, но не ограничивает набор корневых ключей. Ожидается, что новые отрицательные случаи выявят пропуск проверки; результат пока UNKNOWN, тесты не выполнены.
4. При провале предложить минимальное исправление запрета языковой политики. Не вводить строгий whitelist всех root keys без проверки разрешённых extension points и необходимой decision authority: это более широкое изменение формата.

Assertions: запрещённая языковая политика отклоняется с понятным путём поля; valid operational settings принимаются; prompt загружается из profiles.

Закрытие: PASS после согласованного исправления, если оно требуется, и семантической проверки достаточности запрета; удалить GAP-008/allowance. Если точный контракт запрета неоднозначен, сохранить gap и адресное REVIEW, а не объявлять его закрытым.

### GAP-009 — Операционные механизмы вне profiles

Требование: `spec://proofreader/DESKTOP-ASSISTANT#PR-022`.

Файл: `tests/unit/test_config.py`.

Изменения: в отдельные valid profile objects добавить по одному полю для capture, credential, concurrency, paths и logging. Выбирать representative keys и значения с явной операционной семантикой; дополнительно проверить valid profile рядом с отдельными settings.

Assertions: каждое лишнее поле отклоняется `ConfigurationError`, путь указывает на profile и его поле; valid profile не меняется при изменении операционных настроек.

Закрытие: все категории PASS; удалить GAP-009/allowance. Существующий случай лишнего `temperature` не заменяет перечисленные категории.

### GAP-020 — Точная legacy context-схема

Требование: `spec://proofreader/DESKTOP-ASSISTANT#PR-044`.

Файл: `tests/unit/test_config.py`.

Изменения: для schema version 1 принять context ровно с `fields` и `exclusions`; по отдельности удалить каждый обязательный ключ и добавить неизвестный ключ, например старую clipboard/UI policy либо произвольный extra. Проверять форму объекта отдельно от типов содержимого списков, относящихся к другим gaps.

Assertions: positive case загружается; missing/extra дают точный путь `settings.context.<field>`; неизвестный ключ не игнорируется.

Закрытие: positive/missing/extra PASS; удалить GAP-020/allowance.

### GAP-026 — Освобождение native allocation

Требование: `spec://proofreader/DESKTOP-ASSISTANT#PR-065`.

Файл: новый `tests/unit/test_native_credentials.py`; production-код — `Win32CredentialApi` в `src/proofread_it/providers/credentials.py`.

Изменения:

1. Подменить загрузку DLL fake library с callables `CredReadW`, `CredWriteW`, `CredDeleteW`, `CredFree`; вызвать настоящий constructor и production `read_blob`, а не FakeNativeCredentialApi верхнего уровня.
2. Fake успешного чтения передаёт устойчивый ctypes buffer/credential pointer, живущий до конца вызова. Проверить успешную копию байтов.
3. Поднять исключение при копировании данных после успешного native read; проверить finally cleanup.
4. Передать malformed UTF-16 через настоящий `WindowsCredentialStore.read` и fake DLL: ошибка декодирования возникает уже после возврата/освобождения native buffer.
5. Native-read failure без возвращённого выделенного буфера должен давать `CredentialError` и не освобождать NULL/несуществующее allocation. Не вызывать `CredFree` только ради счётчика; отслеживать фактическое владение буфером.

Assertions: каждый успешно возвращённый native buffer освобождён ровно один раз с тем же pointer; копирование/декодирование не обходят cleanup; на отказе без allocation — ноль освобождений; ошибка не содержит sentinel secret. Реальная DLL не вызывается ни в одном случае.

Закрытие: все outcome branches PASS; удалить GAP-026/allowance.

### GAP-027 — Persistence в native write

Требование: `spec://proofreader/DESKTOP-ASSISTANT#PR-066`.

Файлы: `tests/unit/test_native_credentials.py`, при необходимости расширить `tests/unit/test_credential_cli.py`; использовать fake DLL из GAP-026.

Изменения: выполнить команду `credential_cli.main(..., action=set)` с временными manager settings, injected prompt и настоящим `WindowsCredentialStore` поверх production Win32 adapter/fake DLL. В callback `CredWriteW` снять snapshot структуры до завершения вызова, когда blob buffer ещё жив.

Assertions: ровно один native write; `Persist` соответствует документированному `CRED_PERSIST_LOCAL_MACHINE` (2), а не другой persistence; generic type, нужный target, username label и UTF-16 blob переданы корректно; flags равны 0; настоящий Credential Manager не изменён. Expected persistence задавать независимо от private production constant, чтобы обнаружить ошибку константы.

Закрытие: command → store → native write PASS; удалить GAP-027/allowance. Не требуется opt-in native-store round trip для этого unit-теста.

### GAP-037 — Builder использует только переданные входы

Требование: `spec://proofreader/DESKTOP-ASSISTANT#PR-100`.

Файл: `tests/unit/test_request_builder.py`.

Изменения:

1. Подготовить text/profile/normalized context/settings до установки guards, чтобы не запрещать законное чтение конфигурации за пределами builder.
2. На время одного `build_request` установить fail-fast guards на локальные чтения файлов/конфигурации, credential resolver, environment reads и внешний provider access, доступные по соответствующим границам модулей.
3. Снять guards до работы pytest/reporting. Дополнительно сравнить входы до/после; менять cwd/environment между вызовами, сохраняя переданные входы.

Assertions: запрос построен из переданных значений, guard calls равны нулю; входы не изменены; независимые локальные состояния не меняют логический запрос. В описании теста назвать конкретные перехваченные границы; не заявлять доказательство всех возможных I/O только по одному monkeypatch.

Закрытие: guarded execution и сравнение PASS плюс обзор builder на скрытые чтения; удалить GAP-037/allowance.

### GAP-038 — Только разрешённые dynamic данные

Требование: `spec://proofreader/DESKTOP-ASSISTANT#PR-102`.

Файл: `tests/unit/test_request_builder.py`.

Изменения: расширить существующий exact-request test маркировкой, если assertions достаточны, и добавить отдельные параметры для пустого, частичного и полного context intersection. Заполнить остальные profile/settings поля узнаваемыми контрольными значениями; проверить неизвестные context keys, включая попытку передать note через существующий интерфейс.

Assertions: десериализованный dynamic object имеет ровно `selected_text` и `source_context`; source_context имеет только разрешённый intersection; profile instructions, credential settings, paths и notes не попадают в dynamic input; неизвестные context fields отклоняются. Не добавлять post-MVP note API.

Закрытие: exact dynamic schema и negative cases PASS; удалить GAP-038/allowance.

### GAP-042 — Корректность без caching

Требование: `spec://proofreader/DESKTOP-ASSISTANT#PR-115`.

Файл: `tests/component/test_workflow.py`; при необходимости helper существующего fake provider.

Изменения: выполнить две одинаковые операции через независимые fake-provider instances без cache и предыдущих response IDs; затем другую операцию с тем же profile и новым текстом. Каждый fake возвращает самостоятельно заданный valid response.

Assertions: первые запросы полностью совпадают; во всех трёх запросах стабильные instructions/output-contract части одинаковы; dynamic часть третьего отличается ожидаемо; каждый provider реально вызван и каждый результат нормализован независимо. Не требовать cached-token metadata и одинакового model wording; проверить также неизменность входных объектов.

Закрытие: независимое выполнение без cache и стабильные prefixes PASS; удалить GAP-042/allowance.

### GAP-052 — Hotkey routing не требуется в settings

Требование: `spec://proofreader/DESKTOP-ASSISTANT#PR-129`.

Файлы: `tests/unit/test_config.py`, `tests/windows/test_entry_modes.py`; использовать helper GAP-003.

Изменения:

1. Загрузить valid settings versions 1/2 без hotkey/binding/action-routing полей; assert успешную загрузку.
2. В scratch Windows project использовать такой settings document и неизменённые production AHK declarations. Послать обе реальные hotkeys и наблюдать routing в dispatcher/CLI events.
3. Оставить проверки default profile в пределах существующего контракта; не вводить runtime binding configuration.

Assertions: settings принимаются без routing; обе клавиши реально приводят к ожидаемым action; регистрация/маршрутизация взяты из AHK declarations. Одного успешного `load_settings` недостаточно для полного Verification.

Закрытие: unit + обе Windows actions PASS; удалить GAP-052/allowance.

## Порядок и команды проверки

Каждый блок выполняется последовательно одним writer. Общие helpers можно разделять, но gap закрывается только после собственного Verification. Предлагаемый порядок:

1. Config: GAP-006, GAP-008, GAP-009, GAP-020. Сначала прояснить обнаруженный пропуск root validation GAP-008.
2. Native adapter: GAP-026, GAP-027.
3. Core/workflow: GAP-002, GAP-037, GAP-038, GAP-001, GAP-042.
4. Windows helper и entry modes: GAP-003, затем GAP-004 и GAP-052.

Команды ниже предназначены для будущей реализации и не являются результатами выполнения плана. Запускать после появления соответствующих новых файлов. Focused reports писать отдельно от полного отчёта, чтобы не заменять его частичным прогоном.

```powershell
uv run --no-sync pytest -q -p no:cacheprovider tests/unit/test_config.py --spec-report artifacts/spec-traceability-config
uv run --no-sync pytest -q -p no:cacheprovider tests/unit/test_native_credentials.py tests/unit/test_credential_cli.py --spec-report artifacts/spec-traceability-native
uv run --no-sync pytest -q -p no:cacheprovider tests/unit/test_request_builder.py tests/component/test_workflow.py tests/component/test_capture_independence.py --spec-report artifacts/spec-traceability-core
uv run --no-sync pytest -q -p no:cacheprovider tests/windows/test_entry_modes.py --spec-report artifacts/spec-traceability-windows
uv run --no-sync python -m tools.spec_traceability check
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\check.ps1
```

Для Windows блока требуется доступная интерактивная Windows/AHK v2 среда. PASS helpers без запуска фактических hotkeys не считается PASS целевого сценария. При timeout собрать безопасные test logs и завершить только дочерние процессы fixture.

## Обновление реестра и готовность

После каждого успешно проверенного gap:

1. Проверить соответствие assertions его полному canonical address и текущему Verification.
2. Удалить ровно его `[[gaps]]` и `[[baseline]]` записи из `specs/verification.toml` в одном согласованном изменении; не расширять allowances и не менять требования под тест.
3. Сохранить остальные gaps, manual_cases и результаты; не переносить исторический PASS на новый fingerprint.
4. Пересобрать inventory/report. После итогового удаления allowances выполнить полный `scripts/check.ps1`, который создаёт свежий полный run/report на финальном состоянии.
5. Записать exact commands/results, HEAD/input fingerprint, ограничения и remaining manual acceptance в `specs/WAL.md` по его протоколу.

Ожидаемая конечная граница автоматической части: все 14 целевых gaps отсутствуют в open registry/baseline; оставшиеся 49 сохранены; все новые cases действительно PASS, links валидны, полный offline suite/Ruff/mypy/diff-check пройдены. Количество collected cases заранее не фиксируется.

Ручная приёмка требований с `mixed` и семантическое принятие изменения владельцем остаются отдельными фактами. Пока требуемое принятие не состоялось, использовать `AWAITING_HUMAN_REVIEW`, а не объявлять продукт принятой версией на основании тестов.

Добавление этого документа изменяет общий input fingerprint: прежние product run/report относятся к исходной ревизии входов и станут STALE на изменённом checkout. Для подготовки самого плана достаточно проверки адресов/полноты 14 записей и `git diff --check`; продуктовые тесты в рамках планирования не запускаются и gaps не закрываются.
