"""Editing the phone menu by phone (admin mode).

The owner presses * on their main menu and enters the admin PIN (see
voice.menu_input). After that every URL carries a signed, short-lived token `t`
with the owner's id: these webhooks are public, so without it anyone who
guessed a URL could change someone's menu.

Admin keys in any menu:
    1 listen to the greeting      2 record a new greeting
    3 go to a submenu             4 add a submenu
    5 change the menu type        6 delete this menu
    7 listen to voice messages    0 go up one level
    9 repeat
    * exit and hear the menu as a caller

The main menu's type can't be changed by phone: only a "playback" main menu
gathers a keypress, so any other type would lock the owner out of admin mode.
"""
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Request, Depends
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import verify_password
from app.db.session import get_db
from app.models.audio import AudioFile
from app.models.ivr import IVRConfig, Menu, PLAYBACK_ONLY, PLAYBACK_AND_RECORD, DIAL_OUT
from app.models.voicemail import VoiceMessage
from app.services import flexml
from app.services.carrierx import delete_from_carrierx
from app.services.prompts import plural, spoken_date, t
from app.routers.voice import (
    _abs, _param, _params, _play_url, _render_menu, _xml, admin_pin_prompt,
)

router = APIRouter()

MAX_PIN_ATTEMPTS = 3          # per call
MAX_FAILED_BEFORE_LOCK = 5    # across calls
LOCK_DURATION = timedelta(minutes=15)
SESSION_SECONDS = 30 * 60     # since the last keypress: every response carries a fresh token

_signer = URLSafeTimedSerializer(settings.SECRET_KEY, salt="voice-admin")


# --- session token -----------------------------------------------------------

def _owner_from_token(params: dict) -> int | None:
    try:
        return _signer.loads(_param(params, "t"), max_age=SESSION_SECONDS)
    except BadSignature:  # also covers an expired token
        return None


def _url(request: Request, path: str, token: str, **extra) -> str:
    return _abs(request, f"{path}?{urlencode({'t': token, **extra})}")


def _expired() -> str:
    return flexml.say(t("session_expired"))


# --- what the owner hears ----------------------------------------------------

def _label(menu: Menu) -> str:
    """"the main menu" or "menu 2, 1" (keys from the root): names may not be English."""
    if menu.is_root:
        return t("main_menu")
    return t("menu_path", path=", ".join(_path_keys(menu)))


def _spell(number: str) -> str:
    """Digits separated by spaces, so text-to-speech reads them one by one."""
    return " ".join(ch for ch in number if ch.isdigit())


def _keys_list(keys: list[str]) -> str:
    keys = [t("star") if k == "*" else t("pound") if k == "#" else k for k in keys]
    return keys[0] if len(keys) == 1 else ", ".join(keys[:-1]) + f" {t('and')} " + keys[-1]


def _describe(menu: Menu) -> str:
    parts = [t("you_are_in", label=_label(menu))]
    if menu.menu_type == DIAL_OUT:
        parts.append(t("type_dial_out", number=_spell(menu.dial_out_number)))
    elif menu.menu_type == PLAYBACK_AND_RECORD:
        parts.append(t("type_record"))
    else:
        parts.append(t("type_playback"))
    parts.append(t("greeting_yes") if menu.greeting else t("greeting_no"))
    keys = [child.key for child in menu.children]
    if keys:
        parts.append(t("submenu_many" if len(keys) > 1 else "submenu_one", keys=_keys_list(keys)))
    else:
        parts.append(t("submenu_none"))
    return " ".join(parts)


def _options(menu: Menu) -> str:
    options = []
    if menu.greeting:
        options.append(t("opt_listen"))
    options.append(t("opt_record"))
    if menu.children:
        options.append(t("opt_goto"))
    if _free_keys(menu):
        options.append(t("opt_add"))
    if not menu.is_root:
        options.append(t("opt_type_delete"))
    options.append(t("opt_messages"))
    if not menu.is_root:
        options.append(t("opt_up"))
    options.append(t("opt_repeat_exit"))
    return " ".join(options)


# Keys a submenu can get by phone: 0 is "go back", * and # are awkward to dial.
PHONE_KEYS = [str(d) for d in range(1, 10)]

TYPE_BY_DIGIT = {"1": PLAYBACK_ONLY, "2": PLAYBACK_AND_RECORD, "3": DIAL_OUT}


def _free_keys(menu: Menu) -> list[str]:
    used = {child.key for child in menu.children}
    return [k for k in PHONE_KEYS if k not in used]


def _path_keys(menu: Menu) -> list[str]:
    keys = []
    node = menu
    while node.parent is not None:
        keys.append(node.key)
        node = node.parent
    return list(reversed(keys))


def _count_below(db: Session, menu: Menu) -> tuple[int, int]:
    """(submenus, voice messages) that deleting `menu` would also remove."""
    ids = []
    stack = [menu]
    while stack:
        node = stack.pop()
        ids.append(node.id)
        stack.extend(node.children)
    messages = db.query(VoiceMessage).filter(VoiceMessage.menu_id.in_(ids)).count()
    return len(ids) - 1, messages


def _type_prompt(request: Request, menu: Menu, token: str, key: str = "", intro: str | None = None) -> str:
    """Ask for a menu type. With `key` it's for a new submenu of `menu`, otherwise for `menu` itself."""
    extra = {"key": key} if key else {}
    return flexml.prompt(t("type_question"), _url(request, f"/voice/admin/{menu.id}/type/", token, **extra), intro=intro)


def _number_prompt(request: Request, menu: Menu, token: str, key: str = "", intro: str | None = None) -> str:
    extra = {"key": key} if key else {}
    return flexml.prompt(
        t("enter_forward_number"),
        _url(request, f"/voice/admin/{menu.id}/number/", token, **extra),
        num_digits=15, finish_on_key="#", intro=intro,
    )


def _apply_type(request: Request, db: Session, menu: Menu, token: str,
                key: str, menu_type: str, number: str = "") -> str:
    """Create a submenu of `menu` on `key`, or (no key) change `menu` itself."""
    if key:
        if key not in _free_keys(menu):  # taken meanwhile, e.g. from the website
            return _admin_menu(request, menu, token, intro=t("key_used", key=key))
        child = Menu(
            owner_id=menu.owner_id, parent_id=menu.id, key=key,
            name="Menu " + "-".join(_path_keys(menu) + [key]),
            menu_type=menu_type, dial_out_number=number,
        )
        db.add(child)
        db.commit()
        db.refresh(child)
        return _admin_menu(request, child, token, intro=t("submenu_created", key=key), describe=True)
    menu.menu_type = menu_type
    if number:
        menu.dial_out_number = number
    db.commit()
    return _admin_menu(request, menu, token, intro=t("type_changed"), describe=True)


def _admin_menu(request: Request, menu: Menu, token: str, intro: str | None = None,
                describe: bool = False, play_url: str | None = None) -> str:
    if describe:
        intro = f"{intro} {_describe(menu)}" if intro else _describe(menu)
    return flexml.prompt(
        _options(menu), _url(request, f"/voice/admin/{menu.id}/choice/", token),
        intro=intro, play_url=play_url,
    )


def _record_greeting(request: Request, menu: Menu, token: str, intro: str = "") -> str:
    return flexml.record(
        None,
        _url(request, f"/voice/admin/{menu.id}/recorded/", token),
        say_text=f"{intro} {t('record_greeting')}".strip(),
        container_sid=settings.CARRIERX_CONTAINER_SID,
        finish_on_key="#",
        max_length=300,
    )


def _review(request: Request, menu: Menu, token: str, recording: str, play_url: str | None = None) -> str:
    return flexml.prompt(
        t("greeting_review"),
        _url(request, f"/voice/admin/{menu.id}/review/", token, rec=recording),
        play_url=play_url,
    )


def _owner_messages(db: Session, owner_id: int) -> list[VoiceMessage]:
    """Newest first, like the Voicemail page. Not sorted by is_new: listening marks a
    message as heard, and the order must not shift while the owner steps through it."""
    return (
        db.query(VoiceMessage)
        .join(Menu, VoiceMessage.menu_id == Menu.id)
        .filter(Menu.owner_id == owner_id)
        .order_by(VoiceMessage.received_at.desc(), VoiceMessage.id.desc())
        .all()
    )


def _message_xml(request: Request, db: Session, menu: Menu, token: str,
                 messages: list[VoiceMessage], index: int, intro: str | None = None) -> str:
    """Play message number `index`; `menu` is where * returns to."""
    if index >= len(messages):
        text = t("no_more_messages") if messages else t("no_more_voice_messages")
        return _admin_menu(request, menu, token, intro=f"{intro} {text}" if intro else text)
    vm = messages[index]
    vm.is_new = False
    db.commit()
    caller = _spell(vm.caller_number) or t("unknown_number")
    header = t("message_header", index=index + 1, total=len(messages), caller=caller,
               when=spoken_date(vm.received_at))
    return flexml.prompt(
        t("message_options"),
        _url(request, f"/voice/admin/{menu.id}/messages/", token, i=index, id=vm.id),
        intro=f"{intro} {header}" if intro else header,
        play_url=_abs(request, f"/voice/play/{quote(vm.recording_sid, safe='')}/"),
    )


def _get_menu(db: Session, pk: int, owner_id: int) -> Menu | None:
    return db.query(Menu).filter(Menu.id == pk, Menu.owner_id == owner_id).first()


# --- webhooks ----------------------------------------------------------------

@router.api_route("/voice/admin/login/", methods=["GET", "POST"])
async def admin_login(request: Request, db: Session = Depends(get_db)):
    params = await _params(request)
    owner_id = int(_param(params, "owner")) if _param(params, "owner").isdigit() else None
    attempt = int(_param(params, "attempt")) if _param(params, "attempt").isdigit() else 1
    config = db.query(IVRConfig).filter(IVRConfig.owner_id == owner_id).first() if owner_id else None
    root = db.query(Menu).filter(Menu.owner_id == owner_id, Menu.parent_id.is_(None)).first() if owner_id else None
    if not config or not config.admin_pin or not root:
        return _xml(flexml.say(t("admin_not_set_up")))

    now = datetime.now(timezone.utc)
    if config.admin_locked_until and config.admin_locked_until > now:
        return _xml(flexml.say(t("admin_locked")))

    pin = _param(params, "Digits")
    if not pin:
        return _xml(admin_pin_prompt(request, owner_id, attempt))
    if verify_password(pin, config.admin_pin):
        config.admin_failed_attempts = 0
        config.admin_locked_until = None
        db.commit()
        token = _signer.dumps(owner_id)
        return _xml(_admin_menu(request, root, token, intro=t("admin_mode"), describe=True))

    # `attempt` (in the URL) only ends this call; the DB counter is what stops guessing.
    config.admin_failed_attempts += 1
    if config.admin_failed_attempts >= MAX_FAILED_BEFORE_LOCK:
        config.admin_failed_attempts = 0
        config.admin_locked_until = now + LOCK_DURATION
        db.commit()
        return _xml(flexml.say(t("pin_locked_now")))
    db.commit()
    if attempt >= MAX_PIN_ATTEMPTS:
        return _xml(flexml.say(t("pin_too_many")))
    return _xml(admin_pin_prompt(request, owner_id, attempt + 1, intro=t("pin_wrong")))


@router.api_route("/voice/admin/{pk}/", methods=["GET", "POST"])
async def admin_menu(request: Request, pk: int, db: Session = Depends(get_db)):
    params = await _params(request)
    owner_id = _owner_from_token(params)
    menu = _get_menu(db, pk, owner_id) if owner_id else None
    if not menu:
        return _xml(_expired())
    return _xml(_admin_menu(request, menu, _signer.dumps(owner_id), describe=True))


@router.api_route("/voice/admin/{pk}/choice/", methods=["GET", "POST"])
async def admin_choice(request: Request, pk: int, db: Session = Depends(get_db)):
    params = await _params(request)
    owner_id = _owner_from_token(params)
    menu = _get_menu(db, pk, owner_id) if owner_id else None
    if not menu:
        return _xml(_expired())
    token = _signer.dumps(owner_id)
    digit = _param(params, "Digits")

    if digit == "1":
        if menu.greeting:
            return _xml(_admin_menu(request, menu, token, play_url=_play_url(request, menu)))
        return _xml(_admin_menu(request, menu, token, intro=t("no_greeting")))
    if digit == "2":
        return _xml(_record_greeting(request, menu, token))
    if digit == "3":
        if menu.children:
            return _xml(flexml.prompt(
                t("press_submenu_key"), _url(request, f"/voice/admin/{menu.id}/goto/", token),
            ))
        return _xml(_admin_menu(request, menu, token, intro=t("no_submenus")))
    if digit == "4":
        free = _free_keys(menu)
        if not free:
            return _xml(_admin_menu(request, menu, token, intro=t("all_keys_used")))
        return _xml(flexml.prompt(
            t("press_new_key", keys=_keys_list(free)),
            _url(request, f"/voice/admin/{menu.id}/add/", token),
        ))
    if digit == "5" and not menu.is_root:
        return _xml(_type_prompt(request, menu, token))
    if digit == "6" and not menu.is_root:
        submenus, messages = _count_below(db, menu)
        extras = []
        if submenus:
            extras.append(t("delete_item", n=submenus, word=plural(submenus, "submenu")))
        if messages:
            extras.append(t("delete_item", n=messages, word=plural(messages, "voice message")))
        warning = t("delete_warning", label=_label(menu))
        if extras:
            warning += t("delete_with", items=f" {t('and')} ".join(extras))
        return _xml(flexml.prompt(
            t("confirm_delete"),
            _url(request, f"/voice/admin/{menu.id}/delete/", token),
            intro=warning + ".",
        ))
    if digit == "7":
        messages = _owner_messages(db, owner_id)
        if not messages:
            return _xml(_admin_menu(request, menu, token, intro=t("no_messages")))
        new = sum(1 for vm in messages if vm.is_new)
        intro = t("messages_summary", count=f"{len(messages)} {plural(len(messages), 'message')}", new=new)
        return _xml(_message_xml(request, db, menu, token, messages, 0, intro=intro))
    if digit == "0":
        if menu.parent:
            return _xml(_admin_menu(request, menu.parent, token, describe=True))
        return _xml(_admin_menu(request, menu, token, intro=t("already_main")))
    if digit == "9":
        return _xml(_admin_menu(request, menu, token, describe=True))
    if digit == "*":
        root = db.query(Menu).filter(Menu.owner_id == owner_id, Menu.parent_id.is_(None)).first()
        return _xml(_render_menu(request, root))
    return _xml(_admin_menu(request, menu, token, intro=t("not_available")))


@router.api_route("/voice/admin/{pk}/goto/", methods=["GET", "POST"])
async def admin_goto(request: Request, pk: int, db: Session = Depends(get_db)):
    params = await _params(request)
    owner_id = _owner_from_token(params)
    menu = _get_menu(db, pk, owner_id) if owner_id else None
    if not menu:
        return _xml(_expired())
    token = _signer.dumps(owner_id)
    digit = _param(params, "Digits")
    child = db.query(Menu).filter(Menu.parent_id == menu.id, Menu.key == digit).first() if digit else None
    if child:
        return _xml(_admin_menu(request, child, token, describe=True))
    return _xml(_admin_menu(request, menu, token, intro=t("no_submenu_on_key", key=digit) if digit else t("no_submenu_on_that_key")))


@router.api_route("/voice/admin/{pk}/recorded/", methods=["GET", "POST"])
async def admin_recorded(request: Request, pk: int, db: Session = Depends(get_db)):
    """<Record> action: the owner finished recording (pressed # or went silent)."""
    params = await _params(request)
    owner_id = _owner_from_token(params)
    menu = _get_menu(db, pk, owner_id) if owner_id else None
    if not menu:
        return _xml(_expired())
    token = _signer.dumps(owner_id)
    recording = _param(params, "RecordingFileSid") or _param(params, "RecordingSid")
    if not recording:
        return _xml(_admin_menu(request, menu, token, intro=t("no_recording")))
    return _xml(_review(request, menu, token, recording))


@router.api_route("/voice/admin/{pk}/review/", methods=["GET", "POST"])
async def admin_review(request: Request, pk: int, db: Session = Depends(get_db)):
    params = await _params(request)
    owner_id = _owner_from_token(params)
    menu = _get_menu(db, pk, owner_id) if owner_id else None
    if not menu:
        return _xml(_expired())
    token = _signer.dumps(owner_id)
    recording = _param(params, "rec")
    digit = _param(params, "Digits")
    if not recording:
        return _xml(_admin_menu(request, menu, token, intro=t("no_recording")))

    if digit == "1":
        play_url = _abs(request, f"/voice/play/{quote(recording, safe='')}/")
        return _xml(_review(request, menu, token, recording, play_url=play_url))
    if digit == "2":
        delete_from_carrierx(recording)
        return _xml(_record_greeting(request, menu, token))
    if digit == "3":
        audio = db.query(AudioFile).filter(AudioFile.file_sid == recording).first()
        if not audio:  # pressing 3 twice must not try to insert the same file_sid again
            audio = AudioFile(
                owner_id=owner_id,
                name=t("phone_recording_name", label=_label(menu), when=f"{datetime.now():%Y-%m-%d %H:%M}"),
                file_sid=recording,
                container_sid=settings.CARRIERX_CONTAINER_SID,
            )
            db.add(audio)
            db.flush()
        # The previous greeting stays in the Audio library: it may be an uploaded file.
        menu.greeting_id = audio.id
        db.commit()
        db.refresh(menu)
        return _xml(_admin_menu(request, menu, token, intro=t("greeting_saved")))
    if digit == "*":
        delete_from_carrierx(recording)
        return _xml(_admin_menu(request, menu, token, intro=t("recording_discarded")))
    return _xml(_review(request, menu, token, recording))


@router.api_route("/voice/admin/{pk}/add/", methods=["GET", "POST"])
async def admin_add(request: Request, pk: int, db: Session = Depends(get_db)):
    """Key for a new submenu chosen; next ask for its type."""
    params = await _params(request)
    owner_id = _owner_from_token(params)
    menu = _get_menu(db, pk, owner_id) if owner_id else None
    if not menu:
        return _xml(_expired())
    token = _signer.dumps(owner_id)
    key = _param(params, "Digits")
    if key not in _free_keys(menu):
        reason = t("key_used", key=key) if key in PHONE_KEYS else t("use_key_1_9")
        return _xml(_admin_menu(request, menu, token, intro=reason))
    return _xml(_type_prompt(request, menu, token, key=key))


@router.api_route("/voice/admin/{pk}/type/", methods=["GET", "POST"])
async def admin_type(request: Request, pk: int, db: Session = Depends(get_db)):
    params = await _params(request)
    owner_id = _owner_from_token(params)
    menu = _get_menu(db, pk, owner_id) if owner_id else None
    if not menu or (menu.is_root and not _param(params, "key")):
        return _xml(_expired())
    token = _signer.dumps(owner_id)
    key = _param(params, "key")
    menu_type = TYPE_BY_DIGIT.get(_param(params, "Digits"))
    if not menu_type:
        return _xml(_type_prompt(request, menu, token, key=key, intro=t("not_available")))
    if menu_type == DIAL_OUT:
        return _xml(_number_prompt(request, menu, token, key=key))
    return _xml(_apply_type(request, db, menu, token, key, menu_type))


@router.api_route("/voice/admin/{pk}/number/", methods=["GET", "POST"])
async def admin_number(request: Request, pk: int, db: Session = Depends(get_db)):
    """Forwarding number entered; read it back and ask to confirm."""
    params = await _params(request)
    owner_id = _owner_from_token(params)
    menu = _get_menu(db, pk, owner_id) if owner_id else None
    if not menu:
        return _xml(_expired())
    token = _signer.dumps(owner_id)
    key = _param(params, "key")
    number = _param(params, "Digits").replace("#", "")
    if not (number.isdigit() and 7 <= len(number) <= 15):
        return _xml(_number_prompt(request, menu, token, key=key, intro=t("number_invalid")))
    extra = {"key": key} if key else {}
    return _xml(flexml.prompt(
        t("confirm_number"),
        _url(request, f"/voice/admin/{menu.id}/number/confirm/", token, num=number, **extra),
        intro=t("you_entered", number=_spell(number)),
    ))


@router.api_route("/voice/admin/{pk}/number/confirm/", methods=["GET", "POST"])
async def admin_number_confirm(request: Request, pk: int, db: Session = Depends(get_db)):
    params = await _params(request)
    owner_id = _owner_from_token(params)
    menu = _get_menu(db, pk, owner_id) if owner_id else None
    if not menu:
        return _xml(_expired())
    token = _signer.dumps(owner_id)
    key = _param(params, "key")
    number = _param(params, "num")
    if _param(params, "Digits") == "1" and number.isdigit():
        return _xml(_apply_type(request, db, menu, token, key, DIAL_OUT, number))
    return _xml(_number_prompt(request, menu, token, key=key))


@router.api_route("/voice/admin/{pk}/delete/", methods=["GET", "POST"])
async def admin_delete(request: Request, pk: int, db: Session = Depends(get_db)):
    params = await _params(request)
    owner_id = _owner_from_token(params)
    menu = _get_menu(db, pk, owner_id) if owner_id else None
    if not menu or menu.is_root:
        return _xml(_expired())
    token = _signer.dumps(owner_id)
    if _param(params, "Digits") != "1":
        return _xml(_admin_menu(request, menu, token, intro=t("nothing_deleted")))
    parent = menu.parent
    label = _label(menu)
    db.delete(menu)  # submenus go with it (cascade), voice messages via the DB foreign key
    db.commit()
    db.refresh(parent)
    return _xml(_admin_menu(request, parent, token, intro=t("menu_deleted", label=label[:1].upper() + label[1:]), describe=True))


@router.api_route("/voice/admin/{pk}/messages/", methods=["GET", "POST"])
async def admin_messages(request: Request, pk: int, db: Session = Depends(get_db)):
    """Keypress after a voice message: `i` is its position, `id` the message itself."""
    params = await _params(request)
    owner_id = _owner_from_token(params)
    menu = _get_menu(db, pk, owner_id) if owner_id else None
    if not menu:
        return _xml(_expired())
    token = _signer.dumps(owner_id)
    index = int(_param(params, "i")) if _param(params, "i").isdigit() else 0
    digit = _param(params, "Digits")

    if digit == "*":
        return _xml(_admin_menu(request, menu, token, describe=True))
    if digit == "3":
        return _xml(_message_xml(request, db, menu, token, _owner_messages(db, owner_id), index + 1))
    if digit == "2":
        messages = _owner_messages(db, owner_id)
        vm = next((m for m in messages if str(m.id) == _param(params, "id")), None)
        if vm:
            delete_from_carrierx(vm.recording_sid)
            db.delete(vm)
            db.commit()
            messages.remove(vm)
        # The next message has moved into this position, so stay on the same index.
        return _xml(_message_xml(request, db, menu, token, messages, index, intro=t("message_deleted")))
    return _xml(_message_xml(request, db, menu, token, _owner_messages(db, owner_id), index))
