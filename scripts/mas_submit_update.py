"""Mac App Store のアップデート版を App Store Connect API で作成・提出する。

2 回目以降の更新向け（説明文・画面写真・年齢区分・プライバシー・審査メモは
前回の版から引き継がれる）。既定では版の作成・ビルド紐付け・暗号化申告・
whatsNew 設定までを行い、`--submit` を付けたときだけ審査に提出する。

使い方:
  # 準備だけ行う（審査には提出しない）
  op run --env-file=.env -- uv run -q --no-project --with pyjwt --with cryptography \
    python -I scripts/mas_submit_update.py --build 202612142102

  # 審査提出まで一気に行う
  op run --env-file=.env -- uv run -q --no-project --with pyjwt --with cryptography \
    python -I scripts/mas_submit_update.py --build 202612142102 --submit

  # 審査通過後（手動リリース設定時）にリリースする
  op run --env-file=.env -- uv run -q --no-project --with pyjwt --with cryptography \
    python -I scripts/mas_submit_update.py --release

  # API を呼ばずにバージョンと whatsNew の抽出結果だけ確認する
  python3 scripts/mas_submit_update.py --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
import plistlib
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

APP_ID = "6829376468"
PLATFORM = "MAC_OS"
EDITABLE_STATES = (
    "PREPARE_FOR_SUBMISSION",
    "DEVELOPER_REJECTED",
    "REJECTED",
    "METADATA_REJECTED",
)
WHATS_NEW_MAX_LEN = 4000
ROOT = Path(__file__).resolve().parent.parent


class ApiError(RuntimeError):
    """App Store Connect API が HTTP エラーを返したときの例外。"""

    def __init__(self, status: int, method: str, path: str, body: str) -> None:
        self.status = status
        self.method = method
        self.path = path
        self.body = body
        super().__init__(f"{method} {path} -> HTTP {status}\n{body}")


def generate_token(env: dict[str, str] | None = None) -> str:
    """App Store Connect API 用の ES256 JWT を生成する。"""
    import jwt

    src = env if env is not None else os.environ
    kid = src["APP_STORE_API_KEY"].strip()
    iss = src["APP_STORE_API_ISSUER"].strip()
    key_path = Path(f"~/.private_keys/AuthKey_{kid}.p8").expanduser()
    key = key_path.read_text()
    now = int(time.time())
    return jwt.encode(
        {"iss": iss, "iat": now, "exp": now + 900, "aud": "appstoreconnect-v1"},
        key,
        algorithm="ES256",
        headers={"kid": kid},
    )


def make_api_client(token: str) -> Callable[[str, str, dict[str, Any] | None], dict[str, Any]]:
    """指定トークンで App Store Connect API を呼ぶ関数を返す。"""

    def api(method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        req = urllib.request.Request(
            "https://api.appstoreconnect.apple.com" + path,
            data=json.dumps(body).encode() if body is not None else None,
            method=method,
            headers={
                "Authorization": "Bearer " + token,
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            raise ApiError(exc.code, method, path, err_body) from exc
        return json.loads(raw) if raw else {}

    return api


def detect_version(root: Path = ROOT) -> str:
    """MAS ビルド済み .app の Info.plist、無ければ pyproject.toml から版を読む。"""
    plist_path = root / "build/mas/Local OCR.app/Contents/Info.plist"
    if plist_path.exists():
        plist = plistlib.loads(plist_path.read_bytes())
        return str(plist["CFBundleShortVersionString"])
    pyproject_text = (root / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject_text, re.MULTILINE)
    if not match:
        raise ValueError("pyproject.toml から version を読み取れませんでした")
    return match.group(1)


def load_copyright(root: Path = ROOT) -> str:
    """store/mac/listing.json から著作権表示を読む。"""
    listing_path = root / "store/mac/listing.json"
    if listing_path.exists():
        data = json.loads(listing_path.read_text(encoding="utf-8"))
        if "copyright" in data:
            return str(data["copyright"])
    return "2026 Satoru Nakamura"


def extract_whats_new(changelog_text: str, version: str) -> str:
    """changelog.md / changelog-en.md から対象バージョンの箇条書きを抽出する。"""
    heading_re = re.compile(
        rf"^###\s+{re.escape(version)}(?:\b|（|\s|\()[^\n]*$",
        re.MULTILINE,
    )
    match = heading_re.search(changelog_text)
    if not match:
        raise ValueError(f"changelog に版 {version} の見出しが見つかりません")

    rest = changelog_text[match.end() :]
    next_heading = re.search(r"^###\s+", rest, re.MULTILINE)
    section = rest[: next_heading.start()] if next_heading else rest

    lines: list[str] = []
    for raw_line in section.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        # マークダウンのインラインコード記号だけ軽く取り除く
        cleaned = stripped.replace("`", "")
        lines.append(cleaned)

    text = "\n".join(lines).strip()
    if not text:
        raise ValueError(f"changelog の版 {version} に本文がありません")
    if len(text) > WHATS_NEW_MAX_LEN:
        raise ValueError(
            f"whatsNew が上限 {WHATS_NEW_MAX_LEN} 文字を超えています（{len(text)} 文字）"
        )
    return text


def resolve_whats_new(
    version: str,
    *,
    ja: str | None = None,
    en: str | None = None,
    root: Path = ROOT,
) -> dict[str, str]:
    """日英の whatsNew を引数または docs/changelog*.md から決定する。"""
    ja_text = (
        ja.strip()
        if ja is not None
        else extract_whats_new((root / "docs/changelog.md").read_text(encoding="utf-8"), version)
    )
    en_text = (
        en.strip()
        if en is not None
        else extract_whats_new((root / "docs/changelog-en.md").read_text(encoding="utf-8"), version)
    )
    for locale, value in (("ja", ja_text), ("en-US", en_text)):
        if not value:
            raise ValueError(f"{locale} の whatsNew が空です")
        if len(value) > WHATS_NEW_MAX_LEN:
            raise ValueError(
                f"{locale} の whatsNew が上限 {WHATS_NEW_MAX_LEN} 文字を超えています"
            )
    return {"ja": ja_text, "en-US": en_text}


def find_valid_build(
    api: Callable[[str, str, dict[str, Any] | None], dict[str, Any]],
    *,
    app_id: str,
    version: str,
    build_number: str | None = None,
) -> dict[str, Any]:
    """対象バージョンの VALID ビルドを取得する。"""
    res = api(
        "GET",
        f"/v1/builds?filter[app]={app_id}&filter[processingState]=VALID"
        f"&filter[preReleaseVersion.version]={version}&sort=-uploadedDate&limit=20",
        None,
    )
    builds = res.get("data", [])
    if build_number:
        builds = [b for b in builds if b["attributes"]["version"] == build_number]
    if not builds:
        detail = f"（ビルド {build_number}）" if build_number else ""
        raise SystemExit(f"版 {version} の VALID なビルドが見つかりません{detail}")
    return builds[0]


def get_or_create_editable_version(
    api: Callable[[str, str, dict[str, Any] | None], dict[str, Any]],
    *,
    app_id: str,
    version: str,
    copyright_text: str,
) -> tuple[dict[str, Any], bool]:
    """編集可能な MAC_OS 版を取得し、無ければ新規作成する。(version_obj, created) を返す。"""
    states = ",".join(EDITABLE_STATES)
    res = api(
        "GET",
        f"/v1/apps/{app_id}/appStoreVersions?filter[platform]={PLATFORM}"
        f"&filter[appStoreState]={states}",
        None,
    )
    existing = res.get("data", [])
    if existing:
        ver = existing[0]
        if ver["attributes"].get("versionString") != version:
            api(
                "PATCH",
                f"/v1/appStoreVersions/{ver['id']}",
                {
                    "data": {
                        "type": "appStoreVersions",
                        "id": ver["id"],
                        "attributes": {
                            "versionString": version,
                            "copyright": copyright_text,
                        },
                    }
                },
            )
        return ver, False

    created = api(
        "POST",
        "/v1/appStoreVersions",
        {
            "data": {
                "type": "appStoreVersions",
                "attributes": {
                    "platform": PLATFORM,
                    "versionString": version,
                    "copyright": copyright_text,
                },
                "relationships": {
                    "app": {"data": {"type": "apps", "id": app_id}},
                },
            }
        },
    )
    return created["data"], True


def assign_build_and_encryption(
    api: Callable[[str, str, dict[str, Any] | None], dict[str, Any]],
    *,
    version_id: str,
    build_id: str,
) -> bool:
    """ビルドを版に紐付け、暗号化コンプライアンスを設定する。暗号化を設定できたら True。"""
    api(
        "PATCH",
        f"/v1/appStoreVersions/{version_id}/relationships/build",
        {"data": {"type": "builds", "id": build_id}},
    )
    try:
        api(
            "PATCH",
            f"/v1/builds/{build_id}",
            {
                "data": {
                    "type": "builds",
                    "id": build_id,
                    "attributes": {"usesNonExemptEncryption": False},
                }
            },
        )
        return True
    except ApiError as exc:
        if exc.status == 409:
            return False
        raise


def update_whats_new(
    api: Callable[[str, str, dict[str, Any] | None], dict[str, Any]],
    *,
    version_id: str,
    whats_new: dict[str, str],
) -> list[str]:
    """各ロケールの whatsNew を設定する（ロケールが無ければ作成）。"""
    locs = api("GET", f"/v1/appStoreVersions/{version_id}/appStoreVersionLocalizations", None).get(
        "data", []
    )
    by_locale = {x["attributes"]["locale"]: x["id"] for x in locs}
    updated: list[str] = []

    for locale, text in whats_new.items():
        if locale in by_locale:
            loc_id = by_locale[locale]
            api(
                "PATCH",
                f"/v1/appStoreVersionLocalizations/{loc_id}",
                {
                    "data": {
                        "type": "appStoreVersionLocalizations",
                        "id": loc_id,
                        "attributes": {"whatsNew": text},
                    }
                },
            )
        else:
            api(
                "POST",
                "/v1/appStoreVersionLocalizations",
                {
                    "data": {
                        "type": "appStoreVersionLocalizations",
                        "attributes": {"locale": locale, "whatsNew": text},
                        "relationships": {
                            "appStoreVersion": {
                                "data": {"type": "appStoreVersions", "id": version_id}
                            }
                        },
                    }
                },
            )
        updated.append(locale)

    return updated


def submit_for_review(
    api: Callable[[str, str, dict[str, Any] | None], dict[str, Any]],
    *,
    app_id: str,
    version_id: str,
) -> dict[str, Any]:
    """reviewSubmissions API で MAC_OS 版を審査に提出する。"""
    existing = api(
        "GET",
        f"/v1/apps/{app_id}/reviewSubmissions?filter[platform]={PLATFORM}"
        "&filter[state]=READY_FOR_REVIEW",
        None,
    ).get("data", [])

    if existing:
        submission_id = existing[0]["id"]
    else:
        sub = api(
            "POST",
            "/v1/reviewSubmissions",
            {
                "data": {
                    "type": "reviewSubmissions",
                    "attributes": {"platform": PLATFORM},
                    "relationships": {
                        "app": {"data": {"type": "apps", "id": app_id}},
                    },
                }
            },
        )
        submission_id = sub["data"]["id"]

    # すでに同じ version が item として入っていないか確認してから追加する
    items = api("GET", f"/v1/reviewSubmissions/{submission_id}/items", None).get("data", [])
    already_linked = any(
        item.get("relationships", {}).get("appStoreVersion", {}).get("data", {}).get("id")
        == version_id
        for item in items
    )
    if not already_linked:
        api(
            "POST",
            "/v1/reviewSubmissionItems",
            {
                "data": {
                    "type": "reviewSubmissionItems",
                    "relationships": {
                        "reviewSubmission": {
                            "data": {"type": "reviewSubmissions", "id": submission_id}
                        },
                        "appStoreVersion": {
                            "data": {"type": "appStoreVersions", "id": version_id}
                        },
                    },
                }
            },
        )

    res = api(
        "PATCH",
        f"/v1/reviewSubmissions/{submission_id}",
        {
            "data": {
                "type": "reviewSubmissions",
                "id": submission_id,
                "attributes": {"submitted": True},
            }
        },
    )
    return res["data"]


def release_approved_version(
    api: Callable[[str, str, dict[str, Any] | None], dict[str, Any]],
    *,
    app_id: str,
    version: str,
) -> dict[str, Any]:
    """PENDING_DEVELOPER_RELEASE の版を手動リリースする。"""
    res = api(
        "GET",
        f"/v1/apps/{app_id}/appStoreVersions?filter[platform]={PLATFORM}"
        f"&filter[versionString]={version}",
        None,
    )
    versions = res.get("data", [])
    if not versions:
        raise SystemExit(f"版 {version}（{PLATFORM}）が見つかりません")
    ver = versions[0]
    state = ver["attributes"]["appStoreState"]
    if state != "PENDING_DEVELOPER_RELEASE":
        raise SystemExit(
            f"版 {version} の状態は {state} です（PENDING_DEVELOPER_RELEASE ではありません）"
        )
    return api(
        "POST",
        "/v1/appStoreVersionReleaseRequests",
        {
            "data": {
                "type": "appStoreVersionReleaseRequests",
                "relationships": {
                    "appStoreVersion": {
                        "data": {"type": "appStoreVersions", "id": ver["id"]}
                    }
                },
            }
        },
    )


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Mac App Store のアップデート版を App Store Connect API で作成・提出する"
    )
    ap.add_argument("--version", help="版番号（省略時は .app の Info.plist または pyproject.toml）")
    ap.add_argument("--build", help="使うビルド番号（省略時は対象版の最新 VALID ビルド）")
    ap.add_argument("--whats-new-ja", help="日本語の whatsNew（省略時は docs/changelog.md から抽出）")
    ap.add_argument("--whats-new-en", help="英語の whatsNew（省略時は docs/changelog-en.md から抽出）")
    ap.add_argument("--submit", action="store_true", help="準備のあとに審査へ提出する")
    ap.add_argument("--release", action="store_true", help="承認済みの版を手動リリースする")
    ap.add_argument("--dry-run", action="store_true", help="API を呼ばずに入力内容だけ表示する")
    return ap


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    version = args.version or detect_version(ROOT)

    if args.release:
        if args.dry_run:
            print(f"[dry-run] 版 {version}（{PLATFORM}）の手動リリースを実行予定")
            return
        api = make_api_client(generate_token())
        release_approved_version(api, app_id=APP_ID, version=version)
        print(f"版 {version} のリリースを要求しました")
        return

    whats_new = resolve_whats_new(
        version,
        ja=args.whats_new_ja,
        en=args.whats_new_en,
        root=ROOT,
    )
    copyright_text = load_copyright(ROOT)

    if args.dry_run:
        print(f"[dry-run] 版: {version} / ビルド指定: {args.build or '(最新 VALID)'}")
        print(f"[dry-run] 著作権: {copyright_text}")
        print(f"[dry-run] 審査提出: {'する (--submit)' if args.submit else 'しない'}")
        for locale, text in whats_new.items():
            print(f"\n--- whatsNew [{locale}] ({len(text)} 文字) ---\n{text}")
        return

    api = make_api_client(generate_token())

    build = find_valid_build(api, app_id=APP_ID, version=version, build_number=args.build)
    print(f"[1/4] ビルド確認: 版 {version} / ビルド {build['attributes']['version']} (id={build['id']})")

    ver, created = get_or_create_editable_version(
        api,
        app_id=APP_ID,
        version=version,
        copyright_text=copyright_text,
    )
    action = "新規作成" if created else "既存の編集版を使用"
    print(f"[2/4] バージョン準備: {action} (id={ver['id']})")

    enc_set = assign_build_and_encryption(api, version_id=ver["id"], build_id=build["id"])
    enc_msg = "usesNonExemptEncryption=false を設定" if enc_set else "設定済みのためスキップ (409)"
    print(f"[3/4] ビルド紐付け・暗号化申告: 完了（{enc_msg}）")

    locales = update_whats_new(api, version_id=ver["id"], whats_new=whats_new)
    print(f"[4/4] whatsNew 設定: {', '.join(locales)}")

    if args.submit:
        sub = submit_for_review(api, app_id=APP_ID, version_id=ver["id"])
        state = sub.get("attributes", {}).get("state", "UNKNOWN")
        print(f"[提出] 審査提出完了: submission={sub['id']} / state={state}")
    else:
        print("準備完了（まだ審査には提出していません。提出するには --submit を付けて再実行してください）")


if __name__ == "__main__":
    main()
