# Eternity Driver Station — iOS (iPhone 7 Plus / TrollStore)

Нативное UIKit-приложение для iPhone 7 Plus (iOS 14.0+, `arm64`), повторяющее функциональность Rust-станции (`station/`), но оптимизированное под экран 5.5" (`414×736` / `736×414`) и без вывода камеры (только логи).

## Возможности
- Нативный TCP-клиент на POSIX-сокетах: `HEARTBEAT` каждые 250 мс (watchdog 500 мс), статус робота (`IDLE` / `INITIALIZED` / `RUNNING`), индикация пинга (мс) и геймпадов `D1` / `D2`.
- Выбор программ (`GET_LIST`) с разделением на `Автоном` и `Ручной`, полный цикл `INIT` → `GO` → `STOP` + таймер периода (30с / 120с) + `auto_init_teleop_after_auto`.
- Только логи (`LOGS:<offset>`): цветовая подсветка, автоскролл, очистка, ограничение буфера до 1500 строк.
- Адаптивный интерфейс для **портретной** и **альбомной** ориентаций iPhone 7 Plus без наползания элементов; круглая кнопка ~2.5 см с автоограничением под сцену.
- Встроенный редактор `Documents/config.json` (доступен и через «Файлы» / Filza) с валидацией и форматированием JSON.
- Управление Bluetooth-геймпадами на роботе (`BT_SCAN` / `BT_PAIR`).
- Запрет автоблокировки экрана (`isIdleTimerDisabled = true`) во время работы станции.

## Сборка `.ipa` через GitHub Actions
Workflow: `.github/workflows/build-ios-ipa.yml`.
1. Запушьте изменения (`station-ios/` и `.github/workflows/build-ios-ipa.yml`) в GitHub.
2. Откройте вкладку **Actions** → **Build EternityDS iOS IPA (TrollStore)** → **Run workflow** (или дождитесь автосборки после push).
3. Скачайте артефакт **`EternityDS-iOS-TrollStore`**, внутри будет `EternityDS-iOS-TrollStore.ipa`.
4. Откройте `.ipa` через **TrollStore** на iPhone 7 Plus и нажмите **Install**.
