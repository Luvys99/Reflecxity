# gpt_sovits.py가 GPT-SoVITS 서버(api_v2.py)에 보내는 요청과 실패 처리를 확인한다. 서버는 가짜로 바꾼다 (#139)
# 실행: cd backend/ModelServer && .venv/bin/python -m pytest tests
import os

import pytest
import requests

import gpt_sovits

CLIPS = [
    {"file": "ref_1.wav", "text": "안녕하세요", "language": "ko"},
    {"file": "ref_2.wav", "text": "Nice to meet you", "language": "en"},
]


class FakeResponse:
    def __init__(self, status_code, content=b"", text=""):
        self.status_code = status_code
        self.content = content
        self.text = text


def fake_server(monkeypatch, *responses):
    # 가짜 서버: 요청마다 responses를 앞에서부터 하나씩 돌려준다. 예외면 던진다
    requests_sent = []

    def fake_post(url, json, timeout):
        requests_sent.append((url, json, timeout))
        response = responses[len(requests_sent) - 1]
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(gpt_sovits.requests, "post", fake_post)
    return requests_sent


def test_1등_참고_토막과_그_글로_읽고_음성을_돌려준다(monkeypatch):
    monkeypatch.setenv("GPT_SOVITS_URL", "http://gpt-sovits:9880")
    sent = fake_server(monkeypatch, FakeResponse(200, b"wav"))

    audio = gpt_sovits.read_with_my_voice(
        "user1", "Where is the restroom?", CLIPS, os.path.join("user", "user1", "reference")
    )

    url, body, timeout = sent[0]
    assert audio == b"wav"
    assert url == "http://gpt-sovits:9880/tts"
    assert body["text"] == "Where is the restroom?"
    assert body["text_lang"] == "auto"
    assert body["ref_audio_path"] == os.path.abspath(os.path.join("user", "user1", "reference", "ref_1.wav"))
    assert (body["prompt_text"], body["prompt_lang"]) == ("안녕하세요", "ko")
    assert timeout == gpt_sovits.REQUEST_TIMEOUT_SECONDS


def test_거절당하면_다음_참고_토막으로_읽는다(monkeypatch):
    sent = fake_server(monkeypatch, FakeResponse(400, text="bad ref"), FakeResponse(200, b"wav"))

    audio = gpt_sovits.read_with_my_voice("user1", "Hello", CLIPS, "reference")

    assert audio == b"wav"
    assert [body["prompt_text"] for _, body, _ in sent] == ["안녕하세요", "Nice to meet you"]


def test_모든_참고_토막이_거절당하면_이유를_모아_RuntimeError(monkeypatch):
    fake_server(monkeypatch, FakeResponse(400, text="bad ref"), FakeResponse(500, text="tts failed"))

    with pytest.raises(RuntimeError, match="ref_1.wav 400 bad ref / ref_2.wav 500 tts failed"):
        gpt_sovits.read_with_my_voice("user1", "Hello", CLIPS, "reference")


def test_서버에_닿지_않으면_다음_토막을_쓰지_않고_예외를_올린다(monkeypatch):
    # 토막 문제가 아니라 서버 문제라 TTS 워커가 작업 전체를 다시 시도한다
    sent = fake_server(monkeypatch, requests.ConnectionError("refused"))

    with pytest.raises(requests.ConnectionError):
        gpt_sovits.read_with_my_voice("user1", "Hello", CLIPS, "reference")
    assert len(sent) == 1
