"""Experimental text-only Telegram secret chats (layer 144, MTProto 2 only).

The transport has no cloud-message fallback. The account vault holds protocol
state. Text, including received text, never enters the ordinary message journal.
"""

import asyncio
import hmac
import os
import secrets
import struct
import time
from contextlib import suppress
from hashlib import sha1, sha256

from telethon import functions, types
from telethon.crypto import AES
from telethon.extensions import BinaryReader
from telethon.network.mtprotostate import MTProtoState
from telethon.tl import TLObject
from transport import Notice
from voice import checked_config

rpc = functions.messages
BASE = -8_000_000_000_000_000
LAYER = 144
WRAPPER = 0x1BE31789
TEXT = 0x91CC4674
SERVICE = 0x73164160
NOTIFY = 0xF3048883
SET_TTL = 0xA1733AEC
DELETE = 0x65614304
FLUSH = 0x6719E45C
REQUEST = 0xF3C9611B
ACCEPT = 0x6FE1735B
COMMIT = 0xEC2E0B9B
ABORT = 0xDD05EC6B
NOOP = 0xA82FDD63
RESEND = 0x511110B0
pack = struct.pack
encode = TLObject.serialize_bytes


class Invalid(Notice):
    def __init__(self):
        super().__init__("Проверка секретного чата не пройдена. Создайте новый чат.")


def require(ok):
    if not ok:
        raise Invalid()


def random_id():
    return int.from_bytes(os.urandom(8), "little", signed=True)


def public_ok(value, p):
    return 2**1984 < value < p - 2**1984


def offer(config):
    checked_config(config)
    p = int.from_bytes(config.p, "big")
    # Never use the server's random bytes as the private exponent.
    while True:
        exponent = secrets.randbelow(p - 3) + 2
        public = pow(config.g, exponent, p)
        if public_ok(public, p):
            return hex(exponent), public.to_bytes(256, "big")


def shared(exponent, other, p):
    require(0 < len(other) <= 256)
    value = int.from_bytes(other, "big")
    require(public_ok(value, p))
    return pow(value, int(exponent, 16), p).to_bytes(256, "big")


def fingerprint(key):
    return int.from_bytes(sha1(key).digest()[-8:], "little", signed=True)


def visual(key):
    return (sha1(key).digest()[:16] + sha256(key).digest()[:20]).hex(" ").upper()


def tag(key, data, originator):
    start = 88 if originator else 96
    return sha256(key[start : start + 32] + data).digest()[8:24]


def seal(s, payload):
    key = bytes.fromhex(s["key"])
    creator = s["creator"]
    layer = (
        pack("<I", WRAPPER)
        + encode(os.urandom(24))
        + pack("<iii", LAYER, s["rx"] * 2 + int(not creator), s["tx"] * 2 + int(creator))
        + payload
    )
    data = pack("<I", len(layer)) + layer
    data += os.urandom(12 + (-(len(data) + 12)) % 16 + 16 * secrets.randbelow(4))
    msg_key = tag(key, data, creator)
    params = MTProtoState._calc_key(key, msg_key, creator)
    return pack("<q", fingerprint(key)) + msg_key + AES.encrypt_ige(data, *params)


def unseal(s, packet):
    require(72 <= len(packet) <= 131072 and (len(packet) - 24) % 16 == 0)
    key = bytes.fromhex(s["key"])
    require(hmac.compare_digest(packet[:8], pack("<q", fingerprint(key))))
    creator = not s["creator"]
    data = AES.decrypt_ige(packet[24:], *MTProtoState._calc_key(key, packet[8:24], creator))
    require(hmac.compare_digest(tag(key, data, creator), packet[8:24]))
    size = struct.unpack_from("<I", data)[0]
    require(size % 4 == 0 and 12 <= len(data) - size - 4 <= 1024)
    r = BinaryReader(data[4 : 4 + size])
    require(r.read_int(False) == WRAPPER and len(r.tgread_bytes()) >= 15)
    layer, ack, seq = r.read_int(), r.read_int(), r.read_int()
    require(layer >= 73 and ack >= 0 and seq >= 0)
    require(ack % 2 == int(not creator) and seq % 2 == int(creator))
    if seq // 2 < s["rx"]:
        return None
    require(s.get("ack", 0) <= ack // 2 <= s["tx"])
    return seq // 2, ack // 2, r


class PrivateChats:
    def __init__(self, client):
        self.client = client
        self.tg = client.tg
        self.chats = client.account.setdefault("privateChats", {})
        self.rows = {}
        self.sent = {}
        for state in self.chats.values():
            state["unread"] = 0
        self.gaps = {}
        self.lock = asyncio.Lock()

    def save(self):
        if self.tg is self.client.tg:
            self.client.changed += 1
            self.client.save()

    def list(self):
        for sid, s in self.chats.items():
            yield {
                "id": BASE + int(sid),
                "title": s["title"],
                "kind": "secret",
                "date": s["date"],
                "unread": s.get("unread", 0),
                "phase": s["phase"],
                "ttl": s["ttl"],
                "preview": {
                    "incoming": "Приглашение в секретный чат",
                    "waiting": "Ждём принятия",
                    "active": "Секретный чат",
                    "broken": "Нужно создать новый чат",
                }[s["phase"]],
            }

    def new(self, chat, uid, phase, name):
        s = {
            "id": chat.id,
            "uid": uid,
            "title": name,
            "access": chat.access_hash,
            "creator": phase == "waiting",
            "phase": phase,
            "date": int(time.time()),
            "rx": 0,
            "tx": 0,
            "ack": 0,
            "ttl": 0,
        }
        self.chats[str(chat.id)] = s
        return s

    def peer(self, s):
        return types.InputEncryptedChat(s["id"], s["access"])

    async def config(self):
        return checked_config(await self.tg(rpc.GetDhConfigRequest(0, 256)))

    async def start(self, uid):
        user = await self.tg.get_entity(uid)
        if not isinstance(user, types.User) or user.is_self or user.bot or user.deleted:
            raise Notice("Выберите личный диалог с другим человеком.")
        cfg = await self.config()
        exponent, public = offer(cfg)
        result = await self.tg(rpc.RequestEncryptionRequest(user, public))
        require(isinstance(result, types.EncryptedChatWaiting))
        s = self.new(result, uid, "waiting", self.client.chats[uid]["title"])
        s.update(exponent=exponent, p=cfg.p.hex())
        self.save()
        return BASE + result.id

    async def accept(self, s):
        require(s["phase"] == "incoming")
        cfg = await self.config()
        exponent, public = offer(cfg)
        key = shared(exponent, bytes.fromhex(s["public"]), int.from_bytes(cfg.p, "big"))
        result = await self.tg(rpc.AcceptEncryptionRequest(self.peer(s), public, fingerprint(key)))
        require(
            isinstance(result, types.EncryptedChat)
            and result.id == s["id"]
            and result.key_fingerprint == fingerprint(key)
        )
        s.pop("public")
        await self.activate(s, key)

    async def activate(self, s, key):
        s.update(key=key.hex(), phase="active", visual=visual(key), birth=int(time.time()), uses=0)
        self.save()
        await self.service(s, pack("<Ii", NOTIFY, LAYER))

    async def write(self, s, payload, mid, service=False):
        require(s["phase"] == "active")
        envelope = seal(s, payload)
        method = rpc.SendEncryptedServiceRequest if service else rpc.SendEncryptedRequest
        # Reserve the sequence number before I/O, never reuse it on an ambiguous result.
        s["tx"] += 1
        s["uses"] += 1
        sent = self.sent.setdefault(s["id"], [])
        sent.append([s["tx"] - 1, mid, envelope, service])
        del sent[:-32]
        self.save()
        await self.tg(method(self.peer(s), envelope, random_id=mid))

    async def service(self, s, body):
        mid = random_id()
        await self.write(s, pack("<Iq", SERVICE, mid) + body, mid, True)

    def append(self, s, mid, text, out, ttl):
        now = int(time.time())
        row = {
            "id": str(mid),
            "chat": BASE + s["id"],
            "date": now,
            "text": text,
            "out": out,
            "restricted": True,
            "expires": now + ttl if ttl else 0,
        }
        rows = self.rows.setdefault(s["id"], [])
        rows.append(row)
        del rows[:-200]
        s.update(date=now, unread=s.get("unread", 0) + int(not out))
        self.save()

    def expire(self):
        for sid, rows in self.rows.items():
            keep = [r for r in rows if not r["expires"] or r["expires"] > time.time()]
            if len(keep) != len(rows):
                keep_ids = {r["id"] for r in keep}
                self.sent[sid] = [
                    m for m in self.sent.get(sid, []) if m[3] or str(m[1]) in keep_ids
                ]
                self.rows[sid] = keep
                self.client.changed += 1

    def forget(self, sid):
        self.chats.pop(str(sid), None)
        self.rows.pop(sid, None)
        self.gaps.pop(sid, None)
        self.sent.pop(sid, None)
        self.save()

    async def dispatch(self, op, d):
        async with self.lock:
            if op == "secretStart":
                return await self.start(int(d["chat"]))
            sid = int(d["chat"]) - BASE
            s = self.chats.get(str(sid))
            if not s:
                raise Notice("Секретный чат закрыт.")
            if op == "secretClose":
                await self.tg(rpc.DiscardEncryptionRequest(sid, delete_history=False))
                self.forget(sid)
                return
            if op == "secretAccept":
                return await self.accept(s)
            if op == "secretKey":
                return s.get("visual", "")
            if op == "messages":
                self.expire()
                q = d.get("query", "").casefold()
                return {
                    "items": [r for r in self.rows.get(sid, []) if q in r["text"].casefold()],
                    "offset": 0,
                }
            if s["phase"] != "active":
                raise Notice("Секретный чат ещё не готов.")
            if op == "secretTimer":
                ttl = int(d["ttl"])
                if ttl not in (0, 5, 15, 60, 3600, 86400):
                    raise Notice("Выберите время из списка.")
                await self.service(s, pack("<Ii", SET_TTL, ttl))
                s["ttl"] = ttl
                self.save()
                return
            if op == "read":
                if not s.get("unread"):
                    return
                s["unread"] = 0
                self.client.save()
                if not self.client.prefs["ghost"]:
                    await self.tg(rpc.ReadEncryptedHistoryRequest(self.peer(s), int(time.time())))
                return
            if op == "typing":
                if not self.client.prefs["ghost"]:
                    await self.tg(rpc.SetEncryptedTypingRequest(self.peer(s), True))
                return
            if op == "send":
                text = d["text"]
                if (
                    not text.strip()
                    or len(text) > 4096
                    or any(d.get(k) for k in ("file", "edit", "reply", "schedule"))
                ):
                    raise Notice("В секретном чате доступен только обычный текст до 4096 символов.")
                if s.get("exchange"):
                    raise Notice("Обновляется ключ чата. Повторите отправку позже.")
                if s["uses"] >= 96 or time.time() - s["birth"] >= 604800:
                    cfg = await self.config()
                    exponent, public = offer(cfg)
                    xid = random_id()
                    s["exchange"] = {"id": xid, "exponent": exponent, "p": cfg.p.hex()}
                    await self.service(s, pack("<Iq", REQUEST, xid) + encode(public))
                    raise Notice(
                        "Запрошена смена ключа. Повторите отправку после ответа собеседника."
                    )
                mid = random_id()
                payload = pack("<IIqi", TEXT, 2, mid, s["ttl"]) + encode(text)
                await self.write(s, payload, mid)
                self.append(s, mid, text, True, s["ttl"])
                return
            raise Notice("Недоступно в секретном чате.")

    async def update(self, event):
        async with self.lock:
            if self.tg is not self.client.tg:
                return
            if isinstance(event, types.UpdateEncryption):
                item = event.chat
                sid = item.id
            else:
                sid = event.message.chat_id
            s = self.chats.get(str(sid))
            try:
                if isinstance(event, types.UpdateEncryption):
                    if isinstance(item, types.EncryptedChatDiscarded):
                        self.forget(sid)
                    elif isinstance(item, types.EncryptedChatRequested) and not s:
                        name = self.client.chats.get(item.admin_id, {}).get(
                            "title", f"ID {item.admin_id}"
                        )
                        s = self.new(item, item.admin_id, "incoming", name)
                        s["public"] = item.g_a.hex()
                        self.save()
                    elif isinstance(item, types.EncryptedChat) and s and s["phase"] == "waiting":
                        require(item.participant_id == s["uid"])
                        key = shared(s.pop("exponent"), item.g_a_or_b, int(s.pop("p"), 16))
                        require(fingerprint(key) == item.key_fingerprint)
                        await self.activate(s, key)
                elif s and s["phase"] == "active":
                    await self.receive(s, event.message.bytes)
                    if event.qts:
                        with suppress(Exception):
                            await self.tg(rpc.ReceivedQueueRequest(event.qts))
            except (Invalid, struct.error, BufferError, UnicodeError, ValueError, IndexError):
                if s:
                    self.forget(sid)
                    with suppress(Exception):
                        await self.tg(rpc.DiscardEncryptionRequest(sid, delete_history=False))
                self.client.status = str(Invalid())
            except Exception:
                self.client.status = "Не удалось синхронизировать секретный чат."

    async def receive(self, s, packet):
        unpacked = unseal(s, packet)
        if unpacked is None:
            return
        seq, ack, r = unpacked
        sid = s["id"]
        gaps = self.gaps.setdefault(sid, {})
        if seq > s["rx"]:
            require(seq - s["rx"] <= 32)
            if seq not in gaps:
                first_gap = not gaps or seq > max(gaps)
                first_missing = max(gaps, default=s["rx"] - 1) + 1
                gaps[seq] = packet
                if not first_gap or first_missing >= seq:
                    return
                start = 2 * first_missing + int(not s["creator"])
                await self.service(
                    s, pack("<Iii", RESEND, start, start + 2 * (seq - first_missing - 1))
                )
            return
        s.update(rx=seq + 1, ack=ack, uses=s["uses"] + 1)
        self.sent[sid] = [row for row in self.sent.get(sid, []) if row[0] >= ack]
        kind = r.read_int(False)
        if kind in (TEXT, 0x36B091DE):
            flags, mid, ttl = r.read_int(False), r.read_long(), r.read_int()
            require(0 <= ttl <= 31536000)
            text = r.tgread_bytes().decode("utf8")
            if not text and flags & 512:
                text = "Вложение не поддерживается"
            if text:
                self.append(s, mid, text, False, ttl)
                if (
                    self.client.prefs["notifications"]
                    and BASE + sid not in self.client.prefs["muted"]
                ):
                    self.client.host.notify("Hexagram", "Сообщение в секретном чате")
        elif kind == SERVICE:
            r.read_long()
            await self.action(s, r.read_int(False), r)
        else:
            raise Invalid()
        self.save()
        if s["rx"] in gaps:
            await self.receive(s, gaps.pop(s["rx"]))

    async def action(self, s, action, r):
        sid = s["id"]
        ex = s.get("exchange")
        if action == NOTIFY:
            layer = r.read_int()
            require(layer >= 73)
            if layer > LAYER:
                self.client.status = (
                    "У собеседника более новая версия секретных чатов. Проверьте обновления."
                )
            s["layer"] = max(layer, s.get("layer", 46))
        elif action == SET_TTL:
            ttl = r.read_int()
            require(0 <= ttl <= 31536000)
            s["ttl"] = ttl
        elif action == FLUSH:
            self.rows.pop(sid, None)
            self.sent[sid] = []
        elif action == DELETE:
            require(r.read_int(False) == 0x1CB5C415)
            count = r.read_int()
            require(0 <= count <= 4096)
            ids = {str(r.read_long()) for _ in range(count)}
            self.rows[sid] = [m for m in self.rows.get(sid, []) if m["id"] not in ids]
            self.sent[sid] = [m for m in self.sent.get(sid, []) if str(m[1]) not in ids]
        elif action == RESEND:
            self.expire()
            start, end = r.read_int(), r.read_int()
            require(0 <= start <= end and end - start <= 64)
            for seq, mid, raw, svc in self.sent.get(sid, []):
                if start <= 2 * seq + int(s["creator"]) <= end:
                    method = rpc.SendEncryptedServiceRequest if svc else rpc.SendEncryptedRequest
                    await self.tg(method(self.peer(s), raw, random_id=mid))
        elif action == REQUEST:
            xid = r.read_long()
            if ex and (ex.get("key") or ex["id"] >= xid):
                await self.service(s, pack("<Iq", ABORT, xid))
                return
            cfg = await self.config()
            exponent, public = offer(cfg)
            key = shared(exponent, r.tgread_bytes(), int.from_bytes(cfg.p, "big"))
            s["exchange"] = {"id": xid, "key": key.hex()}
            await self.service(
                s, pack("<Iq", ACCEPT, xid) + encode(public) + pack("<q", fingerprint(key))
            )
        elif action in (ACCEPT, COMMIT):
            xid = r.read_long()
            if not ex or ex["id"] != xid:
                await self.service(s, pack("<Iq", ABORT, xid))
                return
            if action == ACCEPT:
                require("exponent" in ex)
                key = shared(ex["exponent"], r.tgread_bytes(), int(ex["p"], 16))
            else:
                require("key" in ex)
                key = bytes.fromhex(ex["key"])
            require(fingerprint(key) == r.read_long())
            if action == ACCEPT:
                await self.service(s, pack("<Iqq", COMMIT, xid, fingerprint(key)))
            del s["exchange"]
            s.update(key=key.hex(), birth=int(time.time()), uses=0)
            if action == COMMIT:
                await self.service(s, pack("<I", NOOP))
        elif action == ABORT and ex and ex["id"] == r.read_long():
            del s["exchange"]
