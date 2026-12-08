"""M4 預授權 P1a：Mock 計數器（M4_PREAUTH_SPEC.md §6.2 偽代碼落實）。

計數對象＝Provider 真實出口的**下游 HTTP 層**（_post/_post_url/_get_url/_libtv_call）
與 comfyui._req——「未授權生成 0 Provider 呼叫」即斷言這些計數為 0。
mock.patch.object(reach_video.providers, ...) 一次覆蓋全部入口（app／reach_mcp／director 同模組）。
"""
from __future__ import annotations

from unittest import mock


class HttpCounter:
    """包裝 providers 的 HTTP 層函式，記錄每次呼叫。"""

    HTTP_FUNCS = ("_post", "_post_url", "_get_url", "_get", "_libtv_call")

    def __init__(self):
        self.calls: list[tuple] = []
        self._patches: list = []

    def _wrap(self, name, fn):
        counter = self

        def _f(*a, **k):
            counter.calls.append((name, a, k))
            return fn(*a, **k)

        return _f

    def install(self):
        from reach_video import providers

        for name in self.HTTP_FUNCS:
            fn = getattr(providers, name)
            self._patches.append(mock.patch.object(providers, name, self._wrap(name, fn)))
        from reach_video import comfyui

        self._patches.append(mock.patch.object(comfyui, "_req", self._wrap("comfyui._req", comfyui._req)))
        for p in self._patches:
            p.start()

    def stop(self):
        for p in self._patches:
            p.stop()
        self._patches.clear()

    def __enter__(self):
        self.install()
        return self

    def __exit__(self, *exc):
        self.stop()
        return False

    @property
    def n(self) -> int:
        return len(self.calls)

    def assert_zero(self, testcase):
        testcase.assertEqual(self.n, 0, f"未授權卻打了 Provider HTTP：{self.calls[:3]}")
