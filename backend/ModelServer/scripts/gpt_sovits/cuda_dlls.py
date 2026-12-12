# GPT-SoVITS Python(runtime\python.exe)에서 Faster Whisper를 켜기 전에 부른다 (#137)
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
