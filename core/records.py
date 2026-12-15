import time

from telethon import utils

from guard import SERVICE
from content import enrich, formatting, bot_content


DEFAULT = dict(
    guard=True,
    threshold=3,
    window=60,
    minutes=15,
    notifications=True,
    theme="dark",
    accent="rose",
    ghost=False,
    compact=False,
    background="",
    autoMedia=True,
    avatars=True,
    motion=True,
    quickActions=True,
    hideArchive=False,
    showStories=True,
    bubbleTails=True,
    smooth=True,
    showPins=True,
    showMute=True,
    chatGradient=False,
    favorites="",
    showTime=True,
    showTabs=True,
    showPanel=True,
    showPreviews=True,
    showCounter=True,
    showFolders=True,
    showWallpaper=True,
    showCall=True,
    showEmoji=True,
    showLabels=False,
    contrast=False,
    roundness=16,
    avatarSize=48,
    density=8,
    blur=30,
    transparency=42,
    bubbleOpacity=54,
    glassRadius=18,
    glassBorder=False,
    unified=True,
    avatarShape=0,
    avatarRotate=False,
    listWidth=25,
    bubbleWidth=83,
    font="Manrope",
    customColor="",
    mode="md3e",
    glass=False,
    scale=16,
    streamer=False,
    clockSeconds=False,
    history=False,
    filters="",
    muted=[],
)


def title(entity):
    if isinstance(entity, dict):
        return (
            entity.get("title")
            or " ".join(filter(None, (entity.get("first_name"), entity.get("last_name"))))
            or entity.get("username")
            or "Чат"
        )
    return utils.get_display_name(entity) or "Чат"


def bot_msg(item, out=False):
    return dict(
        id=item["message_id"],
        album=str(item.get("media_group_id") or ""),
        chat=item["chat"]["id"],
        out=out,
        text=item.get("text") or item.get("caption") or "",
        **bot_content(item),
        date=item["date"],
        edited=bool(item.get("edit_date")),
        sender=title(item.get("from", item["chat"])),
        reply=item.get("reply_to_message", {}).get("message_id"),
        restricted=True,
    )


def tg_msg(item):
    restricted = bool(
        item.chat_id == SERVICE
        or item.ttl_period
        or item.noforwards
        or getattr(item.chat, "noforwards", False)
        or getattr(item.media, "ttl_seconds", None)
    )
    content = enrich(item)
    return dict(
        id=item.id,
        chat=item.chat_id,
        text=item.raw_text or "",
        out=bool(item.out),
        date=int(item.date.timestamp()),
        edited=bool(item.edit_date),
        reply=item.reply_to_msg_id,
        quote=getattr(item.reply_to, "quote_text", None) or "",
        sender=title(item.sender) if item.sender else "",
        **content,
        photo=bool(content["kind"] == "photo" and not restricted),
        ephemeral=bool(getattr(item.media, "ttl_seconds", None) or item.ttl_period),
        formats=formatting(item),
        silent=bool(item.silent),
        album=str(item.grouped_id or ""),
        forwarded=bool(item.fwd_from),
        pinned=bool(item.pinned),
        views=item.views or 0,
        restricted=restricted,
        channel=bool(item.is_channel),
        reactions=[
            r.reaction.emoticon + " " + str(r.count)
            for r in getattr(item.reactions, "results", [])
            if hasattr(r.reaction, "emoticon")
        ],
    )


class Journal:
    """Bounded text-only opt-in record of messages observed by this client."""

    def __init__(self, data):
        self.data = data

    def observe(self, m):
        key = f"{m['chat']}/{m['id']}"
        if m.get("restricted") or m["chat"] == SERVICE or not m.get("text"):
            self.data.pop(key, None)
            return
        old = self.data.get(key)
        if old and old["text"] == m["text"]:
            return
        prev = (old["previous"] + [old["text"]])[-5:] if old else []
        self.data[key] = dict(
            chat=m["chat"],
            id=m["id"],
            text=m["text"],
            date=m["date"],
            channel=m.get("channel", False),
            previous=prev,
            removed=False,
        )
        while len(self.data) > 400:
            self.data.pop(next(iter(self.data)))

    def deleted(self, chat, ids):
        for row in self.data.values():
            # Telegram deletion updates without a peer concern non-channel dialogs.
            if row["id"] in ids and (row["chat"] == chat or chat is None and not row["channel"]):
                row["removed"] = True

    def entries(self, chat):
        return sorted(
            [
                row
                for row in self.data.values()
                if row["chat"] == chat and (row["previous"] or row["removed"])
            ],
            key=lambda row: -row["date"],
        )


def demo_data():
    now = int(time.time())
    chats, messages = {}, {}
    samples = [
        (
            "Алиса Миронова",
            "private",
            [
                (False, "Привет! Как насчёт прогулки в субботу?"),
                (True, "Давай. На набережной?"),
                (False, "Да, там в эти выходные будет книжная ярмарка."),
                (True, "Та самая, где мы нашли старую карту города?"),
                (False, "Ага! В этот раз ещё привезут снимки набережной из архива."),
                (True, "Можно пройтись по тем же местам и сравнить, что изменилось."),
                (False, "О, давай начнём со старой пристани."),
                (False, "Захвати фотоаппарат, если сможешь!"),
                (True, "Договорились, буду к двенадцати."),
                (False, "Тогда встречаемся у главного входа ☀️"),
            ],
        ),
        (
            "Дизайн-студия",
            "group",
            [(False, "Обновила макеты для мобильной версии."), (True, "Смотрю свежую сборку")],
        ),
        ("Город за окном", "channel", [(False, "Вечерние экскурсии начнутся в пятницу")]),
        ("Михаил Соколов", "private", [(False, "Кидай сюда подборку музыки 🎧")]),
        ("Поход на Алтай", "group", [(False, "В воскресенье обсудим маршрут?")]),
        ("Лера", "private", [(True, "Спасибо за рекомендацию!")]),
        ("Мастерская", "channel", [(False, "Как проявить первую плёнку дома")]),
        ("Избранное", "private", [(True, "Список книг на осень")]),
    ]
    for cid, (name, kind, texts) in enumerate(samples, 1):
        rows = [
            dict(
                id=i,
                chat=cid,
                out=out,
                text=text,
                date=now - cid * 892 - (len(texts) - i) * 180,
                sender="Вы" if out else name,
                restricted=False,
            )
            for i, (out, text) in enumerate(texts, 1)
        ]
        messages[cid] = rows
        chats[cid] = dict(
            id=cid,
            title=name,
            kind=kind,
            saved=cid == 8,
            callable=kind == "private" and cid != 8,
            date=rows[-1]["date"],
            preview=rows[-1]["text"],
            unread=1 if cid in (2, 4) else 0,
        )
    extra = [
        dict(kind="service", media="Закреплено сообщение", text=""),
        dict(
            kind="poll",
            media="Опрос",
            text="",
            question="Когда удобнее встретиться?",
            multiple=False,
            votes=0,
            answers=[dict(text="В субботу", votes=0), dict(text="В воскресенье", votes=0)],
        ),
    ]
    messages[9] = [
        dict(row, id=i + 1, chat=9, date=now - 2100 + i * 10, sender="Саша", out=False)
        for i, row in enumerate(extra)
    ]
    chats[9] = dict(
        id=9,
        title="Встреча выпускников",
        kind="group",
        date=now - 2090,
        preview="Опрос · Когда удобнее встретиться?",
        unread=0,
    )
    return chats, messages
