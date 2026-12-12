# GPT-SoVITS 설치 확인 (#137). install_gpt_sovits.ps1이 GPT-SoVITS 폴더에서 runtime\python.exe로 실행한다
#   runtime\python.exe <저장소>\backend\ModelServer\scripts\gpt_sovits\check_install.py <Whisper 모델 폴더> <DNSMOS onnx>
import os
import sys

SITE_PACKAGES = os.path.join(sys.prefix, "Lib", "site-packages")
# Faster Whisper(ctranslate2 3.24)는 cuDNN 8을 찾는데, 패키지의 torch에는 cuDNN 9만 있다.
# cuDNN 8은 nvidia/cudnn/bin에 들어 있지만 Windows가 찾지 못해서 폴더를 알려 준다.
# cuDNN은 부속 파일을 PATH로 찾아서 add_dll_directory만으로는 안 된다
CUDA_DLL_DIRS = [
    os.path.join(SITE_PACKAGES, "nvidia", "cudnn", "bin"),
    os.path.join(SITE_PACKAGES, "torch", "lib"),
]


def add_cuda_dll_dirs():
    for path in CUDA_DLL_DIRS:
        os.add_dll_directory(path)
        os.environ["PATH"] = path + os.pathsep + os.environ["PATH"]


def check_korean():
    from eunjeon import Mecab

    return Mecab().pos("화장실이 어디예요?")


def check_whisper(model_dir):
    from faster_whisper import WhisperModel

    WhisperModel(model_dir, device="cuda", compute_type="float16")
    return model_dir


def check_dnsmos(onnx_path):
    import onnxruntime

    session = onnxruntime.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])
    return [i.name for i in session.get_inputs()]


def check_speaker_model():
    # sv.py가 현재 폴더 기준 경로로 모델을 찾는다 → GPT-SoVITS 폴더에서 실행해야 한다
    sys.path.insert(0, os.path.join(os.getcwd(), "GPT_SoVITS"))
    from sv import SV

    SV("cuda", True)
    return "ERes2NetV2"


def main():
    whisper_dir, dnsmos_path = sys.argv[1], sys.argv[2]
    add_cuda_dll_dirs()
    checks = [
        ("한국어 형태소 분석", check_korean),
        ("받아 적기 (Faster Whisper, GPU)", lambda: check_whisper(whisper_dir)),
        ("깨끗함 점수 (DNSMOS)", lambda: check_dnsmos(dnsmos_path)),
        ("목소리 닮음 (ERes2NetV2, GPU)", check_speaker_model),
    ]
    for name, check in checks:
        print(f"[OK] {name}: {check()}")


if __name__ == "__main__":
    main()
