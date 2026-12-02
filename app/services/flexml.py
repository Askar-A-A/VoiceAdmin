"""CarrierX FlexML call-control markup generation (ported verbatim).

FlexML is CarrierX's TwiML-equivalent: an XML document the telephony platform
fetches from our webhook and executes (play audio, gather digits, dial, record).
All XML lives here, so any syntax corrections are a one-file change.
"""
from xml.sax.saxutils import escape, quoteattr

from app.services.prompts import t


def _document(inner: str) -> str:
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<Response>{inner}</Response>'


def gather_access_code(action_url: str, num_digits: int = 6) -> str:
    return _document(
        f'<Gather numDigits="{num_digits}" finishOnKey="#" action={quoteattr(action_url)} method="POST" timeout="8">'
        f'<Say>{escape(t("enter_access_code"))}</Say>'
        f'</Gather>'
        f'<Say>{escape(t("no_access_code"))}</Say>'
        f'<Hangup/>'
    )


def play_and_gather(play_url: str | None, action_url: str) -> str:
    gather = f'<Gather numDigits="1" action={quoteattr(action_url)} method="POST" timeout="6">'
    if play_url:
        gather += f'<Play>{escape(play_url)}</Play>'
    gather += '</Gather>'
    return _document(gather + '<Hangup/>')


def play_only(play_url: str | None) -> str:
    inner = f'<Play>{escape(play_url)}</Play>' if play_url else ''
    return _document(inner + '<Hangup/>')


def dial(number: str) -> str:
    return _document(f'<Dial>{escape(number)}</Dial>')


def record(
    play_url: str | None,
    action_url: str,
    max_length: int = 120,
    say_text: str | None = None,
    container_sid: str | None = None,
    callback_url: str | None = None,
    finish_on_key: str | None = None,
) -> str:
    """CarrierX FlexML <Record>.

    Unlike TwiML, CarrierX saves nothing unless the recording has a storage
    container (`containerSid`). `action` returns the next instructions once the
    recording ends; `callbackUrl` receives the recording data after the call ends
    (RecordingFileSid, RecordingUrl, ...) — it is what catches callers who hang up
    mid-recording, when `action` is never requested.
    """
    inner = f'<Play>{escape(play_url)}</Play>' if play_url else ''
    if say_text:
        inner += f'<Say>{escape(say_text)}</Say>'
    attrs = f'action={quoteattr(action_url)} method="POST" maxLength="{max_length}" playBeep="true"'
    if container_sid:
        attrs += f' containerSid={quoteattr(container_sid)}'
    if callback_url:
        attrs += f' callbackUrl={quoteattr(callback_url)}'
    if finish_on_key:
        attrs += f' finishOnKey={quoteattr(finish_on_key)}'
    inner += f'<Record {attrs}></Record>'
    return _document(inner)


def prompt(
    text: str,
    action_url: str,
    num_digits: int = 1,
    finish_on_key: str | None = None,
    play_url: str | None = None,
    intro: str | None = None,
    attempts: int = 3,
) -> str:
    """Ask for keypad input, repeating the question up to `attempts` times on silence.

    FlexML runs verbs in order, so a Gather that times out simply falls through
    to the next copy of itself; after the last one the call ends.
    `intro` and then `play_url` are played once, before the first question.
    """
    attrs = f'numDigits="{num_digits}" action={quoteattr(action_url)} method="POST" timeout="8"'
    if finish_on_key:
        attrs += f' finishOnKey={quoteattr(finish_on_key)}'
    head = ''
    if intro:
        head += f'<Say>{escape(intro)}</Say>'
    if play_url:
        head += f'<Play>{escape(play_url)}</Play>'
    gather = f'<Gather {attrs}><Say>{escape(text)}</Say></Gather>'
    return _document(head + gather * attempts + f'<Say>{escape(t("goodbye"))}</Say><Hangup/>')


def say(text: str) -> str:
    return _document(f'<Say>{escape(text)}</Say><Hangup/>')


def review_menu(action_url: str, play_url: str | None = None) -> str:
    """Post-recording menu; `play_url` plays the caller's own message back first."""
    gather = f'<Gather numDigits="1" action={quoteattr(action_url)} method="POST" timeout="8">'
    if play_url:
        gather += f'<Play>{escape(play_url)}</Play>'
    gather += f'<Say>{escape(t("caller_review_menu"))}</Say></Gather>'
    return _document(gather + f'<Say>{escape(t("message_saved"))}</Say><Hangup/>')
