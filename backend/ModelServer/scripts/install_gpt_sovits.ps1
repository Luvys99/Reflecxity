# GPT-SoVITS 설치 (Windows + NVIDIA GPU, #137)
# 통합 패키지를 받아 풀고, 한국어 읽기·받아 적기·참고 토막 점수에 필요한 것을 채운 뒤 확인한다.
# 다시 실행하면 이미 끝난 단계는 건너뛴다.
#
#   powershell -ExecutionPolicy Bypass -File scripts\install_gpt_sovits.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\install_gpt_sovits.ps1 -PackagePath D:\GPT-SoVITS-v5-20261005.7z
param(
    [string]$InstallDir = "C:\dev\gpt-sovits",
    [string]$DownloadDir = "C:\dev\gpt-sovits-download",
    [string]$PackagePath = ""
)
$ErrorActionPreference = "Stop"

$PackageName = "GPT-SoVITS-v5-20261005.7z"
$PackageUrl = "https://huggingface.co/lj1995/GPT-SoVITS-windows-package/resolve/main/$PackageName"
$PackageSha256 = "2c1cd034af0e76854a8023d0f1fd6156ef2414bcfd5c88aae3309e1263e0fffe"
$SevenZipUrl = "https://www.7-zip.org/a/7zr.exe"
$DnsmosUrl = "https://raw.githubusercontent.com/microsoft/DNS-Challenge/master/DNSMOS/DNSMOS/sig_bak_ovr.onnx"
$DnsmosSha256 = "269fbebdb513aa23cddfbb593542ecc540284a91849ac50516870e1ac78f6edd"
$WhisperModel = "large-v3"
$WhisperRepo = "Systran/faster-whisper-large-v3"
$MecabVersion = "1.3.7"

$Python = Join-Path $InstallDir "runtime\python.exe"
$SitePackages = Join-Path $InstallDir "runtime\Lib\site-packages"
$ModelsDir = Join-Path $InstallDir "models"
$WhisperDir = Join-Path $ModelsDir "faster-whisper-$WhisperModel"
$DnsmosPath = Join-Path $ModelsDir "dnsmos\sig_bak_ovr.onnx"
$GptSovitsScripts = Join-Path $PSScriptRoot "gpt_sovits"


function Write-Step($message) {
    Write-Host ""
    Write-Host "== $message" -ForegroundColor Cyan
}

function Invoke-Native($exe, [string[]]$arguments) {
    & $exe @arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$exe 실패 (exit $LASTEXITCODE)"
    }
}

function Test-Sha256($path, $sha256) {
    (Test-Path $path) -and ((Get-FileHash $path -Algorithm SHA256).Hash.ToLower() -eq $sha256)
}

# 끊긴 다운로드는 이어서 받는다 (-C -)
function Get-VerifiedFile($url, $path, $sha256) {
    if (Test-Sha256 $path $sha256) {
        Write-Host "이미 받음: $path"
        return
    }
    New-Item -ItemType Directory -Force (Split-Path $path) | Out-Null
    Invoke-Native curl.exe @("-L", "--fail", "--retry", "5", "-C", "-", "-o", $path, $url)
    if (-not (Test-Sha256 $path $sha256)) {
        throw "체크섬이 다릅니다: $path (파일을 지우고 다시 실행하세요)"
    }
}


Write-Step "1. 통합 패키지 받기 ($PackageName, 약 10.9GB)"
if (-not $PackagePath) {
    $PackagePath = Join-Path $DownloadDir $PackageName
}
Get-VerifiedFile $PackageUrl $PackagePath $PackageSha256

Write-Step "2. 압축 풀기 → $InstallDir"
if (Test-Path $Python) {
    Write-Host "이미 풀려 있음"
} else {
    if (Test-Path $InstallDir) {
        throw "$InstallDir 가 이미 있는데 runtime\python.exe가 없습니다. 폴더를 지우고 다시 실행하세요."
    }
    $SevenZip = Join-Path $DownloadDir "7zr.exe"
    if (-not (Test-Path $SevenZip)) {
        New-Item -ItemType Directory -Force $DownloadDir | Out-Null
        Invoke-Native curl.exe @("-L", "--fail", "-o", $SevenZip, $SevenZipUrl)
    }
    # 압축 안에 GPT-SoVITS-v5-20261006 폴더가 하나 있다 → 풀고 그 폴더를 InstallDir로 옮긴다
    $ExtractDir = "$InstallDir-extract"
    Invoke-Native $SevenZip @("x", "-y", "-o$ExtractDir", $PackagePath)
    Move-Item (Get-ChildItem $ExtractDir -Directory | Select-Object -First 1).FullName $InstallDir
    Remove-Item $ExtractDir
}

Write-Step "3. 한국어 형태소 분석기 (python-mecab-ko + eunjeon 연결), 대기열(Redis)"
# 패키지는 Windows에서 eunjeon을 쓰는데 eunjeon은 Python 3.6용만 있다 (패키지는 3.12)
Invoke-Native $Python @("-m", "pip", "install", "--no-warn-script-location", "python-mecab-ko==$MecabVersion")
# TTS 워커가 이 Python으로 돌며 대기열(Redis)을 읽는다 (#152). Model Server와 같은 버전
Invoke-Native $Python @("-m", "pip", "install", "--no-warn-script-location", "redis==7.0.1")
Copy-Item (Join-Path $GptSovitsScripts "eunjeon") $SitePackages -Recurse -Force

Write-Step "4. 받아 적기 모델 (Faster Whisper $WhisperModel, 약 3GB)"
if (Test-Path (Join-Path $WhisperDir "model.bin")) {
    Write-Host "이미 받음: $WhisperDir"
} else {
    # faster_whisper.download_model은 import만 해도 cuDNN 8을 찾다가 실패해서 Hugging Face에서 직접 받는다 (받는 파일은 download_model과 같음)
    $Files = "['config.json', 'preprocessor_config.json', 'model.bin', 'tokenizer.json', 'vocabulary.*']"
    Invoke-Native $Python @("-c", "from huggingface_hub import snapshot_download; snapshot_download('$WhisperRepo', local_dir=r'$WhisperDir', allow_patterns=$Files)")
}

Write-Step "5. 참고 토막 깨끗함 점수 모델 (DNSMOS, CC BY 4.0)"
Get-VerifiedFile $DnsmosUrl $DnsmosPath $DnsmosSha256

Write-Step "6. 확인"
Push-Location $InstallDir
try {
    Invoke-Native $Python @((Join-Path $GptSovitsScripts "check_install.py"), $WhisperDir, $DnsmosPath)
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "설치 완료. 받은 파일 폴더($DownloadDir)는 지워도 됩니다." -ForegroundColor Green
