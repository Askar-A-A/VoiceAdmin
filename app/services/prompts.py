"""Everything the phone system says, in English and Russian.

`VOICE_LANGUAGE` in .env picks the language ("en" by default). Russian is meant
for local testing: CarrierX's own <Say> voice is English-only, so in "ru" mode
the text is voiced by our server instead (see app/services/tts.py).

Phrases are `str.format` templates: t("key_created", key="5") fills in {key}.
"""
from datetime import datetime

from app.core.config import settings

EN = {
    # --- callers (voice.py, flexml.py) ---
    "goodbye": "Goodbye.",
    "enter_access_code": "Please enter your access code, followed by the pound key.",
    "no_access_code": "We did not receive your code. Goodbye.",
    "access_code_unknown": "That access code was not recognized. Goodbye.",
    "number_no_menu": "This number has no menu set up yet. Goodbye.",
    "account_no_menu": "This account has no menu set up yet. Goodbye.",
    "menu_not_found": "Menu not found. Goodbye.",
    "message_not_received": "We did not receive your message. Goodbye.",
    "message_deleted_rerecord": "Your message was deleted. Please record your new message after the tone.",
    "message_saved": "Your message has been saved. Goodbye.",
    "caller_review_menu": "To listen to your message, press 1. To delete it and record again, press 2. "
                          "To send it, just hang up.",

    # --- admin login ---
    "enter_admin_pin": "Please enter your admin PIN, followed by the pound key.",
    "admin_not_set_up": "Admin access is not set up for this number. Goodbye.",
    "admin_locked": "Admin access is temporarily locked. Please try again later.",
    "admin_mode": "Admin mode.",
    "pin_locked_now": "Too many wrong attempts. Admin access is locked for 15 minutes.",
    "pin_too_many": "Too many wrong attempts. Goodbye.",
    "pin_wrong": "That PIN is incorrect.",
    "session_expired": "Your admin session has expired. Please call again.",

    # --- describing a menu ---
    "main_menu": "the main menu",
    "menu_path": "menu {path}",
    "you_are_in": "You are in {label}.",
    "type_dial_out": "This menu forwards calls to {number}.",
    "type_record": "This menu plays a greeting and records a message.",
    "type_playback": "This menu plays a greeting.",
    "greeting_yes": "A greeting is recorded.",
    "greeting_no": "No greeting is recorded yet.",
    "submenu_one": "Submenu is on key {keys}.",
    "submenu_many": "Submenus are on keys {keys}.",
    "submenu_none": "There are no submenus.",
    "and": "and",
    "star": "star",
    "pound": "pound",

    # --- admin options ---
    "opt_listen": "To listen to the greeting, press 1.",
    "opt_record": "To record a new greeting, press 2.",
    "opt_goto": "To go to a submenu, press 3.",
    "opt_add": "To add a submenu, press 4.",
    "opt_type_delete": "To change the menu type, press 5. To delete this menu, press 6.",
    "opt_messages": "To listen to voice messages, press 7.",
    "opt_up": "To go up one level, press 0.",
    "opt_repeat_exit": "To repeat, press 9. To exit admin mode, press star.",

    # --- admin actions ---
    "no_greeting": "This menu has no greeting yet.",
    "press_submenu_key": "Press the key of the submenu.",
    "no_submenus": "There are no submenus.",
    "all_keys_used": "All keys in this menu are already used.",
    "press_new_key": "Press the key for the new submenu. Free keys are {keys}.",
    "already_main": "You are already in the main menu.",
    "not_available": "That option is not available.",
    "no_submenu_on_key": "There is no submenu on key {key}.",
    "no_submenu_on_that_key": "There is no submenu on the key you pressed.",
    "key_used": "Key {key} is already used.",
    "use_key_1_9": "Please use a key from 1 to 9.",
    "type_question": "For a menu that plays a greeting, press 1. "
                     "For a menu that plays a greeting and records a message, press 2. "
                     "To forward calls to a phone number, press 3.",
    "enter_forward_number": "Enter the phone number to forward calls to, followed by the pound key.",
    "number_invalid": "That number is not valid.",
    "you_entered": "You entered {number}.",
    "confirm_number": "To confirm, press 1. To enter it again, press 2.",
    "submenu_created": "Submenu on key {key} created.",
    "type_changed": "The menu type has been changed.",
    "delete_warning": "This will delete {label}",
    "delete_with": " together with {items}",
    "delete_item": "{n} {word}",
    "confirm_delete": "To confirm, press 1. To cancel, press any other key.",
    "nothing_deleted": "Nothing was deleted.",
    "menu_deleted": "{label} has been deleted.",

    # --- greeting recording ---
    "record_greeting": "Record your greeting after the beep. When you are done, press pound.",
    "greeting_review": "To listen to your recording, press 1. To record again, press 2. "
                       "To save it as the greeting, press 3. To cancel, press star.",
    "no_recording": "We did not receive a recording.",
    "greeting_saved": "Your greeting has been saved.",
    "recording_discarded": "The recording was discarded.",
    "phone_recording_name": "Phone recording - {label} - {when}",

    # --- voice messages ---
    "no_messages": "You have no voice messages.",
    "messages_summary": "You have {count}, {new} of them new.",
    "no_more_messages": "There are no more messages.",
    "no_more_voice_messages": "You have no more voice messages.",
    "unknown_number": "an unknown number",
    "message_header": "Message {index} of {total}, from {caller}, received {when}.",
    "message_options": "To hear it again, press 1. To delete it, press 2. For the next message, press 3. "
                       "To return to the admin menu, press star.",
    "message_deleted": "Message deleted.",
}

RU = {
    "goodbye": "До свидания.",
    "enter_access_code": "Введите код доступа и нажмите решётку.",
    "no_access_code": "Мы не получили код. До свидания.",
    "access_code_unknown": "Код доступа не найден. До свидания.",
    "number_no_menu": "Для этого номера ещё не настроено меню. До свидания.",
    "account_no_menu": "Для этого аккаунта ещё не настроено меню. До свидания.",
    "menu_not_found": "Меню не найдено. До свидания.",
    "message_not_received": "Мы не получили ваше сообщение. До свидания.",
    "message_deleted_rerecord": "Ваше сообщение удалено. Запишите новое после сигнала.",
    "message_saved": "Ваше сообщение сохранено. До свидания.",
    "caller_review_menu": "Чтобы прослушать сообщение, нажмите 1. Чтобы удалить его и записать заново, нажмите 2. "
                          "Чтобы отправить, просто положите трубку.",

    "enter_admin_pin": "Введите PIN администратора и нажмите решётку.",
    "admin_not_set_up": "Для этого номера не настроен доступ администратора. До свидания.",
    "admin_locked": "Доступ администратора временно заблокирован. Попробуйте позже.",
    "admin_mode": "Режим администратора.",
    "pin_locked_now": "Слишком много неверных попыток. Доступ заблокирован на 15 минут.",
    "pin_too_many": "Слишком много неверных попыток. До свидания.",
    "pin_wrong": "Неверный PIN.",
    "session_expired": "Сессия администратора истекла. Позвоните ещё раз.",

    "main_menu": "главное меню",
    "menu_path": "меню {path}",
    "you_are_in": "Текущее меню: {label}.",
    "type_dial_out": "Это меню переводит звонки на номер {number}.",
    "type_record": "Это меню проигрывает приветствие и записывает сообщение.",
    "type_playback": "Это меню проигрывает приветствие.",
    "greeting_yes": "Приветствие записано.",
    "greeting_no": "Приветствие ещё не записано.",
    "submenu_one": "Подменю на клавише {keys}.",
    "submenu_many": "Подменю на клавишах {keys}.",
    "submenu_none": "Подменю нет.",
    "and": "и",
    "star": "звёздочка",
    "pound": "решётка",

    "opt_listen": "Чтобы прослушать приветствие, нажмите 1.",
    "opt_record": "Чтобы записать новое приветствие, нажмите 2.",
    "opt_goto": "Чтобы перейти в подменю, нажмите 3.",
    "opt_add": "Чтобы добавить подменю, нажмите 4.",
    "opt_type_delete": "Чтобы сменить тип меню, нажмите 5. Чтобы удалить это меню, нажмите 6.",
    "opt_messages": "Чтобы прослушать голосовые сообщения, нажмите 7.",
    "opt_up": "Чтобы вернуться на уровень выше, нажмите 0.",
    "opt_repeat_exit": "Чтобы повторить, нажмите 9. Чтобы выйти из режима администратора, нажмите звёздочку.",

    "no_greeting": "У этого меню ещё нет приветствия.",
    "press_submenu_key": "Нажмите клавишу подменю.",
    "no_submenus": "Подменю нет.",
    "all_keys_used": "Все клавиши в этом меню уже заняты.",
    "press_new_key": "Нажмите клавишу для нового подменю. Свободные клавиши: {keys}.",
    "already_main": "Вы уже в главном меню.",
    "not_available": "Такого варианта нет.",
    "no_submenu_on_key": "На клавише {key} нет подменю.",
    "no_submenu_on_that_key": "На этой клавише нет подменю.",
    "key_used": "Клавиша {key} уже занята.",
    "use_key_1_9": "Выберите клавишу от 1 до 9.",
    "type_question": "Для меню с приветствием нажмите 1. "
                     "Для меню с приветствием и записью сообщения нажмите 2. "
                     "Для перевода звонка на номер нажмите 3.",
    "enter_forward_number": "Введите номер для перевода звонков и нажмите решётку.",
    "number_invalid": "Неверный номер.",
    "you_entered": "Вы ввели {number}.",
    "confirm_number": "Чтобы подтвердить, нажмите 1. Чтобы ввести заново, нажмите 2.",
    "submenu_created": "Подменю на клавише {key} создано.",
    "type_changed": "Тип меню изменён.",
    "delete_warning": "Будет удалено: {label}",
    "delete_with": ". Вместе с ним удалятся {items}",
    "delete_item": "{word}: {n}",
    "confirm_delete": "Чтобы подтвердить, нажмите 1. Чтобы отменить, нажмите любую другую клавишу.",
    "nothing_deleted": "Ничего не удалено.",
    "menu_deleted": "{label} удалено.",

    "record_greeting": "Запишите приветствие после сигнала. Когда закончите, нажмите решётку.",
    "greeting_review": "Чтобы прослушать запись, нажмите 1. Чтобы записать заново, нажмите 2. "
                       "Чтобы сохранить её как приветствие, нажмите 3. Чтобы отменить, нажмите звёздочку.",
    "no_recording": "Мы не получили запись.",
    "greeting_saved": "Приветствие сохранено.",
    "recording_discarded": "Запись удалена.",
    "phone_recording_name": "Запись по телефону - {label} - {when}",

    "no_messages": "У вас нет голосовых сообщений.",
    "messages_summary": "У вас {count}, из них новых: {new}.",
    "no_more_messages": "Больше сообщений нет.",
    "no_more_voice_messages": "Голосовых сообщений больше нет.",
    "unknown_number": "неизвестного номера",
    "message_header": "Сообщение {index} из {total}, от {caller}, получено {when}.",
    "message_options": "Чтобы прослушать ещё раз, нажмите 1. Чтобы удалить, нажмите 2. "
                       "Для следующего сообщения нажмите 3. Чтобы вернуться в меню администратора, нажмите звёздочку.",
    "message_deleted": "Сообщение удалено.",
}

# Word forms: English (one, many); Russian (1, 2-4, 5+), e.g. 1 сообщение, 2 сообщения, 5 сообщений.
# In the Russian delete warning a count follows the word ("подменю: 2"), so "submenu"/"voice message"
# use the plural there regardless of the number.
_PLURALS = {
    "en": {
        "message": ("message", "messages"),
        "submenu": ("submenu", "submenus"),
        "voice message": ("voice message", "voice messages"),
    },
    "ru": {
        "message": ("сообщение", "сообщения", "сообщений"),
        "submenu": ("подменю", "подменю", "подменю"),
        "voice message": ("голосовые сообщения", "голосовые сообщения", "голосовые сообщения"),
    },
}

_RU_MONTHS = [
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]


def _lang() -> str:
    return "ru" if settings.VOICE_LANGUAGE.lower() == "ru" else "en"


def t(name: str, /, **values) -> str:
    """The phrase `name` in the configured language, with {placeholders} filled in.

    `name` is positional-only, so a phrase may have its own {key} or {name} placeholder.
    """
    catalog = RU if _lang() == "ru" else EN
    return catalog.get(name, EN[name]).format(**values)


def plural(n: int, word: str) -> str:
    """The right form of `word` for the number `n` (without the number itself)."""
    forms = _PLURALS[_lang()][word]
    if len(forms) == 2:
        return forms[0] if n == 1 else forms[1]
    if n % 10 == 1 and n % 100 != 11:
        return forms[0]
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return forms[1]
    return forms[2]


def spoken_date(dt: datetime) -> str:
    """'October 24 at 3:45 PM' / '24 октября в 15:45': the clock time the Voicemail page shows."""
    if _lang() == "ru":
        return f"{dt.day} {_RU_MONTHS[dt.month - 1]} в {dt.hour}:{dt.minute:02d}"
    hour = dt.hour % 12 or 12
    return f"{dt:%B} {dt.day} at {hour}:{dt.minute:02d} {'AM' if dt.hour < 12 else 'PM'}"
