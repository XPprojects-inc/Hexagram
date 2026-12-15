import asyncio
import json
import re
import ssl
import urllib.error
import urllib.request
from html.parser import HTMLParser

import certifi


class Notice(Exception):
    """Only these messages can be rendered verbatim."""


class RetryLater(Notice):
    def __init__(self, seconds):
        self.seconds = max(1, int(seconds))
        super().__init__(f"Telegram просит подождать {self.seconds} с.")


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
                try:
                    seconds = int(json.loads(ex.read(8192))["parameters"]["retry_after"])
                except (ValueError, TypeError, KeyError, OSError):
                    seconds = 30
                raise RetryLater(seconds) from None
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


# Public pages may return a login screen or a generic landing page with HTTP 200.
# Treat unverifiable pages as manual links, never as matches.
PAGES = {"ВКонтакте": "vk.com", "Одноклассники": "ok.ru", "MAX": "max.ru"}


class PageMetadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "meta" and values.get("content"):
            self.meta[values.get("property")] = values["content"].strip()
        if tag == "link" and values.get("rel") == "canonical":
            self.meta["canonical"] = values.get("href")


def page_preview(url):
    context = ssl.create_default_context(cafile=certifi.where())
    opener = urllib.request.build_opener(NoRedirect, urllib.request.HTTPSHandler(context=context))
    req = urllib.request.Request(url, headers={"Accept": "text/html", "User-Agent": "Hexagram/0.5"})
    with opener.open(req, timeout=7) as response:
        if response.headers.get_content_type() != "text/html":
            return ""
        return response.read(192 * 1024).decode("utf-8", errors="replace").split("</head>", 1)[0]


def public_page(provider, handle):
    url = "https://" + PAGES[provider] + "/" + username(handle)
    result = dict(source=provider, url=url, status="link")
    parser = PageMetadata()
    try:
        parser.feed(page_preview(url))
        meta = parser.meta
        refs = [v for v in (meta.get("canonical"), meta.get("og:url")) if v]
        if (
            refs
            and all(ref.rstrip("/").casefold() == url.casefold() for ref in refs)
            and meta.get("og:title")
            and meta.get("og:image")
            and (
                meta.get("og:type") in ("profile", "article", "group") or meta.get("og:description")
            )
        ):
            result.update(status="public", title=meta["og:title"][:100])
    except (OSError, ValueError, AssertionError):
        pass
    if provider == "Одноклассники" and result["status"] == "link":
        result["url"] = "https://ok.ru/search?st.query=" + username(handle)
    return result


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
