"""Account-local notification gate. Only observe live messages, never history."""

import re
import time
from collections import deque

SERVICE = 777000
CODE = re.compile(r"(?<![\d-])(?:\d-*){4,6}\d(?!-*\d)")


class CodeGuard:
    def __init__(self, until=0, clock=time.time):
        self.until = until
        self.clock = clock
        self.hits = deque()

    def clear(self):
        self.hits.clear()
        self.until = 0

    def suppress(self, chat, sender, mid, text, settings):
        if not settings["guard"] or chat != SERVICE or sender != SERVICE:
            return False
        now = self.clock()
        if now < self.until:
            return True
        cutoff = now - settings["window"]
        while self.hits and self.hits[0][0] <= cutoff:
            self.hits.popleft()
        if not CODE.search(text) or any(entry[1] == mid for entry in self.hits):
            return False
        self.hits.append((now, mid))
        if len(self.hits) < settings["threshold"]:
            return False
        self.hits.clear()
        self.until = int(now) + 60 * settings["minutes"]
        return True
