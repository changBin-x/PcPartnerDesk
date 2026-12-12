"""局域网发现、ET700 指标服务与 Pico W 单播发布。"""

import ipaddress
import json
import selectors
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import psutil

from . import desk_protocol
from .fleet import candidate
from .metrics import available_nics, et_metrics, pico_packet


def broadcasts():
    """只发送到实际连接的局域网，不枚举地址或使用公网代理。"""
    nics = available_nics()
    result = set()
    for name, addresses in psutil.net_if_addrs().items():
        if name not in nics:
            continue
        for addr in addresses:
            if addr.family == socket.AF_INET and addr.netmask:
                net = ipaddress.ip_network((addr.address, addr.netmask), strict=False)
                if net.is_private and net.prefixlen < 31:
                    result.add(str(net.broadcast_address))
    return result


class MetricsHandler(BaseHTTPRequestHandler):
    """ET700 只读旧协议，管理端口从不对局域网暴露。"""

    def setup(self):
        self.request.settimeout(3)
        super().setup()

    def do_GET(self):
        service = self.server.partner
        if not service.allow(self.client_address[0]):
            return self.send_error(403)
        path = self.path.split("?")[0]
        if path == "/healthz":
            data = {"ok": True}
        elif path == "/api/v1/metrics":
            snapshot = service.snapshot
            if not snapshot or service.settings["paused"]:
                return self.send_error(503)
            data = et_metrics(snapshot)
            service.last_request = time.monotonic()
        else:
            return self.send_error(404)
        body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class Network:
    """一个后台管理所有网卡，丢弃畸形广播，授权通道与旧数据通道分离。"""

    def __init__(self, fleet, bind="0.0.0.0", discovery=38700, http=38701):
        self.fleet = fleet
        self.settings = fleet.local
        self.snapshot = None
        self._sending = set()
        self.last_request = 0
        self.issues = []
        self._stop = threading.Event()
        self.scan = threading.Event()
        self.http = None
        self.started = False
        self.selector = selectors.DefaultSelector()
        self.probe = self._bind(bind, 0)
        try:
            self.http = ThreadingHTTPServer((bind, http), MetricsHandler)
            self.http.partner = self
        except OSError:
            self.issues.append("HTTP 指标端口被占用，检查旧 Agent")
        try:
            self.discovery = self._bind(bind, discovery)
        except OSError:
            self.discovery = None
            self.issues.append("发现端口被占用，检查旧 Agent")
        self.thread = threading.Thread(target=self._loop, daemon=True, name="discovery")

    def _bind(self, host, port):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.bind((host, port))
            self.selector.register(sock, selectors.EVENT_READ)
            return sock
        except OSError:
            sock.close()
            raise

    def start(self):
        self.started = True
        if self.http:
            threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.thread.start()

    def allow(self, ip):
        if not ipaddress.ip_address(ip).is_private:
            return False
        return self.settings["legacy"] or any(
            n["kind"] == "et" and n["online"] and n["paired"] and n["ip"] == ip
            for n in self.fleet.view()
        )

    def _loop(self):
        deadline = 0
        while not self._stop.is_set():
            if self.scan.is_set() or time.monotonic() >= deadline:
                deadline = time.monotonic() + 8
                self.scan.clear()
                try:
                    targets = broadcasts()
                except (OSError, ValueError):
                    targets = ()
                for addr in targets:
                    for port, data in ((38701, b"ET700_DISCOVER_V1"), (8765, b'{"c":"probe"}')):
                        try:
                            self.probe.sendto(data, (addr, port))
                        except OSError:
                            pass
            for key, _ in self.selector.select(0.45):
                try:
                    sock = key.fileobj
                    packet, addr = sock.recvfrom(2049)
                    if not ipaddress.ip_address(addr[0]).is_private:
                        continue
                    if packet.strip() == b"USEFULPANEL_DISCOVER_V1":
                        snapshot = self.snapshot
                        if (
                            self.settings["paused"]
                            or not self.http
                            or not snapshot
                            or not self.allow(addr[0])
                        ):
                            continue
                        payload = {
                            "proto": "usefulpanel-v1",
                            "host": snapshot["host"],
                            "os": snapshot["os"],
                            "port": self.http.server_port,
                            "id": self.settings["host"],
                        }
                        sock.sendto(json.dumps(payload, separators=(",", ":")).encode(), addr)
                    else:
                        self.fleet.notice(candidate(packet, addr[0]))
                except (OSError, ValueError):
                    continue

    def publish(self, snapshot):
        self.snapshot = snapshot
        if self.settings["paused"]:
            return
        packet = pico_packet(snapshot)
        for n in self.fleet.view():
            if not n["online"] or n["kind"] != "pico":
                continue
            if n["paired"]:
                key = self.settings["devices"].get(n["id"], {}).get("token")
                if key and n["id"] not in self._sending:
                    self._sending.add(n["id"])
                    self.fleet.workers.submit(self._send, n, key, packet)
            elif n.get("legacy") and self.settings["legacy"]:
                try:
                    self.probe.sendto(packet, (n["ip"], 8765))
                except OSError:
                    continue

    def _send(self, node, key, packet):
        try:
            desk_protocol.send_metrics(
                node["ip"], node["id"], self.settings["host"], key, packet
            )
        except (OSError, ValueError):
            pass
        finally:
            self._sending.discard(node["id"])

    def close(self):
        self._stop.set()
        if self.thread.is_alive():
            self.thread.join(2)
        if self.http:
            if self.started:
                self.http.shutdown()
            self.http.server_close()
        for key in list(self.selector.get_map().values()):
            key.fileobj.close()
        self.selector.close()
