import asyncio
import json
import threading
import concurrent.futures

from engine import Client, friendly


class Runtime:
    def __init__(self, host):
        self.client = Client(host)
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.worker, daemon=True)
        self.thread.start()

    def worker(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def request(self, raw):
        future = None
        try:
            op, data = json.loads(raw)
            future = asyncio.run_coroutine_threadsafe(self.client.dispatch(op, data), self.loop)
            result = future.result(timeout=90)
            return json.dumps({"data": result}, ensure_ascii=True)
        except Exception as error:
            if future and not future.done():
                future.cancel()
            return json.dumps({"error": friendly(error), "retryAfter": self.client.retry_after()})

    def shutdown(self):
        async def shutdown():
            await self.client.cancel()
            await self.client.close()

        future = asyncio.run_coroutine_threadsafe(shutdown(), self.loop)
        try:
            future.result(timeout=5)
        except concurrent.futures.TimeoutError:
            future.cancel()
        finally:
            self.loop.call_soon_threadsafe(self.loop.stop)
