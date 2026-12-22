"""Human-facing console strings. The protocol, commands and tool IDs stay stable."""
from __future__ import annotations

from functools import lru_cache
from types import MappingProxyType
import unicodedata


EN: dict[str, str] = {
    'desktop.workspace': 'Agent workspace',
    'desktop.available': 'Available tools',
    'desktop.localonly': 'Local only',
    'desktop.connection_hint': 'Connect to inspect the tools exposed by this profile.',
    'desktop.session': 'Session',
    'desktop.connected': 'Connected',
    'desktop.disconnected': 'Not connected',
    'desktop.close': 'Close window',
    'desktop.dark': 'Dark',
    'desktop.light': 'Light',
    'desktop.minimize': 'Minimize',
    'desktop.pin': 'Always on top',
    'desktop.time': 'Time',
    'desktop.value': 'Value',
    'desktop.connect_confirm': 'Connect this local MCP profile?',

    'desktop.overview': 'Overview',
    'desktop.activity': 'Activity',
    'desktop.profile': 'Tool profile',
    'desktop.catalog_desc': 'Browse the tools available to agents. Browsing never runs a tool.',
    'desktop.overview_desc': 'Manage the local connection between your computer and your agent.',
    'desktop.settings_desc': 'Changes apply to new sessions.',
    'desktop.diag_desc': 'Check local configuration without capturing your screen or sending input.',
    'desktop.activity_desc': 'Recent local actions. Arguments and private content are omitted.',
    'desktop.no_events': 'No activity yet',
    'desktop.save': 'Save changes',
    'desktop.saved': 'Changes saved',
    'desktop.refresh': 'Refresh',
    'desktop.check': 'Run checks',
    'desktop.ready': 'Ready',
    'desktop.idle': 'Idle',
    'desktop.category': 'Category',
    'desktop.access': 'Access',
    'desktop.all': 'All categories',
    'desktop.recent': 'Recent activity',
    'desktop.consent': 'Confirmation',
    'desktop.inspect': 'Inspect tools',
    'desktop.environment': 'Environment',
    'desktop.connection': 'Core connection',
    'desktop.profile_hint': 'Choose which tools the next agent session may discover.',
    'desktop.mode_hint': 'Manage permissions in your local configuration.',
    'desktop.settings_note': 'Nothing runs when this window opens.',
    'desktop.ok': 'OK',
    'desktop.issue': 'Check',
    'desktop.started': 'Started',
    'desktop.finished': 'Finished',
    'desktop.stop_confirm': 'Stop this AiPC Core?',
    'desktop.no_result': 'Select a tool to see its signature.',

    # главный пункт заголовка
    "title.main": "AiPC by SYSIK",
    "tui.search": "Search", "tui.no_matches": "No matches", "tui.help": "Help",
    "tui.back": "Back", "tui.core": "Core", "tui.shortcuts": "Keyboard shortcuts",
    "tui.actions": "Actions",
    "tui.catalog": "Tool catalog", "tui.arguments": "Arguments",
    # главное меню
    "menu.run": "Launch AiPC-Core",
    "menu.run.hint": "background server, IDE-style handshake",
    "menu.stop": "Stop",
    "menu.stop.hint": "only our own process",
    "menu.status": "Status & self-test",
    "menu.status.hint": "screen, mouse, terminal, MCP",
    "menu.doctor": "Diagnostics",
    "menu.doctor.hint": "install, PATH, IDE configs",
    "menu.update": "Check updates",
    "menu.update.hint": "compare with GitHub releases",
    "menu.setup": "Setup",
    "menu.setup.hint": "mode, IDE, browser, SSH",
    "menu.service": "Service",
    "menu.service.hint": "reinstall, MCP, reset",
    "menu.logs": "Logs",
    "menu.logs.hint": "last 20 lines of audit.log",
    "menu.exit": "Exit",
    "menu.exit.hint": "close the menu",
    # сервисное меню
    "title.service": "Service",
    "service.reinstall": "Reinstall self + MCP (admin)",
    "service.reinstall.hint": "copy, PATH, configs",
    "service.mcp": "Reconfigure MCP in all IDEs",
    "service.mcp.hint": "no admin needed",
    "service.kill": "Stop Core (kill)",
    "service.kill.hint": "by PID file, others untouched",
    "service.where": "Check: where am I / admin",
    "service.where.hint": "path, rights, version",
    "service.back": "Back",
    "service.back.hint": "to main menu",
    # настройки
    "title.setup": "Settings",
    "setup.mode": "Mode ask/auto/read-only",
    "setup.mode.hint": "who confirms actions",
    "setup.ide": "Connect IDE (MCP preset)",
    "setup.ide.hint": "19 configs, with backups",
    "setup.browser": "Connect browser (CDP)",
    "setup.browser.hint": "flag for Chrome tabs",
    "setup.ssh": "SSH hosts",
    "setup.ssh.hint": "host, user, key, port",
    "setup.lang": "Language",
    "setup.lang.hint": "choose the menu language",
    "setup.back": "Back",
    "setup.back.hint": "to main menu",
    # выбор языка
    "title.lang": "Language",
    "lang.en": "English",
    "lang.ru": "Русский",
    "lang.saved": "Language: ",
    # режимы
    "title.mode": "Work mode",
    "mode.ask": "ask — ask me first (default)",
    "mode.auto": "auto — full autonomy",
    "mode.ro": "read-only — watch only",
    "mode.saved": "Mode: ",
    # выбор IDE
    "title.idepick": "Connect IDE",
    "ide.pick": 'numbers comma-separated, "all", empty=back > ',
    "ide.none": "no IDE configs found — install an IDE first",
    # общее
    "common.pause": "\nEnter to go back... ",
    "common.item": "Item ",
    "common.quick": " quick pick 1-",
    # слоган и заголовки нового меню
    "slogan": "a real PC for your agent",
    "title.menu": "menu",
    "title.theme": "Theme",
    "core.running": "running",
    "core.stopped": "stopped",
    "hdr.mode": "mode",
    # футер: клавиши + подписи (строго через таблицу)
    "footer.nav": "↑↓ W S",
    "footer.do": "select",
    "footer.enter": "Enter",
    "footer.open": "open",
    "footer.quick": "quick",
    "footer.exit": "exit",
    "footer.lang": "lang",
    "tools.one": "tool",
    "tools.few": "tools",
    "tools.many": "tools",
    # прочее
    "misc.enlarge": "Enlarge the window",
    "misc.enter_number": "Enter number",
    "setup.theme": "Theme",
    "setup.theme.hint": "colors",
    "theme.green": "Green",
    "theme.mono": "Mono",
    "theme.amber": "Amber",
    "update.ask": "Update now?",
    "update.yes": "Yes, download and update",
    "update.no": "No, later",
    "update.available": "update {ver} available — see Check updates",
    # экраны действий
    "act.error": "Error",
    "act.warn": "Warning",
    "act.status.title": "Status",
    "act.status.mode": "Mode: ",
    "act.status.config": "Config: ",
    "act.status.version": "Tools version: ",
    "act.start.title": "Launch",
    "act.start.checking": "Checking Core like an IDE (handshake)...",
    "act.start.noanswer": "Core is not responding: {err}\nSee Doctor.",
    "act.start.up": "AiPC-Core is up.\nPID {pid} | tools: {n} | mode {mode}",
    "act.start.silent": "Process {pid} started but is silent.\nSee Logs and Doctor.",
    "act.start.fail": "Failed to start: {err}",
    "act.stop.title": "Stop",
    "act.stop.done": "Stopped.",
    "act.doctor.title": "Doctor",
    "act.doctor.busy": "Collecting diagnostics...",
    "act.doctor.crashed": "Doctor crashed: {err}\n{trace}",
    "act.doctor.ok": " Doctor: ALL OK ",
    "act.doctor.issues": " Doctor: notes ",
    "act.update.title": "Updates",
    "act.update.checking": "Checking GitHub...",
    "act.update.fail": "Cannot check: {err}\nCheck internet and retry.",
    "act.update.fresh": "You are fresh: {ver}",
    "act.update.found": "Update found",
    "act.update.started": "Update started, you may close this window.",
    "act.update.exit": "Enter to exit... ",
    "act.logs.title": "Logs (last 20)",
    "act.logs.empty": "(empty)",
    "act.logs.nofile": "(log file empty yet)",
    "act.logs.err": "Read error: {err}",
    "act.crash": "!!! Action crashed (nothing lost, menu alive):",
    "setup.ide.title": "Connect IDE",
    "setup.ide.after": "After that — Refresh MCP / restart IDE.",
    "setup.browser.title": "Browser",
    "setup.browser.body": (
        "For the model to see YOUR browser, not an empty one:\n\n"
        "1. Close Chrome\n"
        "2. In the shortcut properties add:\n"
        "   --remote-debugging-port=9222\n"
        "3. Open Chrome again\n\n"
        "Check: Status item -> browser_tabs must show tabs."
    ),
    "setup.ssh.host": "host (e.g. 192.168.1.10) [empty=back]> ",
    "setup.ssh.user": "user> ",
    "setup.ssh.key": "key_path (empty=ssh-agent)> ",
    "setup.ssh.port": "port [22]> ",
    "setup.ssh.saved": "Saved: {user}@{host}:{port}",
    "svc.done": "Done. Working from: {where}",
    "svc.mcp": " MCP ",
    "kill.none": "Core is not running (no PID file)",
    "kill.bad": "Broken PID file removed",
    "kill.gone": "PID {pid} already gone (file cleaned), others untouched",
    "kill.done": "Process {pid} stopped",
    "st.menu": "rich menu",
    "st.shot": "mss+pillow screenshots",
    "st.mouse": "pyautogui mouse/keyboard",
    "st.term": "terminal run_cmd",
    "st.config": "config",
    "st.mcp": "MCP server",
    "st.browser": "browser CDP",
    "st.tabs": "tabs: {n}",
    "st.browser.need": "Chrome without --remote-debugging-port=9222 (see Setup)",
    "st.title.ok": " Self-test: ALL OK ",
    "st.title.issues": " Self-test: notes ",
}

RU: dict[str, str] = {
    'desktop.workspace': 'Рабочая область агента',
    'desktop.available': 'Доступные инструменты',
    'desktop.localonly': 'Только локально',
    'desktop.connection_hint': 'Подключитесь, чтобы посмотреть доступные в этом профиле инструменты.',
    'desktop.session': 'Сеанс',
    'desktop.connected': 'Подключено',
    'desktop.disconnected': 'Нет соединения',
    'desktop.close': 'Закрыть окно',
    'desktop.dark': 'Тёмная',
    'desktop.light': 'Светлая',
    'desktop.minimize': 'Свернуть',
    'desktop.pin': 'Поверх всех окон',
    'desktop.time': 'Время',
    'desktop.value': 'Значение',
    'desktop.connect_confirm': 'Подключить этот локальный профиль MCP?',

    'desktop.overview': 'Обзор',
    'desktop.activity': 'Действия',
    'desktop.profile': 'Профиль инструментов',
    'desktop.catalog_desc': 'Здесь перечислены доступные агентам инструменты. Просмотр ничего не запускает.',
    'desktop.overview_desc': 'Управляйте локальным соединением между компьютером и агентом.',
    'desktop.settings_desc': 'Изменения вступят в силу в новых сеансах.',
    'desktop.diag_desc': 'Проверьте локальные настройки без захвата экрана и имитации ввода.',
    'desktop.activity_desc': 'Последние действия на этом компьютере. Аргументы и личные данные скрыты.',
    'desktop.no_events': 'Действий пока нет',
    'desktop.save': 'Сохранить изменения',
    'desktop.saved': 'Изменения сохранены',
    'desktop.refresh': 'Обновить',
    'desktop.check': 'Запустить проверку',
    'desktop.ready': 'Готово',
    'desktop.idle': 'Ожидание',
    'desktop.category': 'Категория',
    'desktop.access': 'Доступ',
    'desktop.all': 'Все категории',
    'desktop.recent': 'Последние действия',
    'desktop.consent': 'Подтверждение',
    'desktop.inspect': 'Посмотреть инструменты',
    'desktop.environment': 'Окружение',
    'desktop.connection': 'Соединение с Core',
    'desktop.profile_hint': 'Выберите, какие инструменты будут видны агенту в следующем сеансе.',
    'desktop.mode_hint': 'Права доступа задаются в локальной конфигурации.',
    'desktop.settings_note': 'При открытии окна ничего не запускается.',
    'desktop.ok': 'В порядке',
    'desktop.issue': 'Проверьте',
    'desktop.started': 'Начато',
    'desktop.finished': 'Завершено',
    'desktop.stop_confirm': 'Остановить этот экземпляр AiPC Core?',
    'desktop.no_result': 'Выберите инструмент, чтобы увидеть его параметры.',

    "title.main": "AiPC от SYSIK",
    "tui.search": "Поиск", "tui.no_matches": "Ничего не найдено", "tui.help": "Справка",
    "tui.back": "Назад", "tui.core": "Ядро", "tui.shortcuts": "Горячие клавиши",
    "tui.actions": "Действия",
    "tui.catalog": "Каталог инструментов", "tui.arguments": "Аргументы",
    "menu.run": "Запустить AiPC-Core",
    "menu.run.hint": "фоновый сервер, проверка как у IDE",
    "menu.stop": "Остановить",
    "menu.stop.hint": "только свой процесс",
    "menu.status": "Статус и самотест",
    "menu.status.hint": "экран, мышь, терминал, MCP",
    "menu.doctor": "Диагностика",
    "menu.doctor.hint": "установка, PATH, конфиги IDE",
    "menu.update": "Обновления",
    "menu.update.hint": "сверка с релизами GitHub",
    "menu.setup": "Настройки",
    "menu.setup.hint": "режим, IDE, браузер, SSH",
    "menu.service": "Сервис",
    "menu.service.hint": "переустановка, MCP, сброс",
    "menu.logs": "Логи",
    "menu.logs.hint": "последние 20 строк audit.log",
    "menu.exit": "Выход",
    "menu.exit.hint": "закрыть меню",
    "title.service": "Сервис",
    "service.reinstall": "Переустановить себя + MCP (нужен админ)",
    "service.reinstall.hint": "копия, PATH, конфиги",
    "service.mcp": "Только перенастроить MCP во всех IDE",
    "service.mcp.hint": "без админа",
    "service.kill": "Остановить Core (kill)",
    "service.kill.hint": "по PID-файлу, чужое не трогает",
    "service.where": "Проверить: где лежу / админ",
    "service.where.hint": "путь, права, версия",
    "service.back": "Назад",
    "service.back.hint": "в главное меню",
    "title.setup": "Настроить",
    "setup.mode": "Режим ask/auto/read-only",
    "setup.mode.hint": "кто подтверждает действия",
    "setup.ide": "Подключить IDE (MCP-пресет)",
    "setup.ide.hint": "19 конфигов, с бэкапами",
    "setup.browser": "Подключить браузер (CDP)",
    "setup.browser.hint": "флаг для вкладок Chrome",
    "setup.ssh": "SSH-хосты",
    "setup.ssh.hint": "хост, юзер, ключ, порт",
    "setup.lang": "Язык",
    "setup.lang.hint": "выбрать язык меню",
    "setup.back": "Назад",
    "setup.back.hint": "в главное меню",
    "title.lang": "Язык",
    "lang.en": "English",
    "lang.ru": "Русский",
    "lang.saved": "Язык: ",
    "title.mode": "Режим работы",
    "mode.ask": "ask — спрашивать (по умолчанию)",
    "mode.auto": "auto — полная автономность",
    "mode.ro": "read-only — только смотреть",
    "mode.saved": "Режим: ",
    "title.idepick": "Подключить IDE",
    "ide.pick": 'номера через запятую, "all", пусто=назад > ',
    "ide.none": "конфигов IDE не найдено — сначала поставь IDE",
    "common.pause": "\nEnter чтобы вернуться... ",
    "common.item": "Пункт ",
    "common.quick": " быстрый выбор 1-",
    "slogan": "агенту — настоящий ПК",
    "title.menu": "меню",
    "title.theme": "Тема",
    "core.running": "запущен",
    "core.stopped": "остановлен",
    "hdr.mode": "режим",
    "footer.nav": "↑↓ W S",
    "footer.do": "выбор",
    "footer.enter": "Enter",
    "footer.open": "открыть",
    "footer.quick": "быстро",
    "footer.exit": "выход",
    "footer.lang": "язык",
    "tools.one": "инструмент",
    "tools.few": "инструмента",
    "tools.many": "инструментов",
    "misc.enlarge": "Увеличьте окно",
    "misc.enter_number": "Введи номер",
    "setup.theme": "Тема",
    "setup.theme.hint": "цвета",
    "theme.green": "Зелёная",
    "theme.mono": "Моно",
    "theme.amber": "Янтарная",
    "update.ask": "Обновить сейчас?",
    "update.yes": "Да, скачать и обновить",
    "update.no": "Нет, позже",
    "update.available": "доступно обновление {ver} — пункт Обновления",
    # экраны действий
    "act.error": "Ошибка",
    "act.warn": "Внимание",
    "act.status.title": "Статус",
    "act.status.mode": "Режим: ",
    "act.status.config": "Конфиг: ",
    "act.status.version": "Версия tools: ",
    "act.start.title": "Запустить",
    "act.start.checking": "Проверяю Core как IDE (handshake)...",
    "act.start.noanswer": "Core не отвечает: {err}\nСмотри Doctor.",
    "act.start.up": "AiPC-Core запущен и отвечает.\nPID {pid} | tools: {n} | режим {mode}",
    "act.start.silent": "Процесс {pid} запустился, но не отвечает.\nСмотри Логи и Doctor.",
    "act.start.fail": "Не запустился: {err}",
    "act.stop.title": "Стоп",
    "act.stop.done": "Остановлен.",
    "act.doctor.title": "Doctor",
    "act.doctor.busy": "Собираю диагностику...",
    "act.doctor.crashed": "Doctor упал: {err}\n{trace}",
    "act.doctor.ok": " Doctor: ВСЕ ОК ",
    "act.doctor.issues": " Doctor: есть замечания ",
    "act.update.title": "Обновления",
    "act.update.checking": "Проверяю GitHub...",
    "act.update.fail": "Не проверить: {err}\nПроверь интернет и попробуй позже.",
    "act.update.fresh": "У тебя свежее: {ver}",
    "act.update.found": "Найдено обновление",
    "act.update.started": "Обновление запущено, это окно можно закрыть.",
    "act.update.exit": "Enter чтобы выйти... ",
    "act.logs.title": "Логи (последние 20)",
    "act.logs.empty": "(пусто)",
    "act.logs.nofile": "(лог пока пуст)",
    "act.logs.err": "Ошибка чтения: {err}",
    "act.crash": "!!! Ошибка экшена (ничего не потеряно, меню живое):",
    "setup.ide.title": "Подключить IDE",
    "setup.ide.after": "После — Refresh MCP / перезапуск IDE.",
    "setup.browser.title": "Браузер",
    "setup.browser.body": (
        "Чтобы модель видела ТВОЙ браузер, а не пустой:\n\n"
        "1. Закрой Chrome\n"
        "2. В свойствах ярлыка допиши:\n"
        "   --remote-debugging-port=9222\n"
        "3. Открой Chrome снова\n\n"
        "Проверка: пункт Статус/Проверка -> browser_tabs должен показать вкладки."
    ),
    "setup.ssh.host": "host (напр. 192.168.1.10) [пусто=назад]> ",
    "setup.ssh.user": "user> ",
    "setup.ssh.key": "key_path (пусто=ssh-agent)> ",
    "setup.ssh.port": "port [22]> ",
    "setup.ssh.saved": "Сохранено: {user}@{host}:{port}",
    "svc.done": "Готово. Работаю из: {where}",
    "svc.mcp": " MCP ",
    "kill.none": "Core не запущен (нет PID-файла)",
    "kill.bad": "Битый PID-файл удален",
    "kill.gone": "PID {pid} уже не наш (файл очищен), чужое не тронуто",
    "kill.done": "Процесс {pid} остановлен",
    "st.menu": "меню rich",
    "st.shot": "скриншоты mss+pillow",
    "st.mouse": "мышь/клава pyautogui",
    "st.term": "терминал run_cmd",
    "st.config": "конфиг",
    "st.mcp": "MCP-сервер",
    "st.browser": "браузер CDP",
    "st.tabs": "вкладок: {n}",
    "st.browser.need": "Chrome без --remote-debugging-port=9222 (см. Настроить)",
    "st.title.ok": " Проверка: ВСЕ ОК ",
    "st.title.issues": " Проверка: есть замечания ",
}


# Keep native names untranslated so a user can always find their way back.
_LANGUAGES = {
    "en": "English", "ru": "Русский", "de": "Deutsch", "fr": "Français",
    "es": "Español", "pt-BR": "Português (Brasil)", "it": "Italiano",
    "nl": "Nederlands", "pl": "Polski", "uk": "Українська", "tr": "Türkçe",
    "ar": "العربية", "hi": "हिन्दी", "id": "Bahasa Indonesia", "vi": "Tiếng Việt",
    "th": "ไทย", "zh-CN": "简体中文", "zh-TW": "繁體中文", "ja": "日本語",
    "ko": "한국어",
}
from .locales.extended_index import EXTRA

_LANGUAGES.update({code: info[0] for code, info in EXTRA.items()})
_BY_TAG = {code.lower(): code for code in _LANGUAGES}
_ALIASES = {"pt": "pt-BR", "in": "id", "ua": "uk", "zh": "zh-CN"}


def available_languages() -> tuple[tuple[str, str], ...]:
    return tuple(_LANGUAGES.items())


def normalize_language(raw: object) -> str:
    """Resolve BCP-47/POSIX preferences without consulting system locale."""
    if not isinstance(raw, str):
        return "en"
    tag = raw.strip().lower().split(".", 1)[0].split("@", 1)[0].replace("_", "-")
    parts = tag.split("-")
    if parts[0] == "zh":
        if "hant" in parts:
            return "zh-TW"
        if "hans" in parts:
            return "zh-CN"
        return "zh-TW" if {"tw", "hk", "mo"}.intersection(parts) else "zh-CN"
    canonical = _BY_TAG.get(tag) or _BY_TAG.get(parts[0])
    if canonical:
        return canonical
    old = {"iw": "he", "ji": "yi", "tl": "fil", "nb": "no", **_ALIASES}.get(parts[0], "en")
    return old if old in _LANGUAGES else 'en'


def locale_name(code: str) -> str:
    return _LANGUAGES[normalize_language(code)]


_ENGLISH_NAMES = {'ar': 'Arabic',
 'de': 'German',
 'en': 'English',
 'es': 'Spanish',
 'fr': 'French',
 'hi': 'Hindi',
 'id': 'Indonesian',
 'it': 'Italian',
 'ja': 'Japanese',
 'ko': 'Korean',
 'nl': 'Dutch',
 'pl': 'Polish',
 'pt-BR': 'Portuguese (Brazil)',
 'ru': 'Russian',
 'th': 'Thai',
 'tr': 'Turkish',
 'uk': 'Ukrainian',
 'vi': 'Vietnamese',
 'zh-CN': 'Chinese (Simplified, China)',
 'zh-TW': 'Chinese (Traditional, Taiwan)'}


def english_name(code: str) -> str:
    """Search alias for a native language name. No OS-dependent locale guessing."""
    code = normalize_language(code)
    return EXTRA[code][1] if code in EXTRA else _ENGLISH_NAMES[code]


def is_rtl(code: str) -> bool:
    # Let bidi-capable terminals shape/reorder text. Don't reverse Arabic.
    return normalize_language(code) in {"ar"} or EXTRA.get(normalize_language(code), ("", "", False))[2]


def current_lang() -> str:
    try:
        from .config import load_config
        cfg = load_config()
        lang = cfg.get("language") or "en"
        # Older configurations only set lang; a merged-in English default
        # must not silently erase the user's explicit legacy preference.
        if isinstance(lang, str) and lang.lower() == "en":
            lang = cfg.get("lang") or "en"
        return normalize_language(lang)
    except (OSError, ValueError, TypeError, AttributeError):
        return "en"


@lru_cache(maxsize=12)
def _catalog(code: str):
    # Only canonical codes from the closed registry are admitted.
    if code == "en":
        data = EN
    elif code == "ru":
        data = RU
    elif code in EXTRA:
        from .locales.extended_index import load as load_extra
        data = load_extra(code)
    else:
        from .locales import load
        data = load(code)
    return MappingProxyType(data)


def catalog(code: str):
    """Complete, read-only mapping for audits or batched lookups."""
    return _catalog(normalize_language(code))


def t(key: str, fallback: str = "", lang: str | None = None) -> str:
    table = catalog(current_lang() if lang is None else lang)
    return table.get(key) or EN.get(key) or fallback or key


def tools_word(n: int, lang: str) -> str:
    """The entire count phrase, not just an English-style noun suffix."""
    lang = normalize_language(lang)
    if lang in EXTRA:
        # A category count, not a naive English plural rule (esp. Slavic and
        # Semitic languages). The noun never has to agree with the number.
        return f"{t('tui.catalog', lang=lang)}: {n}"
    count = abs(n)
    # Arabic UI uses a natural count label, avoiding six case-sensitive forms.
    if lang == "ar":
        return f"عدد الأدوات: {n}"
    if lang == "zh-CN":
        return f"{n} 个工具"
    if lang == "zh-TW":
        return f"{n} 個工具"
    if lang == "ja":
        return f"ツール {n} 個"
    if lang == "ko":
        return f"도구 {n}개"
    if lang == "th":
        return f"เครื่องมือ {n} รายการ"
    if lang in ("ru", "uk", "pl"):
        units, ending = count % 10, count % 100
        one = count == 1 if lang == "pl" else units == 1 and ending != 11
        form = "one" if one else "few" if 2 <= units <= 4 and not 12 <= ending <= 14 else "many"
    else:
        one = count in (0, 1) if lang in {"fr", "pt-BR", "hi"} else count == 1
        form = "one" if one else "many"
    return f"{n} {t('tools.' + form, lang=lang)}"


def _clusters(s: str):
    """Keep combining marks, variation selectors and ZWJ runs on their base."""
    cluster = ""
    for ch in s:
        if cluster and not (unicodedata.category(ch).startswith("M") or ch == "\u200d"
                            or cluster.endswith("\u200d") or "\U0001f3fb" <= ch <= "\U0001f3ff"):
            yield cluster
            cluster = ""
        cluster += ch
    if cluster:
        yield cluster


def _cluster_width(s: str) -> int:
    # This project already uses Rich; importing it lazily keeps early setup and
    # configuration usable before optional console dependencies are installed.
    try:
        from rich.cells import cell_len
    except ImportError:
        def cell_len(value):
            if unicodedata.category(value)[0] in "MC":
                return 0
            return 2 if unicodedata.east_asian_width(value) in "WF" else 1
    widths = [cell_len(ch) for ch in s if not unicodedata.category(ch).startswith("M")
              and not "\U0001f3fb" <= ch <= "\U0001f3ff" and ch != "\u200d"]
    if "\u200d" in s:
        return max(widths, default=0)
    if "\ufe0f" in s and widths:
        return max(2, sum(widths))
    return sum(widths)


def cell_width(text: str) -> int:
    """Estimate visible cells for a single plain-text line (not ANSI bytes)."""
    return sum(_cluster_width(group) for group in _clusters(text))


def clip_cells(text: str, max_width: int) -> str:
    """Never split a wide cell or leave a detached combining mark on truncation."""
    out, remaining = [], max(0, max_width)
    for group in _clusters(text):
        width = _cluster_width(group)
        if width > remaining:
            break
        out.append(group)
        remaining -= width
    return "".join(out)
