"""Public page comparison transport. Keep TLS bound to the original hostname."""
import http.client
import ipaddress
import socket
import threading
from concurrent.futures import Future
import ssl
from urllib.parse import urlsplit

import catalog
import network

TIMEOUT = 7


class TemporaryFailure(ValueError):
    """Only transient failures may enter a separately authorized retry batch."""


def public_address(host):
    # A stalled system resolver must not hold the UI task for its full retry cycle.
    # Only resolution runs on this thread. Late results can never start a request.
    result = Future()
    def resolve():
        try:
            result.set_result(socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM))
        except Exception as exc:
            result.set_exception(exc)
    threading.Thread(target=resolve, daemon=True).start()
    try:
        records = result.result(timeout=3)
    except TimeoutError:
        raise TemporaryFailure("网址解析超时。请检查网络，已取得的材料仍然保留") from None
    addresses = [ipaddress.ip_address(item[4][0]) for item in records]
    if not addresses:
        raise ValueError("网址未解析到可用地址")
    for address in addresses:
        ip = getattr(address, "ipv4_mapped", None) or address
        if (not ip.is_global or ip.is_multicast or ip.is_reserved or
                getattr(ip, "is_site_local", False) or getattr(address, "scope_id", None)):
            raise ValueError("解析结果含内网或保留地址，未发起连接。可在浏览器中逐页确认，或导入自己保存的网页副本")
    return addresses[0]


def receive(sock, count):
    data = bytearray()
    while len(data) < count:
        part = sock.recv(count - len(data))
        if not part:
            raise OSError("incomplete proxy response")
        data.extend(part)
    return bytes(data)


def socks(sock, ip):
    # No username, password or remote name resolution.
    sock.sendall(b"\x05\x01\x00")
    if receive(sock, 2) != b"\x05\x00":
        raise OSError("proxy requires authentication")
    family = b"\x01" if ip.version == 4 else b"\x04"
    sock.sendall(b"\x05\x01\x00" + family + ip.packed + b"\x01\xbb")
    reply = receive(sock, 4)
    if reply[:3] != b"\x05\x00\x00":
        raise OSError("proxy rejected destination")
    size = {1: 4, 4: 16}.get(reply[3])
    if reply[3] == 3:
        size = receive(sock, 1)[0]
    if not size:
        raise OSError("invalid response")
    receive(sock, size + 2)


def connect(ip, endpoint):
    if not endpoint:
        return socket.create_connection((str(ip), 443), timeout=TIMEOUT)
    proxy = urlsplit(catalog.proxy(endpoint))
    try:
        if proxy.scheme == "http":
            tunnel = http.client.HTTPConnection(proxy.hostname, proxy.port, timeout=TIMEOUT)
            try:
                tunnel.set_tunnel(str(ip), 443)
                tunnel.connect()
                stream, tunnel.sock = tunnel.sock, None
                return stream
            finally:
                tunnel.close()
        if proxy.scheme != "socks5":
            raise ValueError("不支持的代理类型")
        stream = socket.create_connection((proxy.hostname, proxy.port), timeout=TIMEOUT)
        try:
            socks(stream, ip)
            return stream
        except BaseException:
            stream.close()
            raise
    except (OSError, http.client.HTTPException):
        raise TemporaryFailure("代理连接失败，未改用直连。请检查代理或 ClawVPN 状态后重试") from None


def connection(host):
    endpoint = network.apply({})
    ip = public_address(host)
    client = http.client.HTTPSConnection(host, timeout=TIMEOUT, context=ssl.create_default_context())
    client._create_connection = lambda *a, **kw: connect(ip, endpoint)
    return client
