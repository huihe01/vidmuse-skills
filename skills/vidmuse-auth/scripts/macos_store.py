"""只访问 VidMuse CLI 的 STG 通用密码项，不经过子进程或命令行参数。"""

import ctypes as c
import sys
from contextlib import contextmanager

SERVICE = b"com.huihe.vidmuse.cli.stg"
ACCOUNT = b"active-session"
NOT_FOUND = -25300


def check(status):
    if status:
        raise ValueError(f"无法访问 macOS 钥匙串（{status}），请检查钥匙串是否解锁及访问授权")


@contextmanager
def item():
    if sys.platform != "darwin":
        raise ValueError("当前版本需要 macOS 钥匙串")
    sec = c.CDLL("/System/Library/Frameworks/Security.framework/Security")
    cf = c.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    ptr, size, string = c.c_void_p, c.c_uint32, c.c_char_p
    key_types = [ptr, size, string, size, string]
    sec.SecKeychainFindGenericPassword.argtypes = key_types + [
        c.POINTER(size), c.POINTER(ptr), c.POINTER(ptr)]
    sec.SecKeychainAddGenericPassword.argtypes = key_types + [size, string, c.POINTER(ptr)]
    sec.SecKeychainItemModifyAttributesAndData.argtypes = [ptr, ptr, size, string]
    sec.SecKeychainItemDelete.argtypes = [ptr]
    sec.SecKeychainItemFreeContent.argtypes = [ptr, ptr]
    cf.CFRelease.argtypes = [ptr]
    cf.CFRelease.restype = None
    key = (None, len(SERVICE), SERVICE, len(ACCOUNT), ACCOUNT)
    ref, data, length = ptr(), ptr(), size()
    status = sec.SecKeychainFindGenericPassword(
        *key, c.byref(length), c.byref(data), c.byref(ref))
    if status != NOT_FOUND:
        check(status)
    try:
        yield sec, key, ref, c.string_at(data, length.value) if data else None
    finally:
        if data:
            sec.SecKeychainItemFreeContent(None, data)
        if ref:
            cf.CFRelease(ref)


def read():
    with item() as (_, _, _, value):
        return value


def write(value):
    with item() as (sec, key, ref, _):
        if ref:
            check(sec.SecKeychainItemModifyAttributesAndData(ref, None, len(value), value))
        else:
            check(sec.SecKeychainAddGenericPassword(*key, len(value), value, None))


def delete():
    with item() as (sec, _, ref, _):
        if ref:
            check(sec.SecKeychainItemDelete(ref))
