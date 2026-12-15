"""Telegram audio, camera and group calls. No capture before an explicit call/answer."""

import asyncio
import base64
import json
import time
from contextlib import suppress
from hashlib import sha256

from telethon import functions, types
from transport import Notice
from meetings import join_room, participants, leave_room

phone = functions.phone


def checked_config(config):
    # Pin the known 2048-bit safe group accepted by Telethon. Reject changes.
    if config.g not in (3, 4, 5, 7) or sha256(config.p).hexdigest() != (
        "02f85e7687fc6f33ba678226a963b3c8a191b47c890cf30debe17c1d623b5af1"
    ):
        raise Notice("Telegram предложил неподдерживаемые параметры обмена ключами.")
    return config


def server(c):
    if isinstance(c, types.PhoneConnectionWebrtc):
        return [
            c.id,
            c.ip,
            c.ipv6,
            c.port,
            c.username,
            c.password,
            bool(c.turn),
            bool(c.stun),
            False,
            None,
        ]
    return [c.id, c.ip, c.ipv6, c.port, None, None, True, False, bool(c.tcp), c.peer_tag]


class WindowsAudio:
    def __init__(self, host, owner):
        import ntgcalls as n

        self.n = n
        self.engine = n.NTgCalls()
        self.engine.on_signaling_data(owner.signal)

        def frames(uid, mode, device, rows):
            if mode == n.StreamMode.PLAYBACK and device == n.StreamDevice.CAMERA and rows:
                for row in rows:
                    info = row.frame_data
                    owner.frame(
                        uid, row.ssrc, info.width, info.height, info.rotation.name, row.data
                    )

        self.engine.on_frames(frames)
        self.engine.on_connection_change(lambda user, info: owner.state(user, info.state.name))
        p = self.engine.get_protocol()
        self.protocol = types.PhoneCallProtocol(
            p.min_layer,
            p.max_layer,
            p.library_versions,
            udp_p2p=p.udp_p2p,
            udp_reflector=p.udp_reflector,
        )

    async def streams(self, uid, video, camera, capture_only=False):
        n = self.n
        devices = n.NTgCalls.get_media_devices()
        if not devices.microphone or not devices.speaker:
            raise Notice("Для звонка нужны микрофон и устройство воспроизведения.")
        if camera and not devices.camera:
            raise Notice("Камера не найдена.")
        for mode, dev, role in [
            (n.StreamMode.CAPTURE, devices.microphone[0], "microphone"),
            (n.StreamMode.PLAYBACK, devices.speaker[0], "speaker"),
        ]:
            if capture_only and role == "speaker":
                continue
            audio = n.AudioDescription(n.MediaSource.DEVICE, 48000, 1, dev.metadata, False)
            args = {"microphone": None, "speaker": None, "camera": None, "screen": None}
            args[role] = audio
            if role == "microphone" and camera:
                args["camera"] = n.VideoDescription(
                    n.MediaSource.DEVICE, 640, 480, 24, devices.camera[0].metadata, False
                )
            if role == "speaker" and video:
                args["camera"] = n.VideoDescription(n.MediaSource.EXTERNAL, 320, 240, 12, "", False)
            await self.engine.set_stream_sources(uid, mode, n.MediaDescription(**args))

    async def prepare(self, uid, dh, ga_hash, video=False):
        n = self.n
        await self.engine.create_p2p_call(uid)
        await self.streams(uid, video, video)
        return await self.engine.init_exchange(uid, n.DhConfig(dh.g, dh.p, dh.random), ga_hash)

    async def exchange(self, uid, key, fingerprint):
        result = await self.engine.exchange_keys(uid, key, fingerprint)
        return result.g_a_or_b, result.key_fingerprint

    async def connect(self, uid, call):
        await self.engine.connect_p2p(
            uid,
            [self.n.RTCServer(*server(c)) for c in call.connections],
            call.protocol.library_versions,
            bool(call.p2p_allowed),
            getattr(call.custom_parameters, "data", None),
        )

    async def camera(self, uid, enabled):
        await self.streams(uid, True, enabled, True)

    async def create_group(self, uid, video):
        data = await self.engine.create_call(uid)
        await self.streams(uid, video, video)
        return data

    async def group_connect(self, uid, params):
        await self.engine.connect(uid, params, False)

    async def mappings(self, uid, data):
        await self.engine.update_audio_ssrc_mappings(uid, [self.n.SsrcMapping(*p) for p in data])

    async def subscribe(self, uid, key, endpoint, groups):
        await self.engine.add_incoming_video(
            uid, key, endpoint, [self.n.SsrcGroup(*g) for g in groups]
        )

    async def remove_video(self, uid, endpoint):
        await self.engine.remove_incoming_video(uid, endpoint)

    async def control(self, uid, method, *args):
        return await getattr(self.engine, method)(uid, *args)


class AndroidAudio:
    def __init__(self, host, owner):
        self.engine = host.audio(owner)
        self.protocol = types.PhoneCallProtocol(**json.loads(str(self.engine.protocol())))

    async def create_group(self, uid, video):
        return str(await asyncio.to_thread(self.engine.createGroup, uid, video))

    async def group_connect(self, uid, params):
        await asyncio.to_thread(self.engine.groupConnect, uid, params)

    async def camera(self, uid, enabled):
        await asyncio.to_thread(self.engine.camera, uid, enabled)

    async def mappings(self, uid, data):
        await asyncio.to_thread(self.engine.mappings, uid, json.dumps(data))

    async def subscribe(self, uid, key, endpoint, groups):
        await asyncio.to_thread(self.engine.subscribe, uid, key, endpoint, json.dumps(groups))

    async def remove_video(self, uid, endpoint):
        await asyncio.to_thread(self.engine.removeVideo, uid, endpoint)

    async def prepare(self, uid, dh, ga_hash, video=False):
        return bytes(
            await asyncio.to_thread(self.engine.prepare, uid, dh.g, dh.p, dh.random, ga_hash, video)
        )

    async def exchange(self, uid, key, fingerprint):
        result = await asyncio.to_thread(self.engine.exchange, uid, key, fingerprint)
        return bytes(result.g_a_or_b), int(result.key_fingerprint)

    async def connect(self, uid, call):
        relays = [server(c) for c in call.connections]
        for r in relays:
            if r[-1] is not None:
                r[-1] = base64.b64encode(r[-1]).decode()
        await asyncio.to_thread(
            self.engine.connect,
            uid,
            json.dumps(relays),
            json.dumps(call.protocol.library_versions),
            bool(call.p2p_allowed),
            getattr(call.custom_parameters, "data", None),
        )

    async def control(self, uid, method, *args):
        return await asyncio.to_thread(getattr(self.engine, method), uid, *args)


class Voice:
    def __init__(self, client):
        self.client = client
        self.tg = client.tg
        self.host = client.host
        self.lock = asyncio.Lock()
        self.loop = asyncio.get_running_loop()
        self.media = None
        self.reset()

    def reset(self):
        self.view = None
        self.ref = None
        self.incoming_hash = None
        self.uid = None
        self.deadline = 0
        self.connected = False
        self.buffer = []
        self.joined = False
        self.members = {}
        self.endpoints = set()
        self.source = 0
        self.frames = {}
        self.last_frame = {}

    def frame(self, uid, source, width, height, rotation, data):
        if not self.view or uid != self.uid or not self.view.get("video"):
            return
        now = time.monotonic()
        key = str(source)
        if width != 320 or height != 240 or now - self.last_frame.get(key, 0) < 0.083:
            return
        if key not in self.last_frame and len(self.last_frame) >= 8:
            self.last_frame.pop(next(iter(self.last_frame)), None)
        self.last_frame[key] = now
        blob = bytes(data)
        if len(blob) != width * height * 3 // 2:
            return
        rot = str(rotation).split("_")[-1]
        if self.loop.is_closed():
            return
        self.loop.call_soon_threadsafe(self.accept_frame, self.view, key, rot, blob)

    def accept_frame(self, view, key, rotation, data):
        if not view or self.view is not view:
            return
        if len(self.frames) >= 4 and key not in self.frames:
            self.frames.pop(next(iter(self.frames)))
        self.frames[key] = dict(id=key, rotation=rotation, bytes=base64.b64encode(data).decode())

    def read_frames(self, call_id):
        if not self.view or self.view.get("id") != call_id:
            return []
        frames, self.frames = self.frames, {}
        return list(frames.values())

    def begin(self, uid, stage, name):
        self.uid = uid
        self.view = {"user": uid, "stage": stage, "name": name, "muted": False, "started": 0}
        self.deadline = time.monotonic() + 50
        self.loop.call_later(51, self.post, "timeout", uid, None)

    def signal(self, uid, data):
        self.post("send", uid, bytes(data))

    def state(self, uid, name):
        self.post("state", uid, str(name))

    def post(self, kind, uid, data):
        if not self.loop.is_closed():
            self.loop.call_soon_threadsafe(
                lambda: asyncio.create_task(self.callback(kind, uid, data))
            )

    async def callback(self, kind, uid, data):
        async with self.lock:
            if self.uid != uid or not self.view:
                return
            try:
                if kind == "send" and self.ref:
                    await self.tg(phone.SendSignalingDataRequest(self.ref, data))
                elif kind == "state" and data == "CONNECTED":
                    self.view.update(
                        stage="active", started=self.view["started"] or int(time.time())
                    )
                elif (kind == "state" and data in ("FAILED", "CLOSED", "TIMEOUT")) or (
                    kind == "timeout"
                    and not self.view["started"]
                    and time.monotonic() >= self.deadline
                ):
                    await self.stop(True)
                    self.client.status = "Звонок завершён. Соединения нет."
            except Exception:
                await self.stop(True)
                self.client.status = "Ошибка передачи данных звонка."

    async def prepare(self):
        config = checked_config(await self.tg(functions.messages.GetDhConfigRequest(0, 256)))
        self.backend()
        return await self.media.prepare(
            self.uid, config, self.incoming_hash, self.view.get("video", False)
        )

    def backend(self):
        if not self.media:
            backend = WindowsAudio if self.host.platform() == "Windows" else AndroidAudio
            self.media = backend(self.host, self)

    async def action(self, op, uid=None, call_id=None, video=False, create=False):
        async with self.lock:
            if call_id is not None and (not self.ref or str(self.ref.id) != call_id):
                raise Notice("Звонок уже завершён.")
            if op == "joinRoom":
                return await join_room(self, uid, bool(video), bool(create))
            if op == "raiseHand" and self.view and self.view.get("group"):
                await self.tg(
                    phone.EditGroupCallParticipantRequest(
                        self.ref, types.InputPeerSelf(), raise_hand=True
                    )
                )
                return self.view
            if op == "toggleCamera" and self.view and self.view.get("video") and self.connected:
                enabled = not self.view["camera"]
                await self.media.camera(self.uid, enabled)
                self.view["camera"] = enabled
                if self.view.get("group"):
                    await self.tg(
                        phone.EditGroupCallParticipantRequest(
                            self.ref, types.InputPeerSelf(), video_stopped=not enabled
                        )
                    )
                return self.view
            if op == "hangup":
                await self.stop(True)
                return
            if op == "muteCall" and self.view and self.media and self.view["stage"] == "active":
                if self.view.get("group"):
                    if self.view["muted"] and self.view.get("locked"):
                        raise Notice("Поднимите руку и дождитесь разрешения говорить.")
                    await self.tg(
                        phone.EditGroupCallParticipantRequest(
                            self.ref, types.InputPeerSelf(), muted=not self.view["muted"]
                        )
                    )
                await self.media.control(self.uid, "unmute" if self.view["muted"] else "mute")
                self.view["muted"] = not self.view["muted"]
                return self.view
            if op == "dial":
                if self.view:
                    raise Notice("Уже идёт звонок.")
                user = await self.tg.get_entity(uid)
                if not isinstance(user, types.User) or user.bot or user.is_self or user.deleted:
                    raise Notice("Звонки доступны только в личных чатах с людьми.")
                self.begin(uid, "outgoing", self.client.chats[uid]["title"])
                self.view.update(camera=bool(video), video=bool(video))
            elif op == "answer" and self.view and self.view["stage"] == "incoming":
                self.view["stage"] = "connecting"
            else:
                raise Notice("Звонок уже завершён.")
            try:
                key = await self.prepare()
                if op == "dial":
                    result = await self.tg(
                        phone.RequestCallRequest(uid, key, self.media.protocol, video=bool(video))
                    )
                    self.ref = types.InputPhoneCall(
                        result.phone_call.id, result.phone_call.access_hash
                    )
                    self.view["id"] = str(self.ref.id)
                else:
                    result = await self.tg(
                        phone.AcceptCallRequest(self.ref, key, self.media.protocol)
                    )
                await self.advance(result.phone_call)
                return self.view
            except BaseException as ex:
                await self.stop(True)
                if isinstance(ex, (Notice, asyncio.CancelledError)):
                    raise
                raise Notice(
                    "Звонок не начался. Проверьте микрофон, сеть и разрешения Telegram."
                ) from None

    async def update(self, event):
        async with self.lock:
            if self.tg is not self.client.tg:
                return
            try:
                if isinstance(event, (types.UpdateGroupCall, types.UpdateGroupCallParticipants)):
                    if (
                        self.view
                        and self.view.get("group")
                        and self.ref
                        and self.ref.id == event.call.id
                    ):
                        if isinstance(event, types.UpdateGroupCallParticipants):
                            await participants(self, event.participants)
                        elif isinstance(event.call, types.GroupCallDiscarded):
                            await self.stop(False)
                    return
                if self.view and self.view.get("group"):
                    return
                if isinstance(event, types.UpdatePhoneCallSignalingData):
                    if self.ref and event.phone_call_id == self.ref.id:
                        if self.connected:
                            await self.media.control(self.uid, "send_signaling_data", event.data)
                        elif len(self.buffer) < 100:
                            self.buffer.append(event.data)
                    return
                call = event.phone_call
                if isinstance(call, types.PhoneCallRequested):
                    if self.view or time.time() - call.date.timestamp() > 60:
                        return
                    user = self.client.chats.get(call.admin_id, {})
                    self.begin(call.admin_id, "incoming", user.get("title", "Входящий звонок"))
                    self.ref = types.InputPhoneCall(call.id, call.access_hash)
                    self.view["id"] = str(self.ref.id)
                    self.view.update(video=bool(call.video), camera=bool(call.video))
                    self.incoming_hash = call.g_a_hash
                    await self.tg(phone.ReceivedCallRequest(self.ref))
                    if self.client.prefs["notifications"]:
                        self.host.notify(
                            "Hexagram",
                            "Входящий видеозвонок" if call.video else "Входящий аудиозвонок",
                        )
                elif self.ref and call.id == self.ref.id:
                    await self.advance(call)
            except Exception:
                await self.stop(True)
                self.client.status = "Не удалось установить аудиосоединение."

    async def advance(self, call):
        if isinstance(call, types.PhoneCallDiscarded):
            await self.stop(False)
            return
        if self.connected or self.view["stage"] == "incoming":
            return
        if isinstance(call, types.PhoneCallAccepted) and self.incoming_hash is None:
            self.view["stage"] = "connecting"
            ga, fp = await self.media.exchange(self.uid, call.g_b, 0)
            call = (
                await self.tg(phone.ConfirmCallRequest(self.ref, ga, fp, self.media.protocol))
            ).phone_call
        elif isinstance(call, types.PhoneCall) and self.incoming_hash is not None:
            if sha256(call.g_a_or_b).digest() != self.incoming_hash:
                raise Notice("Не совпал ключ вызова.")
            _, fp = await self.media.exchange(self.uid, call.g_a_or_b, call.key_fingerprint)
            if fp != call.key_fingerprint:
                raise Notice("Не совпал ключ вызова.")
        else:
            return
        if not isinstance(call, types.PhoneCall) or call.key_fingerprint != fp:
            raise Notice("Вызов не подтверждён.")
        await self.media.connect(self.uid, call)
        self.connected = True
        for data in self.buffer:
            await self.media.control(self.uid, "send_signaling_data", data)
        self.buffer.clear()

    async def stop(self, notify):
        if not self.view:
            return
        ref, uid, view = self.ref, self.uid, self.view
        source, joined = self.source, self.joined
        self.reset()
        if self.media and view["stage"] != "incoming":
            with suppress(Exception):
                await self.media.control(uid, "stop")
        if view.get("group"):
            if notify and joined:
                await leave_room(self, ref, source)
            return
        if notify and ref:
            reason = (
                types.PhoneCallDiscardReasonBusy()
                if view["stage"] == "incoming"
                else types.PhoneCallDiscardReasonHangup()
            )
            duration = max(0, int(time.time()) - view["started"]) if view["started"] else 0
            with suppress(Exception):
                await asyncio.wait_for(
                    self.tg(
                        phone.DiscardCallRequest(
                            ref, duration, reason, 0, video=bool(view.get("video"))
                        )
                    ),
                    3,
                )
