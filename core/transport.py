import asyncio
import json
import re
import ssl
import urllib.error
import urllib.request

import certifi


class Notice(Exception):
    """Only these messages can be rendered verbatim."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(url, payload=None, timeout=12, limit=1_000_000):
    # Disable redirects even for public lookups. A Bot API URL contains the token.
    context = ssl.create_default_context(cafile=certifi.where())
    opener = urllib.request.build_opener(NoRedirect, urllib.request.HTTPSHandler(context=context))
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "User-Agent": "Hexagram/0.1",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    with opener.open(req, timeout=timeout) as response:
        raw = response.read(limit + 1)
        if len(raw) > limit:
            raise OSError()
        return json.loads(raw)


class Bot:
    def __init__(self, token):
        if not re.fullmatch(r"[1-9]\d{4,15}:[A-Za-z0-9_-]{25,100}", token):
            raise Notice("Проверьте формат токена BotFather.")
        self._token = token

    async def call(self, method, **params):
        try:
            response = await asyncio.to_thread(
                request,
                "https://api.telegram.org/bot" + self._token + "/" + method,
                params,
                32 if method == "getUpdates" else 15,
                6_000_000,
            )
        except urllib.error.HTTPError as ex:
            if ex.code in (401, 404):
                raise Notice("Telegram отклонил токен бота.") from None
            if ex.code == 409:
                raise Notice("Обновления уже получает другой клиент или webhook.") from None
            if ex.code == 429:
                raise Notice("Telegram временно ограничил запросы. Повторите позже.") from None
            raise Notice("Bot API отклонил запрос. Проверьте права бота и ID чата.") from None
        if not response.get("ok"):
            raise Notice("Bot API отклонил запрос.")
        return response["result"]

    async def login(self):
        me = await self.call("getMe")
        info = await self.call("getWebhookInfo")
        return me, bool(info.get("url"))


def username(value):
    match = re.fullmatch(r"(?:(?:https?://)?t\.me/|@)?([A-Za-z0-9_]{1,32})/?", value.strip(), re.I)
    if not match:
        raise Notice("Укажите один публичный @username или ссылку t.me/username.")
    return match[1]


# Match provider-reported handles, not arbitrary 200 responses.
PUBLIC = {
    "GitHub": ("https://api.github.com/users/{}", "login", "https://github.com/{}"),
    "GitLab": ("https://gitlab.com/api/v4/users?username={}", "username", "https://gitlab.com/{}"),
    "DEV": ("https://dev.to/api/users/by_username?url={}", "username", "https://dev.to/{}"),
    "Chess.com": (
        "https://api.chess.com/pub/player/{}",
        "username",
        "https://www.chess.com/member/{}",
    ),
    "Codeberg": ("https://codeberg.org/api/v1/users/{}", "login", "https://codeberg.org/{}"),
}


def lookup(provider, handle):
    endpoint, field, profile = PUBLIC[provider]
    result = dict(source=provider, url=profile.format(handle), status="unknown")
    try:
        data = request(endpoint.format(handle), timeout=7)
        if isinstance(data, list):
            if not data:
                result["status"] = "missing"
                return result
            data = data[0]
        if data.get(field, "").casefold() == handle.casefold():
            result["status"] = "found"
    except urllib.error.HTTPError as ex:
        if ex.code == 404:
            result["status"] = "missing"
    except (OSError, ValueError, AttributeError, IndexError):
        pass
    return result
