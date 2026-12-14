"""Short, explicitly requested voice messages. No microphone use at startup."""

import asyncio
import io
import time
from contextlib import suppress

from telethon import types
from transport import Notice


class Recording:
    def __init__(self, c):
        self.c = c
        self.target = self.clip = self.timer = None

    def cancel(self):
        if self.target is not None and self.clip is None:
            with suppress(Exception):
                self.c.host.recordCancel()
        if self.timer:
            self.timer.cancel()
        self.target = self.clip = self.timer = None

    async def action(self, op, d):
        if op == "recordCancel":
            self.cancel()
            return
        cid = int(d["chat"])
        if not self.c.tg or cid not in self.c.chats:
            raise Notice("Выберите обычный чат.")
        if op == "recordStart":
            if self.c.voice and self.c.voice.view:
                raise Notice("Сначала завершите звонок.")
            self.cancel()
            self.target = cid
            try:
                await asyncio.to_thread(self.c.host.recordStart)
            except Exception:
                self.cancel()
                raise Notice("Не удалось начать запись. Проверьте разрешения микрофона.") from None
            self.start = time.monotonic()
            self.timer = asyncio.get_running_loop().call_later(94, self.cancel)
            return
        if self.target != cid:
            raise Notice("Запись отменена.")
        if op == "recordStop":
            try:
                self.clip = bytes(await asyncio.to_thread(self.c.host.recordStop))
                self.duration = max(1, round(time.monotonic() - self.start))
                if len(self.clip) < 100 or len(self.clip) > 4 * 1024**2:
                    raise ValueError
                self.timer.cancel()
                self.timer = asyncio.get_running_loop().call_later(300, self.cancel)
                return self.duration
            except Exception:
                self.cancel()
                raise Notice("Запись прервана или слишком короткая.") from None
        if op == "recordSend" and self.clip:
            file = io.BytesIO(self.clip)
            file.name = "voice.ogg" if self.clip.startswith(b"OggS") else "voice.m4a"
            await self.c.tg.send_file(
                cid,
                file,
                voice_note=True,
                attributes=[types.DocumentAttributeAudio(self.duration, voice=True)],
                reply_to=d.get("reply"),
                silent=bool(d.get("silent")),
            )
            self.cancel()
            self.c.changed += 1
            return
        raise Notice("Запись недоступна.")
