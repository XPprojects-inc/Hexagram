"""Telegram archive, dialog filters, pins and notification settings."""

import asyncio
import copy
import time
from datetime import UTC, datetime

from telethon import functions as f
from telethon import types as t
from telethon import utils, errors
from telethon.tl.custom import Dialog
from transport import Notice


def peer_id(peer, own=None):
    return own if isinstance(peer, t.InputPeerSelf) else utils.get_peer_id(peer)


def name(value):
    return getattr(value, "text", value)


def place_pin(others, peer, position):
    if not isinstance(position, int) or not 0 <= position <= len(others):
        raise Notice("Порядок закреплённых изменился. Обновите список.")
    return others[:position] + [peer] + others[position:]


def timestamp(until):
    return int(until.timestamp()) if isinstance(until, datetime) else int(until or 0)


def group_key(entity):
    if isinstance(entity, t.User):
        if entity.bot:
            return "bots"
        return "contacts" if entity.contact or entity.is_self else "non_contacts"
    return "broadcasts" if getattr(entity, "broadcast", False) else "groups"


def matches(c, fil, own):
    cid = c["id"]

    def has(key):
        return any(peer_id(peer, own) == cid for peer in getattr(fil, key, []) or [])

    if has("exclude_peers"):
        return False
    if has("pinned_peers") or has("include_peers"):
        return True
    return bool(
        getattr(fil, c.get("category", ""), False)
        and not (c.get("archived") and getattr(fil, "exclude_archived", False))
        and not (c.get("serverMuted") and getattr(fil, "exclude_muted", False))
        and not (
            not c.get("unread") and not c.get("unreadMark") and getattr(fil, "exclude_read", False)
        )
    )


class Organizer:
    operations = {
        "archive",
        "pin",
        "mute",
        "movePin",
        "moveFolder",
        "folderMember",
        "newFolder",
        "markUnread",
    }

    def __init__(self, client):
        self.client = client
        self.tg = client.tg
        self.filters = []
        self.global_mute = {}
        self.entities = {}
        self.typing = {}
        self.contacts = {}
        self.own = None
        self.dirty = True
        self.last = 0
        self.pins = {0: [], 1: []}
        self.fetched = set()
        self.warn = ""
        if client.active == "demo":
            client.chats[7].update(archived=True)
            client.chats[4].update(serverMuted=True, until=2147483647)
            self.pins[0] = [8, 2]
            self.filters = [
                t.DialogFilter(
                    2,
                    t.TextWithEntities("Работа", []),
                    [t.InputPeerUser(2, 0)],
                    [t.InputPeerUser(4, 0)],
                    [],
                ),
                t.DialogFilter(3, t.TextWithEntities("Личные", []), [], [], [], contacts=True),
            ]
            for c in client.chats.values():
                c["category"] = {"private": "contacts", "channel": "broadcasts", "group": "groups"}[
                    c["kind"]
                ]

    async def refresh(self):
        if not self.tg or (not self.dirty and time.monotonic() - self.last < 120):
            return
        self.dirty = False
        result = await asyncio.gather(
            self.tg(f.messages.GetDialogFiltersRequest()),
            *(
                self.tg(f.account.GetNotifySettingsRequest(scope()))
                for scope in [t.InputNotifyUsers, t.InputNotifyChats, t.InputNotifyBroadcasts]
            ),
            return_exceptions=True,
        )
        for row in result:
            if isinstance(row, (errors.FloodWaitError, errors.FloodPremiumWaitError)):
                self.dirty = True
                raise row
        self.warn = ""
        if hasattr(result[0], "filters"):
            self.filters = result[0].filters
        elif isinstance(result[0], Exception):
            self.warn = "Папки Telegram пока недоступны. Обновите список."
        for typ, row in zip(["users", "groups", "broadcasts"], result[1:]):
            if not isinstance(row, Exception):
                self.global_mute[typ] = timestamp(getattr(row, "mute_until", None))
        self.last = time.monotonic()

    async def additional(self, known):
        peers = {}
        for fil in self.filters:
            for p in getattr(fil, "pinned_peers", []) + getattr(fil, "include_peers", []):
                key = peer_id(p, self.own)
                if key is not None and key not in known and key not in self.fetched:
                    peers[key] = p
        extra = []
        missing = list(peers)
        for start in range(0, len(missing), 80):
            keys = missing[start : start + 80]
            try:
                response = await self.tg(
                    f.messages.GetPeerDialogsRequest([t.InputDialogPeer(peers[x]) for x in keys])
                )
                if not hasattr(response, "dialogs"):
                    break
                entities = {utils.get_peer_id(e): e for e in response.users + response.chats}
                messages = {
                    (utils.get_peer_id(m.peer_id), m.id): m
                    for m in response.messages
                    if getattr(m, "peer_id", None)
                }
                for row in response.dialogs:
                    if not isinstance(row, t.Dialog):
                        continue
                    key = utils.get_peer_id(row.peer)
                    if key in entities:
                        extra.append(
                            Dialog(self.tg, row, entities, messages.get((key, row.top_message)))
                        )
                self.fetched.update(keys)
            except (errors.FloodWaitError, errors.FloodPremiumWaitError):
                raise
            except Exception:
                self.warn = "Некоторые чаты папки пока не загружены."
                break
        return extra

    def muted_until(self, entity, notify):
        until = getattr(notify, "mute_until", None)
        if until is None:
            typ = group_key(entity)
            return self.global_mute.get(typ if typ in ("groups", "broadcasts") else "users", 0)
        return timestamp(until)

    async def activity(self, event):
        if event.client is not self.client.tg or not event.chat_id:
            return
        if event.typing or event.recording or event.uploading:
            self.typing[event.chat_id] = (
                time.monotonic() + 5,
                "Записывает…"
                if event.recording
                else "Отправляет файл…"
                if event.uploading
                else "Печатает…",
            )
        elif event.cancel:
            self.typing.pop(event.chat_id, None)

    async def receipts(self, event):
        if event.client is not self.client.tg or event.inbox:
            return
        c = self.client.chats.get(event.chat_id)
        if c:
            c["seen"] = event.max_id
            self.client.changed += 1

    def activity_text(self, cid):
        expiry, label = self.typing.get(cid, (0, ""))
        return label if expiry > time.monotonic() else ""

    async def update(self, event):
        if self.client.tg is not self.tg:
            return
        if isinstance(
            event,
            (
                t.UpdateNotifySettings,
                t.UpdateDialogFilter,
                t.UpdateDialogFilters,
                t.UpdateDialogFilterOrder,
            ),
        ):
            self.dirty = True
        if isinstance(event, t.UpdateNotifySettings):
            peer = getattr(event.peer, "peer", None)
            until = timestamp(getattr(event.notify_settings, "mute_until", None))
            if peer:
                c = self.client.chats.get(utils.get_peer_id(peer))
                if c:
                    c.update(until=until, serverMuted=until > time.time())
        self.client.changed += 1

    def enrich(self, items):
        folders = []
        for fil in self.filters:
            if not hasattr(fil, "id"):
                folders.append(dict(id=0, title="Все", pins=self.pins[0]))
                continue
            folders.append(
                dict(
                    id=fil.id,
                    title=name(fil.title),
                    pins=[peer_id(p, self.own) for p in fil.pinned_peers],
                    shared=isinstance(fil, t.DialogFilterChatlist),
                )
            )
        if not any(row["id"] == 0 for row in folders):
            folders.insert(0, dict(id=0, title="Все", pins=self.pins[0]))
        folders.append(dict(id=-1, title="Архив", pins=self.pins[1]))
        for c in items:
            if c.get("kind") == "secret":
                c.update(folders=[], pinned=False)
                continue
            c["serverMuted"] = c.get("until", 0) > time.time()
            c["pinned"] = c["id"] in self.pins[int(bool(c.get("archived")))]
            c["folders"] = [
                fil.id for fil in self.filters if hasattr(fil, "id") and matches(c, fil, self.own)
            ]
        return folders

    async def peer(self, cid):
        if self.tg:
            return await self.tg.get_input_entity(cid)
        return t.InputPeerUser(cid, 0)

    async def change(self, op, d):
        fid = int(d.get("folder", 0))
        fil = next((v for v in self.filters if getattr(v, "id", 0) == fid), None)
        if op == "moveFolder":
            order = list(self.filters)
            if fil is None:
                raise Notice("Обновите список папок.")
            idx = order.index(fil)
            nxt = idx + (-1 if d.get("up") else 1)
            if not 0 <= nxt < len(order):
                return
            order[idx], order[nxt] = order[nxt], order[idx]
            if self.tg:
                await self.tg(
                    f.messages.UpdateDialogFiltersOrderRequest([getattr(x, "id", 0) for x in order])
                )
            self.filters = order
        else:
            cid = int(d["chat"])
            c = self.client.chats.get(cid)
            if not c:
                raise Notice("Обновите список диалогов.")
            peer = await self.peer(cid)
            archived = int(bool(c.get("archived")))
            if op == "archive":
                target = int(bool(d["value"]))
                if self.tg:
                    await self.tg(
                        f.folders.EditPeerFoldersRequest([t.InputFolderPeer(peer, target)])
                    )
                if cid in self.pins[archived]:
                    self.pins[archived].remove(cid)
                c.update(archived=bool(target), pinned=False)
            elif op == "markUnread":
                if self.tg:
                    await self.tg(
                        f.messages.MarkDialogUnreadRequest(t.InputDialogPeer(peer), unread=True)
                    )
                c["unreadMark"] = True
            elif op == "mute":
                seconds = int(d["seconds"])
                if seconds not in (0, 3600, 28800, 86400, 604800, -1):
                    raise Notice("Выберите срок из списка.")
                until = (
                    2147483647 if seconds == -1 else int(time.time()) + seconds if seconds else 0
                )
                if self.tg:
                    await self.tg(
                        f.account.UpdateNotifySettingsRequest(
                            t.InputNotifyPeer(peer),
                            t.InputPeerNotifySettings(
                                mute_until=datetime.fromtimestamp(until, UTC)
                            ),
                        )
                    )
                c.update(until=until, serverMuted=bool(until))
                if cid in self.client.prefs["muted"]:
                    self.client.prefs["muted"].remove(cid)
            elif op == "newFolder":
                label = d["title"].strip()
                if not label or len(label) > 12:
                    raise Notice("Название папки должно содержать от 1 до 12 символов.")
                num = max([getattr(row, "id", 0) for row in self.filters] + [1]) + 1
                new = t.DialogFilter(num, t.TextWithEntities(label, []), [], [peer], [])
                if self.tg:
                    await self.tg(f.messages.UpdateDialogFilterRequest(num, new))
                self.filters.append(new)
            elif op in ("pin", "movePin", "folderMember"):
                if fid > 0 and not fil:
                    raise Notice("Папка больше недоступна.")
                if op == "folderMember" and fid <= 0:
                    raise Notice("Выберите папку.")
                if fid > 0:
                    new = copy.deepcopy(fil)
                    if isinstance(new, t.DialogFilterChatlist) and op == "folderMember":
                        raise Notice("Изменение состава общей папки недоступно.")

                    def other(peers):
                        return [p for p in peers if peer_id(p, self.own) != cid]

                    was_pinned = len(other(new.pinned_peers)) != len(new.pinned_peers)
                    if op == "movePin":
                        if not was_pinned:
                            raise Notice("Диалог не закреплён.")
                        new.pinned_peers = place_pin(
                            other(new.pinned_peers), peer, d.get("position", 0)
                        )
                    else:
                        new.pinned_peers = other(new.pinned_peers)
                        new.include_peers = other(new.include_peers)
                        if hasattr(new, "exclude_peers"):
                            new.exclude_peers = other(new.exclude_peers)
                        if op == "folderMember" and not d["value"]:
                            if matches(c, new, self.own):
                                new.exclude_peers.append(peer)
                        elif op == "pin" and not was_pinned:
                            new.pinned_peers.insert(0, peer)
                        else:
                            new.include_peers.append(peer)
                    if self.tg:
                        await self.tg(f.messages.UpdateDialogFilterRequest(fid, new))
                    self.filters[self.filters.index(fil)] = new
                else:
                    pins = self.pins[archived]
                    if op == "movePin":
                        if cid not in pins:
                            raise Notice("Диалог не закреплён.")
                        order = place_pin([i for i in pins if i != cid], cid, d.get("position", 0))
                        if self.tg:
                            peers = [t.InputDialogPeer(await self.peer(i)) for i in order]
                            await self.tg(
                                f.messages.ReorderPinnedDialogsRequest(archived, peers, force=False)
                            )
                        self.pins[archived] = order
                    else:
                        if self.tg:
                            await self.tg(
                                f.messages.ToggleDialogPinRequest(
                                    t.InputDialogPeer(peer), pinned=cid not in pins
                                )
                            )
                        if cid in pins:
                            pins.remove(cid)
                        else:
                            pins.insert(0, cid)
        self.client.changed += 1
        self.client.save()
