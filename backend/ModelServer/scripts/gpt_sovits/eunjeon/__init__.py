# GPT-SoVITS(g2pk2)는 Windows에서 eunjeon.Mecab으로 한국어 형태소를 나누는데,
# eunjeon은 Python 3.6용만 있어서 같은 일을 하는 python-mecab-ko로 연결한다 (#137)
from mecab import MeCab


class Mecab(MeCab):
    # eunjeon은 사전 경로를 받지만 python-mecab-ko는 사전을 같이 설치한다
    def __init__(self, dicpath=None):
        super().__init__()
