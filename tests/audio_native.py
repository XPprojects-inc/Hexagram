"""Exercise the actual NTgCalls binding offline, without opening audio devices."""

import asyncio
import json
import os
import sys
from hashlib import sha256
from pathlib import Path
from unittest.mock import Mock

from telethon import password

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from voice import WindowsAudio


async def test_exchange():
    a, b = WindowsAudio(None, Mock()), WindowsAudio(None, Mock())
    group = bytes(
        next(
            c
            for c in password.check_prime_and_good.__code__.co_consts
            if type(c) == tuple and len(c) == 256
        )
    )

    def config():
        return a.n.DhConfig(3, group, os.urandom(256))

    await a.engine.create_p2p_call(2)
    await b.engine.create_p2p_call(1)
    try:
        ga_hash = await a.engine.init_exchange(2, config(), None)
        gb = await b.engine.init_exchange(1, config(), ga_hash)
        ga, fp = await a.exchange(2, gb, 0)
        assert ga_hash == sha256(ga).digest()
        _, remote = await b.exchange(1, ga, fp)
        assert remote == fp
        print("NTgCalls native P2P keys OK")
    finally:
        await a.control(2, "stop")
        await b.control(1, "stop")
    n = a.n
    offer = json.loads(await a.engine.create_call(-23))
    try:
        assert isinstance(offer["ssrc"], int)
        desc = n.VideoDescription(n.MediaSource.EXTERNAL, 320, 240, 12, "", False)
        await a.engine.set_stream_sources(
            -23, n.StreamMode.PLAYBACK, n.MediaDescription(None, None, desc, None)
        )
        print("NTgCalls group offer and remote I420 video OK")
    finally:
        await a.control(-23, "stop")


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(test_exchange(), 20))
