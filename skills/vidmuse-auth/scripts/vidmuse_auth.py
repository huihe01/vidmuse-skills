"""VidMuse STG 会话。访问令牌仅在进程内使用。"""

import fcntl
import http.client
import json
import os
from contextlib import contextmanager
from pathlib import Path

import macos_store

HOST = "vidmuse-api-stg.huiheoa.com"
PORT = 9100
LOGIN_REQUIRED = "请先在本机终端运行 vidmuse-auth/scripts/auth.py login 登录 STG"


@contextmanager
def locked():
    # 多个 Skill 并行调用时，避免续期覆盖新登录或恢复已退出的会话。
    folder = Path.home() / "Library" / "Caches" / "com.huihe.vidmuse.cli.stg"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(folder / "session.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def request(action, payload=None, access=None):
    headers = {"Content-Type": "application/json"}
    if access:
        headers["Authorization"] = "Bearer " + access
    body = json.dumps(payload).encode() if payload is not None else None
    conn = http.client.HTTPSConnection(HOST, PORT, timeout=20)
    try:
        conn.request("GET" if body is None else "POST", "/api/v1/auth/" + action, body, headers)
        response = conn.getresponse()
        if response.status == 401:
            if action == "login":
                raise ValueError("STG 登录失败，请检查邮箱、密码和企业成员状态")
            raise ValueError("STG 会话已失效。" + LOGIN_REQUIRED)
        if response.status != 200:
            raise ValueError(f"STG 认证接口 {action} 返回 HTTP {response.status}")
        result = json.loads(response.read(1024 * 1024))
    except (OSError, http.client.HTTPException) as exc:
        raise ValueError("STG 认证连接失败，请检查网络和系统证书") from exc
    finally:
        conn.close()
    if not isinstance(result, dict):
        raise ValueError("STG 认证响应格式异常")
    return result


def require(obj, *fields):
    if not isinstance(obj, dict) or not all(
        isinstance(obj.get(k), str) and obj[k].strip() for k in fields
    ):
        raise ValueError("STG 会话字段不完整，请核对服务版本或重新登录")


def save(result):
    require(result, "token", "session_id", "refreshToken")
    session = {k: result[k] for k in ("session_id", "refreshToken")}
    macos_store.write(json.dumps(session).encode())


def login(username, password, choose):
    if not username or not password:
        raise ValueError("邮箱和密码不能为空")
    form = {"username": username, "password": password, "remember": False}
    result = request("login", form)
    if "tenants" in result:
        tenants = result["tenants"]
        if not isinstance(tenants, list) or not tenants:
            raise ValueError("没有可选企业")
        for tenant in tenants:
            require(tenant, "id", "name")
        index = choose(tenants)
        if not 0 <= index < len(tenants):
            raise ValueError("企业编号无效")
        form["tenant_id"] = tenants[index]["id"]
        result = request("login", form)
    user = identity(result)
    if form.get("tenant_id", user["tenant"]["id"]) != user["tenant"]["id"]:
        raise ValueError("返回的企业与选择不一致")
    with locked():
        save(result)
    return user


def identity(result):
    user = result.get("user")
    require(user, "username", "user_id")
    require(user.get("tenant"), "id", "name")
    return user


def access_token(*, active=False):
    with locked():
        raw = macos_store.read()
        if not raw:
            raise ValueError(LOGIN_REQUIRED)
        session = json.loads(raw)
        require(session, "session_id", "refreshToken")
        payload = {k: session[k] for k in ("session_id", "refreshToken")}
        result = request("activity" if active else "refresh", payload)
        require(result, "token", "session_id")
        if result["session_id"] != session["session_id"]:
            raise ValueError("STG 会话发生变化，请重新登录")
        if active or result.get("refreshToken"):
            save(result)
        return result["token"]


def status():
    return identity(request("me", access=access_token()))


def logout():
    with locked():
        macos_store.delete()
