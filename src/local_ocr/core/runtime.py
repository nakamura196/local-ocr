"""取得とサーバの起動・停止。画面から呼ばれる側で、Flet には依存しない。"""

from __future__ import annotations

import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from collections.abc import Callable
from pathlib import Path

from . import assets, bridge, bundled, child, fetch, prefs
from .assets import Asset
from .fetch import Progress

DEFAULT_PORT = 8080


class Runtime:
    """取得済みかを見て、llama-server を起動・停止する。

    **どの GGUF を、どのポートで動かすかは持たない。** PaddleOCR-VL と Yigdzin は
    別のモデル・別のポートで、2 つ同時に立てられる必要がある(`engines/paddle_vl.py`
    と `engines/yigdzin.py` が、それぞれ自分の `Runtime` を作って渡す)。ここは
    起動・停止・ヘルスチェックという、モデルによらない部分だけを持つ。
    """

    def __init__(
        self,
        *,
        model_path: Path,
        mmproj_path: Path,
        missing: Callable[[], list[Asset]],
        port_pref_key: str = "port",
        default_port: int = DEFAULT_PORT,
        extra_args: tuple[str, ...] = (),
    ) -> None:
        self._model_path = model_path
        self._mmproj_path = mmproj_path
        self._missing = missing
        self._port_pref_key = port_pref_key
        self._default_port = default_port
        self._extra_args = extra_args
        self._proc: subprocess.Popen[str] | None = None
        # 同じポートで既に動いているものを借りているか。前の版のアプリや、
        # もう 1 つ開いたこのアプリが立てたサーバがこれにあたる。
        self._borrowed = False
        # 決まったポートを別のアプリがふさいでいたときに、代わりに使う空きポート。
        # 保存しない。次の起動ではまた決まったポートから試す。
        self._spare_port: int | None = None
        # 画面の下に出す用。全部ためると長時間動かしたとき際限なく増える。
        self.log: deque[str] = deque(maxlen=400)
        self._lock = threading.Lock()

    # --- 設定 -------------------------------------------------------------
    @property
    def port(self) -> int:
        if self._spare_port is not None:
            return self._spare_port
        return int(prefs.get(self._port_pref_key, self._default_port))

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def fetched(self) -> bool:
        """重みが揃っているか(立てられるか)。"""
        return not self._missing()

    # --- 取得 -------------------------------------------------------------
    def fetch_missing(self, on_progress: Progress) -> None:
        fetch.download_all(self._missing(), on_progress)

    # --- サーバ -----------------------------------------------------------
    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    @property
    def ready(self) -> bool:
        """読ませられる状態か。自分で立てたものでも、借りているものでもよい。"""
        return self.running or self._borrowed

    def start(self) -> None:
        with self._lock:
            if self.ready:
                return
            # **同じポートで既に動いていたら、立ち上げ直さない。**
            # 立てても bind に失敗して静かに死に、こちらは相手のサーバに
            # 投げ続けることになる(重みの二重読み込みで 2GB 無駄にもなる)。
            if self.health() != "down":
                self._borrowed = True
                return
            # **llama-server ではない何かがポートをふさいでいたら、空きポートへ移る。**
            # そのまま立てると bind に失敗して即座に終わり、「起動できませんでした」
            # だけが出る(2026-10-03、宮崎さんの Mac で Yigdzin-1 の 8081 がこれだった
            # と見ている。8081 はほかのアプリもよく使う)。このポートは外に見せない
            # (窓口は 8080 のまま、その後ろで使うだけ)ので、どこに移ってもよい。
            if _taken(self.port):
                self._spare_port = _free_port()
            server = assets.server_path()
            if server is None:
                # 配布物では必ず入っている。ここに来るのは開発中に
                # scripts/fetch-binaries.zsh を走らせ忘れたときだけなので、
                # 「取得してください」ではなく、何をすればよいかを出す。
                raise RuntimeError(
                    "OCR の本体（llama-server）が同梱されていません。"
                    "開発中は ./scripts/fetch-binaries.zsh を実行してください"
                )
            bundled.ensure_executable(server)
            if self._missing():
                raise RuntimeError("先に取得を済ませてください")
            cmd = [
                str(server),
                "-m", str(self._model_path),
                "--mmproj", str(self._mmproj_path),
                "--host", "127.0.0.1",
                "--port", str(self.port),
                "-c", "8192",
                "-ngl", "99",
                # Keep no copies of past prompts. By default llama-server saves each one, image
                # included, in up to 8 GB of memory. Every page is a new image, so they are
                # never used again (docs/notes/tonggu-lines.md, 2026-12-22).
                "--cache-ram", "0",
                # **省いてはいけない。** 既定は `*` で、その機械で開いている
                # どの頁からでも投げられる状態になる。ほかの道具は窓口
                # (core/gateway.py) を通して使うので、ここは誰も通さない。
                "--cors-origins", bridge.DENY_ALL,
                *self._extra_args,
            ]
            # アプリが kill されても残らない形で立てる(core/child.py)。
            self._proc = child.spawn(cmd)
            threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            return
        with proc.stdout:
            for line in proc.stdout:
                self.log.append(line.rstrip())

    def stop(self) -> None:
        with self._lock:
            # 借りているだけのサーバは、こちらの都合で止めない。
            self._borrowed = False
            proc, self._proc = self._proc, None
        if proc is not None:
            child.halt(proc)

    def failure(self) -> str:
        """立ち上がらなかったときの、llama-server の最後のことば。画面にそのまま添える。

        「起動できませんでした」だけでは、利用者からの報告を受けても原因が分からない。
        llama-server は終わる直前にエラーの行(`E ` を含む)を書くので、それを優先して拾う。
        """
        lines = [line for line in self.log if line.strip()]
        errors = [line for line in lines if " E " in line]
        return "\n".join((errors or lines)[-3:])

    def health(self, timeout: float = 1.0) -> str:
        """'ready' / 'loading' / 'down'。

        llama-server は重みを読んでいる間 /health に 503 を返す。これは
        「起動していない」ではなく「起動途中」なので、分けて返す。
        """
        try:
            with urllib.request.urlopen(f"{self.endpoint}/health", timeout=timeout) as r:
                return "ready" if r.status == 200 else "loading"
        except urllib.error.HTTPError as e:
            return "loading" if e.code == 503 else "down"
        except OSError:
            return "down"

    def wait_ready(self, timeout: float = 180.0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.health() == "ready":
                return True
            if not self.ready:
                return False
            time.sleep(1.0)
        return False


def _taken(port: int) -> bool:
    """127.0.0.1 の `port` で、何かが既に待っているか。"""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def _free_port() -> int:
    """OS に空いているポートを 1 つ選ばせる。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
