"""Use the desktop task engine on two built-in samples in a disposable account."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import threading
import time


def run(home):
    os.environ["HOME"] = str(home)
    work = home / "agent"
    work.mkdir(mode=0o700)
    os.chdir(work)
    sys.path.insert(0, str(SOURCE))
    import comparison

    tasks = comparison.Tasks(threading.Event())
    urls = ["sample://north", "sample://notice"]
    fields = ["日票", "开放时间"]
    task = tasks.handle(dict(action="create", goal="北岸公园的日票多少钱？",
                             fields=fields, urls=urls))

    def step(action, **options):
        return tasks.handle(dict(id=task["id"], action=action, **options))

    result = step("begin", urls=urls, allow=True, low=True)
    deadline = time.monotonic() + 10
    while result["phase"] == "reading" and time.monotonic() < deadline:
        time.sleep(0.02)
        result = step("get")
    if result["phase"] != "review" or result["differences"] != ["日票"]:
        raise RuntimeError("没有得到预期的票价差异")
    note = "两份资料的票价不同，出发前请向售票处确认。"
    step("edit", fields=fields, exclude=[], notes=note)
    name = "北岸公园.md"
    step("write", name=name, allow=True)
    reopened = comparison.Tasks(threading.Event()).load(task["id"])
    data = (work / name).read_bytes()
    if reopened["phase"] != "done" or hashlib.sha256(data).hexdigest() != reopened["files"][-1]["sha"]:
        raise RuntimeError("文件读回校验失败")
    report = data.decode("utf-8")
    if not all(fragment in report for fragment in ("68", "78", note)):
        raise RuntimeError("缺少来源或判断")
    print(report)
    print("已重新打开任务，并核对 Markdown 文件的 SHA-256。示例目录将自动清理。")


if __name__ == "__main__":
    SOURCE = Path(__file__).resolve().parents[1] / "rootfs/opt/agentos"
    original = Path.cwd()
    with tempfile.TemporaryDirectory() as folder:
        try:
            run(Path(folder).resolve())
        finally:
            os.chdir(original)
