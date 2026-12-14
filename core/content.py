"""Presentation models. Telegram data remains plain text until escaped by the UI."""

from telethon import types as t

ACTIONS = {
    "ChatCreate": "Создана группа",
    "ChatEditTitle": "Новое название",
    "ChatEditPhoto": "Обновлено фото чата",
    "ChatDeletePhoto": "Удалено фото чата",
    "ChatAddUser": "Добавлены участники",
    "ChatDeleteUser": "Участник покинул чат",
    "ChatJoinedByLink": "Вступление по ссылке",
    "ChatJoinedByRequest": "Заявка на вступление одобрена",
    "ChannelCreate": "Создан канал",
    "ChatMigrateTo": "Группа преобразована в супергруппу",
    "ChannelMigrateFrom": "Чат перенесён из группы",
    "PinMessage": "Закреплено сообщение",
    "HistoryClear": "История очищена",
    "GameScore": "Игровой рекорд",
    "PaymentSent": "Платёж отправлен",
    "PaymentSentMe": "Платёж получен",
    "PhoneCall": "Звонок",
    "ScreenshotTaken": "Сделан снимок экрана",
    "CustomAction": "",
    "BotAllowed": "Боту разрешена отправка сообщений",
    "SecureValuesSentMe": "Получены данные Telegram Passport",
    "SecureValuesSent": "Отправлены данные Telegram Passport",
    "ContactSignUp": "Контакт присоединился к Telegram",
    "GeoProximityReached": "Пользователь рядом",
    "GroupCall": "Групповой звонок",
    "InviteToGroupCall": "Приглашение в групповой звонок",
    "SetMessagesTTL": "Изменён таймер автоудаления",
    "GroupCallScheduled": "Запланирована трансляция",
    "SetChatTheme": "Изменена тема чата",
    "WebViewDataSentMe": "Получены данные веб-приложения",
    "WebViewDataSent": "Отправлены данные веб-приложения",
    "GiftPremium": "Подарок Telegram Premium",
    "TopicCreate": "Создана тема",
    "TopicEdit": "Изменена тема",
    "SuggestProfilePhoto": "Предложено фото профиля",
    "RequestedPeer": "Передан контакт или чат",
    "SetChatWallPaper": "Изменён фон чата",
    "GiftCode": "Подарочный код",
    "GiveawayLaunch": "Начался розыгрыш",
    "GiveawayResults": "Результаты розыгрыша",
    "BoostApply": "Добавлены голоса",
    "PaymentRefunded": "Возврат платежа",
    "GiftStars": "Подарены звёзды",
    "PrizeStars": "Выиграны звёзды",
    "StarGift": "Получен подарок",
    "StarGiftUnique": "Коллекционный подарок",
    "PaidMessagesRefunded": "Возврат за сообщения",
    "PaidMessagesPrice": "Изменена стоимость сообщений",
    "ConferenceCall": "Конференция",
    "TodoCompletions": "Изменены отметки в списке",
    "TodoAppendTasks": "Добавлены задачи",
    "SuggestedPostApproval": "Решение о публикации",
    "SuggestedPostRefund": "Возврат за публикацию",
    "SuggestedPostSuccess": "Публикация размещена",
    "GiftTon": "Подарок TON",
    "SuggestBirthday": "Предложена дата рождения",
    "StarGiftPurchaseOffer": "Предложение о покупке подарка",
    "StarGiftPurchaseOfferDeclined": "Предложение отклонено",
    "ChatJoinedViaCommunity": "Вступление через сообщество",
    "ChangeCreator": "Владелец чата изменён",
    "ChangeCommunity": "Изменено сообщество",
    "RequestedPeerSentMe": "Получен контакт или чат",
    "NoForwardsToggle": "Изменена защита контента",
    "NoForwardsRequest": "Запрос пересылки",
    "NewCreatorPending": "Ожидается смена владельца",
    "ManagedBotCreated": "Создан управляемый бот",
    "PollAppendAnswer": "Добавлен вариант ответа",
    "PollDeleteAnswer": "Удалён вариант ответа",
    "NoPaidMessagesTokenUsed": "Использовано право на бесплатное сообщение",
    "GramTransfer": "Перевод",
    "WalletTonConnectRequest": "Запрос на подключение кошелька",
    "Empty": "Событие чата",
}
MEDIA = {
    "Photo": "Фото",
    "Video": "Видео",
    "Document": "Файл",
    "Voice": "Голосовое сообщение",
    "Audio": "Аудио",
    "Round": "Видеосообщение",
    "Sticker": "Стикер",
    "Gif": "GIF",
    "Game": "Игра",
    "WebPage": "Ссылка",
    "Story": "История",
    "Poll": "Опрос",
    "ToDo": "Список задач",
    "Invoice": "Счёт",
    "Contact": "Контакт",
    "Geo": "Геопозиция",
    "GeoLive": "Геопозиция в реальном времени",
    "Venue": "Место",
    "PaidMedia": "Платный материал",
    "Giveaway": "Розыгрыш",
    "GiveawayResults": "Результаты розыгрыша",
    "Dice": "Бросок",
    "VideoStream": "Видеотрансляция",
    "Widget": "Виджет",
    "Unsupported": "Для просмотра обновите клиент",
}


def txt(value):
    return str(getattr(value, "text", value) or "")


def duration(n):
    n = int(n or 0)
    return f"{n // 60}:{n % 60:02}" if n else ""


def service(action):
    key = type(action).__name__.removeprefix("MessageAction")
    label = ACTIONS.get(key, "Событие чата")
    if key == "PhoneCall":
        label = "Видеозвонок" if action.video else "Аудиозвонок"
        if isinstance(action.reason, t.PhoneCallDiscardReasonMissed):
            label += " пропущен"
        if isinstance(action.reason, t.PhoneCallDiscardReasonBusy):
            label += " отклонён"
    values = [
        label,
        txt(getattr(action, "title", "")),
        txt(getattr(action, "message", "")),
        duration(getattr(action, "duration", None)),
    ]
    if key == "SetMessagesTTL":
        values.append(f"{action.period} с" if action.period else "Выключен")
    if key == "ChatAddUser":
        values.append(str(len(action.users)))
    if key == "TopicEdit" and action.closed is not None:
        values.append("Закрыта" if action.closed else "Открыта")
    return " · ".join(v for v in values if v) or "Событие чата"


def enrich(item):
    action = getattr(item, "action", None)
    media = getattr(item, "media", None)
    if action:
        return dict(kind="service", media=service(action))
    if not media or isinstance(media, t.MessageMediaEmpty):
        return dict(kind="text", media="")
    key = type(media).__name__.removeprefix("MessageMedia")
    extra = dict(spoiler=bool(getattr(media, "spoiler", False)))
    if key == "Document":
        doc = media.document
        attrs = getattr(doc, "attributes", [])
        audio = next((a for a in attrs if isinstance(a, t.DocumentAttributeAudio)), None)
        video = next((a for a in attrs if isinstance(a, t.DocumentAttributeVideo)), None)
        sticker = next((a for a in attrs if isinstance(a, t.DocumentAttributeSticker)), None)
        name = next(
            (a.file_name for a in attrs if isinstance(a, t.DocumentAttributeFilename)), None
        )
        if sticker:
            key = "Sticker"
            extra.update(
                emoji=sticker.alt,
                hasPack=not isinstance(sticker.stickerset, t.InputStickerSetEmpty),
            )
        elif (
            any(isinstance(a, t.DocumentAttributeAnimated) for a in attrs)
            or getattr(doc, "mime_type", "") == "image/gif"
        ):
            key = "Gif"
        elif video:
            key = "Round" if video.round_message else "Video"
        elif audio:
            key = "Voice" if audio.voice else "Audio"
        elif getattr(doc, "mime_type", "") in ("image/jpeg", "image/png", "image/webp"):
            key = "Photo"
        if video or audio:
            extra["duration"] = duration((video or audio).duration)
        if audio:
            extra["detail"] = " · ".join(a for a in (audio.performer, audio.title) if a)
        extra.update(
            filename=name, size=getattr(doc, "size", 0), mime=getattr(doc, "mime_type", "")
        )
    elif key == "WebPage":
        page = media.webpage
        extra.update(
            detail="\n".join(
                str(x)
                for x in [
                    getattr(page, "site_name", None),
                    getattr(page, "title", None),
                    getattr(page, "description", None),
                ]
                if x
            )[:600],
            url=getattr(page, "url", None),
        )
    elif key == "Contact":
        extra.update(detail=f"{media.first_name} {media.last_name}\n{media.phone_number}".strip())
    elif key in ("Geo", "Venue", "GeoLive"):
        g = media.geo
        if hasattr(g, "lat"):
            extra.update(
                detail=f"{getattr(media, 'title', '')} {getattr(media, 'address', '')}\n{g.lat:.6f}, {g.long:.6f}".strip(),
                url=f"https://www.openstreetmap.org/?mlat={g.lat}&mlon={g.long}",
            )
    elif key == "Poll":
        p = media.poll
        results = {r.option: r for r in media.results.results or []}
        extra.update(
            question=txt(p.question),
            multiple=bool(p.multiple_choice),
            closed=bool(p.closed),
            quiz=bool(p.quiz),
            votes=media.results.total_voters or 0,
            answers=[
                dict(
                    text=txt(a.text),
                    votes=getattr(results.get(a.option), "voters", 0),
                    chosen=bool(getattr(results.get(a.option), "chosen", False)),
                )
                for a in p.answers
            ],
        )
    elif key == "Game":
        extra["detail"] = media.game.title + "\n" + media.game.description
    elif key == "Dice":
        extra["detail"] = media.emoticon + " " + str(media.value)
    elif key == "Invoice":
        extra["detail"] = media.title + "\n" + media.description
    elif key == "ToDo":
        task = getattr(media, "todo", None)
        extra["detail"] = "\n".join(
            [txt(getattr(task, "title", ""))]
            + ["• " + txt(i.title) for i in getattr(task, "list", [])]
        )
    elif key == "Story":
        extra["detail"] = f"История №{media.id}"
    elif key == "Giveaway":
        extra["detail"] = f"Призов · {media.quantity}"
    elif key == "PaidMedia":
        extra["detail"] = f"{media.stars_amount} ★"
    return dict(kind=key.lower(), media=MEDIA.get(key, "Вложение Telegram"), **extra)


def formatting(item):
    rows = []
    supported = {
        "Bold",
        "Italic",
        "Underline",
        "Strike",
        "Code",
        "Pre",
        "Spoiler",
        "Blockquote",
        "TextUrl",
        "Url",
        "Mention",
        "Hashtag",
        "CustomEmoji",
    }
    for ent in (getattr(item, "entities", None) or [])[:200]:
        name = type(ent).__name__.removeprefix("MessageEntity")
        if name in supported:
            rows.append(
                dict(
                    start=ent.offset,
                    end=ent.offset + ent.length,
                    tag=name,
                    url=getattr(ent, "url", None),
                )
            )
    return rows


def bot_content(msg):
    keys = {
        "photo": "Photo",
        "video": "Video",
        "video_note": "Round",
        "voice": "Voice",
        "audio": "Audio",
        "animation": "Gif",
        "sticker": "Sticker",
        "location": "Geo",
        "venue": "Venue",
        "contact": "Contact",
        "document": "Document",
        "poll": "Poll",
        "dice": "Dice",
        "invoice": "Invoice",
        "game": "Game",
        "story": "Story",
    }
    for field, kind in keys.items():
        if not msg.get(field):
            continue
        value = msg[field]
        if isinstance(value, list):
            value = value[-1]
        detail = (
            value.get("title")
            or value.get("file_name")
            or value.get("question")
            or value.get("phone_number")
            or value.get("emoji")
            or ""
        )
        if field == "location":
            detail = f"{value['latitude']}, {value['longitude']}"
        if field == "poll":
            detail += "\n" + "\n".join("• " + a["text"] for a in value["options"])
        return dict(
            media=MEDIA[kind],
            kind=kind.lower(),
            detail=detail,
            botFile=value.get("file_id"),
            mime=value.get("mime_type", ""),
            size=value.get("file_size", 0),
        )
    for field, key in [
        ("new_chat_members", "ChatAddUser"),
        ("left_chat_member", "ChatDeleteUser"),
        ("new_chat_title", "ChatEditTitle"),
        ("pinned_message", "PinMessage"),
        ("new_chat_photo", "ChatEditPhoto"),
        ("delete_chat_photo", "ChatDeletePhoto"),
        ("group_chat_created", "ChatCreate"),
        ("video_chat_started", "GroupCall"),
        ("video_chat_ended", "GroupCall"),
        ("forum_topic_created", "TopicCreate"),
    ]:
        if field in msg:
            return dict(media=ACTIONS[key], kind="service")
    return dict(
        media="" if msg.get("text") else "Событие Telegram",
        kind="text" if msg.get("text") else "service",
    )
