"""Headless interface to the account's desktop comparison tasks."""
import argparse
import contextlib
import fcntl
import json
import os
import re
import sys
import stat
from urllib.parse import urlsplit
import threading
import time
from pathlib import Path

import comparison
import workspace

EXAMPLES = {
    "conflict": ("北岸通票", ["日票", "开放时间"], ["north", "notice"]),
    "missing": ("两座展馆", ["门票", "停车费"], ["gallery", "museum"]),
    "login": ("海湾渡轮", ["首班", "票价"], ["public", "member"]),
}


def tasks():
    if os.environ.get("AGENTOS_HEADLESS") != "1":
        raise ValueError("请在纯终端会话操作，图形会话请用桌面网页比较")
    return comparison.Tasks(threading.Event())


@contextlib.contextmanager
def exclusive(store):
    # Only a live worker can own a reading checkpoint. Do not let another
    # process run recovery on it. The kernel drops the lock on abrupt exit.
    fd = os.open(store.folder, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("另一个终端正在处理网页比较，稍后再试") from None
        yield
    finally:
        os.close(fd)


def resolve(store, ref):
    if not isinstance(ref, str) or not re.fullmatch("[0-9a-f]{8,32}", ref):
        raise ValueError("请使用至少 8 位任务编号")
    matches = [p.stem for p in store.folder.glob(ref + "*.json")
               if re.fullmatch("[0-9a-f]{32}", p.stem) and not p.is_symlink()]
    if len(matches) != 1:
        raise ValueError("找不到唯一任务，请用 agentos compare list 核对编号")
    return matches[0]


def snapshot(req):
    store = tasks()
    with exclusive(store):
        if req["method"] == "comparisons":
            return store.handle({"action": "list"})
        key = resolve(store, req.get("task"))
        return store.handle({"action": "get", "id": key})


def number(t, i):
    if not 1 <= i <= len(t["urls"]):
        raise ValueError("请按网址列表选择来源编号，从 1 开始")
    return t["urls"][i-1]


def clean(text):
    # Terminal output must not execute control sequences copied from a web page.
    return "".join(ch if ch.isprintable() else ascii(ch)[1:-1] for ch in text)


def overview(t):
    out = [f'{t["id"]}  {t["phase"]}  {clean(t["goal"])}',
           "比较项  " + " · ".join(map(clean, t["fields"]))]
    if t.get("differences"):
        out.append("摘录不同，请核对  " + " · ".join(map(clean, t["differences"])))
    rows = {r["url"]: r for r in t["sources"]}
    for i, url in enumerate(t["urls"], 1):
        r = rows.get(url)
        out.append(f"{i}. {clean(url)}")
        if r is None:
            out.append("   待读取")
            continue
        if r.get("copySha256"):
            out.append("   本人导入的网页副本，网址未经核验。导入时间如下")
        out.append("   " + clean(r["time"]) + "  " + clean(r["title"]))
        if r["excluded"] or r["error"]:
            out.append("   已排除" if r["excluded"] else "   " + clean(r["error"]))
        else:
            failure=t.get("refreshFailures",{}).get(url)
            if failure:out.append("   "+clean(comparison.refresh_note(failure)))
            if r.get("limited"):
                out.append("   仅保留部分正文")
            for j,(field,value) in enumerate(zip(t["fields"],r["cells"])):
                out.append("   "+clean(comparison.fact_line(field,value)))
                if field in r["pending"]:
                    out.append("   匹配行 "+", ".join(map(str,r["matches"][j]))+"，用 agentos compare source "+t["id"][:8]+" "+str(i)+" 核对")
                elif r["choices"][j] is not None:
                    out.append("   已选第 "+str(r["choices"][j])+" 行" if r["choices"][j] else "   已手动标为未找到")
    if t["notes"]:
        out.append("我的判断  " + clean(t["notes"]))
    for f in t["files"]:
        out.append("已保存  ~/agent/" + clean(f["path"]) + "  " + f["sha"])
    return "\n".join(out)


def prompt(message, token):
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise ValueError("需要本人在交互终端核对，本次未授权")
    print(message, file=sys.stderr)
    print(f"输入 {token} 确认，回车取消 > ", file=sys.stderr, end="", flush=True)
    return sys.stdin.readline().strip() == token


def prepare(t, args):
    if args.action == "save":
        if t["phase"] != "review":
            raise ValueError("请先核对，已有成果请用 copy 准备另存")
        name = args.name.strip()
        if not re.fullmatch(r"[^\\/\x00-\x1f]{1,100}\.md", name) or name.startswith("."):
            raise ValueError("请填写工作目录内的 .md 文件名")
        if os.path.lexists(workspace.ROOT / name):
            raise ValueError("同名文件已存在，请换个文件名另存")
        comparison.render(t)
        stale=sum(url not in t["exclude"] for url in t.get("refreshFailures",{}))
        warning=f"。将使用 {stale} 页旧快照，文档会标出更新失败" if stale else ""
        return "仅新建 ~/agent/" + clean(name) + "，不会覆盖旧文件"+warning, {"action": "write", "name": name}
    if t["phase"] in ("collecting", "done"):
        raise ValueError("请先补充来源，已有成果请用 copy 准备另存")
    urls = [u for u in t["urls"] if not any(x["url"] == u for x in t["sources"])]
    req = {"action": "begin", "urls": t["urls"]}
    if args.retry_failed:
        if urls:raise ValueError("请先处理未读取的来源")
        urls=comparison.retry_pages(t)
        if not urls:raise ValueError("没有可批量重试的页面")
        req.update(retryFailed=urls,revision=len(t["log"]))
    elif args.retry is not None:
        if urls:
            raise ValueError("请先处理未读取的来源")
        req["retry"] = number(t, args.retry)
        urls = [req["retry"]]
    if not urls:
        raise ValueError("没有新网址。用 read 编号 --retry 来源序号 单独重试")
    caution="更新成功后，请重新核对该页原文。失败时保留旧快照。\n" if args.retry_failed or args.retry else ""
    return (caution+"只读取以下公开页面，不登录或提交表单。每页最多 1 MiB\n" +
            "\n".join("  " + clean(u) for u in urls)), req


def checked_file(info):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
        raise ValueError("请选择本人工作目录内的普通文件，不接受链接")
    if not 0 < info.st_size <= 1048576:
        raise ValueError("网页副本需要在 1 字节至 1 MiB 之间")
    return info.st_dev, info.st_ino, info.st_size, info.st_ctime_ns, info.st_mtime_ns


def attach(store, original, args):
    url = number(original, args.index)
    comparison.validate(url)
    host = urlsplit(url).hostname or ""
    if (not url.startswith("https://") or "?" in url or "." not in host or
            host.rstrip(".").endswith((".local", ".localhost", ".internal", ".lan", ".home"))):
        raise ValueError("只能关联不含查询参数的公开 HTTPS 网址")
    if original["phase"] in ("done", "collecting", "writing", "reading"):
        raise ValueError("请先补充待确认的网址或选择另存一份")
    store.allow_replacement(original,url,args.replace_snapshot)
    name = args.name
    if (name.startswith(".") or not name.isprintable() or "/" in name or "\\" in name or
            Path(name).suffix.lower() not in (".html", ".htm") or len(name.encode()) > 255):
        raise ValueError("请指定 ~/agent 下的单个 .html 或 .htm 文件名")
    directory = os.open(workspace.ROOT, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        def current():
            return checked_file(os.stat(name, dir_fd=directory, follow_symlinks=False))
        expected = current()
        description = (f'任务  {clean(original["goal"])}\n关联网址  {clean(url)}\n'
                       f'本次只读 ~/agent/{name}（{expected[2]} 字节）。\n'
                       '仅导入本人确认公开的静态正文。文件内容与网址的对应关系未经系统验证。\n'
                       '不会打开网页、运行脚本或上传。请勿导入登录页或私人资料。')
        if args.replace_snapshot:
            description+="\n将替换更新失败前的旧快照，该页的原文选择需重新核对。"
        if not prompt(description, "attach"):
            raise ValueError("已取消，未读取文件内容")
        with exclusive(store):
            if store.load(original["id"]) != original:
                raise ValueError("任务已变化，请重新核对")
            if current() != expected:
                raise ValueError("文件已变化，请重新选择")
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
            with os.fdopen(fd, "rb") as stream:
                if checked_file(os.fstat(fd)) != expected:
                    raise ValueError("文件已变化，请重新选择")
                data = stream.read(1048577)
                if len(data) != expected[2] or current() != expected or checked_file(os.fstat(fd)) != expected:
                    raise ValueError("文件已变化，请重新选择")
            return store.import_copy(original, url, data,replace_snapshot=args.replace_snapshot)
    finally:
        os.close(directory)


def approved(store, key, args, original):
    message, req = prepare(original, args)
    accepted = prompt(overview(store.view(original)) + "\n" + message, args.action)
    with exclusive(store):
        def act(op, **kw):
            return store.handle(dict(id=key, action=op, **kw))
        if store.load(key) != original:
            raise ValueError("等待确认时任务已变化，请重新核对")
        if not accepted:
            if args.action == "read" and args.retry is None and not args.retry_failed:
                act("deny")
            raise ValueError("已取消，保留当前草稿和材料")
        if args.action == "save":
            return store.handle(dict(req, id=key, allow=True))
        try:
            store.handle(dict(req, id=key, allow=True))
            deadline = time.monotonic() + 120
            while True:
                with store.lock:
                    if key not in store.active:
                        result = act("get")
                        if result["phase"] != "review":
                            if result["log"][-1][1].startswith("电量较低"):
                                raise ValueError(result["log"][-1][1])
                            raise ValueError("读取中断，已保留进度")
                        return result
                if time.monotonic() > deadline:
                    raise TimeoutError
                time.sleep(0.05)
        except (KeyboardInterrupt, TimeoutError):
            act("pause")
            if args.retry_failed or args.retry:
                raise ValueError("已暂停并保留进度。请用 show 核对后重新授权重试") from None
            raise ValueError("已暂停并保留进度。下次 read 仅处理剩余来源") from None


def execute(args):
    store = tasks()
    action = args.action
    if action == "import":
        source = "本次启动传给当前账户的手机草稿" if args.name == "@phone" else "~/agent/" + clean(args.name)
        if not prompt("仅在本地检查 " + source + "，不读取网页。", "inspect"):
            raise ValueError("已取消，未读取草稿")
        plan = store.handle(dict(action="phone-preview", name=args.name))
        message = ("接续手机草稿，来源和判断未经核实。相同文件会打开已有任务。\n"
                   + json.dumps(plan, ensure_ascii=False) + "\n此步不联网、不保存文档。")
        if not prompt(message, "import"):
            raise ValueError("已取消，未创建任务")
        with exclusive(store):
            return store.handle(dict(action="phone-import", name=args.name, sha=plan["sha"], allow=True))
    with exclusive(store):
        if action == "list":
            return store.handle({"action": "list"})
        if action in ("new", "demo"):
            if action == "demo":
                goal, fields, samples = EXAMPLES[args.case]
                urls = [comparison.sample(x) for x in samples]
            else:
                goal, fields, urls = args.goal, args.field, args.urls
            return store.handle(dict(action="create", goal=goal, fields=fields, urls=urls))
        key = resolve(store, args.task)

        def act(op, **kw):
            return store.handle(dict(id=key, action=op, **kw))

        t = store.load(key)
        if action == "show":
            return store.view(t)
        if action in ("source", "choose"):
            url = number(t, args.index)
            for i, row in enumerate(t["sources"]):
                if row["url"] == url:
                    if action == "choose":
                        line=args.line
                        if re.fullmatch(r"[0-9]{1,3}",line):line=int(line)
                        return act("choose",index=i,field=args.field,line=line,snapshot=args.snapshot)
                    return act("source", index=i)
            raise ValueError("这个来源还未读取")
        if action == "add":
            return act("add", url=args.url)
        if action == "edit":
            if not (args.field or args.exclude or args.include or args.notes is not None):
                raise ValueError("请选择要修改的比较项、个人判断或来源")
            if set(args.exclude) & set(args.include):
                raise ValueError("不能同时排除和恢复同一来源")
            excluded = set(t["exclude"])
            excluded.update(number(t, i) for i in args.exclude)
            excluded.difference_update(number(t, i) for i in args.include)
            return act("edit", fields=args.field or t["fields"],
                       notes=t["notes"] if args.notes is None else args.notes,
                       exclude=[u for u in t["urls"] if u in excluded])
        if action == "copy":
            return act("again", copy=True)
        if action == "review":
            return act("review")
        if action == "drop-pending":
            return act("drop-pending", urls=t["urls"])
        if action == "preview":
            return {"markdown": comparison.render(t).decode()}
    # Do not hold a lock while a person is deciding.
    if action == "attach":
        return attach(store, t, args)
    return approved(store, key, args, t)


def main(argv):
    cli = argparse.ArgumentParser(prog="agentos compare",
        description="在终端比较网页，和桌面共用草稿。编号可用前 8 位。")
    cli.add_argument("--json", action="store_true", help="输出 JSON，授权仍需本人操作终端")
    sub = cli.add_subparsers(dest="action", required=True)
    sub.add_parser("list", help="查看任务及已保存文件")
    sub.add_parser("demo", help="新建离线示例").add_argument("case", choices=EXAMPLES, nargs="?", default="conflict")
    sub.add_parser("import", help="接续手机比较草稿").add_argument("name", help="~/agent 中的文件名，或 @phone 接续本次启动传入的草稿")
    new = sub.add_parser("new", help="新建任务，暂不读取")
    new.add_argument("--goal", required=True)
    new.add_argument("--field", action="append", required=True)
    new.add_argument("urls", nargs="+")
    def command(name, help):
        p = sub.add_parser(name, help=help)
        p.add_argument("task")
        return p
    command("show", "核对摘录和差异")
    retry=command("read", "确认后读取新网址，Ctrl+C 暂停").add_mutually_exclusive_group()
    retry.add_argument("--retry", type=int)
    retry.add_argument("--retry-failed", action="store_true", help="仅重试未排除且遇到临时网络故障的页面")
    command("source", "看已保存的原文").add_argument("index", type=int)
    pick = command("choose", "选择快照中的原文，0 表示未找到，auto 撤回选择")
    pick.add_argument("index", type=int)
    pick.add_argument("field")
    pick.add_argument("line")
    pick.add_argument("--snapshot", required=True, help="source 显示的快照编号")
    attach_cmd = command("attach", "将 ~/agent 中的网页副本关联到待查来源，需本人确认")
    attach_cmd.add_argument("index", type=int)
    attach_cmd.add_argument("name")
    attach_cmd.add_argument("--replace-snapshot",help="确认用本地副本替换更新失败的快照，提供 source 中的快照编号")
    command("add", "补充一个待确认的网址").add_argument("url")
    command("drop-pending", "撤回待确认网址，保留已取得的材料")
    command("review", "恢复核对")
    edit = command("edit", "修改比较项、个人判断或来源")
    edit.add_argument("--field", action="append")
    edit.add_argument("--exclude", type=int, action="append", default=[])
    edit.add_argument("--include", type=int, action="append", default=[])
    edit.add_argument("--notes")
    command("preview", "预览文档，不写文件")
    command("save", "核对后另存为 Markdown").add_argument("name")
    command("copy", "保留已保存的文件，重新编辑")
    args = cli.parse_args(argv)
    try:
        result = execute(args)
    except (ValueError, OSError, KeyboardInterrupt) as exc:
        error = clean(str(exc)) or "已取消"
        if args.json:
            print(json.dumps({"error": error}))
        else:
            print(error, file=sys.stderr)
        return 130 if isinstance(exc, KeyboardInterrupt) else 1
    if args.json:
        print(json.dumps(result))
    elif args.action == "list":
        for t in result:
            print(t["id"], t["phase"], clean(t["goal"]), *(clean(f["path"]) for f in t["files"]))
        if not result:
            print("还没有任务。用 agentos compare demo 试用离线比较。")
    elif args.action == "source":
        if result.get("copySha256"):
            print("本人导入的网页副本，网址未经核验。导入时间如下", result["copySha256"])
        print(clean(result["url"]), clean(result["time"]), clean(result["error"]))
        if result.get("refreshFailure"):print(clean(comparison.refresh_note(result["refreshFailure"])))
        print("快照",result["snapshot"])
        for i,line in enumerate(result["lines"],1):
            print(i,clean(line))
    elif args.action == "preview":
        for line in result["markdown"].splitlines():
            print(clean(line))
    else:
        print(overview(result))
        key = result["id"][:8]
        suggestion = {"ready": "read", "denied": "read", "paused": "read", "stopped": "read",
                      "review": "preview", "done": "show", "collecting": "add"}.get(result["phase"])
        if result['phase'] in ('paused','stopped','denied') and len(result['sources'])==len(result['urls']):
            suggestion='review'
        for i, url in enumerate(result["urls"], 1):
            if any(r["error"] and r["url"] == url for r in result["sources"]) and url.startswith("https://") and "?" not in url:
                print("已有公开网页副本时  agentos compare attach", key, i, "page.html")
        if result.get("retryableUrls") and result["phase"]=="review":
            print("连接恢复后可用  agentos compare read", key, "--retry-failed")
        if suggestion:
            print("下一步  agentos compare", suggestion, key)
