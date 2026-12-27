# -*- coding: utf-8 -*-
"""三命合参 · 进程内排盘引擎（纯标准库）。

把 `scripts/sanming.py` 当模块加载一次，之后每次排盘都在当前进程内调用它的
`main(argv)`，用 StringIO 捕获 stdout / stderr：

- 不再为每次请求派生 Python 子进程，冻结后也不再重新拉起 exe / 解包临时目录；
- 返回语义与原来的子进程调用一致：`(ok, stdout, stderr)`，argparse 报错（SystemExit 2）
  也转换成 `ok=False` 并把报错文本放进 stderr；
- sanming 是纯计算、无全局可变状态，但 `redirect_stdout` 是进程级全局状态，所以用一把
  可重入锁把调用串行化（单次排盘为毫秒级）。
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import sys
import threading
import traceback
from pathlib import Path

_LOCK = threading.RLock()
_MODULE = None
_LOADED_FROM: str | None = None


def _load(sanming_path: Path):
    """按文件路径加载 scripts/sanming.py（模块名独立，避免与测试里的 `import sanming` 冲突）。"""
    global _MODULE, _LOADED_FROM
    key = str(sanming_path)
    if _MODULE is not None and _LOADED_FROM == key:
        return _MODULE
    lib_dir = str(sanming_path.parent / "lib")
    if lib_dir not in sys.path:
        sys.path.insert(0, lib_dir)
    spec = importlib.util.spec_from_file_location("sanming_engine", key)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载技能脚本：{key}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _MODULE, _LOADED_FROM = module, key
    return module


def reset() -> None:
    """丢弃已加载的模块（测试或切换 SANMING 路径时用）。"""
    global _MODULE, _LOADED_FROM
    with _LOCK:
        _MODULE = None
        _LOADED_FROM = None


def run(sanming_path: Path, args: list[str], timeout: int = 90) -> tuple[bool, str, str]:
    """在进程内运行 sanming 的一个子命令，返回 `(ok, stdout, stderr)`。

    `timeout` 仅为保持旧调用签名：脚本是纯计算、不做阻塞 I/O，进程内无需强杀。
    """
    if not sanming_path.exists():
        return False, "", (
            f"找不到技能脚本：{sanming_path}"
            "（请把 web/ 放在技能仓库内，或把仓库克隆到 web 的上一级 repo/bazi-ziwei，"
            "或设置环境变量 SANMING_DIR）"
        )
    with _LOCK:
        try:
            module = _load(sanming_path)
        except BaseException:  # noqa: BLE001 - 加载期任何异常都转成排盘错误
            return False, "", traceback.format_exc()

        out_buf, err_buf = io.StringIO(), io.StringIO()
        code: int | str = 0
        try:
            with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
                try:
                    module.main(list(args))
                except SystemExit as exc:
                    code = exc.code if exc.code is not None else 0
                    if not isinstance(code, int) and code != 0:
                        print(str(code), file=sys.stderr)
                        code = 1
        except BaseException:  # noqa: BLE001 - 与子进程模式一致：异常落到 stderr，ok=False
            err_buf.write(traceback.format_exc())
            code = 1

        out, err = out_buf.getvalue(), err_buf.getvalue()
        ok = code in (0, None)
        if not ok and not err.strip():
            err = f"排盘脚本异常退出（返回码 {code}）"
        return ok, out, err
