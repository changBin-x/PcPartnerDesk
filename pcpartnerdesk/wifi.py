"""Desk 配网后端。只在用户确认后短暂切网，串口按 USB 身份和协议双重检查。"""

import http.client
import json
import locale
import os
import re
import socket
import subprocess
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlencode
from xml.sax.saxutils import escape

import psutil
import serial
from serial.tools import list_ports

_GATEWAY = "192.168.4.1"
_ET = "UsefulPanel-ET700"
_PICO = re.compile(r"桌面伴侣-[0-9a-fA-F]{4}")
_WINDOWS = os.name == "nt"
_SWITCH = threading.Lock()


def credentials(request: dict) -> dict:
    """按网络帧字节数检查。保留有效的前后空格，错误消息不插入用户输入。"""
    ssid = request.get("ssid")
    psk = request.get("psk", "")
    if not isinstance(ssid, str) or not isinstance(psk, str):
        raise ValueError("网络名称和密码必须是文本")  # noqa: TRY004 统一 IPC 校验错误
    if any(ord(ch) < 32 or ord(ch) == 127 or 0xD800 <= ord(ch) <= 0xDFFF for ch in ssid + psk):
        raise ValueError("网络名称或密码包含无效字符")
    if not 1 <= len(ssid.encode()) <= 32:
        raise ValueError("网络名称须为 1–32 字节")
    if psk and not 8 <= len(psk.encode()) <= 63:
        raise ValueError("密码须为 8–63 字节，开放网络留空")
    return {"ssid": ssid, "psk": psk}


def _ports():
    return sorted(
        {
            p.device
            for p in list_ports.comports()
            # ACM 编号随枚举变化。原厂桥接器为 1a86:55d3，永远不会通过 Pico 的 VID 筛选。
            if p.vid == 0x2E8A and p.device
        }
    )


def _run(*args: str, data: bytes | None = None) -> str:
    """口令仅可经 stdin 或专用临时文件传入。禁止在异常中包含进程输出。"""
    proc = subprocess.run(
        list(args),
        input=data,
        capture_output=True,
        timeout=25,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        env=None if _WINDOWS else {**os.environ, "LC_ALL": "C.UTF-8"},
    )
    if proc.returncode:
        raise OSError("系统无线网络命令失败")
    try:
        return proc.stdout.decode("utf-8")
    except UnicodeDecodeError:
        return proc.stdout.decode(
            "oem" if os.name == "nt" else locale.getpreferredencoding(), "replace"
        )


def _scan() -> dict[str, bool]:
    """返回名称及是否为开放网络。未识别的热点按加密处理。"""
    result = {}
    if _WINDOWS:
        name = ""
        for line in _run("netsh", "wlan", "show", "networks", "mode=bssid").splitlines():
            found = re.match(r"^\s*SSID\s+\d+\s*[:：]\s*(.*)", line, flags=re.IGNORECASE)
            if found:
                name = found[1]
                if name:
                    result.setdefault(name, False)
            elif name and re.match(
                r"^\s*(Authentication|身份验证|认证)\s*[:：]\s*(Open|开放式|开放)\s*$",
                line,
                re.IGNORECASE,
            ):
                result[name] = True
    else:
        rows = _run("nmcli", "-t", "-e", "no", "-f", "SSID,SECURITY", "device", "wifi", "list")
        for line in rows.splitlines():
            name, sep, security = line.rpartition(":")
            if sep and name:
                result[name] = security in ("", "--")
    return result


def networks() -> dict:
    """扫描时不打开串口，也不改变当前连接。没有无线网卡时保留 USB 选项。"""
    try:
        names = sorted(_scan())
    except (OSError, subprocess.SubprocessError):
        names = []
    try:
        ports = _ports()
    except OSError:
        ports = []
    aps = [s for s in names if s == _ET or _PICO.fullmatch(s)]
    return {"ssids": [s for s in names if s not in aps], "ports": ports, "aps": aps}


def _payload(data: dict) -> bytes:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()


def _ack(result):
    if (
        not isinstance(result, dict)
        or result.get("prv") != "ack"
        or result.get("cmd") != "set_wifi"
        or result.get("status") != "connecting"
    ):
        raise ValueError("Pico W 未接受请求，请检查六位码、无线网络和设备状态")


def _serial_command(link, body: dict):
    link.write(_payload(body) + b"\n")
    link.flush()
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        line = link.read_until(b"\n", size=1024)
        if line.startswith(b"@PRV:") and line.endswith(b"\n"):
            return json.loads(line[5:])
    raise ValueError("未收到 Pico W 应答，请检查 USB 连接")


def _usb(port: str, params: dict):
    if not port or port not in _ports():
        raise ValueError("请选择已识别的 Pico W 串口")
    with serial.Serial(port, baudrate=115200, timeout=0.5, write_timeout=2) as link:
        link.reset_input_buffer()
        info = _serial_command(link, {"prv": "info"})
        if (
            not isinstance(info, dict)
            or info.get("prv") != "info"
            or type(info.get("cmdset")) is not int
            or info["cmdset"] < 3
            or not isinstance(info.get("fw"), str)
            or not info["fw"]
        ):
            raise ValueError("需要支持指令集 3 或更高版本的 Pico W 固件，未写入网络")
        _ack(_serial_command(link, {"prv": "set_wifi", **params}))


def _win_status():
    data = _run("netsh", "wlan", "show", "interfaces")
    rows = []
    for line in data.splitlines():
        key, sep, value = line.strip().partition(":")
        if not sep:
            continue
        field = key.strip().casefold()
        if field in {"name", "名称", "接口名称"}:
            rows.append([value.strip(), "", ""])
        if rows and field in {"profile", "配置文件"}:
            rows[-1][1] = value.strip()
        if rows and field == "ssid":
            rows[-1][2] = value.strip()
    return rows


def _linux_status():
    rows = _run(
        "nmcli", "-t", "-e", "no", "-f", "DEVICE,TYPE,STATE,CON-UUID", "device", "status"
    )
    result = []
    for line in rows.splitlines():
        fields = line.split(":")
        if (
            len(fields) == 4
            and fields[1] == "wifi"
            and fields[2] in {"connected", "disconnected"}
        ):
            dev, _, status, previous = fields
            if status == "connected" and previous in {"", "--"}:
                raise ValueError("无法确认原无线网络，未切换连接")
            result.append((dev, previous if status == "connected" else "", ""))
    return result


def _win_add(interface: str, profile: str, ap: str, passphrase: str):
    """netsh 以当前用户身份导入临时配置，导入后立即删除明文 XML。"""
    security = (
        (
            "<authEncryption><authentication>WPA2PSK</authentication>"
            "<encryption>AES</encryption><useOneX>false</useOneX></authEncryption>"
            "<sharedKey><keyType>passPhrase</keyType><protected>false</protected>"
            f"<keyMaterial>{escape(passphrase)}</keyMaterial></sharedKey>"
        )
        if passphrase
        else (
            "<authEncryption><authentication>open</authentication>"
            "<encryption>none</encryption><useOneX>false</useOneX></authEncryption>"
        )
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">'
        f"<name>{profile}</name><SSIDConfig><SSID><hex>{ap.encode().hex().upper()}</hex>"
        f"<name>{escape(ap)}</name></SSID></SSIDConfig><connectionType>ESS</connectionType>"
        f"<connectionMode>manual</connectionMode><MSM><security>{security}</security>"
        "</MSM></WLANProfile>"
    )
    with tempfile.TemporaryDirectory(prefix="pcpartner-") as folder:
        path = Path(folder, "wlan.xml")
        path.write_text(xml, encoding="utf-8")
        _run(
            "netsh",
            "wlan",
            "add",
            "profile",
            f"filename={path}",
            f"interface={interface}",
            "user=current",
        )


def _connect(dev, name, ap, passphrase):
    if _WINDOWS:
        _win_add(dev, name, ap, passphrase)
        _run("netsh", "wlan", "connect", f"name={name}", f"ssid={ap}", f"interface={dev}")
    else:
        # 临时 NetworkManager 配置不落盘。密码仅经 stdin 交给 nmcli。
        security = (
            ["wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk-flags", "2"] if passphrase else []
        )
        _run(
            "nmcli",
            "connection",
            "add",
            "type",
            "wifi",
            "ifname",
            dev,
            "con-name",
            name,
            "autoconnect",
            "no",
            "save",
            "no",
            "ssid",
            ap,
            "ipv4.never-default",
            "yes",
            *security,
        )
        password = ["passwd-file", "/dev/stdin"] if passphrase else []
        data = f"802-11-wireless-security.psk:{passphrase}\n".encode() if passphrase else None
        _run(
            "nmcli",
            "-w",
            "16",
            "connection",
            "up",
            "id",
            name,
            "ifname",
            dev,
            *password,
            data=data,
        )


def _wait_route(dev, ap):
    """只从选定的热点网卡发送。原网络同为 192.168.4.x 时避免发往旧网关。"""
    for _ in range(20):
        if _WINDOWS:
            current = any(d == dev and name == ap for d, _, name in _win_status())
        else:
            current = (
                f"yes:{ap}"
                in _run(
                    "nmcli",
                    "-t",
                    "-e",
                    "no",
                    "-f",
                    "ACTIVE,SSID",
                    "device",
                    "wifi",
                    "list",
                    "ifname",
                    dev,
                    "--rescan",
                    "no",
                ).splitlines()
            )
        if current:
            addresses = psutil.net_if_addrs().get(dev, ())
            for item in addresses:
                if (
                    item.family == socket.AF_INET
                    and item.address.startswith("192.168.4.")
                    and item.address != _GATEWAY
                ):
                    return item.address
        time.sleep(0.45)
    raise ValueError("未连接选定的设备热点，未发送家庭网络信息")


def _restore(dev, name, previous):
    try:
        if _WINDOWS:
            _run("netsh", "wlan", "delete", "profile", f"name={name}", f"interface={dev}")
        else:
            _run("nmcli", "connection", "delete", "id", name)
    finally:
        if previous:
            if _WINDOWS:
                _run("netsh", "wlan", "connect", f"name={previous}", f"interface={dev}")
                for _ in range(20):
                    if any(d == dev and p == previous and s for d, p, s in _win_status()):
                        break
                    time.sleep(0.45)
                else:
                    raise OSError("未能确认原网络")
            else:
                _run("nmcli", "-w", "16", "connection", "up", "uuid", previous, "ifname", dev)


@contextmanager
def _temporary(ap, passphrase):
    rows = _win_status() if _WINDOWS else _linux_status()
    if not rows:
        raise ValueError("没有可用的无线网卡，请改用手机扫码或 Pico W 的 USB 配网")
    dev, previous, current = max(rows, key=lambda row: bool(row[1]))
    if current == ap:
        yield _wait_route(dev, ap)
        return
    if current and not previous:
        raise ValueError("无法确认原无线网络，未切换连接")
    name = "PcPartner-" + uuid.uuid4().hex[:12]
    try:
        _connect(dev, name, ap, passphrase)
        yield _wait_route(dev, ap)
    finally:
        try:
            _restore(dev, name, previous)
        except (OSError, subprocess.SubprocessError):
            raise ValueError("请检查并手动恢复电脑原网络，确认设备屏幕上的连接结果") from None


def _post_et(source, params):
    # 固定网关直连，禁用系统代理、跳转和自动重试。
    conn = http.client.HTTPConnection(_GATEWAY, 80, timeout=8, source_address=(source, 0))
    try:
        conn.request(
            "POST",
            "/connect",
            body=urlencode(params).encode(),
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "X-Requested-With": "fetch",
            },
        )
        response = conn.getresponse()
        if response.status != 200 or response.read(32).strip() != b"OK":
            raise ValueError("ET700 未接受配网请求，请核对名称和密码格式")
    finally:
        conn.close()


def _post_pico(source, params, otp):
    packet = _payload(dict(prv="set_wifi", otp=otp, **params))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((source, 0))
        sock.settimeout(5)
        sock.connect((_GATEWAY, 8765))
        sock.send(packet)
        _ack(json.loads(sock.recv(1024)))


def provision(request: dict) -> str:
    """等待设备确认已启动试连，返回后上层按稳定身份重新发现。"""
    if request.get("confirmed") is not True:
        raise ValueError("请确认目标设备及临时切网风险后再配网")
    params = credentials(request)
    method = request.get("method")
    if not _SWITCH.acquire(False):
        raise ValueError("已有配网任务正在运行")
    try:
        if method == "usb":
            _usb(request.get("port"), params)
        elif method in ("pico_ap", "et_ap"):
            ap = request.get("ap")
            otp = request.get("otp", "")
            pico = method == "pico_ap"
            if not isinstance(ap, str) or not (_PICO.fullmatch(ap) if pico else ap == _ET):
                raise ValueError("请选择目标型号对应的热点")
            if pico and (not isinstance(otp, str) or not re.fullmatch("[0-9]{6}", otp)):
                raise ValueError("请输入 Pico W 屏幕上的六位码")
            if not pico and any(c in params["psk"] for c in ' "\\'):
                raise ValueError("ET700 的密码不能包含空格、引号或反斜杠")
            scanned = _scan()
            if ap not in scanned:
                raise ValueError("找不到选定热点，请靠近设备后重新扫描")
            with _temporary(ap, "PW" + otp if pico and not scanned[ap] else "") as source:
                if pico:
                    _post_pico(source, params, otp)
                else:
                    _post_et(source, params)
        else:
            raise ValueError("不支持此配网方式")
    except (
        OSError,
        subprocess.SubprocessError,
        http.client.HTTPException,
        UnicodeError,
        json.JSONDecodeError,
        psutil.Error,
    ):
        raise ValueError("未能确认配网结果，请检查设备屏幕和电脑网络") from None
    finally:
        _SWITCH.release()
    return "设备已受理试连，请等待重新发现，首次连接还需配对"
