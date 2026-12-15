"""Offline checks of Telegram requests and media handling for 0.4."""

import asyncio
import base64
import json
import sys
from datetime import datetime, UTC, timedelta
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch

import pytest
from telethon import types as t, functions as f, utils

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from community import manage, rights, MOD, DENY
from social import app_address, web_origin, media_upload, Social
from meetings import signed
from voice import Voice
from transport import Notice
from test_library import make

NOW = datetime.now(UTC)


@pytest.mark.parametrize(
    "address",
    [
        "https://t.me.evil/a",
        "https://evil.example/a",
        "http://telegram.me/name",
        "tg://resolve",
        "https://t.me/a/b/c",
        "https://t.me/%2F",
        "@",
        "https://t.me/bot/app?startapp=%00",
    ],
)
def test_mini_invalid(address):
    with pytest.raises(Notice):
        app_address(address)


def test_mini_links():
    assert app_address("@sample_bot") == ("sample_bot", "", "")
    assert app_address("https://t.me/TestBot/Widget?startapp=abc-def") == (
        "TestBot",
        "Widget",
        "abc-def",
    )
    assert web_origin("https://example.org/app?x=test#test") == "example.org"
    for url in [
        "http://test",
        "javascript:run",
        "https://a@b",
        "data:test",
        "https://example.org/\n",
    ]:
        with pytest.raises(Notice):
            web_origin(url)


def test_launch_app():
    async def run():
        host = Mock()
        tg = AsyncMock(return_value=t.WebViewResultUrl("https://example.invalid/test"))
        tg.get_entity.return_value = t.User(77, access_hash=1, bot=True, username="Sample_bot")
        s = Social(NS(tg=tg, host=host))
        await s.launch(dict(address="@Sample_bot"))
        assert isinstance(tg.await_args.args[0], f.messages.RequestMainWebViewRequest)
        host.openMini.assert_called_once_with("https://example.invalid/test", "example.invalid")
        await s.launch(dict(address="t.me/Sample_bot/game?startapp=abc"))
        r = tg.await_args.args[0]
        assert isinstance(r, f.messages.RequestAppWebViewRequest)
        assert not r.write_allowed and r.start_param == "abc"
        bytes(r)
        s.close()

    asyncio.run(run())


def test_circles():
    data = dict(
        bytes=base64.b64encode(b"1234ftyp" + "synthetic".encode()).decode(),
        height=384,
        width=384,
        seconds=3.4,
    )
    clip, attrs = media_upload(data, True)
    assert clip.name.endswith(".mp4") and attrs[0].round_message
    for bad in [dict(width=512), dict(seconds=0), dict(seconds=61), dict(bytes="YWJj")]:
        with pytest.raises(Notice):
            media_upload({**data, **bad}, True)

    async def run():
        c, tg = await make()
        await c.dispatch("circleSend", dict(**data, chat=7, reply=3))
        assert (
            tg.send_file.await_args.kwargs["video_note"]
            and tg.send_file.await_args.kwargs["reply_to"] == 3
        )
        await c.close()

    asyncio.run(run())


def test_stories():
    async def run():
        tg = AsyncMock()
        tg.get_me.return_value = t.User(88, is_self=True)
        person = t.User(7, access_hash=9, first_name="Mike")
        item = t.StoryItem(
            4,
            NOW,
            NOW + timedelta(days=1),
            t.MessageMediaPhoto(photo=t.PhotoEmpty(9)),
            caption="Test",
        )
        group = t.PeerStories(t.PeerUser(7), [item], max_read_id=2)
        tg.return_value = NS(
            state="abc", chats=[], users=[person], peer_stories=[group], has_more=False
        )
        s = Social(NS(tg=tg))
        page = await s.action("stories", {})
        assert page["rows"][0]["unread"] and page["rows"][0]["name"] == "Mike"
        tg.return_value = NS(stories=[item])
        tg.download_media.return_value = b"\xff\xd8\xffmock"
        assert (await s.asset(7, 4))[1] == "image/jpeg"
        data = dict(chat=7, id=4)
        assert (await s.action("storyRead", data))["caption"] == "Test"
        assert isinstance(tg.await_args.args[0], f.stories.IncrementStoryViewsRequest)
        with pytest.raises(Notice):
            await s.action("storyDelete", data)
        tg.upload_file.return_value = t.InputFile(1, 1, "file.jpg", "abc")
        await s.action(
            "storySend",
            dict(bytes=base64.b64encode(b"\xff\xd8\xffmock").decode(), audience="contacts"),
        )
        req = tg.await_args.args[0]
        assert isinstance(req.privacy_rules[0], t.InputPrivacyValueAllowContacts)
        bytes(req)

    asyncio.run(run())


def test_rights_and_permissions():
    with pytest.raises(Notice):
        rights(t.ChatAdminRights, MOD, ["fake"])
    assert rights(t.ChatBannedRights, DENY, ["send_plain"], until_date=0).send_plain

    async def run():
        channel = t.Channel(4, "Tester", t.ChatPhotoEmpty(), NOW, megagroup=True, access_hash=1)
        cid = utils.get_peer_id(channel)
        tg = AsyncMock()
        tg.get_input_entity.return_value = t.InputPeerChannel(4, 1)
        tg.get_me.return_value = t.User(9, is_self=True)
        tg.return_value = NS(chats=[channel], full_chat=NS(about="test"))
        c = NS(tg=tg, changed=0)
        d = dict(chat=cid, task="slow", value=60)
        with pytest.raises(Notice):
            await manage(c, d)
        channel.creator = True
        await manage(c, d)
        assert isinstance(tg.await_args.args[0], f.channels.ToggleSlowModeRequest)
        await manage(c, dict(chat=cid, task="defaults", values=["send_photos"]))
        assert tg.await_args.args[0].banned_rights.send_photos
        with pytest.raises(Notice):
            await manage(c, dict(task="ban", chat=cid, user=9))
        with pytest.raises(Notice):
            await manage(c, dict(task="slow", chat=cid, value=27))
        assert c.changed == 2

    asyncio.run(run())


def test_quote_utf16():
    async def run():
        c, tg = await make()
        msg = t.Message(5, peer_id=t.PeerUser(7), date=NOW, message="🌷 hello")
        tg.get_messages.return_value = msg
        data = dict(text="answer", chat=7, reply=5, quote="hello", quoteOffset=3)
        with pytest.raises(Notice):
            await c.send(dict(data, quoteOffset=2))
        # The transport resolves integer chat IDs before serialization.
        old = tg.__class__.__call__

        async def resolve(self, req):
            if isinstance(req, f.messages.SendMessageRequest):
                req.peer = t.InputPeerUser(7, 11)
            return await old(self, req)

        with patch.object(type(tg), "__call__", resolve):
            await c.send(data)
        assert tg.calls[-1].reply_to.quote_offset == 3
        await c.close()

    asyncio.run(run())


def test_group_call_join_and_leave():
    async def run():
        ref = t.InputGroupCall(17, 2)
        client = NS(host=Mock(), tg=AsyncMock(), chats={-4: dict(title="Test")})
        client.tg.return_value = NS(
            updates=[t.UpdateGroupCallConnection(t.DataJSON('{"transport":{}}'))]
        )
        room = NS(call=t.GroupCall(17, 2, 1, 10, 1), participants=[])
        voice = Voice(client)
        voice.media = AsyncMock()
        voice.media.create_group.return_value = json.dumps(dict(ssrc=2**32 - 9))
        with patch("meetings.get_room", AsyncMock(return_value=(ref, room))):
            await voice.action("joinRoom", -4, video=True)
        j = client.tg.await_args.args[0]
        bytes(j)
        assert isinstance(j, f.phone.JoinGroupCallRequest) and j.muted and not j.video_stopped
        assert voice.source == signed(2**32 - 9) == -9
        voice.media.group_connect.assert_awaited()
        voice.frame(-4, 1, 320, 240, "VIDEO_ROTATION_90", b"X" * 115200)
        await asyncio.sleep(0)
        assert not voice.read_frames("wrong")
        assert voice.read_frames("17")[0]["rotation"] == "90"
        await voice.action("hangup")
        r = client.tg.await_args.args[0]
        assert isinstance(r, f.phone.LeaveGroupCallRequest) and r.source == -9
        assert voice.view is None

    asyncio.run(run())


def test_video_request():
    async def run():
        c, tg = await make()
        await c.dispatch("dialogs", {})
        tg.get_entity.return_value = t.User(7, first_name="User")
        ref = t.PhoneCallWaiting(42, 33, NOW, 1, 7, t.PhoneCallProtocol(1, 2, []), video=True)

        async def request(r):
            return NS(phone_call=ref)

        voice = c.voice
        voice.tg = AsyncMock(side_effect=request)
        voice.tg.get_entity = tg.get_entity
        voice.media = AsyncMock()
        voice.prepare = AsyncMock(return_value=b"0" * 32)
        await voice.action("dial", 7, video=True)
        assert voice.view["video"]
        assert voice.tg.await_args.args[0].video
        await c.close()

    asyncio.run(run())
