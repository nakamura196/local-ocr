"""scripts/mas_submit_update.py の単体テスト（外部通信なし）。"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO / "scripts" / "mas_submit_update.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("mas_submit_update", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mas = _load_module()


class FakeApi:
    """呼び出し履歴を記録し、事前登録した応答を返すモック API。"""

    def __init__(self, responses: list[dict[str, Any] | Exception]) -> None:
        self._responses = list(responses)
        self.calls: list[tuple[str, str, dict[str, Any] | None]] = []

    def __call__(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self.calls.append((method, path, body))
        if not self._responses:
            raise AssertionError(f"予期しない API 呼び出し: {method} {path}")
        nxt = self._responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


def test_extract_whats_new_from_real_changelogs():
    ja_md = (REPO / "docs/changelog.md").read_text(encoding="utf-8")
    en_md = (REPO / "docs/changelog-en.md").read_text(encoding="utf-8")

    ja = mas.extract_whats_new(ja_md, "0.1.13")
    en = mas.extract_whats_new(en_md, "0.1.13")

    assert ja.startswith("- ")
    assert "2026年12月15日" not in ja.splitlines()[0]
    assert "NDLOCR Lite" in ja
    assert "透明テキスト付き PDF" in ja
    assert "`" not in ja
    assert "PP-OCRv6" not in ja  # 前バージョンが混ざらないこと

    assert en.startswith("- ")
    assert "15 December 2026" not in en.splitlines()[0]
    assert "NDLOCR Lite" in en
    assert "Searchable PDF" in en
    assert "`" not in en
    assert "PP-OCRv6" not in en


def test_extract_whats_new_errors():
    with pytest.raises(ValueError, match="見つかりません"):
        mas.extract_whats_new("### 0.1.12\n- old\n", "9.9.9")

    with pytest.raises(ValueError, match="本文がありません"):
        mas.extract_whats_new("### 0.1.13\n\n### 0.1.12\n- old\n", "0.1.13")

    too_long = "### 0.1.13\n- " + ("あ" * (mas.WHATS_NEW_MAX_LEN + 10))
    with pytest.raises(ValueError, match="上限"):
        mas.extract_whats_new(too_long, "0.1.13")


def test_find_valid_build_selects_requested_or_latest():
    payload = {
        "data": [
            {"id": "b-new", "attributes": {"version": "202612142102"}},
            {"id": "b-old", "attributes": {"version": "202612141000"}},
        ]
    }
    api = FakeApi([payload, payload, payload])

    latest = mas.find_valid_build(api, app_id="123", version="0.1.13")
    assert latest["id"] == "b-new"

    picked = mas.find_valid_build(api, app_id="123", version="0.1.13", build_number="202612141000")
    assert picked["id"] == "b-old"

    with pytest.raises(SystemExit, match="見つかりません"):
        mas.find_valid_build(api, app_id="123", version="0.1.13", build_number="9999")


def test_get_or_create_editable_version_creates_when_missing():
    api = FakeApi([
        {"data": []},
        {"data": {"id": "ver-new", "attributes": {"versionString": "0.1.13"}}},
    ])

    ver, created = mas.get_or_create_editable_version(
        api, app_id="6829376468", version="0.1.13", copyright_text="2026 Satoru Nakamura"
    )
    assert created is True
    assert ver["id"] == "ver-new"
    assert api.calls[0][0] == "GET"
    assert "filter[platform]=MAC_OS" in api.calls[0][1]
    assert api.calls[1][0] == "POST"
    assert api.calls[1][1] == "/v1/appStoreVersions"
    attrs = api.calls[1][2]["data"]["attributes"]
    assert attrs["platform"] == "MAC_OS"
    assert attrs["versionString"] == "0.1.13"


def test_get_or_create_editable_version_reuses_existing_and_patches_if_needed():
    # 同バージョンなら PATCH なし
    api_same = FakeApi([
        {"data": [{"id": "ver-1", "attributes": {"versionString": "0.1.13"}}]},
    ])
    ver, created = mas.get_or_create_editable_version(
        api_same, app_id="6829376468", version="0.1.13", copyright_text="2026 Satoru Nakamura"
    )
    assert created is False
    assert ver["id"] == "ver-1"
    assert len(api_same.calls) == 1

    # 旧バージョン文字列なら PATCH で更新
    api_diff = FakeApi([
        {"data": [{"id": "ver-1", "attributes": {"versionString": "0.1.12"}}]},
        {"data": {"id": "ver-1"}},
    ])
    ver2, created2 = mas.get_or_create_editable_version(
        api_diff, app_id="6829376468", version="0.1.13", copyright_text="2026 Satoru Nakamura"
    )
    assert created2 is False
    assert ver2["id"] == "ver-1"
    assert api_diff.calls[1][0] == "PATCH"
    assert api_diff.calls[1][2]["data"]["attributes"]["versionString"] == "0.1.13"


def test_assign_build_and_encryption_handles_ok_409_and_other_errors():
    api_ok = FakeApi([{}, {}])
    assert mas.assign_build_and_encryption(api_ok, version_id="v1", build_id="b1") is True
    assert api_ok.calls[0] == (
        "PATCH",
        "/v1/appStoreVersions/v1/relationships/build",
        {"data": {"type": "builds", "id": "b1"}},
    )
    assert api_ok.calls[1][2]["data"]["attributes"] == {"usesNonExemptEncryption": False}

    # 409 は設定済みとしてスキップ
    api_409 = FakeApi([{}, mas.ApiError(409, "PATCH", "/v1/builds/b1", "conflict")])
    assert mas.assign_build_and_encryption(api_409, version_id="v1", build_id="b1") is False

    # 403 等はそのまま例外
    api_403 = FakeApi([{}, mas.ApiError(403, "PATCH", "/v1/builds/b1", "forbidden")])
    with pytest.raises(mas.ApiError):
        mas.assign_build_and_encryption(api_403, version_id="v1", build_id="b1")


def test_update_whats_new_patches_existing_and_creates_missing_locale():
    api = FakeApi([
        {"data": [{"id": "loc-ja", "attributes": {"locale": "ja"}}]},
        {},
        {},
    ])
    updated = mas.update_whats_new(
        api,
        version_id="v1",
        whats_new={"ja": "日本語の更新", "en-US": "English update"},
    )
    assert updated == ["ja", "en-US"]
    assert api.calls[1][0] == "PATCH"
    assert api.calls[1][1] == "/v1/appStoreVersionLocalizations/loc-ja"
    assert api.calls[1][2]["data"]["attributes"] == {"whatsNew": "日本語の更新"}

    assert api.calls[2][0] == "POST"
    assert api.calls[2][1] == "/v1/appStoreVersionLocalizations"
    assert api.calls[2][2]["data"]["attributes"] == {
        "locale": "en-US",
        "whatsNew": "English update",
    }


def test_submit_for_review_creates_and_submits():
    api = FakeApi([
        {"data": []},  # 既存 READY_FOR_REVIEW なし
        {"data": {"id": "sub-1"}},  # POST reviewSubmissions
        {"data": []},  # GET items
        {"data": {"id": "item-1"}},  # POST reviewSubmissionItems
        {"data": {"id": "sub-1", "attributes": {"state": "WAITING_FOR_REVIEW"}}},  # PATCH submit
    ])
    res = mas.submit_for_review(api, app_id="6829376468", version_id="ver-1")
    assert res["attributes"]["state"] == "WAITING_FOR_REVIEW"
    assert api.calls[1][0] == "POST"
    assert api.calls[1][2]["data"]["attributes"] == {"platform": "MAC_OS"}
    assert api.calls[3][0] == "POST"
    assert api.calls[3][1] == "/v1/reviewSubmissionItems"
    assert api.calls[4] == (
        "PATCH",
        "/v1/reviewSubmissions/sub-1",
        {"data": {"type": "reviewSubmissions", "id": "sub-1", "attributes": {"submitted": True}}},
    )


def test_submit_for_review_reuses_existing_submission_and_item():
    api = FakeApi([
        {"data": [{"id": "sub-existing"}]},
        {
            "data": [
                {
                    "id": "item-existing",
                    "relationships": {"appStoreVersion": {"data": {"id": "ver-1"}}},
                }
            ]
        },
        {"data": {"id": "sub-existing", "attributes": {"state": "WAITING_FOR_REVIEW"}}},
    ])
    res = mas.submit_for_review(api, app_id="6829376468", version_id="ver-1")
    assert res["id"] == "sub-existing"
    assert [c[0] for c in api.calls] == ["GET", "GET", "PATCH"]


def test_release_approved_version():
    api_ok = FakeApi([
        {"data": [{"id": "ver-1", "attributes": {"appStoreState": "PENDING_DEVELOPER_RELEASE"}}]},
        {"data": {"id": "rel-1"}},
    ])
    res = mas.release_approved_version(api_ok, app_id="6829376468", version="0.1.13")
    assert res["data"]["id"] == "rel-1"
    assert api_ok.calls[1][0] == "POST"
    assert api_ok.calls[1][1] == "/v1/appStoreVersionReleaseRequests"

    api_wait = FakeApi([
        {"data": [{"id": "ver-1", "attributes": {"appStoreState": "WAITING_FOR_REVIEW"}}]},
    ])
    with pytest.raises(SystemExit, match="PENDING_DEVELOPER_RELEASE ではありません"):
        mas.release_approved_version(api_wait, app_id="6829376468", version="0.1.13")


def test_main_dry_run_outputs_version_and_whats_new(capsys):
    mas.main(["--dry-run", "--version", "0.1.13", "--build", "202612142102"])
    out = capsys.readouterr().out
    assert "0.1.13" in out
    assert "202612142102" in out
    assert "whatsNew [ja]" in out
    assert "whatsNew [en-US]" in out
