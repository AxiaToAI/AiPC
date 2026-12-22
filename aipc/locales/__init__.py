"""On-demand locale packs, using explicit imports for frozen one-file builds."""


def load(code: str) -> dict[str, str]:
    # The explicit import graph also lets PyInstaller discover the packs without
    # filesystem or network access at runtime.
    match code:
        case "de":
            from .de import MESSAGES
        case "fr":
            from .fr import MESSAGES
        case "es":
            from .es import MESSAGES
        case "pt-BR":
            from .pt_br import MESSAGES
        case "it":
            from .it import MESSAGES
        case "nl":
            from .nl import MESSAGES
        case "pl":
            from .pl import MESSAGES
        case "uk":
            from .uk import MESSAGES
        case "tr":
            from .tr import MESSAGES
        case "ar":
            from .ar import MESSAGES
        case "hi":
            from .hi import MESSAGES
        case "id":
            from .id import MESSAGES
        case "vi":
            from .vi import MESSAGES
        case "th":
            from .th import MESSAGES
        case "zh-CN":
            from .zh_cn import MESSAGES
        case "zh-TW":
            from .zh_tw import MESSAGES
        case "ja":
            from .ja import MESSAGES
        case "ko":
            from .ko import MESSAGES
        case _:
            raise KeyError(code)
    return MESSAGES
