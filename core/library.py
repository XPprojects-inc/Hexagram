"""Account-scoped access to Telegram media, stickers and editable profiles."""

import asyncio
import base64
import gzip
import io
import json
import re
import secrets
import ssl
import time
import urllib.request
from urllib.parse import urlsplit

import certifi
from records import tg_msg, title
from telethon import functions as f
from telethon import types as t
from telethon import utils
from transport import NoRedirect, Notice

MAX = 32 * 1024**2
BLOCK = 192 * 1024
IMAGES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
TGS = "application/x-tgsticker"
PLAYABLE = IMAGES | {
    TGS,
    "video/mp4",
    "video/webm",
    "video/quicktime",
    "audio/ogg",
    "audio/webm",
    "audio/mpeg",
    "audio/mp4",
    "audio/wav",
    "audio/flac",
    "audio/aac",
}


def check_animation(blob):
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(blob)) as stream:
            raw = stream.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError
        anim = json.loads(raw)
        if not isinstance(anim, dict) or not (
            0 < anim["w"] <= 1024
            and 0 < anim["h"] <= 1024
            and 0 < anim["fr"] <= 120
            and 0 < anim["op"] <= 720
        ):
            raise ValueError
        if anim.get("fonts") or any(a.get("p") or a.get("u") for a in anim.get("assets", [])):
            raise ValueError
        return raw
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, EOFError, OSError):
        raise Notice("Не удалось открыть анимированный стикер.") from None


def filetype(blob, hint):
    if blob[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if blob[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if blob[:4] == b"RIFF" and blob[8:12] == b"WEBP":
        return "image/webp"
    if blob[:4] == b"GIF8":
        return "image/gif"
    if blob[:4] == b"OggS":
        return "audio/ogg"
    if blob[4:8] == b"ftyp":
        return "audio/mp4" if hint == "audio/mp4" else "video/mp4"
    return hint if hint in PLAYABLE else "application/octet-stream"


def clean_filename(name):
    name = re.sub(r'[\x00-\x1f<>:"/\\|?*\u202a-\u202e\u2066-\u2069]', "_", name or "file").strip(
        " ."
    )[:140]
    return "Telegram_" + (name or "file")


def avatar_bytes(data):
    if len(data) > 6_000_000:
        raise Notice("Слишком большое фото профиля.")
    raw = base64.b64decode(data, validate=True)
    if filetype(raw, "") != "image/jpeg" or not raw.endswith(b"\xff\xd9"):
        raise Notice("Для аватара нужен JPEG.")
    return raw


def bot_download(url):
    handler = urllib.request.HTTPSHandler(
        context=ssl.create_default_context(cafile=certifi.where())
    )
    with urllib.request.build_opener(NoRedirect, handler).open(url, timeout=16) as response:
        return response.read(MAX + 1)


def limited(done, total):
    if done > MAX or total and total > MAX:
        raise Notice("Файлы больше 32 МБ пока недоступны.")


def options(poll, indices):
    if poll.closed:
        raise Notice("Опрос завершён.")
    if (
        not indices
        or len(set(indices)) != len(indices)
        or not poll.multiple_choice
        and len(indices) != 1
    ):
        raise Notice("Проверьте варианты ответа.")
    if not all(type(i) == int and 0 <= i < len(poll.answers) for i in indices):
        raise Notice("Опрос изменился.")
    return [poll.answers[i].option for i in indices]


class Library:
    operations = {
        "contacts",
        "openContact",
        "newCommunity",
        "joinInvite",
        "profile",
        "saveProfile",
        "changeAvatar",
        "deleteAvatar",
        "packs",
        "pack",
        "addPack",
        "removePack",
        "sticker",
        "vote",
        "makePoll",
        "saveFile",
        "openUrl",
        "contactInfo",
        "pinMessage",
        "unpinMessage",
        "dice",
    }

    def __init__(self, client):
        self.c = client
        self.tg = client.tg
        self.documents = {}
        self.packs = {}
        self.transfers = {}
        self.limit = asyncio.Semaphore(4)
        self.demo = dict(
            first="Алексей", last="Серов", about="", username="demo_hexagram", avatar=""
        )
        self.demo_avatar = None

    async def profile(self):
        if not self.tg:
            return self.demo
        me = await self.tg.get_me()
        info = (await self.tg(f.users.GetFullUserRequest("me"))).full_user
        return dict(
            first=me.first_name or "",
            last=me.last_name or "",
            username=me.username or "",
            about=info.about or "",
            avatar=str(getattr(me.photo, "photo_id", "")),
        )

    async def edit(self, d):
        first, last, about, username = [
            str(d[k]).strip() for k in ("first", "last", "about", "username")
        ]
        username = username.lstrip("@")
        if not first or max(len(first), len(last)) > 64 or len(about) > 140:
            raise Notice("Проверьте имя и описание.")
        existing = await self.profile()
        if (
            username != existing["username"]
            and username
            and not re.fullmatch("[a-zA-Z][A-Za-z0-9_]{4,31}", username)
        ):
            raise Notice(
                "Имя пользователя должно содержать от 5 до 32 латинских букв, цифр или знаков подчёркивания."
            )
        if self.tg:
            rename = username != existing["username"]
            if rename and username and not await self.tg(f.account.CheckUsernameRequest(username)):
                raise Notice("Имя пользователя уже занято.")
            if any(
                existing[k] != v for k, v in zip(("first", "last", "about"), (first, last, about))
            ):
                await self.tg(
                    f.account.UpdateProfileRequest(first_name=first, last_name=last, about=about)
                )
            if rename:
                await self.tg(f.account.UpdateUsernameRequest(username))
        else:
            self.demo.update(first=first, last=last, about=about, username=username)
        self.c.account["name"] = f"{first} {last}".strip()
        self.c.changed += 1
        self.c.save()
        return self.c.snapshot()

    async def source(self, cid, mid):
        if self.tg:
            m = await self.tg.get_messages(cid, ids=mid)
            if not m or m.chat_id != cid:
                raise Notice("Сообщение недоступно.")
            return m
        row = next((m for m in self.c.rows.get(cid, []) if m["id"] == mid), None)
        if not row:
            raise Notice("Сообщение недоступно.")
        return row

    async def fetch(self, d, save=False):
        cid = int(d.get("chat", 0))
        mid = int(d.get("id", 0))
        preview = bool(d.get("preview")) and not save
        kind = d.get("type", "message")
        mime = ""
        name = "media"
        if kind == "story":
            if save or not self.c.social:
                raise Notice("Историю нельзя сохранить.")
            return await self.c.social.asset(cid, mid)
        if kind == "avatar":
            if not self.tg:
                return self.demo_avatar, "image/jpeg", "avatar.jpg"
            entity = self.c.organizer.entities.get(cid, cid) if cid else "me"
            blob = await self.tg.download_profile_photo(
                entity, file=bytes, download_big=not preview
            )
            mime = "image/jpeg"
        elif kind == "sticker":
            doc = self.documents.get(str(mid))
            if not doc:
                raise Notice("Откройте набор ещё раз.")
            mime = doc.mime_type
            if doc.size > 3 * 1024**2:
                raise Notice("Файл стикера слишком большой.")
            blob = await self.tg.download_media(doc, file=bytes)
        else:
            m = await self.source(cid, mid)
            row = tg_msg(m) if self.tg else m
            if row.get("ephemeral") or (
                save and (row.get("restricted") or self.c.chats.get(cid, {}).get("protected"))
            ):
                raise Notice("Владелец ограничил доступ к материалу.")
            mime = row.get("mime", "")
            name = row.get("filename") or f"{mid}." + {
                "photo": "jpg",
                "sticker": "webp",
                "video": "mp4",
                "voice": "ogg",
                "round": "mp4",
                "audio": "mp3",
            }.get(row.get("kind"), "bin")
            if self.tg:
                thumb = None
                if preview and m.photo:
                    thumb = -2 if len(m.photo.sizes) > 2 else -1
                elif (
                    preview
                    and m.document
                    and getattr(m.document, "thumbs", None)
                    and not (row["kind"] == "sticker" and mime in ("image/webp", "video/webm", TGS))
                ):
                    thumb = -1
                elif preview and (
                    row.get("size", 0) > 2 * 1024**2 or row["kind"] in ("video", "round")
                ):
                    return None, "", ""
                elif not save and mime == TGS and row.get("size", 0) > 3 * 1024**2:
                    thumb = -1
                if thumb is None:
                    limited(0, row.get("size"))
                blob = await self.tg.download_media(
                    m, file=bytes, thumb=thumb, progress_callback=limited
                )
            elif self.c.bot:
                if not row.get("botFile") or preview and row.get("size", 0) > 2 * 1024**2:
                    return None, "", ""
                data = await self.c.bot.call("getFile", file_id=row["botFile"])
                path = data.get("file_path", "")
                if not path or not re.fullmatch(r"[A-Za-z0-9_./-]+", path) or ".." in path:
                    raise Notice("Файл недоступен.")
                blob = await asyncio.to_thread(
                    bot_download,
                    "https://api.telegram.org/file/bot" + self.c.bot._token + "/" + path,
                )
            else:
                blob = row.get("demoMedia")
        if not blob:
            return None, "", ""
        limited(len(blob), 0)
        return blob, filetype(blob, mime), clean_filename(name)

    def part(self, key, offset):
        if key not in self.transfers:
            raise Notice("Загрузка истекла. Откройте файл снова.")
        blob, mime, _ = self.transfers[key]
        if not 0 <= offset < len(blob):
            raise Notice("Проверьте размер файла.")
        data = blob[offset : offset + BLOCK]
        end = offset + len(data)
        if end >= len(blob):
            del self.transfers[key]
        return dict(
            data=base64.b64encode(data).decode(),
            mime=mime,
            next=end if end < len(blob) else 0,
            key=key,
        )

    async def stickers(self, d):
        if d.get("id"):
            msg = await self.source(int(d["chat"]), int(d["id"]))
            ref = next(
                (
                    a.stickerset
                    for a in msg.document.attributes
                    if isinstance(a, t.DocumentAttributeSticker)
                ),
                None,
            )
        elif d.get("name"):
            label = d["name"].strip().rstrip("/").split("/")[-1]
            if not re.fullmatch("[a-zA-Z0-9_]{1,64}", label):
                raise Notice("Проверьте имя набора.")
            ref = t.InputStickerSetShortName(label)
        else:
            ref = self.packs.get(d.get("set"))
        if not ref:
            raise Notice("Набор не найден.")
        pack = await self.tg(f.messages.GetStickerSetRequest(ref, 0))
        key = str(pack.set.id)
        self.packs[key] = t.InputStickerSetID(pack.set.id, pack.set.access_hash)
        items = []
        for doc in pack.documents:
            self.documents[str(doc.id)] = doc
            items.append(
                dict(
                    id=str(doc.id),
                    emoji=next(
                        (
                            a.alt
                            for a in doc.attributes
                            if isinstance(a, t.DocumentAttributeSticker)
                        ),
                        "",
                    ),
                )
            )
        while len(self.documents) > 600:
            self.documents.pop(next(iter(self.documents)))
        return dict(
            id=key, title=pack.set.title, installed=bool(pack.set.installed_date), items=items
        )

    async def action(self, op, d):
        tg = self.tg
        cid = int(d.get("chat", 0))
        mid = int(d.get("id", 0))
        if op == "chunk":
            return self.part(d["key"], int(d["offset"]))
        if op == "asset":
            async with self.limit:
                blob, mime, _ = await self.fetch(d)
                if not blob or mime not in PLAYABLE:
                    return None
                if mime == TGS:
                    blob = check_animation(blob)
                self.transfers = {
                    k: v for k, v in self.transfers.items() if time.monotonic() - v[2] < 90
                }
                if len(self.transfers) >= 6:
                    self.transfers.pop(next(iter(self.transfers)))
                key = secrets.token_hex(12)
                self.transfers[key] = (blob, mime, time.monotonic())
                return self.part(key, 0)
        if op == "openUrl":
            url = d["url"]
            parts = urlsplit(url)
            if (
                parts.scheme not in ("http", "https")
                or not parts.hostname
                or parts.username
                or any(ord(x) <= 32 or x == "\\" for x in url)
            ):
                raise Notice("Ссылка недоступна.")
            self.c.host.link(url)
            return
        if self.c.bot:
            raise Notice("Действие доступно только в личном профиле.")
        if op == "profile":
            return await self.profile()
        if op == "saveProfile":
            return await self.edit(d)
        if op in ("changeAvatar", "deleteAvatar"):
            if op == "changeAvatar":
                raw = avatar_bytes(d["image"])
                if tg:
                    upload = await tg.upload_file(raw, file_name="profile.jpg")
                    await tg(f.photos.UploadProfilePhotoRequest(file=upload))
                else:
                    self.demo_avatar = raw
            elif tg:
                photos = await tg.get_profile_photos("me", limit=1)
                if photos:
                    await tg(f.photos.DeletePhotosRequest([utils.get_input_photo(photos[0])]))
            else:
                self.demo_avatar = None
            self.demo.update(avatar=str(time.time_ns()) if self.demo_avatar else "")
            self.c.changed += 1
            return await self.profile()
        if op == "vote":
            m = await self.source(cid, mid)
            if tg:
                await tg(f.messages.SendVoteRequest(cid, mid, options(m.media.poll, d["choices"])))
            else:
                for i, a in enumerate(m["answers"]):
                    a["chosen"] = i in d["choices"]
                    a["votes"] = int(a["chosen"])
                m["votes"] = 1
            self.c.changed += 1
            return
        if op == "makePoll":
            question = d["question"].strip()
            answers = [label.strip() for label in d["answers"] if label.strip()]
            if (
                not 1 <= len(question) <= 255
                or not 2 <= len(answers) <= 10
                or any(len(a) > 100 for a in answers)
            ):
                raise Notice("Нужны вопрос и от 2 до 10 вариантов длиной до 100 символов.")
            if tg:
                poll = t.Poll(
                    0,
                    t.TextWithEntities(question, []),
                    [
                        t.PollAnswer(t.TextWithEntities(a, []), str(i).encode())
                        for i, a in enumerate(answers)
                    ],
                    0,
                    multiple_choice=d["multiple"],
                )
                await tg.send_file(cid, t.InputMediaPoll(poll))
            else:
                self.c.append(
                    dict(
                        id=max((row["id"] for row in self.c.rows[cid]), default=0) + 1,
                        chat=cid,
                        date=int(time.time()),
                        out=True,
                        text="",
                        kind="poll",
                        media="Опрос",
                        question=question,
                        votes=0,
                        multiple=d["multiple"],
                        answers=[dict(text=a, votes=0, chosen=False) for a in answers],
                    )
                )
            self.c.changed += 1
            return
        if not tg:
            raise Notice("Доступно в личном аккаунте Telegram.")
        if op == "contacts":
            rows = (await tg(f.contacts.GetContactsRequest(0))).users
            self.c.organizer.contacts = {u.id: u for u in rows if not u.is_self and not u.deleted}
            self.c.organizer.entities.update(self.c.organizer.contacts)
            return sorted(
                [
                    dict(
                        id=u.id,
                        title=title(u),
                        handle=u.username,
                        avatar=str(getattr(u.photo, "photo_id", "")),
                    )
                    for u in self.c.organizer.contacts.values()
                ],
                key=lambda x: x["title"].casefold(),
            )
        if op == "openContact":
            u = self.c.organizer.contacts[cid]
            return self.c.chats.setdefault(
                cid,
                dict(
                    id=cid,
                    title=title(u),
                    handle=u.username,
                    kind="private",
                    category="contacts",
                    avatar=str(getattr(u.photo, "photo_id", "")),
                    callable=not u.bot,
                    unread=0,
                    date=0,
                    preview="",
                ),
            )
        if op == "newCommunity":
            name = d["title"].strip()
            if not name or len(name) > 128 or len(d["about"]) > 255:
                raise Notice("Проверьте название и описание.")
            group = d["type"] == "group"
            result = await tg(
                f.channels.CreateChannelRequest(
                    name, d["about"].strip(), megagroup=group, broadcast=not group
                )
            )
            self.c.changed += 1
            return utils.get_peer_id(result.chats[0])
        if op == "joinInvite":
            link = d["link"].strip()
            private = re.fullmatch(r"(?:https?://)?t\.me/(?:\+|joinchat/)([\w-]{6,128})/?", link)
            public = re.fullmatch(r"(?:(?:https?://)?t\.me/|@)?([a-zA-Z0-9_]{3,32})/?", link)
            if private:
                result = await tg(f.messages.ImportChatInviteRequest(private[1]))
            elif public:
                result = await tg(f.channels.JoinChannelRequest(public[1]))
            else:
                raise Notice("Проверьте ссылку на группу или канал.")
            self.c.changed += 1
            return utils.get_peer_id(result.chats[0]) if result.chats else None
        if op == "saveFile":
            blob, _, filename = await self.fetch(dict(chat=cid, id=mid), True)
            if not blob:
                raise Notice("Файл недоступен.")
            return self.c.host.saveDownload(filename, blob)
        if op == "contactInfo":
            peer = await tg.get_entity(cid)
            full = (
                (await tg(f.users.GetFullUserRequest(peer))).full_user
                if isinstance(peer, t.User)
                else None
            )
            return dict(
                name=title(peer),
                about=getattr(full, "about", ""),
                username=getattr(peer, "username", ""),
                phone=getattr(peer, "phone", "") if not self.c.prefs["streamer"] else "",
            )
        if op == "packs":
            result = await tg(f.messages.GetAllStickersRequest(0))
            self.packs = {str(s.id): t.InputStickerSetID(s.id, s.access_hash) for s in result.sets}
            return [dict(id=str(s.id), title=s.title, count=s.count) for s in result.sets]
        if op == "pack":
            return await self.stickers(d)
        if op in ("addPack", "removePack"):
            ref = self.packs[d["set"]]
            await tg(
                f.messages.InstallStickerSetRequest(ref, False)
                if op == "addPack"
                else f.messages.UninstallStickerSetRequest(ref)
            )
            return
        if op == "sticker":
            if str(mid) not in self.documents:
                raise Notice("Откройте набор снова.")
            await tg.send_file(
                cid,
                self.documents[str(mid)],
                reply_to=d.get("reply"),
                silent=d.get("silent", False),
            )
        if op == "pinMessage":
            await tg.pin_message(cid, mid, notify=False)
        if op == "unpinMessage":
            await tg.unpin_message(cid, mid)
        if op == "dice":
            await tg.send_file(cid, t.InputMediaDice(d.get("emoji", "🎲")))
        self.c.changed += 1
