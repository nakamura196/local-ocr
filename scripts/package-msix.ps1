# build\windows\ の一式を MSIX に包む。Microsoft ストアに出すための形。
#
# 使い方:
#   pwsh -File scripts/package-msix.ps1            # 提出用（Identity が要る）
#   pwsh -File scripts/package-msix.ps1 -Test      # 手元の確認用（提出はできない）
#   （PowerShell 7 が無ければ powershell -File でも動く）
#
# **先に scripts/build.ps1 を通しておくこと。** ここは build\windows\ を包むだけで、
# 作り直しはしない。
#
# 署名はしない。**ストアに MSIX で出すと Microsoft が署名し直す**ので、
# Windows 用の証明書を買わずに済む（docs/release.md の「決めたこと」）。
#
# Identity は Partner Center が発行した値でなければならない。環境変数で渡す:
#   $env:MSIX_IDENTITY_NAME = "..."   # Package/Identity/Name
#   $env:MSIX_PUBLISHER     = "CN=..."  # Package/Identity/Publisher
# -Test を付けると仮の値で包む。**その MSIX は提出できない。** 形が出来るか、
# makeappx が通るかを手元で見るためだけのもの。

[CmdletBinding()]
param([switch]$Test)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

Set-Location (Join-Path $PSScriptRoot "..")

$BuildDir = "build\windows"
if (-not (Test-Path $BuildDir)) {
    throw "$BuildDir がありません。先に scripts/build.ps1 を通してください"
}

$Exe = @(Get-ChildItem -Path $BuildDir -Filter "*.exe" -File)[0]
if (-not $Exe) { throw "$BuildDir に exe が見つかりません" }
$Root = $Exe.Directory.FullName

# 版は pyproject.toml から読む。**ここに書かない。**
$m = Select-String -Path "pyproject.toml" -Pattern '^version = "(.+)"' | Select-Object -First 1
if (-not $m) { throw "pyproject.toml から version を読めませんでした" }
# **MSIX の Version は 4 つ組で、末尾は 0 でなければならない。**
$Version = "$($m.Matches[0].Groups[1].Value).0"

if ($Test) {
    # 手元の確認用の仮の値。Partner Center の値ではないので提出はできない。
    $IdentityName = "LocalOcrTest"
    $Publisher    = "CN=Local OCR Test"
    $Out          = "dist\LocalOCR-test.msix"
    Write-Host "**-Test で包みます。出来る MSIX は提出できません。**"
} else {
    $IdentityName = $env:MSIX_IDENTITY_NAME
    $Publisher    = $env:MSIX_PUBLISHER
    if (-not $IdentityName -or -not $Publisher) {
        throw @"
MSIX_IDENTITY_NAME と MSIX_PUBLISHER が要ります。
Partner Center の「Product identity」ページの Package/Identity/Name と
Package/Identity/Publisher をそのまま入れてください。1 文字でも違うと
ストアが受理しません。手元で形だけ見るなら -Test を付けてください。
"@
    }
    $Out = "dist\LocalOCR.msix"
}

Write-Host "[1/3] マニフェストを書く"
# **-Encoding UTF8 を必ず付ける。** 付けないと PowerShell 5.1 が
# ANSI（日本語環境では Shift-JIS）として読み、中の日本語が壊れたまま包まれる。
$manifest = (Get-Content "packaging\windows\AppxManifest.xml.in" -Raw -Encoding UTF8) `
    -replace '@EXE@', $Exe.Name `
    -replace '@VERSION@', $Version `
    -replace '@IDENTITY_NAME@', $IdentityName `
    -replace '@PUBLISHER@', $Publisher
Set-Content -Path (Join-Path $Root "AppxManifest.xml") -Value $manifest -Encoding UTF8
Write-Host "  $($Exe.Name) / $Version / $IdentityName"

Copy-Item -Recurse -Force "packaging\windows\Assets" -Destination (Join-Path $Root "Assets")
$logos = @(Get-ChildItem -File -Path (Join-Path $Root "Assets")).Count
if ($logos -eq 0) { throw "Assets が空です。packaging\windows\Assets を確かめてください" }
Write-Host "  Assets（$logos 枚）"

Write-Host "[2/3] MakeAppx で包む"
# MakeAppx は Windows SDK に入っている。**版を決め打ちにしない。**
# 機械や runner の更新で変わる。一番新しいものを拾う。
$makeappx = Get-ChildItem -Path "C:\Program Files (x86)\Windows Kits\10\bin" `
    -Recurse -Filter "makeappx.exe" -ErrorAction SilentlyContinue |
    Where-Object { $_.Directory.Name -eq 'x64' } |
    Sort-Object FullName -Descending | Select-Object -First 1
if (-not $makeappx) {
    throw "MakeAppx.exe が見つかりません（Windows SDK が入っていません）"
}
Write-Host "  $($makeappx.FullName)"

New-Item -ItemType Directory -Force -Path "dist" | Out-Null
& $makeappx.FullName pack /d $Root /p $Out /o
if ($LASTEXITCODE -ne 0) { throw "MSIX の作成に失敗しました" }

Write-Host "[3/3] 出来ました"
$size = (Get-Item $Out).Length
Write-Host ("  {0}  ({1:N0} MB)" -f $Out, ($size / 1MB))
if ($Test) {
    Write-Host ""
    Write-Host "  **これは確認用です。提出には Partner Center の Identity が要ります。**"
}
