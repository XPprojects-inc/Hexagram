import asyncio
import base64
import hashlib
import datetime as dt
import json
import sys
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from telethon import errors, functions, types

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core"))
import transport
from addons import Plugin, apply_hooks
from engine import Client, friendly
from guard import CodeGuard, SERVICE
from records import DEFAULT, Journal, tg_msg
from runtime import Runtime
from transport import Bot, Notice, lookup, username


class Host:
    def __init__(self):
        self.data = ""
        self.notices = []

    def read(self):
        return self.data

    def save(self, data):
        self.data = data

    def platform(self):
        return "Tests"

    def notify(self, *args):
        self.notices.append(args)


def run(fn):
    return lambda: asyncio.run(fn())


class BundledHost(Host):
    def provisioning(self):
        return "bundled"

    def credentials(self, pin):
        assert pin == ""
        pair = (1234).to_bytes(4, "big") + bytes.fromhex("ab" * 16)
        return base64.b64encode(pair + hashlib.sha256(pair).digest()).decode()


@run
async def test_bundled_phone_and_resume_without_storing_app_keys():
    host = BundledHost()
    client = Client(host)
    assert await client.dispatch("boot", {}) == {"profiles": [], "provision": "bundled"}
    with pytest.raises(Notice):
        await client.dispatch("setup", {})
    tg = Mock()
    tg.connect = tg.disconnect = AsyncMock()
    tg.send_code_request = AsyncMock()
    tg.is_user_authorized = AsyncMock(return_value=True)
    tg.sign_in = AsyncMock(return_value=types.User(id=47, first_name="Demo"))
    tg.session.save.return_value = "mock session"
    client.telegram = Mock(return_value=tg)
    client.accounts["u47"] = dict(apiId=23, apiHash="old", kind="user", name="Old")
    assert await client.begin(dict(kind="phone", phone="+10000000000")) == {"step": "code"}
    keys = dict(apiId=1234, apiHash="ab" * 16)
    client.telegram.assert_called_once_with(keys)
    tg.send_code_request.assert_awaited_once_with("+10000000000")
    view = await client.finish(dict(step="code", value="12345"))
    assert view["active"] == "u47"
    for data in [host.data, json.dumps(view)]:
        assert all(x not in data for x in ["apiHash", "apiId", keys["apiHash"], "12345"])
    assert json.loads(host.data)["u47"]["bundledApp"]
    await client.close()
    await client.resume("u47")
    client.telegram.assert_called_with(dict(client.accounts["u47"], **keys))
    await client.close()
    host.provisioning = lambda: ""
    with pytest.raises(Notice):
        await client.resume("u47")
    host.provisioning = lambda: "bundled"
    host.credentials = Mock(side_effect=AssertionError)
    await client.begin(dict(kind="phone", phone="+10000000000", apiId="82", apiHash="c" * 32))
    client.telegram.assert_called_with(dict(apiId=82, apiHash="c" * 32))
    await client.finish(dict(step="code", value="12345"))
    assert "bundledApp" not in client.accounts["u47"]
    host.credentials.assert_not_called()
    await client.close()


@run
async def test_bundled_qr_and_corrupt_config():
    host = BundledHost()
    client = Client(host)
    await client.dispatch("boot", {})
    tg = Mock()
    tg.connect = tg.disconnect = AsyncMock()
    tg.qr_login = AsyncMock(return_value=SimpleNamespace(
        url="tg://login?token=fixture", wait=AsyncMock(return_value=None)
    ))
    client.telegram = Mock(return_value=tg)
    assert (await client.begin({"kind": "qr"}))["step"] == "qr"
    client.telegram.assert_called_once_with(dict(apiId=1234, apiHash="ab" * 16))
    await client.cancel()
    host.credentials = lambda pin: base64.b64encode(bytes(52)).decode()
    with pytest.raises(Notice, match="настройки Hexagram"):
        await client.begin(dict(kind="qr"))
    assert client.telegram.call_count == 1
    await client.close()


def test_guard():
    now = [1000]
    guard = CodeGuard(clock=lambda: now[0])

    def accept(mid, chat=SERVICE, sender=SERVICE, text="Ваш код 0-0-0-0-0"):
        return guard.suppress(chat, sender, mid, text, DEFAULT)

    assert not accept(0, 5)
    assert not accept(1, sender=9)
    assert not accept(2, text="Служебное сообщение")
    assert not accept(3, text="20261214")
    assert not accept(4)
    assert not accept(4)
    assert not accept(5)
    now[0] += 60
    assert not accept(6)
    assert not accept(7)
    assert accept(8)
    assert not accept(9, chat=3)
    assert accept(10, text="Другая запись")
    assert guard.until == 1960
    now[0] = guard.until
    assert not accept(11)
    assert not accept(12)
    guard.clear()
    assert not accept(13)


@run
async def test_guard_alerts_are_redacted_and_manual_resume():
    h = Host()
    client = Client(h)
    await client.dispatch("boot", {})
    await client.begin(dict(kind="demo"))
    client.active = "u1"
    client.accounts["u1"] = client.account
    for i in range(10):
        client.notify(dict(chat=SERVICE, id=i, text="Code 54321", out=False), SERVICE)
    assert len(h.notices) == 3 and "54321" not in str(h.notices)
    assert "54321" not in h.data
    assert json.loads(h.data)["u1"]["until"] > 0
    client.settings(dict(key="restore"))
    assert not client.guard.until


def test_plugins_portable_settings_and_priorities():
    def source(name):
        return (ROOT / "plugins" / (name + ".plugin")).read_text(encoding="utf8")

    clean = Plugin(source("clean"))
    sign = Plugin(source("signature"), dict(signature="Подпись"))
    assert apply_hooks([sign, clean], "  Ты  здесь? ", 1) == "Ты здесь?\n\nПодпись"
    assert apply_hooks([sign], "Привет\n\nПодпись", 1) == "Привет\n\nПодпись"
    cancel = Plugin(source("clean").replace("HookStrategy.MODIFY", "HookStrategy.CANCEL"))
    with pytest.raises(Notice):
        apply_hooks([cancel], "отмена", 3)


@pytest.mark.parametrize(
    "bad",
    [
        "import os",
        "from java import jclass",
        "open('file')",
        "x = __import__('os')",
        "class MyPlugin: pass",
        "x" * 40000,
    ],
)
def test_plugin_imports_cannot_run(bad):
    with pytest.raises(Notice):
        Plugin(bad + "\n" + (ROOT / "plugins/clean.plugin").read_text("utf8"))


def test_journal_deleted_scopes_and_protected_messages():
    j = Journal({})
    for cid in (123, -1000000000456):
        chat = dict(chat=cid, id=5, date=12, channel=cid < 0)
        j.observe(dict(chat, text="one"))
        j.observe(dict(chat, text="two"))
    j.deleted(None, [5])
    assert j.entries(123)[0]["removed"] and not j.entries(-1000000000456)[0]["removed"]
    j.observe(dict(id=5, chat=123, text="restricted", restricted=True))
    assert not j.entries(123)
    j.observe(dict(id=4, chat=SERVICE, text="secret"))
    assert "secret" not in str(j.data)


def test_tg_types():
    for kwargs in ({"ttl_period": 10}, {"noforwards": True}, {}):
        msg = types.Message(
            id=7, peer_id=types.PeerUser(33), date=dt.datetime.now(), message="Текст", **kwargs
        )
        assert tg_msg(msg)["restricted"] == bool(kwargs)


@pytest.mark.parametrize("name", ["@User_1", "https://t.me/User_1", "t.me/User_1/", "User_1"])
def test_usernames(name):
    assert username(name) == "User_1"


@pytest.mark.parametrize(
    "value", ["https://example.com", "@a/../../", "user?token=a", "one\ntwo", "@%2e"]
)
def test_bad_names(value):
    with pytest.raises(Notice):
        username(value)


def test_public_result_must_match(monkeypatch):
    monkeypatch.setattr(transport, "request", lambda *a, **kw: {"login": "other"})
    assert lookup("GitHub", "user")["status"] == "unknown"
    monkeypatch.setattr(transport, "request", lambda *a, **kw: [{"username": "User"}])
    assert lookup("GitLab", "user")["status"] == "found"


@run
async def test_user_login_and_restore_with_mock_telegram():
    h = Host()
    client = Client(h)
    await client.dispatch("boot", {})
    me = types.User(id=91, first_name="Test")
    tg = Mock()
    tg.session.save.return_value = "encrypted-by-host"
    tg.connect = AsyncMock()
    tg.is_user_authorized = AsyncMock(return_value=True)
    tg.send_code_request = AsyncMock()
    tg.sign_in = AsyncMock(side_effect=[errors.SessionPasswordNeededError(None), me])
    tg.disconnect = AsyncMock()
    tg.send_message = AsyncMock()
    tg.log_out = AsyncMock(return_value=True)
    client.telegram = lambda data: tg
    assert (
        await client.begin(dict(kind="phone", phone="+10000000000", apiId="100", apiHash="1" * 32))
    )["step"] == "code"
    assert (await client.finish({"step": "code", "value": "99999"}))["step"] == "password"
    snapshot = await client.finish({"step": "password", "value": "Test2FA"})
    assert snapshot["active"] == "u91"
    assert "encrypted-by-host" not in json.dumps(snapshot)
    assert "99999" not in h.data and "Test2FA" not in h.data
    await client.dispatch("send", dict(chat=77, text="hello", reply=5))
    assert tg.send_message.await_args.kwargs["reply_to"] == 5
    await client.dispatch("switch", {})
    assert client.active is None
    await client.resume("u91")
    assert client.active == "u91"
    await client.dispatch("logout", {})
    assert h.data == "{}"


@run
async def test_devices_current_cant_be_terminated():
    client = Client(Host())
    await client.dispatch("boot", {})
    await client.begin(dict(kind="demo"))
    now = dt.datetime.now()
    sessions = [
        types.Authorization(
            hash=n,
            current=not n,
            device_model="Phone",
            platform="Android",
            system_version="36",
            api_id=0,
            app_name="Test",
            app_version="1",
            date_created=now,
            date_active=now,
            ip="not-displayed",
            country="Test",
            region="Test",
        )
        for n in [0, 2**60 + 1]
    ]
    client.tg = AsyncMock(return_value=SimpleNamespace(authorizations=sessions))
    result = await client.dispatch("sessions", {})
    assert str(2**60 + 1) == result[1]["hash"] and "not-displayed" not in str(result)
    assert "0" not in client.devices
    await client.dispatch("terminate", {"hash": str(2**60 + 1)})
    assert isinstance(client.tg.await_args.args[0], functions.account.ResetAuthorizationRequest)
    assert not client.devices


def test_bot_webhook_is_not_changed(monkeypatch):
    calls = []

    def api(url, *args):
        method = url.split("/")[-1]
        calls.append(method)
        return dict(
            ok=True,
            result={
                "getMe": dict(id=11, username="a_bot"),
                "getWebhookInfo": dict(url="https://example.invalid"),
            }[method],
        )

    monkeypatch.setattr(transport, "request", api)

    async def simulate():
        h = Host()
        client = Client(h)
        await client.dispatch("boot", {})
        token = "123456:" + "x" * 32
        result = await client.begin(dict(kind="bot", token=token))
        assert not client.poller and result["webhook"]
        assert token not in str(result) and token in h.data
        assert calls == ["getMe", "getWebhookInfo"]

    asyncio.run(simulate())


def test_bot_conflict_and_no_secret_in_error(monkeypatch):
    token = "123456:" + "x" * 32

    def api(*args):
        raise urllib.error.HTTPError(token, 409, token, {}, None)

    monkeypatch.setattr(transport, "request", api)
    with pytest.raises(Notice, match="webhook"):
        asyncio.run(Bot(token).call("getUpdates"))
    assert token not in friendly(ValueError(token))


def test_demo_no_persistence():
    host = Host()
    rt = Runtime(host)
    try:

        def call(op, **params):
            return json.loads(rt.request(json.dumps([op, params])))["data"]

        call("boot")
        call("begin", kind="demo")
        call("send", chat=1, text="hello")
        assert call("messages", chat=1)["items"][-1]["text"] == "hello"
        call("settings", key="filters", value="HELLO")
        assert not any("hello" in m["text"] for m in call("messages", chat=1)["items"])
        call("switch")
        assert host.data == ""
    finally:
        rt.shutdown()


@run
async def test_qr_ticket_is_volatile():
    host = Host()
    client = Client(host)
    await client.dispatch("boot", {})
    tg = Mock()
    tg.connect = AsyncMock()
    tg.disconnect = AsyncMock()
    ticket = SimpleNamespace(
        url="tg://login?token=fixture",
        wait=AsyncMock(return_value=types.User(id=47, first_name="Demo")),
    )
    tg.qr_login = AsyncMock(return_value=ticket)
    tg.session.save.return_value = "mock session"
    client.telegram = lambda data: tg
    result = await client.begin(dict(kind="qr", apiId="1245", apiHash="1" * 32))
    assert result["step"] == "qr" and len(result["matrix"]) >= 21
    await asyncio.sleep(0)
    assert (await client.finish({"step": "qr"}))["active"] == "u47"
    assert "fixture" not in host.data
    await client.close()


@run
async def test_no_cross_account_send():
    client = Client(Host())
    await client.dispatch("boot", {})
    await client.begin(dict(kind="demo"))
    with pytest.raises(Notice):
        await client.dispatch("send", dict(chat=1, text="wrong account", _profile="u87"))
    assert client.rows[1][-1]["text"] != "wrong account"


@run
async def test_telegram_exact_username():
    client = Client(Host())
    await client.dispatch("boot", {})
    await client.begin(dict(kind="demo"))
    user = types.User(id=117, username="example_profile", first_name="Example")
    client.tg = AsyncMock(
        return_value=SimpleNamespace(users=[user], chats=[], peer=types.PeerUser(117))
    )
    result = await client.search({"name": "@example_profile"})
    assert len(result) == 1 and result[0]["chat"] == 117 and result[0]["status"] == "found"
    assert isinstance(client.tg.await_args.args[0], functions.contacts.ResolveUsernameRequest)
    assert client.tg.await_args.args[0].username == "example_profile"


@run
async def test_bot_poll_and_reply():
    h = Host()
    client = Client(h)
    await client.dispatch("boot", {})
    chat = {"type": "private", "id": 120, "first_name": "Demo"}
    entry = {"message_id": 323, "chat": chat, "text": "fixture", "date": 100}
    received = asyncio.Event()

    async def api(method, **params):
        if method == "sendMessage":
            assert params["chat_id"] == 120 and params["reply_parameters"]["message_id"] == 323
            return dict(entry, message_id=324, text=params["text"])
        if params["offset"] == 0:
            return [{"update_id": 5, "message": entry}]
        assert params["offset"] == 6
        received.set()
        await asyncio.sleep(60)

    await client.activate(
        "b100", dict(kind="bot", name="Bot", webhook=False), SimpleNamespace(call=api)
    )
    await asyncio.wait_for(received.wait(), timeout=2)
    assert len(h.notices) == 1 and "fixture" not in h.data
    await client.send(dict(chat=120, text="reply", reply=323))
    assert client.rows[120][-1]["text"] == "reply" and client.rows[120][-1]["out"]
    await client.close()


@run
async def test_public_discovery_is_separate_and_deduplicated():
    client = Client(Host())
    await client.dispatch("boot", {})
    await client.begin(dict(kind="demo"))
    peer = types.PeerUser(110)
    channel = types.Channel(
        id=119,
        title="Example",
        photo=types.ChatPhotoEmpty(),
        date=dt.datetime.now(),
        broadcast=True,
        username="example_news",
    )
    bot = types.User(id=110, first_name="Example", bot=True, username="example_bot")
    client.tg = AsyncMock(
        return_value=types.contacts.Found([peer], [peer, types.PeerChannel(119)], [channel], [bot])
    )
    assert not await client.dispatch("discover", dict(query="@ab"))
    rows = await client.dispatch("discover", dict(query="Example"))
    assert [r["id"] for r in rows] == [110, -1000000000119]
    assert rows[0]["bot"] and rows[1]["kind"] == "channel"
    assert await client.dispatch("discover", dict(query="@example")) == rows
    assert client.tg.await_count == 1
    assert 110 not in client.chats
    assert (await client.dispatch("selectPeer", dict(chat=110)))["bot"]
    assert client.organizer.entities[110] is bot


@run
async def test_buttons_use_original_bytes_and_expire_on_edit():
    client = Client(Host())
    await client.dispatch("boot", {})
    await client.begin(dict(kind="demo"))
    tg = client.tg = AsyncMock(
        return_value=types.messages.BotCallbackAnswer(30, alert=True, message="Готово")
    )
    data = b"\x00\xffprivate"
    btn = types.KeyboardInlineButton("Да", types.InlineButtonTypeCallback(data))
    markup = types.ReplyInlineMarkup([types.KeyboardInlineButtonRow([btn])])
    message = types.Message(
        id=7,
        peer_id=types.PeerUser(111),
        date=dt.datetime.now(),
        message="Выбрать?",
        reply_markup=markup,
    )
    tg.get_messages.return_value = [message]
    row = (await client.dispatch("messages", dict(chat=111)))["items"][0]
    assert "private" not in json.dumps(row)
    key = row["keyboard"]["rows"][0][0]["key"]
    action = dict(chat=111, id=7, key=key)
    assert (await client.dispatch("pressButton", action))["alert"]
    request = tg.await_args.args[0]
    assert isinstance(request, functions.messages.GetBotCallbackAnswerRequest)
    assert request.msg_id == 7 and request.data == data
    message.reply_markup = types.ReplyKeyboardMarkup(
        [
            types.KeyboardButtonRow(
                [
                    types.KeyboardButton("Готово", types.ButtonTypeDefault()),
                    types.KeyboardButton("Телефон", types.ButtonTypeRequestPhone()),
                ]
            )
        ],
        single_use=True,
    )
    keys = client.peers.markup(111, message)
    assert keys["single"]
    with pytest.raises(Notice):
        await client.dispatch("pressButton", action)
    with pytest.raises(Notice):
        await client.dispatch("pressButton", dict(action, key=keys["rows"][0][1]["key"]))
    tg.send_message.assert_not_called()
    tg.send_file.assert_not_called()
    client.organizer.entities[111] = types.User(id=111, bot=True)
    tg.get_me.return_value = types.User(id=131, first_name="Demo", phone="00000")
    await client.dispatch(
        "pressButton", dict(action, key=keys["rows"][0][1]["key"], sharePhone=True)
    )
    assert isinstance(tg.send_file.await_args.args[1], types.InputMediaContact)
    await client.dispatch("pressButton", dict(action, key=keys["rows"][0][0]["key"]))
    tg.send_message.assert_awaited_once_with(111, "Готово", parse_mode=None)
    message.reply_markup = types.ReplyKeyboardHide()
    assert client.peers.markup(111, message) == dict(hide=True)


@run
async def test_flood_wait_pauses_requests_without_blocking_poll():
    client = Client(Host())
    await client.dispatch("boot", {})
    await client.begin(dict(kind="demo"))
    tg = client.tg = AsyncMock()
    tg.get_messages.side_effect = errors.FloodWaitError(request=None, capture=37)
    with pytest.raises(errors.FloodWaitError):
        await client.dispatch("messages", dict(chat=1))
    assert 35 <= (await client.dispatch("poll", {}))["retryAfter"] <= 37
    with pytest.raises(Notice):
        await client.dispatch("messages", dict(chat=1))
    tg.get_messages.assert_awaited_once()
    client.retry_at = 0
    tg.get_messages.side_effect = None
    tg.get_messages.return_value = []
    assert not (await client.dispatch("messages", dict(chat=1)))["items"]


@run
async def test_contact_full_data_privacy_and_cache():
    client = Client(Host())
    await client.dispatch("boot", {})
    await client.begin(dict(kind="demo"))
    user = types.User(id=112, first_name="Example", username="example_profile", phone="000000")
    channel = types.Channel(
        id=112,
        title="Channel",
        date=dt.datetime.now(),
        photo=types.ChatPhotoEmpty(),
        broadcast=True,
        participants_count=20,
    )
    client.organizer.entities[112] = user
    full = SimpleNamespace(
        about="About",
        personal_channel_id=112,
        personal_channel_message=13,
        birthday=types.Birthday(day=3, month=12),
        common_chats_count=2,
    )
    client.tg = AsyncMock(
        return_value=SimpleNamespace(users=[user], chats=[channel], full_user=full)
    )
    client.tg.get_messages.return_value = SimpleNamespace(raw_text="Last post")
    info = await client.dispatch("contactInfo", dict(chat=112))
    assert info["linked"]["preview"] == "Last post"
    assert info["birthday"] == dict(day=3, month=12, year=None)
    assert info["phone"] == "000000" and info["handles"] == ["example_profile"]
    assert await client.dispatch("contactInfo", dict(chat=112)) == info
    assert client.tg.await_count == 1
    assert await client.dispatch("contactQr", dict(chat=112, handle="example_profile"))
    client.prefs["streamer"] = True
    assert await client.dispatch("contactInfo", dict(chat=112)) == {}
    with pytest.raises(Notice):
        await client.dispatch("contactQr", dict(chat=112, handle="example_profile"))
    client.tg.return_value = SimpleNamespace(peer=types.PeerUser(112), users=[user], chats=[])
    with patch("engine.PUBLIC", {}), patch("transport.page_preview", return_value=""):
        results = await client.search(dict(name="@example_profile", external=True))
    assert "phone" not in results[0]
    assert [x["status"] for x in results[1:]] == ["link"] * 3
    assert all(x["url"] in client.links for x in results)


@run
async def test_bot_retry_after():
    import io

    err = urllib.error.HTTPError(
        "https://example.invalid", 429, "busy", {}, io.BytesIO(b'{"parameters":{"retry_after":43}}')
    )
    with (
        patch.object(transport, "request", side_effect=err),
        pytest.raises(transport.RetryLater) as error,
    ):
        await Bot("123456:" + "a" * 30).call("getUpdates")
    assert error.value.seconds == 43


@pytest.mark.parametrize("provider", list(transport.PAGES))
def test_public_page_requires_matching_metadata(monkeypatch, provider):
    url = "https://" + transport.PAGES[provider] + "/demo"
    meta = '<meta property="og:title" content="Example"><meta property="og:image" content="photo"><meta property="og:type" content="profile">'
    for page in ("", meta, meta + f'<link rel="canonical" href="{url}_other">'):
        monkeypatch.setattr(transport, "page_preview", Mock(return_value=page))
        assert transport.public_page(provider, "demo")["status"] == "link"
    monkeypatch.setattr(
        transport,
        "page_preview",
        Mock(return_value=meta + f'<meta property="og:url" content="{url}">'),
    )
    result = transport.public_page(provider, "demo")
    assert result["status"] == "public" and result["url"] == url


@run
async def test_bot_and_channel_profile_fields():
    client = Client(Host())
    await client.dispatch("boot", {})
    await client.begin(dict(kind="demo"))
    bot = types.User(id=132, first_name="Example", bot=True, bot_active_users=39)
    channel = types.Channel(
        id=123,
        title="Channel",
        photo=types.ChatPhotoEmpty(),
        date=dt.datetime.now(),
        broadcast=True,
    )
    info = types.BotInfo(description="Demo", commands=[types.BotCommand("help", "Help")])
    client.organizer.entities.update({132: bot, -1000000000123: channel})
    client.tg = AsyncMock(
        side_effect=[
            SimpleNamespace(users=[bot], chats=[], full_user=SimpleNamespace(bot_info=info)),
            SimpleNamespace(
                users=[],
                chats=[channel],
                full_chat=SimpleNamespace(about="News", participants_count=42, admins_count=2),
            ),
        ]
    )
    user = await client.dispatch("contactInfo", dict(chat=132))
    assert user["commands"] == [dict(command="/help", description="Help")] and user["monthly"] == 39
    group = await client.dispatch("contactInfo", dict(chat=-1000000000123))
    assert group["members"] == 42 and group["admins"] == 2 and group["about"] == "News"
    assert isinstance(client.tg.await_args.args[0], functions.channels.GetFullChannelRequest)
