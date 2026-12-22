"""Offline model/client panel strings. Unknown locales use the English baseline."""
from functools import lru_cache

from . import i18n
from .desktop_adapter_locale_data import ROWS
from .desktop_adapter_partial import PARTIAL

_KEYS = ("integrations","appearance","models","clients","choose_model","choose_client","search","previous","next","auto","select","documented","discovered","unknown","verified-config","retired","compatibility","native_tools","vision","structured_output","context","yes","no","not_listed","prompt","config","copy","copied","select_copy","limits","metadata","check","auto_check","never","checking","offline","ready","empty","current","checked","error","source","manual_only","info","available","continuous")
_EN = ("Models & clients","Appearance","Models","Clients","Choose model","Choose client","Search by name or ID","Previous","Next","Auto · conservative","Choose","Documented","Discovered","Unknown","Documented format","Retired","Declared capabilities","Tool calling","Vision","Structured output","Context limit","Yes","No","Not specified","AiPC instructions","Client configuration","Copy","Copied","Select and copy the text","Preview only. AiPC cannot change a hosted model’s system instructions or configure another app.","Public catalog updates","Check now","Check automatically","Not checked yet","Checking…","Offline · using saved data","Up to date","No matches","Selection","Last check","Check failed · saved catalog retained","Source","No verified config template. Check the client’s documentation.","Preview","Available locally","Only public catalog metadata is requested; no prompts or settings are sent.")
_RU = ("Модели и клиенты","Оформление","Модели","Клиенты","Выбрать модель","Выбрать клиент","Поиск по названию или ID","Назад","Далее","Авто · базовый режим","Выбрать","Документация","Обнаружена","Неизвестно","Формат задокументирован","Снят с поддержки","Заявленные возможности","Вызов инструментов","Зрение","Структурированный вывод","Лимит контекста","Да","Нет","Не указано","Инструкции AiPC","Конфигурация клиента","Копировать","Скопировано","Выделите и скопируйте текст","Это предпросмотр. AiPC не меняет системные инструкции облачной модели и не настраивает другое приложение.","Обновления каталога","Проверить","Проверять автоматически","Ещё не проверяли","Проверяем…","Офлайн · из локального кэша","Актуально","Ничего не найдено","Выбор","Последняя проверка","Не удалось проверить · каталог сохранён","Источник","Нет проверенного шаблона. Сверьтесь с документацией клиента.","Предпросмотр","Доступно локально","Запрашиваются только публичные сведения о каталоге. Ваши запросы и настройки не отправляются.")
_EXTRA = {
    "en":("Retry later","Cached models","Since last check","No changes","Local profile","Example profile"),
    "ru":("Повторите позже","Моделей в кэше","С прошлой проверки","Без изменений","Профиль сессии","Профиль примера"),
}

ADAPTER_KEYS = _KEYS + ("cooldown", "cached", "delta", "unchanged", "active_profile", "example_profile")
FULL_PANEL_LOCALES = frozenset({"en", "ru", *ROWS})
# Reuse only source labels with the same meaning. The general UI's automatic
# permission mode has a different meaning from the conservative model profile.
_SHARED = {"empty": "tui.no_matches"}


@lru_cache(maxsize=160)
def _values(code):
    if code == "en":
        return _EN + _EXTRA["en"]
    if code == "ru":
        return _RU + _EXTRA["ru"]
    if code in ROWS:
        return ROWS[code]
    catalog = i18n.catalog(code)
    english = _EN + _EXTRA["en"]
    result = []
    for key, original in zip(ADAPTER_KEYS, english, strict=True):
        translated = PARTIAL.get(code, {}).get(key) or catalog.get(_SHARED.get(key, ""))
        result.append(translated if translated and not translated.startswith("[EN] ")
                      else "[EN] " + original)
    return tuple(result)


def labels(lang="en"):
    """Return a fresh mapping; every fallback in a supported non-English locale is explicit."""
    code = i18n.normalize_language(lang)
    return dict(zip(ADAPTER_KEYS, _values(code), strict=True))
