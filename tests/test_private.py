"""Offline two-party integration tests using Telethon's real TL types."""

import asyncio
import datetime as dt
import json
import os
import sys
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from telethon import functions, password, types

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from engine import Client
from private_chat import BASE, Invalid, shared, unseal
from transport import Notice
from voice import checked_config

rpc = functions.messages
prime = bytes(
    next(
        c
        for c in password.check_prime_and_good.__code__.co_consts
        if type(c) == tuple and len(c) == 256
    )
)
now = dt.datetime.now(dt.UTC)
sid = 19
chat = BASE + sid
params = (sid, 321, now, 1, 2)


class Peer:
    def __init__(self):
        self.packets = []
        self.calls = []
        self.get_entity = AsyncMock(side_effect=lambda uid: types.User(id=uid))
        self.get_dialogs = AsyncMock(return_value=[])
        self.send_read_acknowledge = AsyncMock()
        self.disconnect = AsyncMock()
        self.add_event_handler = Mock()
        self.host = Mock()
        self.host.platform.return_value = "Windows"
        self.client = Client(self.host)
        self.client.loaded = True
        self.client.chats = {}

    async def open(self):
        await self.client.activate("local", {"kind": "user", "name": "Test"}, self)
        self.client.chats = {
            i: {"id": i, "preview": "", "title": str(i), "date": 0} for i in [1, 2]
        }
        self.secret = self.client.private
        return self

    async def __call__(self, r):
        self.calls.append(r)
        if isinstance(r, rpc.GetDhConfigRequest):
            return types.messages.DhConfig(3, prime, 1, os.urandom(256))
        if isinstance(r, rpc.RequestEncryptionRequest):
            self.ga = r.g_a
            return types.EncryptedChatWaiting(*params)
        if isinstance(r, rpc.AcceptEncryptionRequest):
            self.confirmed = types.EncryptedChat(*params, r.g_b, r.key_fingerprint)
            return self.confirmed
        if isinstance(r, (rpc.SendEncryptedRequest, rpc.SendEncryptedServiceRequest)):
            self.packets.append(r.data)
        return True

    async def request(self, op, **kwargs):
        return await self.client.dispatch(op, dict(chat=chat, **kwargs))

    @property
    def state(self):
        return self.secret.chats[str(sid)]

    async def deliver(self, target, index=0):
        raw = self.packets.pop(index)
        await target.secret.update(
            types.UpdateNewEncryptedMessage(
                types.EncryptedMessage(sid, now, raw, types.EncryptedFileEmpty()), 1
            )
        )
        return raw


async def pair():
    a, b = await Peer().open(), await Peer().open()
    assert await a.client.dispatch("secretStart", {"chat": 2}) == chat
    await b.secret.update(types.UpdateEncryption(types.EncryptedChatRequested(*params, a.ga), now))
    assert b.state["phase"] == "incoming"
    await b.request("secretAccept")
    await a.secret.update(types.UpdateEncryption(b.confirmed, now))
    assert a.state["phase"] == b.state["phase"] == "active"
    assert a.state["key"] == b.state["key"]
    assert await a.request("secretKey") == await b.request("secretKey")
    await a.deliver(b)
    await b.deliver(a)
    assert a.state["rx"] == b.state["rx"] == 1
    return a, b


def test_private_exchange():
    async def scenario():
        a, b = await pair()
        a.client.prefs["history"] = True
        text = "проверка 🔏"
        await a.request("send", text=text)
        wire = await a.deliver(b)
        assert text.encode() not in wire
        await b.secret.receive(b.state, wire)
        items = (await b.request("messages"))["items"]
        assert len(items) == 1 and items[0]["text"] == text and items[0]["restricted"]
        assert b.host.notify.call_args.args[1] == "Сообщение в секретном чате"
        assert (await b.client.dispatch("dialogs", {}))["items"][0]["kind"] == "secret"
        for peer in a, b:
            assert text not in json.dumps(peer.client.accounts, ensure_ascii=False)
            assert not peer.client.journal.data
            assert "sent" not in peer.state
        await b.request("read")
        assert b.state["unread"] == 0
        with pytest.raises(Notice):
            await a.request("send", text=text, file={"name": "x"})
        with pytest.raises(Notice):
            await a.request("forward", target=2, id=5)
        await a.request("secretClose")
        assert not a.secret.rows and not a.secret.sent and not a.secret.chats

    asyncio.run(scenario())


def test_authentication_and_reordering():
    async def scenario():
        a, b = await pair()
        await a.request("send", text="first")
        await a.request("send", text="second")
        wire = a.packets[0]
        for offset in (0, 10, 26, 48):
            tampered = bytearray(wire)
            tampered[offset] ^= 1
            with pytest.raises(Invalid):
                unseal(b.state, bytes(tampered))
        with pytest.raises(Invalid):
            unseal(a.state, wire)
        await a.deliver(b, 1)
        assert not b.secret.rows and b.packets
        await b.deliver(a)
        assert a.packets[1] == a.packets[0]
        await a.deliver(b)
        assert [x["text"] for x in b.secret.rows[sid]] == ["first", "second"]
        a.packets[0] = bytes(tampered)
        await a.deliver(b)
        assert not b.secret.chats and not b.secret.rows

    asyncio.run(scenario())


def test_rekey_ttl_and_ghost(monkeypatch):
    async def scenario():
        a, b = await pair()
        old = a.state["key"]
        a.state["uses"] = 96
        with pytest.raises(Notice):
            await a.request("send", text="rekey")
        await a.deliver(b)
        await b.deliver(a)
        await a.deliver(b)
        await b.deliver(a)
        assert a.state["key"] == b.state["key"] != old
        await b.request("secretTimer", ttl=5)
        await b.deliver(a)
        await a.request("send", text="temporary")
        await a.deliver(b)
        assert b.secret.rows[sid][0]["text"] == "temporary"
        assert a.state["ttl"] == b.state["ttl"] == 5
        b.client.prefs["ghost"] = True
        before = len(b.calls)
        await b.request("read")
        await b.request("typing")
        assert len(b.calls) == before
        monkeypatch.setattr("private_chat.time.time", lambda: 10**10)
        await a.client.dispatch("poll", {})
        await b.client.dispatch("poll", {})
        assert not a.secret.rows[sid] and not b.secret.rows[sid]
        assert all(m[3] for m in a.secret.sent[sid])

    asyncio.run(scenario())


def test_reject_bad_public_values():
    with pytest.raises(Notice):
        checked_config(types.messages.DhConfig(3, bytes(256), 1, os.urandom(256)))
    with pytest.raises(Invalid):
        shared("0xabc", b"\\1", int.from_bytes(prime, "big"))


def test_ghost_cloud():
    async def scenario():
        a = await Peer().open()
        c = a.client
        await c.dispatch("settings", {"key": "ghost", "value": True})
        await asyncio.sleep(0.01)
        assert any(
            isinstance(r, functions.account.UpdateStatusRequest) and r.offline for r in a.calls
        )
        for enabled in (True, False):
            if not enabled:
                await c.dispatch("settings", {"key": "ghost", "value": False})
            await c.dispatch("read", {"chat": 1, "id": 3})
            await c.dispatch("typing", {"chat": 1})
            assert a.send_read_acknowledge.await_count == int(not enabled)
            assert any(isinstance(r, rpc.SetTypingRequest) for r in a.calls) == (not enabled)
        await c.close()

    asyncio.run(scenario())


protocol = types.PhoneCallProtocol(92, 100, ["test"], True, True)


def fake_engine():
    return SimpleNamespace(
        protocol=protocol,
        prepare=AsyncMock(return_value=b"public"),
        exchange=AsyncMock(return_value=(b"ga", 123)),
        connect=AsyncMock(),
        control=AsyncMock(),
    )


class Caller(Peer):
    async def __call__(self, r):
        if isinstance(r, (functions.phone.RequestCallRequest, functions.phone.AcceptCallRequest)):
            return SimpleNamespace(phone_call=types.PhoneCallWaiting(*params, protocol))
        if isinstance(r, functions.phone.ConfirmCallRequest):
            return SimpleNamespace(
                phone_call=types.PhoneCall(*params, r.g_a, r.key_fingerprint, protocol, [], now)
            )
        return await super().__call__(r)


def test_audio_outgoing(monkeypatch):
    async def scenario():
        peer = await Caller().open()
        media = fake_engine()
        monkeypatch.setattr("voice.WindowsAudio", lambda *args: media)
        v = peer.client.voice
        assert (await v.action("dial", 2))["stage"] == "outgoing"
        await v.update(types.UpdatePhoneCall(types.PhoneCallAccepted(*params, b"gb", protocol)))
        media.connect.assert_awaited_once()
        await v.callback("state", 2, "CONNECTED")
        assert (await v.action("muteCall"))["muted"]
        assert not (await v.action("muteCall"))["muted"]
        await v.action("hangup")
        assert v.view is None
        media.control.assert_awaited_with(2, "stop")

    asyncio.run(scenario())


@pytest.mark.parametrize("bad", [False, True])
def test_audio_incoming(bad, monkeypatch):
    async def scenario():
        peer = await Caller().open()
        media = fake_engine()
        monkeypatch.setattr("voice.WindowsAudio", lambda *args: media)
        v = peer.client.voice
        event = types.UpdatePhoneCall(
            types.PhoneCallRequested(*params, sha256(b"ga").digest(), protocol)
        )
        await v.update(event)
        assert v.view["stage"] == "incoming"
        media.prepare.assert_not_awaited()
        await v.action("answer")
        await v.update(
            types.UpdatePhoneCall(
                types.PhoneCall(*params, b"bad" if bad else b"ga", 123, protocol, [], now)
            )
        )
        assert media.connect.await_count == int(not bad)
        if bad:
            assert v.view is None
        await v.action("hangup")

    asyncio.run(scenario())
