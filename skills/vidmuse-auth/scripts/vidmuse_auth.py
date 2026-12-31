"""VidMuse STG 会话。访问令牌仅在进程内使用。"""

import fcntl
import http.client
import json
import os
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

import macos_store

HOST = "vidmuse-api-stg.huiheoa.com"
PORT = 9100
LOGIN_REQUIRED = "请通过 vidmuse-auth 登录 STG"
LOGIN_TIMEOUT = 300
LOGIN_COMMAND = Path(__file__).resolve().parents[1] / "登录.command"


class LoginRequired(ValueError):
    """Only missing credentials and authentication 401s trigger interactive login."""


@contextmanager
def locked():
    # 多个 Skill 并行调用时，避免续期覆盖新登录或恢复已退出的会话。
    folder = Path.home() / "Library" / "Caches" / "com.huihe.vidmuse.cli.stg"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(folder / "session.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield folder / "login.pending"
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
            raise LoginRequired("STG 会话已失效。" + LOGIN_REQUIRED)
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


def login(username, password, choose, *, attempt=None):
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
    with locked() as path:
        if attempt and _pending(path) != attempt:
            raise ValueError("此登录窗口已失效，请使用最新的登录窗口")
        save(result)
    return user


def identity(result):
    user = result.get("user")
    require(user, "username", "user_id")
    require(user.get("tenant"), "id", "name")
    return user


def _refresh(active):
    raw = macos_store.read()
    if not raw:
        raise LoginRequired(LOGIN_REQUIRED)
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


def _pending(path):
    try:
        return path.read_text(encoding="ascii")
    except FileNotFoundError:
        return None


@contextmanager
def login_attempt():
    # Only the terminal that started for this attempt can release its waiters.
    with locked() as path:
        attempt = _pending(path)
    try:
        yield attempt
    finally:
        if attempt:
            with locked() as path:
                if _pending(path) == attempt:
                    path.unlink()


def _launch():
    try:
        subprocess.run(["/usr/bin/open", "-a", "Terminal", str(LOGIN_COMMAND)],
                       check=True, timeout=10)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"无法打开终端，请双击 {LOGIN_COMMAND} 登录后重试") from exc


def access_token(*, active=False, interactive=True):
    with locked() as path:
        try:
            return _refresh(active)
        except LoginRequired:
            if not interactive:
                raise
        attempt = _pending(path)
        if not attempt or time.time() - path.stat().st_mtime >= LOGIN_TIMEOUT:
            attempt = uuid.uuid4().hex
            temp = path.with_name(attempt)
            with temp.open("x", encoding="ascii") as marker:
                marker.write(attempt)
            temp.replace(path)
            try:
                _launch()
            except ValueError:
                path.unlink()
                raise
        remaining = LOGIN_TIMEOUT - max(0, time.time() - path.stat().st_mtime)

    # Release the session lock while Terminal writes to Keychain. The marker
    # contains only a random attempt ID, never credentials or a login result.
    print("请在弹出的终端登录 VidMuse STG 并选择企业，完成后将自动继续。",
          file=sys.stderr, flush=True)
    deadline = time.monotonic() + remaining
    while _pending(path) == attempt:
        if time.monotonic() >= deadline:
            raise ValueError("等待登录超时，任务已停止。请完成终端登录后重试")
        time.sleep(0.5)
    with locked():
        try:
            return _refresh(active)
        except LoginRequired as exc:
            raise ValueError("登录未完成或会话无效，任务已停止，请重试") from exc


def status(*, interactive=False):
    return identity(request("me", access=access_token(interactive=interactive)))


def logout():
    with locked() as path:
        macos_store.delete()
        path.unlink(missing_ok=True)
