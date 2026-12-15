"""Stories, short video messages, and Telegram-authenticated app launches."""

import asyncio
import base64
import io
import re
import time
from urllib.parse import urlsplit, parse_qs
from telethon import functions as f, types as t, utils
from records import title
from transport import Notice
from library import limited, filetype


def app_address(value):
    value = value.strip()
    if value.startswith(("t.me/", "telegram.me/")):
        value = "https://" + value
    parsed = urlsplit(value if "://" in value else "https://t.me/" + value.lstrip("@"))
    if parsed.scheme != "https" or parsed.netloc not in ("t.me", "telegram.me"):
        raise Notice("Укажите @имя_бота или ссылку t.me/бот/приложение.")
    parts = parsed.path.strip("/").split("/")
    start = parse_qs(parsed.query).get("startapp", [""])[0]
    if not (
        1 <= len(parts) <= 2
        and re.fullmatch("[A-Za-z][A-Za-z0-9_]{2,31}", parts[0])
        and all(re.fullmatch("[a-zA-Z0-9_]{1,64}", x) for x in parts[1:])
        and re.fullmatch("[a-zA-Z0-9_-]{0,512}", start)
    ):
        raise Notice("Некорректная ссылка на мини-приложение.")
    return parts[0], parts[1] if len(parts) == 2 else "", start


def web_origin(url):
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or "\\" in url
        or any(ord(c) <= 32 for c in url)
    ):
        raise Notice("Небезопасный адрес мини-приложения.")
    return parsed.hostname


def media_upload(d, round_video=False):
    raw = base64.b64decode(d["bytes"], validate=True)
    if not 0 < len(raw) <= 16 * 1024**2:
        raise Notice("Допустимый размер до 16 МБ.")
    video = raw[4:8] == b"ftyp"
    if not video and (round_video or not raw.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n"))):
        raise Notice("Нужно изображение JPEG, PNG или видео MP4.")
    file = io.BytesIO(raw)
    file.name = (
        "circle.mp4"
        if round_video
        else "story.mp4"
        if video
        else "story.jpg"
        if raw[0] == 255
        else "story.png"
    )
    attrs = []
    if video:
        w, h, seconds = int(d["width"]), int(d["height"]), float(d["seconds"])
        if not (0 < seconds <= 60 and 0 < w <= 8192 and 0 < h <= 8192) or (round_video and w != h):
            raise Notice("Проверьте размеры видео и длительность до минуты.")
        attrs = [
            t.DocumentAttributeVideo(
                seconds, w, h, round_message=round_video, supports_streaming=True
            )
        ]
    return file, attrs


class Social:
    operations = {
        "stories",
        "storyRead",
        "storySend",
        "storyDelete",
        "storyPin",
        "storyReact",
        "storyViewers",
        "miniApp",
        "circleSend",
    }

    def __init__(self, client):
        self.c = client
        self.tg = client.tg
        self.page = ""
        self.apps = None
        self.items = {}
        self.peers = {}
        self.me = None

    def close(self):
        if self.apps:
            self.apps.cancel()
            self.apps = None
        if hasattr(self.c.host, "closeMini"):
            self.c.host.closeMini()
        self.items.clear()
        self.peers.clear()

    async def keep_alive(self, peer, bot, query):
        try:
            while self.c.tg is self.tg:
                await asyncio.sleep(45)
                if not self.c.host.miniVisible():
                    return
                if query:
                    await self.tg(f.messages.ProlongWebViewRequest(peer, bot, query))
        except Exception:
            self.c.host.closeMini()

    async def launch(self, d):
        username, short, start = app_address(d["address"])
        bot = await self.tg.get_entity("@" + username)
        if (
            not isinstance(bot, t.User)
            or not bot.bot
            or not any(
                str(v).lower() == username.lower()
                for v in [bot.username] + [a.username for a in bot.usernames or [] if a.active]
            )
        ):
            raise Notice("Имя не принадлежит боту.")
        peer = utils.get_input_peer(bot)
        user = utils.get_input_user(bot)
        platform = "android" if self.c.host.platform() == "Android" else "tdesktop"
        params = dict(peer=peer, platform=platform, start_param=start or None)
        if short:
            app = t.InputBotAppShortName(user, short)
            req = f.messages.RequestAppWebViewRequest(app=app, write_allowed=False, **params)
        else:
            req = f.messages.RequestMainWebViewRequest(bot=user, **params)
        result = await self.tg(req)
        self.show_app(peer, user, result)

    async def button_app(self, cid, bot, kind):
        web_origin(kind.url)
        peer = await self.tg.get_input_entity(cid)
        user = utils.get_input_user(bot)
        platform = "android" if self.c.host.platform() == "Android" else "tdesktop"
        if isinstance(kind, t.ButtonTypeSimpleWebView):
            request = f.messages.RequestSimpleWebViewRequest(user, platform, url=kind.url)
        else:
            request = f.messages.RequestWebViewRequest(peer, user, platform, url=kind.url)
        self.show_app(peer, user, await self.tg(request))

    def show_app(self, peer, user, result):
        domain = web_origin(result.url)
        if self.apps:
            self.apps.cancel()
        self.c.host.openMini(result.url, domain)
        self.apps = asyncio.create_task(self.keep_alive(peer, user, result.query_id))

    def collect(self, peer, items, name, read=0, archive=False):
        cid = utils.get_peer_id(peer)
        self.peers[cid] = peer
        rows = []
        for item in items:
            if isinstance(item, t.StoryItemDeleted):
                continue
            self.items[cid, item.id] = item
            rows.append(
                dict(
                    id=item.id,
                    chat=cid,
                    name=name,
                    mine=cid == self.me,
                    unread=item.id > read and not archive,
                    date=int(item.date.timestamp()),
                    archive=archive,
                )
            )
        return rows

    async def feed(self, d):
        own = await self.tg.get_me()
        self.me = own.id
        kind = d.get("scope", "all")
        if kind in ("archive", "mine", "peer"):
            peer = own if kind != "peer" else await self.tg.get_entity(int(d["chat"]))
            inp = utils.get_input_peer(peer)
            if kind == "archive":
                result = await self.tg(
                    f.stories.GetStoriesArchiveRequest(inp, int(d.get("offset", 0)), 40)
                )
                return dict(
                    rows=self.collect(peer, result.stories, title(peer), archive=True),
                    more=len(result.stories) == 40,
                )
            data = (await self.tg(f.stories.GetPeerStoriesRequest(inp))).stories
            return dict(rows=self.collect(peer, data.stories, title(peer), data.max_read_id or 0))
        cont = bool(d.get("more") and self.page)
        page = await self.tg(
            f.stories.GetAllStoriesRequest(
                next=cont, state=self.page if cont else None, hidden=kind == "hidden"
            )
        )
        self.page = page.state
        entities = {utils.get_peer_id(v): v for v in page.users + page.chats}
        rows = []
        for group in page.peer_stories:
            p = entities.get(utils.get_peer_id(group.peer))
            if p:
                rows.extend(self.collect(p, group.stories, title(p), group.max_read_id or 0))
        return dict(rows=rows, more=bool(page.has_more))

    async def asset(self, cid, sid):
        if (cid, sid) not in self.items:
            raise Notice("Обновите список историй.")
        peer = self.peers[cid]
        data = await self.tg(f.stories.GetStoriesByIDRequest(peer, [sid]))
        item = next((x for x in data.stories if isinstance(x, t.StoryItem) and x.id == sid), None)
        if not item or (
            cid != self.me and item.expire_date.timestamp() <= time.time() and not item.pinned
        ):
            raise Notice("История больше недоступна.")
        self.items[cid, sid] = item
        doc = getattr(item.media, "document", None)
        limited(0, getattr(doc, "size", 0))
        raw = await self.tg.download_media(item.media, file=bytes, progress_callback=limited)
        if not raw:
            raise Notice("История недоступна.")
        mime = filetype(raw, getattr(doc, "mime_type", "image/jpeg"))
        if mime not in ("image/jpeg", "image/png", "video/mp4", "video/webm"):
            raise Notice("Формат истории не поддерживается.")
        return raw, mime, "story"

    async def action(self, op, d):
        if op == "miniApp":
            return await self.launch(d)
        if op == "stories":
            return await self.feed(d)
        if op == "circleSend":
            file, attrs = media_upload(d, True)
            await self.tg.send_file(
                int(d["chat"]),
                file,
                video_note=True,
                attributes=attrs,
                reply_to=d.get("reply"),
                silent=bool(d.get("silent")),
            )
            self.c.changed += 1
            return
        if op == "storySend":
            file, attrs = media_upload(d)
            rule = {
                "contacts": t.InputPrivacyValueAllowContacts,
                "friends": t.InputPrivacyValueAllowCloseFriends,
                "all": t.InputPrivacyValueAllowAll,
            }.get(d["audience"])
            if not rule:
                raise Notice("Выберите аудиторию истории.")
            upload = await self.tg.upload_file(file)
            media = (
                t.InputMediaUploadedDocument(upload, "video/mp4", attrs)
                if attrs
                else t.InputMediaUploadedPhoto(upload)
            )
            await self.tg(
                f.stories.SendStoryRequest(
                    t.InputPeerSelf(),
                    media,
                    [rule()],
                    caption=d.get("caption", "")[:2048],
                    period=86400,
                    noforwards=bool(d.get("protected")),
                )
            )
            return
        cid, sid = int(d["chat"]), int(d["id"])
        peer, item = self.peers.get(cid), self.items.get((cid, sid))
        if not peer or not isinstance(item, t.StoryItem):
            raise Notice("Откройте историю снова.")
        api = f.stories
        if op == "storyRead":
            if cid != self.me:
                await self.tg(api.ReadStoriesRequest(peer, sid))
                await self.tg(api.IncrementStoryViewsRequest(peer, [sid]))
            return dict(
                caption=item.caption or "",
                pinned=bool(item.pinned),
                liked=bool(item.sent_reaction),
                views=getattr(item.views, "views_count", 0),
            )
        if op == "storyReact":
            emoji = t.ReactionEmoji("❤") if d["like"] else t.ReactionEmpty()
            await self.tg(api.SendReactionRequest(peer, sid, emoji))
            return
        if cid != self.me:
            raise Notice("Доступно только для своей истории.")
        if op == "storyDelete":
            await self.tg(api.DeleteStoriesRequest(peer, [sid]))
            self.items.pop((cid, sid), None)
        if op == "storyPin":
            await self.tg(api.TogglePinnedRequest(peer, [sid], bool(d["pinned"])))
        if op == "storyViewers":
            data = await self.tg(api.GetStoryViewsListRequest(peer, sid, "", 100))
            return [title(u) for u in data.users]
