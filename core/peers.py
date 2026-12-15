"""Session-scoped Telegram search, public profile fields and bot keyboards."""

import hashlib
import re
import time
from collections import OrderedDict

import qrcode
from telethon import errors, functions as f, types as t, utils

from guard import SERVICE
from organizer import group_key
from records import title
from transport import Notice


def remember(cache, key, value, capacity):
    cache[key] = value
    cache.move_to_end(key)
    if len(cache) > capacity:
        cache.popitem(last=False)


def summary(peer):
    user = isinstance(peer, t.User)
    cid = utils.get_peer_id(peer)
    return dict(
        id=cid,
        title=title(peer),
        handle=getattr(peer, "username", None),
        avatar=str(getattr(getattr(peer, "photo", None), "photo_id", "")),
        category=group_key(peer),
        kind="private" if user else "channel" if getattr(peer, "broadcast", False) else "group",
        bot=bool(user and peer.bot),
        verified=bool(getattr(peer, "verified", False)),
        callable=bool(user and not (peer.is_self or peer.deleted or peer.bot or cid == SERVICE)),
        protected=bool(getattr(peer, "noforwards", False)),
        unread=0,
        date=0,
        preview="",
    )


class Peers:
    def __init__(self, client):
        self.c = client
        self.found = OrderedDict()
        self.profiles = OrderedDict()
        self.keyboards = OrderedDict()
        self.last_search = None

    def offer(self, peer):
        row = summary(peer)
        remember(self.found, row["id"], peer, 256)
        return row

    def select(self, cid):
        if cid in self.c.chats:
            return dict(self.c.chats[cid], preview="")
        if cid not in self.found:
            raise Notice("Повторите поиск, чтобы открыть чат.")
        peer = self.found[cid]
        self.c.organizer.entities[cid] = peer
        return summary(peer)

    async def discover(self, query):
        q = re.sub(r"^(?:(?:https?://)?t\.me/|@)", "", query.strip(), flags=re.I).rstrip("/")
        if not self.c.tg or not 3 <= len(q) <= 64:
            return []
        if self.last_search:
            name, until, rows = self.last_search
            if name == q.casefold() and time.monotonic() < until:
                return rows
        try:
            result = await self.c.tg(f.contacts.SearchRequest(q, limit=24))
        except errors.QueryTooShortError:
            return []
        entities = {utils.get_peer_id(x): x for x in result.users + result.chats}
        rows = {}
        for item in result.my_results + result.results:
            cid = utils.get_peer_id(item)
            peer = entities.get(cid)
            if isinstance(peer, (t.User, t.Channel, t.Chat)) and not getattr(
                peer, "deleted", False
            ):
                rows[cid] = self.offer(peer)
        items = list(rows.values())
        self.last_search = (q.casefold(), time.monotonic() + 45, items)
        return items

    async def info(self, cid):
        if self.c.prefs["streamer"]:
            return {}
        if self.c.active == "demo" and not self.c.tg:
            if cid == 1:
                out = dict(
                    about="Снимаю город и собираю старые карты",
                    handles=["alisa_demo"],
                    birthday=dict(day=18, month=5),
                    common=2,
                    linked=dict(
                        id=3,
                        title=self.c.chats[3]["title"],
                        preview=self.c.chats[3]["preview"],
                        count=128,
                    ),
                )
                self.profiles[cid] = (time.monotonic() + 300, out, None)
                return out
            return {}
        if not self.c.tg:
            return {}
        cached = self.profiles.get(cid)
        if cached and time.monotonic() < cached[0]:
            return cached[1]
        tg = self.c.tg
        peer = self.c.organizer.entities.get(cid) or await tg.get_entity(cid)
        if isinstance(peer, t.User):
            data = await tg(f.users.GetFullUserRequest(peer))
            full = data.full_user
        elif isinstance(peer, t.Channel):
            data = await tg(f.channels.GetFullChannelRequest(peer))
            full = data.full_chat
        elif isinstance(peer, t.Chat):
            data = await tg(f.messages.GetFullChatRequest(peer.id))
            full = data.full_chat
        else:
            return {}
        entries = {utils.get_peer_id(x): x for x in data.users + data.chats}
        peer = entries.get(cid, peer)
        self.c.organizer.entities[cid] = peer
        handles = [getattr(peer, "username", None)]
        handles.extend(u.username for u in getattr(peer, "usernames", None) or [] if u.active)
        bot = getattr(full, "bot_info", None) if isinstance(peer, t.User) else None
        birth = getattr(full, "birthday", None)
        place = getattr(full, "business_location", None) or getattr(full, "location", None)
        song = getattr(full, "saved_music", None)
        audio = next(
            (a for a in getattr(song, "attributes", []) if isinstance(a, t.DocumentAttributeAudio)),
            None,
        )
        out = dict(
            name=title(peer),
            about=getattr(full, "about", None),
            handles=list(dict.fromkeys(filter(None, handles))),
            phone=getattr(peer, "phone", None),
            verified=bool(getattr(peer, "verified", False)),
            premium=bool(getattr(peer, "premium", False)),
            common=getattr(full, "common_chats_count", None),
            birthday=dict(day=birth.day, month=birth.month, year=birth.year) if birth else None,
            rating=getattr(getattr(full, "stars_rating", None), "level", None),
            gifts=getattr(full, "stargifts_count", None),
            address=getattr(place, "address", None),
            members=getattr(full, "participants_count", None)
            or getattr(peer, "participants_count", None),
            online=getattr(full, "online_count", None),
            admins=getattr(full, "admins_count", None),
            monthly=getattr(peer, "bot_active_users", None),
            description=getattr(bot, "description", None),
            policy=getattr(bot, "privacy_policy_url", None),
            commands=[
                dict(command="/" + x.command, description=x.description)
                for x in getattr(bot, "commands", None) or []
            ],
        )
        if audio:
            out["music"] = dict(
                label=" — ".join(filter(None, (audio.title, audio.performer))) or "Музыка профиля",
                id=str(song.id),
            )
        linked = getattr(full, "personal_channel_id", None) or getattr(full, "linked_chat_id", None)
        if linked:
            channel = entries.get(utils.get_peer_id(t.PeerChannel(linked)))
            if isinstance(channel, t.Channel):
                row = self.offer(channel)
                row["count"] = channel.participants_count
                row["preview"] = self.c.chats.get(row["id"], {}).get("preview", "")[:140]
                mid = getattr(full, "personal_channel_message", None)
                if self.c.filtered(row["preview"], row["id"]):
                    row["preview"] = ""
                if mid and not row["preview"]:
                    try:
                        post = await tg.get_messages(channel, ids=mid)
                        if post and not self.c.filtered(post.raw_text or "", row["id"]):
                            row["preview"] = (post.raw_text or "Вложение")[:140]
                    except (errors.FloodWaitError, errors.FloodPremiumWaitError):
                        raise
                    except (ValueError, OSError, errors.RPCError):
                        pass
                out["linked"] = row
        remember(self.profiles, cid, (time.monotonic() + 300, out, song), 96)
        return out

    def qr(self, cid, handle):
        item = self.profiles.get(cid)
        if self.c.prefs["streamer"] or not item or handle not in item[1]["handles"]:
            raise Notice("Повторно откройте профиль.")
        code = qrcode.QRCode(border=3)
        code.add_data("https://t.me/" + handle)
        return code.get_matrix()

    def markup(self, cid, msg):
        markup = getattr(msg, "reply_markup", None)
        key = (cid, msg.id)
        self.keyboards.pop(key, None)
        if isinstance(markup, t.ReplyKeyboardHide):
            return dict(hide=True)
        if not isinstance(markup, (t.ReplyInlineMarkup, t.ReplyKeyboardMarkup)):
            return None
        inline = isinstance(markup, t.ReplyInlineMarkup)
        version = hashlib.sha256(bytes(markup)).hexdigest()[:20]
        rows, actions = [], {}
        for i, row in enumerate(markup.rows):
            visible = []
            for j, button in enumerate(row.buttons):
                token = f"{version}.{i}.{j}"
                kind = button.type
                actions[token] = button
                launch = isinstance(kind, (t.InlineButtonTypeWebView, t.ButtonTypeSimpleWebView))
                link = isinstance(kind, (t.InlineButtonTypeUrl, t.InlineButtonTypeUrlAuth))
                visible.append(
                    dict(
                        key=token,
                        text=button.text,
                        web=kind.url if launch else None,
                        link=link,
                        phone=isinstance(kind, t.ButtonTypeRequestPhone),
                        disabled=isinstance(kind, t.InlineButtonTypeDisabled),
                    )
                )
            rows.append(visible)
        remember(self.keyboards, key, (actions, msg.via_bot_id or msg.sender_id), 1024)
        return dict(inline=inline, single=bool(getattr(markup, "single_use", False)), rows=rows)

    async def press(self, d):
        cid, mid = int(d["chat"]), int(d["id"])
        actions, sender = self.keyboards.get((cid, mid), ({}, None))
        button = actions.get(d.get("key"))
        if not button or not self.c.tg:
            raise Notice("Кнопка устарела. Обновите чат.")
        kind, tg = button.type, self.c.tg
        if isinstance(kind, (t.InlineButtonTypeUrl, t.InlineButtonTypeUrlAuth)):
            return dict(url=kind.url)
        if isinstance(kind, t.InlineButtonTypeCopy):
            return dict(copy=kind.copy_text)
        if isinstance(kind, t.InlineButtonTypeUserProfile):
            return dict(peer=self.offer(await tg.get_entity(t.PeerUser(kind.user_id)))["id"])
        if isinstance(kind, t.ButtonTypeRequestPoll) and not kind.quiz:
            return dict(poll=True)
        if isinstance(kind, t.ButtonTypeRequestPhone):
            if (
                d.get("sharePhone") is not True
                or cid != sender
                or cid <= 0
                or self.c.prefs["streamer"]
            ):
                raise Notice("Отправка контакта требует подтверждения в личном чате бота.")
            target = self.c.organizer.entities.get(cid) or await tg.get_entity(cid)
            if not isinstance(target, t.User) or not target.bot:
                raise Notice("Отправка контакта доступна в личном чате бота.")
            me = await tg.get_me()
            if not me.phone:
                raise Notice("Телефон недоступен.")
            await tg.send_file(
                cid, t.InputMediaContact(me.phone, me.first_name or "", me.last_name or "", "")
            )
            self.c.changed += 1
            return dict(sent=True)
        if isinstance(kind, t.ButtonTypeDefault):
            await tg.send_message(cid, button.text, parse_mode=None)
            self.c.changed += 1
            return dict(sent=True)
        if isinstance(kind, (t.InlineButtonTypeCallback, t.InlineButtonTypeGame)):
            if getattr(kind, "requires_password", False):
                raise Notice("Для этой кнопки требуется подтверждение паролем в Telegram.")
            answer = await tg(
                f.messages.GetBotCallbackAnswerRequest(
                    cid,
                    mid,
                    data=getattr(kind, "data", None),
                    game=isinstance(kind, t.InlineButtonTypeGame),
                )
            )
            return dict(message=answer.message, alert=answer.alert, url=answer.url)
        if isinstance(
            kind,
            (t.InlineButtonTypeSwitchInline, t.InlineButtonTypeWebView, t.ButtonTypeSimpleWebView),
        ):
            bot = self.c.organizer.entities.get(sender) or await tg.get_entity(sender)
            if not isinstance(bot, t.User) or not bot.bot or not bot.username:
                raise Notice("Бот недоступен.")
            if isinstance(kind, t.InlineButtonTypeSwitchInline):
                return dict(draft="@" + bot.username + " " + kind.query, choose=not kind.same_peer)
            if not d.get("confirmed"):
                raise Notice("Подтвердите открытие приложения.")
            await self.c.social.button_app(cid, bot, kind)
            return {}
        raise Notice("Эта кнопка требует специального действия в Telegram.")
