import asyncio
import base64
import datetime as dt
import io
import json
import re
import time

import qrcode
from app_keys import decode_app_keys
from community import manage
from social import Social
from telethon import TelegramClient, errors, events, functions, types, utils
from telethon.sessions import StringSession

from peers import Peers
from organizer import Organizer, group_key
from content import enrich, formatting
from library import Library
from recording import Recording
from addons import Plugin, apply_hooks
from guard import CodeGuard, SERVICE
from private_chat import BASE, PrivateChats
from voice import Voice
from records import DEFAULT, Journal, bot_msg, tg_msg, demo_data, title
from transport import Bot, Notice, RetryLater, PUBLIC, PAGES, lookup, public_page, username


ERRORS = {
    "ApiIdInvalidError": "Проверьте API ID и API Hash.",
    "PhoneNumberInvalidError": "Проверьте международный формат номера.",
    "PhoneCodeInvalidError": "Код не подошёл. Проверьте цифры.",
    "PhoneCodeExpiredError": "Код истёк. Запросите новый.",
    "PasswordHashInvalidError": "Неверный облачный пароль.",
    "PhoneNumberBannedError": "Этот номер заблокирован в Telegram.",
    "AuthKeyUnregisteredError": "Сессия истекла. Войдите заново.",
    "BotAppInvalidError": "Не удалось найти приложение бота. Проверьте ссылку.",
    "BotAppNotModifiedError": "Нужно заново открыть приложение.",
    "StoriesTooMuchError": "Достигнут лимит активных историй.",
    "ChatAdminRequiredError": "Telegram требует права администратора.",
    "RightForbiddenError": "Это право недоступно вашей роли.",
    "UserAdminInvalidError": "Нельзя изменить права этого администратора.",
    "ChatNotModifiedError": "Новых изменений нет.",
    "ChatWriteForbiddenError": "Нет права писать в этот чат.",
    "MessageNotModifiedError": "Текст сообщения не изменился.",
    "UserPrivacyRestrictedError": "Действие ограничено настройками приватности.",
    "MessageEditTimeExpiredError": "Время редактирования истекло.",
    "MessageTooLongError": "Сообщение слишком длинное.",
    "UserDeactivatedBanError": "Учётная запись заблокирована.",
    "FreshResetAuthorisationForbiddenError": "Telegram временно ограничивает завершение сеансов с нового устройства.",
    "PremiumAccountRequiredError": "Для этого действия Telegram требует Premium.",
}


def friendly(exc):
    if isinstance(exc, Notice):
        return str(exc)
    if isinstance(exc, (errors.FloodWaitError, errors.FloodPremiumWaitError)):
        return f"Повторите через {exc.seconds} с."
    if isinstance(exc, (TimeoutError, OSError, ConnectionError)):
        return "Не удалось подключиться. Проверьте сеть и повторите."
    return ERRORS.get(
        type(exc).__name__, "Не удалось выполнить действие. Проверьте данные и соединение."
    )


class Client:
    def __init__(self, host):
        self.host = host
        self.accounts = {}
        self.active = None
        self.tg = self.bot = self.pending = self.poller = self.qr = None
        self.chats, self.rows = {}, {}
        self.changed = 0
        self.status = ""
        self.lock = asyncio.Lock()
        self.links = {"https://my.telegram.org/apps"}
        self.dialog_limit = 80
        self.devices = set()
        self.loaded = False
        self.recording = Recording(self)
        self.voice = self.private = self.presence = None
        self.social = self.library = self.organizer = self.peers = None
        self.retry_at = 0

    def save(self):
        if self.active != "demo":
            self.host.save(json.dumps(self.accounts, ensure_ascii=False))

    def profiles(self):
        return [
            dict(
                key=k,
                name="Аккаунт" if v.get("prefs", {}).get("streamer") else v["name"],
                kind=v["kind"],
            )
            for k, v in self.accounts.items()
        ]

    def snapshot(self):
        return dict(
            active=self.active,
            provision=self.provision(),
            kind=self.account["kind"],
            name=self.account["name"],
            prefs=self.prefs,
            profiles=self.profiles(),
            version=self.changed,
            until=self.guard.until,
            status=self.status,
            call=self.voice.view if self.voice else None,
            webhook=self.account.get("webhook", False),
            plugins=[
                dict(
                    meta=p.meta,
                    fields=p.fields,
                    values=p.settings,
                    enabled=self.account["plugins"][k]["enabled"],
                )
                for k, p in self.plugins.items()
            ],
        )

    async def close(self):
        self.recording.cancel()
        if self.presence:
            self.presence.cancel()
        if self.social:
            self.social.close()
        if self.voice:
            await self.voice.action("hangup")
            self.voice.media = None
        self.voice = self.private = self.presence = None
        if self.poller:
            self.poller.cancel()
        if self.tg:
            await self.tg.disconnect()
        self.tg = self.bot = self.poller = self.active = None
        self.status = ""
        self.chats, self.rows, self.plugins = {}, {}, {}
        self.account = self.prefs = self.journal = self.guard = None
        self.social = self.library = self.organizer = self.peers = None
        self.retry_at = 0
        self.dialog_limit = 80
        self.devices.clear()
        self.links = {"https://my.telegram.org/apps"}
        self.changed += 1

    async def cancel(self):
        if self.qr:
            self.qr.cancel()
            await asyncio.gather(self.qr, return_exceptions=True)
        if self.pending:
            await self.pending.disconnect()
        self.pending = self.qr = None
        self.auth = {}

    def telegram(self, data):
        return TelegramClient(
            StringSession(data.get("session")),
            data["apiId"],
            data["apiHash"],
            device_model="Hexagram",
            system_version=str(self.host.platform()),
            app_version="0.5.2",
            lang_code="ru",
            system_lang_code="ru",
            flood_sleep_threshold=0,
            connection_retries=1,
            request_retries=1,
            timeout=9,
        )

    def provision(self):
        value = str(getattr(self.host, "provisioning", lambda: "")())
        return value if value in ("windows", "android", "bundled") else ""

    def credentials(self, pin=""):
        bundled = self.provision() == "bundled"
        try:
            config = str(self.host.credentials(pin))
            return decode_app_keys(config) if bundled else json.loads(config)
        except Exception:
            if bundled:
                raise Notice(
                    "Не удалось загрузить настройки Hexagram. Введите свои API ID и API Hash."
                ) from None
            raise Notice(
                "Не удалось открыть ключи. Проверьте код настройки или введите API ID и Hash вручную."
            ) from None

    async def begin(self, data):
        await self.cancel()
        if data["kind"] == "demo":
            return await self.activate("demo", dict(kind="demo", name="Демо-режим"))
        if data["kind"] == "bot":
            bot = Bot(data["token"].strip())
            me, hook = await bot.login()
            key = "b" + str(me["id"])
            account = dict(
                self.accounts.get(key, {}),
                kind="bot",
                token=bot._token,
                name="@" + me["username"],
                webhook=hook,
            )
            return await self.activate(key, account, bot)
        automatic = not data.get("apiId") and not data.get("apiHash")
        bundled = automatic and self.provision() == "bundled"
        if automatic and self.provision():
            app = self.credentials(data.get("setup", "").replace(" ", ""))
            data = dict(data, apiId=app["apiId"], apiHash=app["apiHash"])
        if (
            not re.fullmatch(r"[1-9][0-9]{0,9}", data.get("apiId", ""))
            or int(data["apiId"]) >= 2**31
        ):
            raise Notice("Введите числовой API ID из my.telegram.org.")
        if not re.fullmatch(r"[0-9a-fA-F]{32}", data.get("apiHash", "")):
            raise Notice("API Hash должен содержать 32 шестнадцатеричных символа.")
        keys = dict(apiId=int(data["apiId"]), apiHash=data["apiHash"])
        self.phone = re.sub(r"[\s()-]", "", data.get("phone", ""))
        if data["kind"] != "qr" and not re.fullmatch(r"\+\d{7,15}", self.phone):
            raise Notice("Укажите телефон с кодом страны, начиная с +.")
        self.auth = {"bundledApp": True} if bundled else keys
        self.pending = self.telegram(keys)
        await self.pending.connect()
        if data["kind"] == "qr":
            ticket = await self.pending.qr_login()
            self.qr = asyncio.create_task(ticket.wait())
            qr = qrcode.QRCode(box_size=4, border=3)
            qr.add_data(ticket.url)
            qr.make()
            return dict(step="qr", matrix=qr.get_matrix())
        await self.pending.send_code_request(self.phone)
        return dict(step="code")

    async def finish(self, data):
        if self.pending is None:
            raise Notice("Начните вход заново.")
        try:
            if data["step"] == "qr":
                if not self.qr.done():
                    return dict(step="waiting")
                try:
                    me = self.qr.result()
                except TimeoutError:
                    raise Notice("QR-код истёк. Создайте новый.") from None
            elif data["step"] == "code":
                me = await self.pending.sign_in(self.phone, data["value"].strip())
            else:
                me = await self.pending.sign_in(password=data["value"])
        except errors.SessionPasswordNeededError:
            return dict(step="password")
        key = "u" + str(me.id)
        previous = self.accounts.get(key, {}).copy()
        for field in ("apiId", "apiHash", "bundledApp"):
            previous.pop(field, None)
        account = dict(
            previous,
            **self.auth,
            kind="user",
            session=self.pending.session.save(),
            name=title(me),
        )
        tg = self.pending
        self.pending = self.qr = None
        self.auth = {}
        self.phone = ""
        return await self.activate(key, account, tg)

    async def resume(self, key):
        data = self.accounts[key]
        if data["kind"] == "bot":
            client = Bot(data["token"])
            _, data["webhook"] = await client.login()
        else:
            login = data
            if data.get("bundledApp"):
                if self.provision() != "bundled":
                    raise Notice(
                        "Для этого профиля нужна сборка со встроенным входом. Можно войти заново со своими ключами."
                    )
                app = self.credentials()
                login = dict(data, apiId=int(app["apiId"]), apiHash=app["apiHash"])
            client = self.telegram(login)
            try:
                await client.connect()
                if not await client.is_user_authorized():
                    raise Notice("Сессия отозвана. Войдите заново.")
            except BaseException:
                await client.disconnect()
                raise
        return await self.activate(key, data, client)

    async def activate(self, key, data, client=None):
        await self.close()
        self.account = data
        self.active = key
        if "ghost" not in data.get("prefs", {}):
            previous = data.setdefault("prefs", {})
            if previous.get("accent") == "blue":
                previous.update(accent="rose", glass=False)
        previous = data.get("prefs", {})
        if "bubbleOpacity" not in previous:
            # Apply the new preset only to untouched 0.4 values.
            if previous.get("blur") == 20:
                previous.pop("blur")
            if previous.get("transparency") == 76:
                previous.pop("transparency")
            elif "transparency" in previous:
                previous["transparency"] = min(85, previous["transparency"])
        self.prefs = data["prefs"] = {**DEFAULT, "muted": [], **previous}
        if self.prefs["glass"]:
            self.prefs["mode"] = "glass"
        self.guard = CodeGuard(data.get("until", 0))
        self.journal = Journal(data.setdefault("journal", {}))
        self.plugins = {}
        for pid, row in data.setdefault("plugins", {}).items():
            self.plugins[pid] = Plugin(row["source"], row["values"])
        if key == "demo":
            self.chats, self.rows = demo_data()
        else:
            self.accounts[key] = data
            self.save()
        if data["kind"] == "user":
            self.tg = client
        self.organizer = Organizer(self)
        self.peers = Peers(self)
        self.library = Library(self)
        if data["kind"] == "user":
            client.add_event_handler(
                self.organizer.update,
                events.Raw(
                    (
                        types.UpdateDialogPinned,
                        types.UpdatePinnedDialogs,
                        types.UpdateDialogFilter,
                        types.UpdateDialogFilters,
                        types.UpdateDialogFilterOrder,
                        types.UpdateFolderPeers,
                        types.UpdateNotifySettings,
                        types.UpdateDialogUnreadMark,
                    )
                ),
            )
            self.voice = Voice(self)
            self.social = Social(self)
            self.private = PrivateChats(self)
            client.add_event_handler(
                self.voice.update,
                events.Raw(
                    (
                        types.UpdatePhoneCall,
                        types.UpdatePhoneCallSignalingData,
                        types.UpdateGroupCall,
                        types.UpdateGroupCallParticipants,
                    )
                ),
            )
            client.add_event_handler(
                self.private.update,
                events.Raw((types.UpdateEncryption, types.UpdateNewEncryptedMessage)),
            )
            if self.prefs["ghost"]:
                self.presence = asyncio.create_task(self.offline(client))
            client.add_event_handler(self.organizer.activity, events.UserUpdate())
            client.add_event_handler(self.organizer.receipts, events.MessageRead())
            client.add_event_handler(self.incoming, events.NewMessage())
            client.add_event_handler(self.edited, events.MessageEdited())
            client.add_event_handler(self.deleted, events.MessageDeleted())
            client.add_event_handler(self.authorization, events.Raw(types.UpdateNewAuthorization))
        if data["kind"] == "bot":
            self.bot = client
            if data["webhook"]:
                self.status = "Webhook активен. Получение обновлений в Hexagram отключено."
            else:
                self.poller = asyncio.create_task(self.poll_bot())
        return self.snapshot()

    async def offline(self, tg):
        while self.tg is tg and self.prefs["ghost"]:
            try:
                await tg(functions.account.UpdateStatusRequest(offline=True))
            except errors.FloodWaitError as error:
                await asyncio.sleep(error.seconds)
            except Exception:
                self.status = (
                    "Не удалось обновить статус. Другие пользователи могут видеть вас в сети."
                )
            await asyncio.sleep(45)

    async def authorization(self, event):
        if self.active and getattr(event, "unconfirmed", False):
            self.status = "Новый вход в Telegram. Проверьте устройства в разделе «Защита»."
            self.host.notify("Безопасность Telegram", self.status)

    def notify(self, row, sender):
        if row["out"]:
            return
        cid = row["chat"]
        before = self.guard.until
        quiet = self.guard.suppress(cid, sender, row["id"], row["text"], self.prefs)
        if before != self.guard.until:
            self.account["until"] = self.guard.until
            self.save()
            if self.prefs["notifications"]:
                self.host.notify(
                    "Hexagram", "Серия кодов входа. Проверьте активные сеансы Telegram."
                )
        if (
            quiet
            or row.get("silent")
            or not self.prefs["notifications"]
            or cid in self.prefs["muted"]
        ):
            return
        record = self.chats.get(cid, {})
        if (
            record.get("until", 0) > time.time()
            or ("until" not in record and record.get("serverMuted"))
            or self.filtered(row["text"], cid)
        ):
            return
        if cid == SERVICE or self.prefs["streamer"]:
            self.host.notify(
                "Hexagram", "Новое сообщение" if cid != SERVICE else "Служебное сообщение Telegram"
            )
        else:
            self.host.notify(
                self.chats.get(cid, {}).get("title", "Hexagram")[:48],
                row["text"][:100] or row.get("media") or "Вложение",
            )

    async def incoming(self, event):
        if not self.tg or event.client is not self.tg:
            return
        row = tg_msg(event.message)
        self.changed += 1
        self.observe(row)
        if row["chat"] not in self.chats and not row["out"] and row["chat"] != SERVICE:
            if self.retry_after():
                return
            try:
                peer = await event.get_input_chat()
                notify = await self.tg(
                    functions.account.GetNotifySettingsRequest(types.InputNotifyPeer(peer))
                )
                if self.organizer.muted_until(await event.get_chat(), notify) > time.time():
                    return
            except (errors.FloodWaitError, errors.FloodPremiumWaitError) as error:
                self.retry_at = max(self.retry_at, time.monotonic() + error.seconds)
                return
            except Exception:
                return
        if event.client is self.tg:
            self.organizer.typing.pop(row["chat"], None)
            self.notify(row, event.sender_id)

    def observe(self, row):
        if self.prefs["history"]:
            self.journal.observe(row)
            self.save()

    async def edited(self, event):
        if self.tg and event.client is self.tg:
            self.peers.keyboards.pop((event.chat_id, event.message.id), None)
            self.observe(tg_msg(event.message))
            self.changed += 1

    async def deleted(self, event):
        if self.tg and event.client is self.tg:
            ids = set(event.deleted_ids)
            for key in list(self.peers.keyboards):
                if key[1] in ids and (
                    event.chat_id == key[0] or event.chat_id is None and key[0] > -(10**12)
                ):
                    del self.peers.keyboards[key]
            if self.prefs["history"]:
                self.journal.deleted(event.chat_id, event.deleted_ids)
                self.save()
            self.changed += 1

    def append(self, row, name="", kind="private"):
        cid = row["chat"]
        chat = self.chats.setdefault(cid, dict(id=cid, title=name or str(cid), kind=kind, unread=0))
        if name:
            chat["title"] = name
        rows = self.rows.setdefault(cid, [])
        old = next((i for i, m in enumerate(rows) if m["id"] == row["id"]), None)
        if old is not None:
            rows[old] = row
        else:
            rows.append(row)
            del rows[:-250]
            chat["unread"] += int(not row["out"])
        chat.update(preview=rows[-1]["text"] or rows[-1].get("media", ""), date=rows[-1]["date"])
        self.changed += 1
        self.observe(row)

    async def poll_bot(self):
        while self.bot:
            try:
                batch = await self.bot.call(
                    "getUpdates", offset=self.account.get("offset", 0), timeout=20
                )
                self.status = ""
                for item in batch:
                    self.account["offset"] = item["update_id"] + 1
                    msg = next(
                        (
                            item[k]
                            for k in (
                                "message",
                                "channel_post",
                                "edited_message",
                                "edited_channel_post",
                            )
                            if k in item
                        ),
                        None,
                    )
                    if msg:
                        row = bot_msg(msg)
                        self.append(row, title(msg["chat"]), msg["chat"]["type"])
                        if not row["edited"]:
                            self.notify(row, 0)
                if batch:
                    self.save()
            except RetryLater as error:
                self.status = "Обновления бота приостановлены. Возобновим автоматически."
                await asyncio.sleep(error.seconds)
            except Notice as error:
                self.status = str(error)
                return
            except (OSError, ValueError):
                self.status = "Нет связи с Bot API. Повторяем подключение…"
                await asyncio.sleep(6)

    def filtered(self, text, cid):
        return cid != SERVICE and any(
            x.strip().casefold() in text.casefold()
            for x in self.prefs["filters"].splitlines()
            if x.strip()
        )

    async def dialogs(self, data):
        if self.tg:
            if data.get("more"):
                self.dialog_limit += 80
            main, archive, _ = await asyncio.gather(
                self.tg.get_dialogs(limit=self.dialog_limit, folder=0),
                self.tg.get_dialogs(limit=self.dialog_limit, folder=1),
                self.organizer.refresh(),
            )
            self.organizer.pins = {
                0: [d.id for d in main if d.pinned],
                1: [d.id for d in archive if d.pinned],
            }
            loaded = list(main) + list(archive)
            extra = await self.organizer.additional({d.id for d in loaded})
            for d in loaded + extra:
                until = self.organizer.muted_until(d.entity, d.dialog.notify_settings)
                if getattr(d.entity, "is_self", False):
                    self.organizer.own = d.id
                self.organizer.entities[d.id] = d.entity
                if d.is_user and getattr(d.entity, "bot", False):
                    status = "Бот"
                elif d.is_user:
                    state = getattr(d.entity, "status", None)
                    status = (
                        "В сети"
                        if isinstance(state, types.UserStatusOnline)
                        and state.expires.timestamp() > time.time()
                        else "Был(а) недавно"
                        if isinstance(state, types.UserStatusRecently)
                        else "Был(а) " + state.was_online.astimezone().strftime("%d.%m · %H:%M")
                        if isinstance(state, types.UserStatusOffline)
                        else ""
                    )
                else:
                    status = ""
                photo = getattr(d.entity, "photo", None)
                self.chats[d.id] = dict(
                    category=group_key(d.entity),
                    archived=bool(d.folder_id),
                    until=until,
                    unreadMark=bool(getattr(d.dialog, "unread_mark", False)),
                    avatar=str(getattr(photo, "photo_id", "")),
                    status=status,
                    seen=getattr(d.dialog, "read_outbox_max_id", 0),
                    canDelete=bool(
                        getattr(d.entity, "creator", False)
                        or getattr(
                            getattr(d.entity, "admin_rights", None), "delete_messages", False
                        )
                    ),
                    bot=bool(getattr(d.entity, "bot", False)),
                    protected=bool(getattr(d.entity, "noforwards", False)),
                    id=d.id,
                    title="Избранное"
                    if getattr(d.entity, "is_self", False)
                    else d.name or str(d.id),
                    kind="private" if d.is_user else "group" if d.is_group else "channel",
                    date=int(d.date.timestamp()) if d.date else 0,
                    unread=d.unread_count,
                    preview=(d.message.raw_text or enrich(d.message)["media"] or "Вложение")
                    if d.message
                    else "",
                    pinned=bool(d.pinned),
                    handle=getattr(d.entity, "username", None),
                    callable=bool(
                        d.is_user
                        and not getattr(d.entity, "bot", False)
                        and not getattr(d.entity, "is_self", False)
                        and not getattr(d.entity, "deleted", False)
                        and d.id != SERVICE
                    ),
                    saved=bool(getattr(d.entity, "is_self", False)),
                    serverMuted=until > time.time(),
                )
        result = list(self.private.list()) if self.private else []
        for chat in self.chats.values():
            hidden = self.prefs["streamer"] or self.filtered(chat["preview"], chat["id"])
            result.append(
                dict(
                    chat,
                    preview="Служебное сообщение"
                    if chat["id"] == SERVICE
                    else "Скрыто"
                    if hidden
                    else chat["preview"][:120],
                )
            )
        folders = self.organizer.enrich(result)
        return dict(
            folders=folders,
            warning=self.organizer.warn,
            items=sorted(result, key=lambda c: c["date"], reverse=True),
            more=bool(self.tg and max(len(main), len(archive)) >= self.dialog_limit),
        )

    async def messages(self, data):
        cid, offset = int(data["chat"]), int(data.get("offset", 0))
        query = data.get("query", "").strip()
        if self.tg:
            page = await self.tg.get_messages(cid, limit=50, offset_id=offset, search=query or None)
            rows = [
                dict(tg_msg(item), keyboard=self.peers.markup(cid, item))
                for item in reversed(page)
                if item
            ]
            if self.chats.get(cid, {}).get("protected"):
                for row in rows:
                    row.update(restricted=True, photo=False)
            if self.prefs["history"]:
                for row in rows:
                    self.journal.observe(row)
                self.save()
        else:
            rows = [x for x in self.rows.get(cid, []) if query.casefold() in x["text"].casefold()]
        return dict(
            items=[x for x in rows if not self.filtered(x["text"], cid)],
            offset=rows[0]["id"] if self.tg and len(rows) == 50 else 0,
        )

    async def send(self, data):
        cid = int(data["chat"])
        text = apply_hooks(
            [p for k, p in self.plugins.items() if self.account["plugins"][k]["enabled"]],
            data["text"],
            cid,
        )
        mid, reply, when = data.get("edit"), data.get("reply"), data.get("schedule")
        attachment = data.get("file")
        if not text.strip() and not attachment or len(text) > 4096:
            raise Notice("Проверьте длину сообщения. Допустимо от 1 до 4096 символов.")
        if self.tg:
            file = None
            if attachment:
                parts = attachment if isinstance(attachment, list) else [attachment]
                if mid or len(parts) > 10:
                    raise Notice("За один раз можно отправить до 10 новых вложений.")
                uploads = []
                total = 0
                for part in parts:
                    binary = base64.b64decode(part["bytes"], validate=True)
                    total += len(binary)
                    if total > 8 * 1024**2 or not binary:
                        raise Notice("Выберите непустые файлы общим размером до 8 МБ.")
                    upload = io.BytesIO(binary)
                    upload.name = re.sub(r'[\\/:*?"<>|]', "_", part["name"])[:160]
                    if len(parts) > 1 and not upload.name.lower().endswith(
                        (".jpg", ".jpeg", ".png", ".mp4")
                    ):
                        raise Notice("Для альбома выберите фото JPEG, PNG или видео MP4.")
                    uploads.append(upload)
                file = uploads[0] if len(uploads) == 1 else uploads
            if when and when < time.time() + 10:
                raise Notice("Укажите время в будущем.")
            quote = data.get("quote")
            if quote:
                if not reply or mid or file or not isinstance(quote, str) or len(quote) > 1024:
                    raise Notice("Цитата доступна для текстового ответа до 1024 знаков цитаты.")
                original = await self.tg.get_messages(cid, ids=int(reply))
                if not original or original.chat_id != cid or tg_msg(original)["restricted"]:
                    raise Notice("Исходное сообщение недоступно для цитирования.")
                raw = original.raw_text or ""
                index = int(data.get("quoteOffset", 0))
                if index < 0 or raw.encode("utf-16-le")[index * 2 :][
                    : len(quote.encode("utf-16-le"))
                ] != quote.encode("utf-16-le"):
                    raise Notice("Сообщение изменилось. Выделите цитату заново.")
                await self.tg(
                    functions.messages.SendMessageRequest(
                        cid,
                        text,
                        reply_to=types.InputReplyToMessage(
                            int(reply), quote_text=quote, quote_offset=index
                        ),
                        silent=bool(data.get("silent")),
                        schedule_date=dt.datetime.fromtimestamp(when, dt.timezone.utc)
                        if when
                        else None,
                    )
                )
            elif mid:
                await self.tg.edit_message(cid, mid, text, parse_mode=None)
            else:
                await self.tg.send_message(
                    cid,
                    text,
                    parse_mode=None,
                    reply_to=reply,
                    file=file,
                    silent=bool(data.get("silent")),
                    schedule=dt.datetime.fromtimestamp(when, dt.timezone.utc) if when else None,
                )
        elif self.bot:
            params = dict(chat_id=cid, text=text)
            if mid:
                msg = await self.bot.call("editMessageText", message_id=mid, **params)
            else:
                if reply:
                    params["reply_parameters"] = dict(message_id=reply)
                msg = await self.bot.call(
                    "sendMessage", disable_notification=bool(data.get("silent")), **params
                )
            self.append(bot_msg(msg, True), title(msg["chat"]), msg["chat"]["type"])
        else:
            rows = self.rows[cid]
            self.append(
                dict(
                    id=mid or max((r["id"] for r in rows), default=0) + 1,
                    chat=cid,
                    text=text,
                    sender="Вы",
                    date=int(time.time()),
                    out=True,
                    reply=reply,
                    edited=bool(mid),
                )
            )
        self.changed += 1

    async def search(self, data):
        handle = username(data["name"])
        tg = dict(source="Telegram", url="https://t.me/" + handle, status="link")
        if self.tg and re.fullmatch("[a-zA-Z][a-zA-Z0-9_]{2,31}", handle):
            try:
                result = await self.tg(functions.contacts.ResolveUsernameRequest(handle))
                entity = next(
                    x
                    for x in result.users + result.chats
                    if utils.get_peer_id(x) == utils.get_peer_id(result.peer)
                )
                cid = utils.get_peer_id(entity)
                tg.update(status="found", title=title(entity), chat=cid)
                self.peers.offer(entity)
                if not self.prefs["streamer"] and getattr(entity, "phone", None):
                    tg["phone"] = entity.phone
            except (
                ValueError,
                StopIteration,
                errors.UsernameInvalidError,
                errors.UsernameNotOccupiedError,
            ):
                tg["status"] = "missing"
            except (errors.FloodWaitError, errors.FloodPremiumWaitError):
                raise
            except (OSError, errors.RPCError):
                tg["status"] = "unknown"
        if self.bot and re.fullmatch("[a-zA-Z][a-zA-Z0-9_]{2,31}", handle):
            try:
                info = await self.bot.call("getChat", chat_id="@" + handle)
                if (
                    info.get("type") in ("channel", "supergroup")
                    and info.get("username", "").casefold() == handle.casefold()
                ):
                    cid = info["id"]
                    tg.update(status="found", title=title(info), chat=cid)
                    self.chats.setdefault(
                        cid,
                        dict(
                            id=cid,
                            title=tg["title"],
                            kind=info["type"],
                            preview="@" + handle,
                            unread=0,
                            date=0,
                        ),
                    )
            except RetryLater:
                raise
            except (Notice, OSError):
                pass
        results = [tg]
        if data.get("external"):
            results.extend(
                await asyncio.gather(
                    *(asyncio.to_thread(lookup, p, handle) for p in PUBLIC),
                    *(asyncio.to_thread(public_page, p, handle) for p in PAGES),
                )
            )
        self.links.update(r["url"] for r in results)
        return results

    async def sessions(self):
        sessions = (await self.tg(functions.account.GetAuthorizationsRequest())).authorizations
        self.devices = {str(s.hash) for s in sessions if not s.current}
        return [
            dict(
                device=s.device_model,
                app=s.app_name,
                current=bool(s.current),
                pending=bool(s.unconfirmed or s.password_pending),
                hash=str(s.hash),
                place="" if self.prefs["streamer"] else s.country,
                last=int(s.date_active.timestamp()) if s.date_active else None,
            )
            for s in sessions
        ]

    async def message_tool(self, op, d, cid, mid):
        original = await self.tg.get_messages(cid, ids=mid)
        if not original or original.chat_id != cid or tg_msg(original)["restricted"]:
            raise Notice("Для этого сообщения действие недоступно.")
        if op == "translate":
            language = d["lang"]
            if language not in ("ru", "en", "de", "es", "fr", "zh"):
                raise Notice("Выберите язык.")
            response = await self.tg(
                functions.messages.TranslateTextRequest(to_lang=language, peer=cid, id=[mid])
            )
            if not response.result:
                raise Notice("Перевод недоступен.")
            return (
                dict(text=response.result[0].text, formats=formatting(response.result[0]))
                if d.get("rich")
                else response.result[0].text
            )
        target = d["target"]
        if target != "me" and int(target) not in self.chats:
            raise Notice("Выберите чат из списка.")
        await self.tg.forward_messages("me" if target == "me" else int(target), original)
        self.changed += 1

    def plugin(self, data):
        files = self.account["plugins"]
        pid = data.get("id")
        if data["op"] == "install":
            plugin = Plugin(data["source"])
            pid = plugin.meta["id"]
            if pid in self.plugins:
                raise Notice("Этот плагин уже установлен.")
            if len(files) >= 30:
                raise Notice("Достигнут лимит в 30 плагинов.")
            self.plugins[pid] = plugin
            files[pid] = dict(source=data["source"], enabled=False, values=plugin.settings)
        elif data["op"] == "remove":
            del files[pid], self.plugins[pid]
        elif data["op"] == "toggle":
            files[pid]["enabled"] = not files[pid]["enabled"]
        elif data["op"] == "setting":
            plugin = self.plugins[pid]
            key, value = data["key"], data["value"]
            if key in plugin.settings and type(value) in (str, bool) and len(str(value)) < 500:
                plugin.settings[key] = value
                files[pid]["values"] = plugin.settings
        self.save()
        return self.snapshot()

    def settings(self, data):
        key, value = data["key"], data.get("value")
        if key == "restore":
            self.guard.clear()
        elif key == "clear":
            self.journal.data.clear()
        elif key == "resetLook":
            for k in list(DEFAULT)[list(DEFAULT).index("theme") : list(DEFAULT).index("streamer")]:
                self.prefs[k] = DEFAULT[k]
            self.prefs.update(glass=False, scale=16, clockSeconds=False)
        elif key == "background":
            if value and (
                not isinstance(value, str)
                or len(value) > 950000
                or not base64.b64decode(value, validate=True).startswith(b"\xff\xd8\xff")
            ):
                raise Notice("Проверьте фоновое изображение.")
            self.prefs[key] = value
        elif key == "muted":
            ids = self.prefs[key]
            if value in ids:
                ids.remove(value)
            else:
                ids.append(int(value))
        else:
            options = dict(
                theme=["light", "dark", "system"],
                mode=["classic", "md3", "md3e", "glass"],
                roundness=range(0, 29),
                avatarSize=range(32, 65),
                density=range(2, 17),
                blur=range(0, 49),
                transparency=range(15, 86),
                bubbleOpacity=range(20, 96),
                glassRadius=range(8, 29),
                avatarShape=range(9),
                listWidth=range(20, 39),
                bubbleWidth=range(56, 97),
                font=["Manrope", "Roboto", "Segoe UI", "Arial", "Georgia", "monospace"],
                accent=["rose", "blue", "mint", "violet", "peach"],
                threshold=range(2, 11),
                window=[30, 60, 120, 300],
                minutes=[1, 5, 15, 30, 60],
                scale=range(13, 23),
            )
            if (
                key not in DEFAULT
                or type(value) != type(DEFAULT[key])
                or key in options
                and value not in options[key]
                or key == "customColor"
                and value
                and not re.fullmatch("#[0-9a-fA-F]{6}", value)
                or len(str(value)) > 1500
            ):
                raise Notice("Проверьте значение настройки.")
            self.prefs[key] = value
            if key == "mode":
                self.prefs["glass"] = value == "glass"
            if key == "glass":
                self.prefs["mode"] = "glass" if value else "md3e"
            if key == "accent":
                self.prefs["customColor"] = ""
            if key in ("guard", "threshold", "window", "minutes"):
                self.guard.clear()
            if key == "history" and not value:
                self.journal.data.clear()
        self.account["until"] = self.guard.until
        self.save()
        return self.snapshot()

    def retry_after(self):
        return max(0, int(self.retry_at - time.monotonic() + 0.999))

    async def dispatch(self, op, d):
        owner = self.active
        try:
            return await self._dispatch(op, d)
        except (errors.FloodWaitError, errors.FloodPremiumWaitError, RetryLater) as error:
            if owner and owner == self.active:
                self.retry_at = max(self.retry_at, time.monotonic() + max(1, error.seconds))
            raise

    async def _dispatch(self, op, d):
        if op == "videoFrames":
            if self.voice and d.get("_profile") == self.active:
                return self.voice.read_frames(d.get("callId"))
            return []
        if op == "poll":
            if self.private:
                self.private.expire()
            return dict(
                version=self.changed,
                retryAfter=self.retry_after(),
                typing=self.organizer.activity_text(d.get("chat")) if self.organizer else "",
                call=self.voice.view if self.voice else None,
                until=self.guard.until if self.active else 0,
                status=self.status,
            )
        if op == "link":
            if d["url"] in self.links:
                self.host.link(d["url"])
            return
        if op in ("asset", "chunk") and self.library and self.active:
            if d.get("_profile") != self.active:
                raise Notice("Сменился профиль.")
            if op == "asset" and self.retry_after():
                raise Notice("Загрузка временно приостановлена.")
            library = self.library
            response = await library.action(op, d)
            if library is self.library:
                return response
            raise Notice("Сменился профиль.")
        async with self.lock:
            if d.get("_profile") and d["_profile"] != self.active:
                raise Notice("Аккаунт изменился. Повторите действие.")
            if op == "boot":
                if not self.loaded:
                    self.accounts = json.loads(str(self.host.read()) or "{}")
                    self.loaded = True
                return (
                    self.snapshot()
                    if self.active
                    else dict(profiles=self.profiles(), provision=self.provision())
                )
            if not self.loaded:
                raise Notice("Хранилище недоступно.")
            if op == "setup" and self.provision() == "windows":
                return self.credentials()["setup"]
            if op == "begin":
                return await self.begin(d)
            if op == "finish":
                return await self.finish(d)
            if op == "cancel":
                return await self.cancel()
            if op == "resume":
                return await self.resume(d["key"])
            if op == "forget" and d["key"] != self.active:
                self.accounts.pop(d["key"], None)
                self.save()
                return dict(profiles=self.profiles())
            if not self.active:
                raise Notice("Сначала войдите в аккаунт.")
            if op in ("logout", "switch"):
                if op == "logout" and self.active != "demo":
                    if self.tg and not await self.tg.log_out():
                        raise Notice("Telegram не подтвердил выход. Повторите попытку.")
                    self.accounts.pop(self.active, None)
                    self.save()
                await self.close()
                return dict(profiles=self.profiles())
            if (
                op in ("dialogs", "messages", "discover", "typing", "read", "contactInfo", "search")
                and self.retry_after()
            ):
                raise Notice(f"Повторите через {self.retry_after()} с.")
            if op == "discover":
                return await self.peers.discover(d["query"])
            if op == "selectPeer":
                return self.peers.select(int(d["chat"]))
            if op == "contactInfo":
                return await self.peers.info(int(d["chat"]))
            if op == "contactQr":
                return self.peers.qr(int(d["chat"]), d["handle"])
            if op == "pressButton":
                return await self.peers.press(d)
            if op == "settings":
                result = self.settings(d)
                if d.get("key") == "ghost" and self.tg:
                    if self.presence:
                        self.presence.cancel()
                    self.presence = (
                        asyncio.create_task(self.offline(self.tg)) if self.prefs["ghost"] else None
                    )
                return result
            if op in (
                "dial",
                "answer",
                "hangup",
                "muteCall",
                "joinRoom",
                "toggleCamera",
                "raiseHand",
            ):
                if not self.voice:
                    raise Notice("Для звонка нужен личный аккаунт Telegram.")
                return await self.voice.action(
                    op, d.get("chat"), d.get("callId"), d.get("video"), d.get("create")
                )
            if op.startswith("secret") or (
                d.get("chat") is not None and abs(int(d["chat"]) - BASE) <= 2**31
            ):
                if not self.private:
                    raise Notice("Для секретного чата нужен личный аккаунт Telegram.")
                return await self.private.dispatch(op, d)
            if op in ("typing", "read") and self.prefs["ghost"]:
                return
            if op in ("recordStart", "recordStop", "recordSend", "recordCancel"):
                return await self.recording.action(op, d)
            if op in Social.operations:
                if not self.social:
                    raise Notice("Для этого нужен личный аккаунт Telegram.")
                return await self.social.action(op, d)
            if op == "admin" and self.tg:
                return await manage(self, d)
            if op in Organizer.operations:
                return await self.organizer.change(op, d)
            if op in Library.operations:
                return await self.library.action(op, d)
            if op == "plugin":
                return self.plugin(d)
            if op == "search":
                return await self.search(d)
            if op == "saved" and self.tg:
                own = await self.tg.get_me()
                return self.chats.setdefault(
                    own.id,
                    dict(
                        id=own.id,
                        title="Избранное",
                        kind="private",
                        saved=True,
                        unread=0,
                        date=0,
                        preview="",
                    ),
                )
            if op == "dialogs":
                return await self.dialogs(d)
            if op == "messages":
                return await self.messages(d)
            if op == "send":
                return await self.send(d)
            if op == "sessions" and self.tg:
                return await self.sessions()
            if op == "terminate" and self.tg and d["hash"] in self.devices:
                if not await self.tg(functions.account.ResetAuthorizationRequest(int(d["hash"]))):
                    raise Notice("Telegram не подтвердил завершение сеанса.")
                self.devices.discard(d["hash"])
                return
            if op == "simulate" and self.active == "demo":
                for i in range(self.prefs["threshold"]):
                    self.guard.suppress(SERVICE, SERVICE, i, "Code 00000", self.prefs)
                return self.snapshot()
            cid = int(d["chat"])
            mid = int(d.get("id", 0))
            if op in ("forward", "translate") and self.tg:
                return await self.message_tool(op, d, cid, mid)
            if op == "typing" and self.tg:
                await self.tg(
                    functions.messages.SetTypingRequest(cid, types.SendMessageTypingAction())
                )
            elif op == "read":
                if self.tg:
                    await self.tg.send_read_acknowledge(cid, max_id=mid)
                if cid in self.chats:
                    self.chats[cid].update(unread=0, unreadMark=False)
            elif op == "journal":
                return self.journal.entries(cid)
            elif op == "photo" and self.tg:
                m = await self.tg.get_messages(cid, ids=mid)
                if m and tg_msg(m)["photo"]:
                    blob = await self.tg.download_media(
                        m, file=bytes, thumb=-2 if len(m.photo.sizes) > 1 else -1
                    )
                    if blob and len(blob) < 6 * 1024**2:
                        return base64.b64encode(blob).decode()
                raise Notice("Фото недоступно.")
            elif op == "delete":
                if self.tg:
                    m = await self.tg.get_messages(cid, ids=mid)
                    if not m or not m.out or m.chat_id != cid:
                        raise Notice("Можно удалить только своё сообщение из этого чата.")
                    await self.tg.delete_messages(cid, [mid])
                else:
                    if self.bot:
                        await self.bot.call("deleteMessage", chat_id=cid, message_id=mid)
                    self.rows[cid] = [r for r in self.rows[cid] if r["id"] != mid]
                    self.chats[cid]["preview"] = (
                        self.rows[cid][-1]["text"] if self.rows[cid] else ""
                    )
                self.journal.deleted(cid, [mid])
                self.save()
                self.changed += 1
            elif op == "react":
                emoji = d["emoji"]
                if self.tg:
                    await self.tg(
                        functions.messages.SendReactionRequest(
                            cid, mid, reaction=[types.ReactionEmoji(emoji)] if emoji else []
                        )
                    )
                elif self.bot:
                    await self.bot.call(
                        "setMessageReaction",
                        chat_id=cid,
                        message_id=mid,
                        reaction=[dict(type="emoji", emoji=emoji)] if emoji else [],
                    )
                else:
                    next(x for x in self.rows[cid] if x["id"] == mid)["reactions"] = (
                        [emoji] if emoji else []
                    )
                self.changed += 1
            else:
                raise Notice("Действие недоступно.")
