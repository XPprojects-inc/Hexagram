"""No Telegram login. Exercise real TL serialization where possible."""

import asyncio
import base64
import datetime as dt
import gzip
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock

import pytest
from telethon import functions as f
from telethon import types as t

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from engine import Client
from library import BLOCK, check_animation, clean_filename, filetype, options
from organizer import matches
from records import bot_msg, tg_msg
from transport import Notice

now = dt.datetime.now(dt.UTC)


def message(media=None, **params):
    return t.Message(id=5, peer_id=t.PeerUser(7), message="", date=now, media=media, **params)


def document(mime, attrs):
    return t.Document(871, 123, b"x", now, mime, 1024, 2, attrs)


def test_services_and_polls():
    row = tg_msg(message(action=t.MessageActionPhoneCall(5, duration=65)))
    assert row["kind"] == "service" and "1:05" in row["media"]
    assert "Работа" in tg_msg(message(action=t.MessageActionChatEditTitle("Работа")))["media"]
    poll = t.Poll(
        1,
        t.TextWithEntities("Куда?", []),
        [
            t.PollAnswer(t.TextWithEntities("Лес", []), b"forest"),
            t.PollAnswer(t.TextWithEntities("Море", []), b"sea"),
        ],
        0,
    )
    row = tg_msg(message(t.MessageMediaPoll(poll, t.PollResults(total_voters=6))))
    assert row["votes"] == 6 and row["answers"][0]["text"] == "Лес"
    assert options(poll, [1]) == [b"sea"]
    with pytest.raises(Notice):
        options(poll, [1, 0])
    with pytest.raises(Notice):
        options(poll, [-1])
    assert tg_msg(message(t.MessageMediaDice(4, "🎲")))["detail"].endswith("4")
    assert tg_msg(message(t.MessageMediaContact("123", "А", "Б", "", 1)))["detail"] == "А Б\n123"
    assert tg_msg(message(t.MessageMediaPhoto(photo=t.PhotoEmpty(2))))["kind"] == "photo"
    assert tg_msg(message(t.MessageMediaPhoto(photo=t.PhotoEmpty(2), ttl_seconds=2)))["ephemeral"]


@pytest.mark.parametrize(
    "attr,kind",
    [
        (t.DocumentAttributeAudio(5, voice=True), "voice"),
        (t.DocumentAttributeAudio(12, title="test"), "audio"),
        (t.DocumentAttributeVideo(3, 100, 100, round_message=True), "round"),
        (t.DocumentAttributeVideo(3, 100, 100), "video"),
        (t.DocumentAttributeAnimated(), "gif"),
        (t.DocumentAttributeSticker("🌷", t.InputStickerSetID(1, 2)), "sticker"),
        (t.DocumentAttributeFilename("work.pdf"), "document"),
    ],
)
def test_document_kind(attr, kind):
    doc = document("application/octet-stream", [attr])
    assert tg_msg(message(t.MessageMediaDocument(document=doc)))["kind"] == kind


def test_bot_media():
    d = dict(message_id=1, date=1, chat={"id": 1}, sticker={"file_id": "test", "emoji": "🌷"})
    row = bot_msg(d)
    assert row["kind"] == "sticker" and row["botFile"] == "test"


def test_files():
    assert "/" not in clean_filename("../a.exe") and "\\" not in clean_filename("..\\a")
    assert filetype(b"OggSexample", "") == "audio/ogg"
    animation = dict(fr=60, w=512, h=512, op=150, layers=[])
    blob = gzip.compress(json.dumps(animation).encode())
    assert json.loads(check_animation(blob)) == animation
    with pytest.raises(Notice):
        check_animation(gzip.compress(b"a" * 2_000_020))
    with pytest.raises(Notice):
        check_animation(
            gzip.compress(json.dumps(dict(animation, assets=[{"p": "https://invalid/"}])).encode())
        )


def test_filters():
    fil = t.DialogFilter(
        4,
        t.TextWithEntities("Chats", []),
        [],
        [t.InputPeerUser(2, 12)],
        [t.InputPeerUser(1, 23)],
        groups=True,
        exclude_archived=True,
        exclude_muted=True,
    )
    for cid, flags, want in [
        (1, {}, False),
        (2, {"serverMuted": True}, True),
        (3, {}, True),
        (4, {"archived": True}, False),
        (5, {"serverMuted": True}, False),
    ]:
        assert matches(dict(id=cid, category="groups", **flags), fil, 10) == want


class Telegram:
    def __init__(self):
        self.calls = []
        self.me = t.User(88, is_self=True, first_name="Имя", username="myname")
        self.get_me = AsyncMock(return_value=self.me)
        self.get_entity = AsyncMock(return_value=self.me)
        self.get_input_entity = AsyncMock(side_effect=lambda i: t.InputPeerUser(i, 11))
        self.add_event_handler = Mock()
        self.disconnect = AsyncMock()
        self.get_messages = AsyncMock(
            return_value=message(t.MessageMediaPhoto(photo=t.PhotoEmpty(2)))
        )
        self.download_media = AsyncMock(return_value=b"\xff\xd8\xff" + b"x" * (BLOCK + 10))
        self.send_file = AsyncMock()
        self.doc = document(
            "image/webp", [t.DocumentAttributeSticker("🌷", t.InputStickerSetID(10, 1))]
        )
        self.pack = NS(id=10, access_hash=22, title="Tulips", installed_date=now, count=1)

    async def get_dialogs(self, limit, folder):
        def dialog(cid):
            settings = NS(mute_until=None if cid == 7 else 0)
            return NS(
                id=cid,
                entity=t.User(cid, contact=True),
                dialog=NS(notify_settings=settings, unread_mark=False),
                is_user=True,
                date=now - dt.timedelta(days=cid),
                unread_count=1,
                message=None,
                pinned=True,
                folder_id=folder,
                name="User " + str(cid),
            )

        return [dialog(3)] if folder else [dialog(7), dialog(1)]

    async def __call__(self, r):
        self.calls.append(r)
        if isinstance(r, f.messages.GetDialogFiltersRequest):
            return NS(
                filters=[
                    t.DialogFilterDefault(),
                    t.DialogFilter(
                        2,
                        t.TextWithEntities("Друзья", []),
                        [t.InputPeerUser(1, 11)],
                        [],
                        [],
                        contacts=True,
                        exclude_archived=True,
                    ),
                ]
            )
        if isinstance(r, f.account.GetNotifySettingsRequest):
            return NS(mute_until=2147483647)
        if isinstance(r, f.users.GetFullUserRequest):
            return NS(full_user=NS(about="bio"))
        if isinstance(r, f.messages.GetAllStickersRequest):
            return NS(sets=[self.pack])
        if isinstance(r, f.messages.GetStickerSetRequest):
            return NS(set=self.pack, documents=[self.doc])
        bytes(r)
        return True


async def make():
    host = Mock()
    host.read.return_value = ""
    tg = Telegram()
    c = Client(host)
    await c.dispatch("boot", {})
    await c.activate("tester", dict(kind="user", name="Имя"), tg)
    return c, tg


def test_organizer():
    async def scenario():
        c, tg = await make()
        view = await c.dispatch("dialogs", {})
        assert view["folders"][0]["pins"] == [7, 1]
        assert view["folders"][1]["pins"] == [1]
        assert view["folders"][2]["pins"] == [3]
        assert c.chats[7]["serverMuted"] and not c.chats[1]["serverMuted"]
        assert c.chats[3]["archived"]
        c.notify(dict(out=False, chat=7, text="test", id=2), 7)
        c.host.notify.assert_not_called()
        for op, kwargs, kind in [
            ("mute", {"seconds": 0}, f.account.UpdateNotifySettingsRequest),
            ("archive", {"value": True}, f.folders.EditPeerFoldersRequest),
            ("pin", {}, f.messages.ToggleDialogPinRequest),
            ("pin", {"folder": 2}, f.messages.UpdateDialogFilterRequest),
            ("folderMember", {"folder": 2, "value": False}, f.messages.UpdateDialogFilterRequest),
            ("newFolder", {"title": "Работа"}, f.messages.UpdateDialogFilterRequest),
            ("moveFolder", {"folder": 3, "up": True}, f.messages.UpdateDialogFiltersOrderRequest),
        ]:
            await c.dispatch(op, dict(chat=7, **kwargs))
            assert isinstance(tg.calls[-1], kind)
        assert not c.chats[7]["until"]
        await c.close()

    asyncio.run(scenario())


def test_library():
    async def scenario():
        c, tg = await make()
        data = await c.dispatch("asset", dict(_profile="tester", chat=7, id=5))
        tail = await c.dispatch(
            "chunk", dict(_profile="tester", key=data["key"], offset=data["next"])
        )
        assert base64.b64decode(data["data"] + tail["data"]) == tg.download_media.return_value
        with pytest.raises(Notice):
            await c.dispatch("asset", dict(_profile="other", chat=7, id=5))
        tg.get_messages.return_value = message(
            t.MessageMediaPhoto(photo=t.PhotoEmpty(2), ttl_seconds=1)
        )
        with pytest.raises(Notice):
            await c.dispatch("asset", dict(_profile="tester", chat=7, id=5))
        packs = await c.dispatch("packs", {})
        pack = await c.dispatch("pack", dict(set=packs[0]["id"]))
        await c.dispatch("sticker", dict(chat=7, id=pack["items"][0]["id"]))
        tg.send_file.assert_awaited_once()
        assert (await c.dispatch("profile", {}))["about"] == "bio"
        change = await c.dispatch(
            "saveProfile", dict(first="Анна", last="Иванова", about="Профиль", username="myname")
        )
        assert change["name"] == "Анна Иванова"
        assert isinstance(tg.calls[-1], f.account.UpdateProfileRequest)
        await c.close()

    asyncio.run(scenario())


def test_provision():
    async def scenario():
        h = Mock()
        h.provisioning.return_value = "windows"
        h.credentials.return_value = json.dumps(
            dict(apiId="1234", apiHash="a" * 32, setup="0" * 16)
        )
        h.read.return_value = ""
        c = Client(h)
        boot = await c.dispatch("boot", {})
        assert boot["provision"] == "windows" and "apiHash" not in str(boot)
        tg = AsyncMock()
        c.telegram = Mock(return_value=tg)
        await c.dispatch("begin", dict(kind="phone", phone="+10000000000"))
        c.telegram.assert_called_once_with({"apiId": 1234, "apiHash": "a" * 32})
        tg.send_code_request.assert_awaited_once()

    asyncio.run(scenario())


def test_voice_recording_no_device():
    async def scenario():
        c, tg = await make()
        await c.dispatch("dialogs", {})
        c.host.recordStop.return_value = b"OggS" + bytes(200)
        await c.dispatch("recordStart", dict(chat=7))
        await c.dispatch("recordStop", dict(chat=7))
        tg.send_file.assert_not_awaited()
        with pytest.raises(Notice):
            await c.dispatch("recordSend", dict(chat=1))
        await c.dispatch("recordSend", dict(chat=7))
        assert tg.send_file.await_args.kwargs["voice_note"]
        await c.dispatch("recordStart", dict(chat=1))
        await c.dispatch("recordCancel", dict(chat=1))
        c.host.recordCancel.assert_called_once()
        assert tg.send_file.await_count == 1
        await c.close()

    asyncio.run(scenario())


def test_look_settings():
    async def scenario():
        c, tg = await make()
        await c.dispatch("settings", dict(key="customColor", value="#adbadb"))
        await c.dispatch("settings", dict(key="mode", value="glass"))
        assert c.prefs["glass"] and c.prefs["customColor"] == "#adbadb"
        for key, value in [
            ("blur", 48),
            ("transparency", 15),
            ("bubbleOpacity", 95),
            ("glassRadius", 28),
            ("avatarShape", 8),
            ("avatarRotate", True),
            ("glassBorder", True),
            ("unified", False),
        ]:
            await c.dispatch("settings", dict(key=key, value=value))
            assert c.prefs[key] == value
        for key, value in [
            ("mode", "bad"),
            ("blur", 49),
            ("transparency", 14),
            ("bubbleOpacity", 96),
            ("glassRadius", 7),
            ("avatarShape", 9),
            ("avatarRotate", 1),
            ("unified", "yes"),
            ("listWidth", 999),
            ("customColor", "red"),
            ("font", "bad"),
        ]:
            with pytest.raises(Notice):
                await c.dispatch("settings", dict(key=key, value=value))
        await c.dispatch("settings", dict(key="resetLook"))
        assert c.prefs["mode"] == "md3e" and not c.prefs["glass"] and not c.prefs["customColor"]
        assert c.prefs["bubbleOpacity"] == 54 and c.prefs["unified"]
        assert c.prefs["avatarShape"] == 0 and not c.prefs["avatarRotate"]
        await c.close()

    asyncio.run(scenario())


def test_glass_migration():
    async def scenario():
        c, tg = await make()
        for old, expected in [
            (dict(blur=20, transparency=76), (30, 42)),
            (dict(blur=0, transparency=100), (0, 85)),
            (dict(blur=14, transparency=69), (14, 69)),
            (dict(blur=20, transparency=76, bubbleOpacity=42), (20, 76)),
        ]:
            data = dict(kind="user", name="Имя", prefs=dict(old, ghost=False, glass=True))
            await c.activate("tester", data, tg)
            assert (c.prefs["blur"], c.prefs["transparency"]) == expected
            assert c.prefs["mode"] == "glass"
        await c.close()

    asyncio.run(scenario())


def test_pin_position():
    async def scenario():
        c, tg = await make()
        await c.dispatch("dialogs", {})
        await c.dispatch("movePin", dict(chat=7, position=1))
        assert [p.peer.user_id for p in tg.calls[-1].order] == [1, 7]
        assert c.organizer.pins[0] == [1, 7]
        await c.dispatch("pin", dict(chat=7, folder=2))
        await c.dispatch("movePin", dict(chat=7, folder=2, position=1))
        assert [p.user_id for p in tg.calls[-1].filter.pinned_peers] == [1, 7]
        with pytest.raises(Notice):
            await c.dispatch("movePin", dict(chat=7, folder=2, position=2))
        await c.close()

    asyncio.run(scenario())


def test_album_send():
    async def scenario():
        c, tg = await make()
        tg.send_message = AsyncMock()
        first = dict(name="a.jpg", bytes=base64.b64encode(b"photo").decode())
        second = dict(name="b.mp4", bytes=base64.b64encode(b"video").decode())
        data = dict(chat=7, text="Weekend", reply=3, silent=True)
        await c.dispatch("send", dict(**data, file=[first, second]))
        args = tg.send_message.await_args
        assert args.args == (7, "Weekend")
        assert args.kwargs["reply_to"] == 3 and args.kwargs["silent"]
        assert [(item.name, item.read()) for item in args.kwargs["file"]] == [
            ("a.jpg", b"photo"),
            ("b.mp4", b"video"),
        ]
        for invalid in [
            [first] * 11,
            [first, dict(second, name="doc.pdf")],
            [first, dict(second, bytes="")],
        ]:
            with pytest.raises(Notice):
                await c.dispatch("send", dict(**data, file=invalid))
        tg.send_message.assert_awaited_once()
        await c.close()

    asyncio.run(scenario())
