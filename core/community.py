"""Group and channel management. Server permissions remain authoritative."""

import re
from datetime import UTC, datetime, timedelta
from telethon import functions as f, types as t, utils
from records import title
from transport import Notice

MOD = dict(
    change_info="Сведения сообщества",
    post_messages="Публикация",
    edit_messages="Изменение публикаций",
    delete_messages="Удаление сообщений",
    ban_users="Блокировка участников",
    invite_users="Приглашения",
    pin_messages="Закрепления",
    add_admins="Назначение администраторов",
    anonymous="Анонимность",
    manage_call="Управление звонками",
    manage_topics="Темы",
    post_stories="Публикация историй",
    edit_stories="Изменение историй",
    delete_stories="Удаление историй",
    manage_direct_messages="Личные сообщения канала",
    manage_ranks="Метки участников",
)
DENY = dict(
    send_plain="Текст",
    send_photos="Фото",
    send_videos="Видео",
    send_roundvideos="Видеокружки",
    send_audios="Музыка",
    send_voices="Голосовые",
    send_docs="Файлы",
    send_stickers="Стикеры",
    send_gifs="GIF",
    send_games="Игры",
    send_inline="Встроенные боты",
    embed_links="Превью ссылок",
    send_polls="Опросы",
    invite_users="Приглашения",
    pin_messages="Закрепления",
    change_info="Сведения сообщества",
    manage_topics="Темы",
    send_reactions="Реакции",
)


def flags(obj, keys):
    return [key for key in keys if getattr(obj, key, False)]


def rights(cls, allowed, data, current=None, **extra):
    import inspect

    chosen = set(data)
    if chosen - allowed.keys():
        raise Notice("Неизвестное разрешение.")
    keep = {
        k: True
        for k in inspect.signature(cls).parameters
        if k not in allowed and k not in extra and getattr(current, k, False) is True
    }
    return cls(**keep, **dict.fromkeys(chosen, True), **extra)


async def full_chat(tg, cid):
    peer = await tg.get_input_entity(cid)
    basic = isinstance(peer, t.InputPeerChat)
    if not basic and not isinstance(peer, t.InputPeerChannel):
        raise Notice("Выберите группу или канал.")
    result = await tg(
        f.messages.GetFullChatRequest(peer.chat_id)
        if basic
        else f.channels.GetFullChannelRequest(peer)
    )
    entity = next((v for v in result.chats if utils.get_peer_id(v) == cid), None)
    if not entity:
        raise Notice("Сообщество не найдено.")
    return peer, entity, result.full_chat, basic


def member_info(u):
    p = getattr(u, "participant", None)
    role = (
        "Владелец"
        if isinstance(p, (t.ChannelParticipantCreator, t.ChatParticipantCreator))
        else "Администратор"
        if isinstance(p, (t.ChannelParticipantAdmin, t.ChatParticipantAdmin))
        else "Участник"
    )
    return dict(id=u.id, name=title(u), role=role, username=getattr(u, "username", "") or "")


async def manage(client, d):
    tg = client.tg
    cid = int(d["chat"])
    task = d["task"]
    peer, entity, full, basic = await full_chat(tg, cid)
    owner = bool(getattr(entity, "creator", False))
    admin = getattr(entity, "admin_rights", None)
    broadcast = bool(getattr(entity, "broadcast", False))

    def can(key):
        return owner or bool(getattr(admin, key, False))

    def require(key):
        if not can(key):
            raise Notice("Недостаточно прав в этом сообществе.")

    defaults = getattr(entity, "default_banned_rights", None)
    mods = {
        k: v
        for k, v in MOD.items()
        if (broadcast or k not in ("post_messages", "edit_messages", "manage_direct_messages"))
        and (not broadcast or k not in ("pin_messages", "manage_topics", "anonymous"))
    }
    if task == "summary":
        return dict(
            name=title(entity),
            about=full.about or "",
            username=getattr(entity, "username", None) or "",
            basic=basic,
            broadcast=broadcast,
            owner=owner,
            can=[k for k in MOD if can(k)],
            admin=owner or bool(admin),
            mods=mods,
            deny=DENY,
            defaults=flags(defaults, DENY),
            slow=getattr(full, "slowmode_seconds", 0) or 0,
            join=bool(getattr(entity, "join_request", False)),
            count=getattr(full, "participants_count", None),
        )
    if task == "members":
        scope = d.get("scope", "all")
        filt = {
            "admins": t.ChannelParticipantsAdmins(),
            "bots": t.ChannelParticipantsBots(),
            "banned": t.ChannelParticipantsKicked(""),
            "limited": t.ChannelParticipantsBanned(""),
        }.get(scope)
        if basic and filt:
            raise Notice("В обычной группе доступен общий список.")
        search = d.get("q", "").strip()[:100]
        offset = max(int(d.get("offset", 0)), 0)
        if not basic:
            result = await tg(
                f.channels.GetParticipantsRequest(
                    peer, filt or t.ChannelParticipantsSearch(search), offset, 50, 0
                )
            )
            by_id = {u.id: u for u in result.users}
            rows = []
            for p in result.participants:
                uid = getattr(p, "user_id", None) or getattr(
                    getattr(p, "peer", None), "user_id", None
                )
                if uid in by_id:
                    u = by_id[uid]
                    u.participant = p
                    rows.append(member_info(u))
            return dict(rows=rows, more=len(result.participants) == 50)
        return dict(
            rows=[
                member_info(u) async for u in tg.iter_participants(peer, limit=200, search=search)
            ],
            more=False,
        )
    if task == "log":
        if basic or not (owner or admin):
            raise Notice("Журнал доступен администраторам каналов и супергрупп.")
        data = await tg(
            f.channels.GetAdminLogRequest(peer, d.get("q", "")[:100], int(d.get("max", 0)), 0, 40)
        )
        names = {u.id: title(u) for u in data.users}
        return [
            dict(
                id=str(row.id),
                actor=names.get(row.user_id, str(row.user_id)),
                date=int(row.date.timestamp()),
                action=type(row.action).__name__.removeprefix("ChannelAdminLogEventAction"),
            )
            for row in data.events
        ]
    if task in ("invites", "issue", "revoke", "requests", "approve", "invite"):
        require("invite_users")
        if task == "invites":
            links = await tg(f.messages.GetExportedChatInvitesRequest(peer, t.InputUserSelf(), 50))
            return [
                dict(link=x.link, title=x.title or "Приглашение", uses=x.usage or 0)
                for x in links.invites
                if getattr(x, "link", None)
            ]
        if task == "issue":
            expiry = int(d.get("days", 0))
            if expiry not in [0, 1, 7, 30]:
                raise Notice("Неверный срок.")
            return (
                await tg(
                    f.messages.ExportChatInviteRequest(
                        peer,
                        title=d.get("title", "")[:32],
                        request_needed=bool(d.get("request")),
                        expire_date=datetime.now(UTC) + timedelta(days=expiry) if expiry else None,
                    )
                )
            ).link
        if task == "revoke":
            await tg(f.messages.EditExportedChatInviteRequest(peer, d["link"], revoked=True))
        if task == "requests":
            rows = await tg(
                f.messages.GetChatInviteImportersRequest(
                    peer, 0, t.InputUserEmpty(), 50, requested=True
                )
            )
            names = {u.id: title(u) for u in rows.users}
            return [
                dict(id=i.user_id, name=names.get(i.user_id, str(i.user_id)), about=i.about or "")
                for i in rows.importers
            ]
        if task == "approve":
            await tg(
                f.messages.HideChatJoinRequestRequest(
                    peer, int(d["user"]), approved=bool(d["value"])
                )
            )
        if task == "invite":
            username = d["username"].strip().lstrip("@")
            if not re.fullmatch("[A-Za-z0-9_]{3,32}", username):
                raise Notice("Укажите имя пользователя.")
            person = await tg.get_input_entity("@" + username)
            response = await tg(
                f.messages.AddChatUserRequest(peer.chat_id, person, 0)
                if basic
                else f.channels.InviteToChannelRequest(peer, [person])
            )
            if getattr(response, "missing_invitees", None):
                raise Notice("Не удалось пригласить пользователя. Проверьте настройки приватности.")
    elif task == "info":
        require("change_info")
        label = d["title"].strip()
        about = d["about"].strip()
        if not 1 <= len(label) <= 128 or len(about) > 255:
            raise Notice("Проверьте длину названия и описания.")
        if label != entity.title:
            await tg(
                f.messages.EditChatTitleRequest(peer.chat_id, label)
                if basic
                else f.channels.EditTitleRequest(peer, label)
            )
        if about != (full.about or ""):
            await tg(f.messages.EditChatAboutRequest(peer, about))
    elif task == "username" and not basic:
        if not owner:
            raise Notice("Доступно владельцу.")
        await tg(f.channels.UpdateUsernameRequest(peer, d["username"].strip().lstrip("@")))
    elif task == "join" and not basic:
        require("invite_users")
        await tg(f.channels.ToggleJoinRequestRequest(peer, bool(d["value"])))
    elif task == "slow" and not basic:
        require("ban_users")
        value = int(d["value"])
        if value not in [0, 10, 30, 60, 300, 900, 3600]:
            raise Notice("Неизвестный интервал.")
        await tg(f.channels.ToggleSlowModeRequest(peer, value))
    elif task == "defaults":
        require("ban_users")
        await tg(
            f.messages.EditChatDefaultBannedRightsRequest(
                peer, rights(t.ChatBannedRights, DENY, d["values"], defaults, until_date=0)
            )
        )
    elif task in ["person", "restrict", "role", "ban", "unban", "remove"]:
        uid = int(d["user"])
        if uid == (await tg.get_me()).id:
            raise Notice("Собственные права здесь не меняются.")
        participant = None
        if not basic:
            participant = (await tg(f.channels.GetParticipantRequest(peer, uid))).participant
            if isinstance(participant, t.ChannelParticipantCreator):
                raise Notice("Права владельца менять нельзя.")
        current = getattr(participant, "admin_rights", None)
        banned = getattr(participant, "banned_rights", None)
        if task == "person":
            return dict(
                admin=flags(current, mods),
                restricted=flags(banned, DENY),
                rank=getattr(participant, "rank", None) or "",
                blocked=bool(getattr(banned, "view_messages", False)),
            )
        if task == "role":
            require("add_admins")
            if basic:
                await tg(f.messages.EditChatAdminRequest(peer.chat_id, uid, bool(d["values"])))
            else:
                values = d["values"]
                if any(not can(key) and key not in flags(current, mods) for key in values):
                    raise Notice("Можно передать только доступные вам права.")
                result = rights(t.ChatAdminRights, mods, values, current if values else None)
                await tg(
                    f.channels.EditAdminRequest(
                        peer, uid, result, d.get("rank", "")[:16] if values else ""
                    )
                )
        else:
            require("ban_users")
            if task == "remove":
                await tg.kick_participant(peer, uid)
            elif not basic:
                hours = int(d.get("hours", 0))
                if hours not in [0, 1, 24, 168]:
                    raise Notice("Неверный срок.")
                until = datetime.now(UTC) + timedelta(hours=hours) if hours else 0
                rules = (
                    rights(t.ChatBannedRights, DENY, d["values"], until_date=until)
                    if task == "restrict"
                    else t.ChatBannedRights(until_date=until, view_messages=task == "ban")
                )
                await tg(f.channels.EditBannedRequest(peer, uid, rules))
            else:
                raise Notice("Операция доступна в супергруппе.")
    elif task == "deleteMessage":
        require("delete_messages")
        message = await tg.get_messages(peer, ids=int(d["id"]))
        if not message or message.chat_id != cid:
            raise Notice("Сообщение не найдено в этом чате.")
        await tg.delete_messages(peer, [message.id])
    else:
        raise Notice("Действие здесь недоступно.")
    client.changed += 1
