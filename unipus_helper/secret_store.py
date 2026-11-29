"""Protect the PTA password for the current Windows user with DPAPI."""

from __future__ import annotations

import base64
import binascii
import ctypes
import sys
from ctypes import wintypes


PREFIX = "dpapi:"
CRYPTPROTECT_UI_FORBIDDEN = 0x1


class DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.c_void_p)]


def _crypt(raw: bytes, *, decrypt: bool) -> bytes:
    if sys.platform != "win32":
        raise OSError("PTA 密码保护需要 Windows。")
    source_buffer = ctypes.create_string_buffer(raw)
    source = DataBlob(len(raw), ctypes.cast(source_buffer, ctypes.c_void_p))
    result = DataBlob()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    if decrypt:
        operation = crypt32.CryptUnprotectData
        operation.argtypes = [ctypes.POINTER(DataBlob), ctypes.c_void_p, ctypes.c_void_p,
                              ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
                              ctypes.POINTER(DataBlob)]
        arguments = (ctypes.byref(source), None, None, None, None,
                     CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(result))
    else:
        operation = crypt32.CryptProtectData
        operation.argtypes = [ctypes.POINTER(DataBlob), wintypes.LPCWSTR, ctypes.c_void_p,
                              ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
                              ctypes.POINTER(DataBlob)]
        arguments = (ctypes.byref(source), "UniCampusHelper PTA password", None, None, None,
                     CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(result))
    operation.restype = wintypes.BOOL
    if not operation(*arguments):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree.restype = ctypes.c_void_p
        kernel32.LocalFree(result.pbData)


def protect_pta_password(password: str) -> str:
    if not password:
        return ""
    protected = _crypt(password.encode("utf-8"), decrypt=False)
    return PREFIX + base64.b64encode(protected).decode("ascii")


def unprotect_pta_password(value: str) -> str:
    if not value:
        return ""
    if not value.startswith(PREFIX):
        raise ValueError("PTA 密码未加密，请在程序设置中重新保存。")
    try:
        protected = base64.b64decode(value[len(PREFIX):], validate=True)
        return _crypt(protected, decrypt=True).decode("utf-8")
    except (ValueError, binascii.Error, UnicodeDecodeError, OSError) as exc:
        raise ValueError("PTA 密码无法解密，请在程序设置中重新保存。") from exc
