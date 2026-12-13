from collections.abc import Mapping
import json
from typing import NotRequired, TypedDict, cast
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .config import Config


class TelegramError(Exception):
    pass


class TelegramCommand(TypedDict):
    command: str
    description: str


class TelegramChat(TypedDict):
    id: int


class TelegramMessage(TypedDict):
    chat: TelegramChat
    message_id: int
    text: NotRequired[str]


class TelegramUpdate(TypedDict):
    update_id: int
    message: NotRequired[TelegramMessage]


def telegram_request(
    config: Config, method: str, payload: Mapping[str, object], timeout: float = 10,
) -> object:
    request = Request(
        f"https://api.telegram.org/bot{config.telegram_bot_token}/{method}",
        data=json.dumps(dict(payload)).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            result: object = json.load(response)
    except HTTPError as error:
        raise TelegramError(f"Telegram {method} returned HTTP {error.code}.") from None
    except (OSError, ValueError) as error:
        raise TelegramError(f"Telegram request failed ({type(error).__name__}).") from None
    if not isinstance(result, dict) or result.get("ok") is not True:
        raise TelegramError(f"Telegram did not confirm {method}.")
    return result.get("result")


def send_telegram(config: Config, message: str, reply_to: int | None = None) -> None:
    payload: dict[str, object] = {"chat_id": config.telegram_chat_id, "text": message}
    if reply_to is not None:
        payload["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
    telegram_request(config, "sendMessage", payload)


def register_telegram_commands(config: Config) -> None:
    scope = {"type": "chat", "chat_id": int(config.telegram_chat_id)}
    result = telegram_request(config, "getMyCommands", {"scope": scope})
    if not isinstance(result, list):
        raise TelegramError("Telegram returned an invalid command list.")
    commands = cast(list[TelegramCommand], result)
    if not any(command["command"] == "status" for command in commands):
        commands.append({"command": "status", "description": "Ver el estado de la batería"})
        telegram_request(config, "setMyCommands", {"scope": scope, "commands": commands})


def get_bot_username(config: Config) -> str:
    bot = telegram_request(config, "getMe", {})
    username: object = bot.get("username") if isinstance(bot, dict) else None
    if not isinstance(username, str):
        raise TelegramError("Telegram did not return a bot username.")
    return username


def get_updates(config: Config, offset: int, poll_timeout: int) -> list[TelegramUpdate]:
    result = telegram_request(
        config,
        "getUpdates",
        {"offset": offset, "timeout": poll_timeout, "allowed_updates": ["message"]},
        timeout=30,
    )
    if not isinstance(result, list):
        raise TelegramError("Telegram returned an invalid update list.")
    return cast(list[TelegramUpdate], result)
