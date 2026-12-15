"""Classic Telegram voice chats in groups and channels."""

import json
import asyncio
import contextlib
from telethon import functions as f, types as t, utils
from community import full_chat
from transport import Notice


def signed(source):
    return ((int(source) + 2**31) % 2**32) - 2**31


async def get_room(tg, cid, create):
    peer, entity, details, basic = await full_chat(tg, cid)
    ref = getattr(details, "call", None)
    if create:
        if ref:
            raise Notice("Уже идёт групповой звонок. Выберите подключение.")
        data = await tg(f.phone.CreateGroupCallRequest(peer))
        created = next(
            (
                x.call
                for x in data.updates
                if isinstance(x, t.UpdateGroupCall) and isinstance(x.call, t.GroupCall)
            ),
            None,
        )
        if not created:
            raise Notice("Проверьте, появился ли звонок в группе.")
        ref = t.InputGroupCall(created.id, created.access_hash)
    if not ref:
        raise Notice("В группе сейчас нет активного звонка.")
    room = await tg(f.phone.GetGroupCallRequest(ref, 100))
    if not isinstance(room.call, t.GroupCall) or room.call.schedule_date or room.call.rtmp_stream:
        raise Notice("Поддерживаются активные голосовые и видеочаты без RTMP.")
    return ref, room


async def join_room(owner, uid, video, create):
    if owner.view:
        raise Notice("Уже идёт звонок.")
    ref, room = await get_room(owner.tg, uid, create)
    owner.begin(uid, "connecting", room.call.title or owner.client.chats[uid]["title"])
    owner.ref = ref
    owner.view.update(
        group=True,
        id=str(ref.id),
        video=video,
        camera=video,
        muted=True,
        count=room.call.participants_count,
    )
    try:
        owner.backend()
        data = await owner.media.create_group(uid, video)
        owner.source = signed(json.loads(data)["ssrc"])
        result = await owner.tg(
            f.phone.JoinGroupCallRequest(
                ref, t.InputPeerSelf(), t.DataJSON(data), muted=True, video_stopped=not video
            )
        )
        owner.joined = True
        params = next(
            (
                x.params.data
                for x in result.updates
                if isinstance(x, t.UpdateGroupCallConnection) and not x.presentation
            ),
            None,
        )
        if not params:
            raise Notice("Telegram не прислал параметры голосового чата.")
        await owner.media.control(uid, "mute")
        await owner.media.group_connect(uid, params)
        owner.connected = True
        await participants(owner, room.participants)
        for u in result.updates:
            if isinstance(u, t.UpdateGroupCallParticipants) and u.call.id == ref.id:
                await participants(owner, u.participants)
        return owner.view
    except BaseException:
        await owner.stop(True)
        raise


async def participants(owner, rows):
    for p in rows:
        key = utils.get_peer_id(p.peer)
        if p.left:
            owner.members.pop(key, None)
            if p.is_self and signed(p.source) == owner.source:
                await owner.stop(False)
                return
        elif p.is_self:
            if signed(p.source) != owner.source:
                continue
            if p.muted and not owner.view["muted"]:
                await owner.media.control(owner.uid, "mute")
                owner.view["muted"] = True
            owner.view["locked"] = bool(p.muted and not p.can_self_unmute)
        else:
            owner.members[key] = p
    owner.view["count"] = max(1, len(owner.members) + 1)
    peers = [(uid, signed(p.source)) for uid, p in owner.members.items() if p.source]
    if peers:
        with contextlib.suppress(Exception):
            await owner.media.mappings(owner.uid, peers)
    if not owner.view["video"]:
        return
    active = {}
    for key, p in owner.members.items():
        if p.video and not p.video.paused:
            active[p.video.endpoint] = (
                key,
                [(g.semantics, [signed(s) for s in g.sources]) for g in p.video.source_groups],
            )
            if len(active) == 4:
                break
    for old in owner.endpoints - set(active):
        with contextlib.suppress(Exception):
            await owner.media.remove_video(owner.uid, old)
        owner.endpoints.discard(old)
    for endpoint, (key, groups) in active.items():
        if endpoint not in owner.endpoints:
            try:
                await owner.media.subscribe(owner.uid, key, endpoint, groups)
                owner.endpoints.add(endpoint)
            except Exception:
                owner.client.status = "Не удалось подключить один из видеопотоков."


async def leave_room(owner, ref, source):
    with contextlib.suppress(Exception):
        await asyncio.wait_for(owner.tg(f.phone.LeaveGroupCallRequest(ref, source)), 3)
