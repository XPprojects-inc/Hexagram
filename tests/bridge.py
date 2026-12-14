import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from runtime import Runtime


class Host:
    def read(self):
        return ""

    def platform(self):
        return "Tests"

    def save(self, data):
        raise AssertionError("demo must be ephemeral")


service = Runtime(Host())
for line in sys.stdin.buffer:
    print(service.request(line.decode("utf-8")), flush=True)
service.shutdown()
