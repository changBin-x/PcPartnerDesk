"""ET700 管理通道。首次以屏幕码确认，后续固定设备证书指纹。"""

import hashlib
import hmac
import json
import socket
import ssl


def request(ip, device, host, token, command, port=38701):
    """先核对自签证书的 DER 哈希，再发送授权数据。单帧单独读取。"""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    with (
        socket.create_connection((ip, port), timeout=6) as link,
        context.wrap_socket(link) as tls,
    ):
        digest = hashlib.sha256(tls.getpeercert(binary_form=True)).hexdigest()
        if not hmac.compare_digest(device, digest):
            raise ValueError("设备证书与已选设备不符，请重新发现")
        data = dict(command, id=device, host=host)
        if token:
            data["token"] = token
        tls.sendall(
            json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
        )
        with tls.makefile("rb") as stream:
            line = stream.readline(16385)
            if not line.endswith(b"\n") or len(line) > 16384:
                raise ValueError("设备应答不完整")
            reply = json.loads(line)
            if not isinstance(reply, dict) or reply.get("ok") is not True:
                raise ValueError(
                    reply.get("error", "设备拒绝请求")
                    if isinstance(reply, dict)
                    else "设备应答格式错误"
                )
            if reply.get("id") != device:
                raise ValueError("设备身份变化")
            if command["cmd"] == "shot":
                if reply.get("size") != 800 * 480 * 2 or reply.get("format") != "rgb565":
                    raise ValueError("屏幕帧格式不符")
                image = stream.read(reply["size"])
                if len(image) != reply["size"]:
                    raise ValueError("屏幕帧未收全")
                return image
            return reply
