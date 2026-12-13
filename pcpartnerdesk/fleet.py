"""按设备身份管理发现、认证、版本化写入和离线状态。"""

import base64
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import desk_protocol, et700

TTL = 35
ERRORS = {
    "conflict": "配置已被其他电脑更新，已读回，请重新操作",
    "unauthorized": "此电脑未获授权或授权已撤销，请重新配对",
    "invalid": "设备拒绝了当前参数",
    "storage": "终端无法保存配置",
}


def candidate(packet, ip):
    """只接收带稳定身份的设备广播，候选地址须经配对或认证读回。"""
    if len(packet) > 2048:
        return None
    try:
        obj = json.loads(packet)
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    if not isinstance(obj, dict):
        return None
    if (
        obj.get("proto") == "et700-v1"
        and isinstance(obj.get("id"), str)
        and re.fullmatch("[0-9a-f]{64}", obj["id"])
    ):
        return {"id": obj["id"], "kind": "et", "ip": ip, "model": "ET700"}
    if obj.get("hb") == 1 and type(obj.get("th")) is int and 0 <= obj["th"] <= 4:
        stable = obj.get("device")
        version = obj.get("cmdset", 0)
        stable_ok = isinstance(stable, str) and re.fullmatch(r"PICO-[0-9A-F]{16}", stable)
        if not stable_ok or type(version) is not int or version < 3:
            return None
        return {
            "id": stable,
            "kind": "pico",
            "ip": ip,
            "model": "Pico W",
            "fw": str(obj.get("fw", ""))[:32],
            "theme": "EABCD"[obj["th"]],
            "cmdset": version,
        }
    return None


def _state(reply, kind):
    """只转发允许展示的字段，令牌与配网口令不进入前端。"""
    if not isinstance(reply, dict):
        raise ValueError("无法读取设备状态")  # noqa: TRY004 设备应答统一归为协议错误
    theme = reply.get("theme")
    if (
        theme not in (list("ABCDE") if kind == "pico" else list("ABCD"))
        or type(reply.get("revision")) is not int
    ):
        raise ValueError("终端返回了无效的主题或配置版本")
    state = {
        k: reply[k]
        for k in (
            "theme",
            "revision",
            "name",
            "brightness",
            "hosts",
            "manual",
            "host_names",
            "status",
            "caps",
            "cmdset",
            "fw",
        )
        if k in reply
    }
    caps = state.get("caps", [])
    if not isinstance(caps, list) or not all(isinstance(c, str) for c in caps):
        raise ValueError("设备能力列表无效")
    state["caps"] = [
        c
        for c in caps
        if c in ("theme", "name", "brightness", "hosts", "revoke", "shot", "wifi")
    ]
    hosts = state.get("hosts", [])
    if not isinstance(hosts, list) or not all(
        isinstance(h, str) and re.fullmatch("[0-9a-f]{32}", h) for h in hosts
    ):
        raise ValueError("设备主机列表无效")
    status = state.get("status")
    if isinstance(status, dict):
        info = {
            k: status[k]
            for k in (
                "city",
                "time",
                "host",
                "stale",
                "synced",
                "temp_c",
                "condition",
                "wind",
                "high_c",
                "low_c",
                "humidity",
            )
            if isinstance(status.get(k), (str, int, float))
        }
        for name, count in (("hours", 6), ("days", 7)):
            parts = status.get(name)
            if isinstance(parts, list):
                info[name] = [
                    {
                        k: v
                        for k, v in row.items()
                        if k in ("label", "sky", "high", "low", "value") and isinstance(v, str)
                    }
                    if isinstance(row, dict)
                    else {}
                    for row in parts[:count]
                ]
        state["status"] = info
    else:
        state.pop("status", None)
    return state


class Fleet:
    """在线地址须通过认证读回后才可替代上次连接。设备各自串行处理命令。"""

    def __init__(self, config):
        self.config = config
        self.local = config.data
        self.lock = threading.RLock()
        self.nodes = {}
        self._locks = {}
        self._checking = set()
        self.workers = ThreadPoolExecutor(4, thread_name_prefix="desk-device")
        for device, info in self.local["devices"].items():
            self.nodes[device] = {
                "id": device,
                "kind": info["kind"],
                "ip": info["ip"],
                "model": "ET700" if info["kind"] == "et" else "Pico W",
                "name": info.get("name", ""),
                "seen": 0,
                "paired": True,
                "caps": [],
            }

    def view(self):
        with self.lock:
            now = time.monotonic()
            self.nodes = {
                k: v for k, v in self.nodes.items() if v.get("paired") or now - v["seen"] < 120
            }
            return [
                dict(v, online=bool(v["seen"]) and now - v["seen"] < TTL)
                for v in self.nodes.values()
            ]

    def notice(self, found):
        if not found:
            return
        device = found["id"]
        now = time.monotonic()
        with self.lock:
            old = self.nodes.get(device)
            if not old or not old.get("paired"):
                if old or len(self.nodes) < 64:
                    self.nodes[device] = dict(found, seen=now, paired=False, caps=[])
                return
            if device in self._checking or (
                old["ip"] == found["ip"] and old["seen"] and now - old["seen"] < 12
            ):
                return
            self._checking.add(device)
        self.workers.submit(self._check, device, found["ip"])

    def _check(self, device, ip):
        try:
            self.command({"op": "get", "device": device}, probe_ip=ip)
        except (ValueError, OSError):
            pass
        finally:
            with self.lock:
                self._checking.discard(device)

    def _accept(self, node, reply, token):
        state = _state(reply, node["kind"])
        if not re.fullmatch("[0-9a-fA-F]{64}", token):
            raise ValueError("配对凭据格式无效")
        identity = node["id"]
        saved = {
            "token": token,
            "ip": node["ip"],
            "kind": node["kind"],
            "name": state.get("name", ""),
        }
        with self.lock:
            if self.local["devices"].get(identity) != saved:
                self.local["devices"][identity] = saved
                self.config.save()
            self.nodes[identity] = dict(node, **state, seen=time.monotonic(), paired=True)

    def command(self, request, probe_ip=None):
        """写入使用窗口预览时的版本号。冲突只读回，不自动覆盖。"""
        device = request.get("device")
        with self.lock:
            if device not in self.nodes:
                raise ValueError("未找到目标设备")
            gate = self._locks.setdefault(device, threading.Lock())
        with gate:
            return self._perform(device, request, probe_ip)

    def _perform(self, device, request, probe_ip):
        with self.lock:
            if device not in self.nodes:
                raise ValueError("设备已被移除")
            node = dict(self.nodes[device])
            info = self.local["devices"].get(device, {})
        host = self.local["host"]
        token = info.get("token", "")
        op = request["op"]
        if op == "forget":
            with self.lock:
                self.local["devices"].pop(device, None)
                self.nodes.pop(device, None)
                self.config.save()
            return "已移除本机记录，设备端授权需另行撤销"
        if op != "get" and (not node["seen"] or time.monotonic() - node["seen"] >= TTL):
            raise ValueError("设备不在线，未保存待执行的修改")
        ip = node["ip"] = probe_ip or node["ip"]
        pico = node["kind"] == "pico"
        transact = desk_protocol.request if pico else et700.request

        def call(payload):
            return transact(ip, device, host, token, payload)

        if op in ("begin", "pair") and token:
            raise ValueError("已配对的设备请先读取配置")
        if op == "begin":
            if pico:
                desk_protocol.begin_pair(ip, device, host)
                return "请查看 Pico W 屏幕上的临时配对码"
            return "请在 ET700 长按「返回」1.5 秒，输入屏幕上的临时配对码"
        if op == "pair":
            code = request.get("code", "")
            if not re.fullmatch(r"[0-9]{6}", code):
                raise ValueError("需要六位数字配对码")
            if pico:
                token, reply = desk_protocol.pair(
                    ip, device, host, code, self.local["host_name"]
                )
            else:
                reply = call(
                    {"cmd": "pair", "code": code, "host_name": self.local["host_name"]}
                )
                token = reply.get("token", "")
            self._accept(node, reply, token)
            return "设备已配对，已读取配置"
        if not token:
            raise ValueError("请先配对")
        if op == "get":
            self._accept(node, call({"cmd": "get"}), token)
            return "已读取设备配置"
        if op == "shot" and not pico and "shot" in node["caps"]:
            image = call({"cmd": "shot"})
            return {
                "frame": base64.b64encode(image).decode("ascii"),
                "at": int(time.time()),
                "id": device,
            }
        if request.get("revision") != node["revision"]:
            raise ValueError(ERRORS["conflict"])
        payload = {"cmd": op, "revision": node["revision"]}
        if op == "set":
            values = request.get("values", {})
            fields = {"theme", "brightness", "hosts", "manual", "name"}
            if not isinstance(values, dict) or not values or not set(values) <= fields:
                raise ValueError("未提供有效的修改")
            for key in values:
                if ("hosts" if key == "manual" else key) not in node["caps"]:
                    raise ValueError("当前设备不支持此功能")
            if "theme" in values and values["theme"] not in list("ABCDE" if pico else "ABCD"):
                raise ValueError("此机型不支持该主题")
            if "name" in values:
                name = values["name"]
                if (
                    not isinstance(name, str)
                    or not name.strip()
                    or len(name.encode()) > (24 if pico else 96)
                ):
                    raise ValueError("名称不能为空，Pico W 最多 24 字节，ET700 最多 96 字节")
            payload.update(values)
        elif op == "wifi" and "wifi" in node["caps"]:
            from .wifi import credentials

            payload.update(credentials(request))
            if not pico and any(c in payload["psk"] for c in ' "\\'):
                raise ValueError("ET700 的密码不能包含空格、引号或反斜杠")
        elif op == "revoke" and "revoke" in node["caps"]:
            payload["target"] = request["target"]
        else:
            raise ValueError("当前固件未提供该能力")
        missing_ack = False
        try:
            reply = call(payload)
            if op == "wifi" and not pico and reply.get("pending") is not True:
                raise ValueError("设备未确认试连请求")
        except TimeoutError:
            if not pico or op != "set":
                raise
            # 写入可能已落盘。只读回状态，不重复发送修改。
            missing_ack = True
        except ValueError as exc:
            if str(exc) == "conflict":
                self._accept(node, call({"cmd": "get"}), token)
            raise
        if op == "wifi":
            with self.lock:
                self.nodes[device]["seen"] = 0
            return "已请求试连，等待同一设备重新上线"
        if op == "revoke" and request["target"] == host:
            return self._perform(device, {"op": "forget"}, None)
        try:
            updated = call({"cmd": "get"})
        except TimeoutError as exc:
            if pico and op == "set":
                raise ValueError("写后读回超时，保存结果未确认，请先读取配置") from exc
            raise
        self._accept(node, updated, token)
        if missing_ack and updated["revision"] != node["revision"] + 1:
            raise ValueError("未收到保存回执，已读回当前配置，请核对后再操作")
        if op == "set" and any(updated.get(k) != v for k, v in values.items()):
            raise ValueError("写后读回不一致，请核对设备状态")
        return "设备已保存，读回校验通过"

    def close(self):
        self.workers.shutdown(wait=True, cancel_futures=True)
