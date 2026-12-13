# 학습(training.py): 참고 토막 고르기 스크립트를 어떻게 부르는지 확인한다. 스크립트는 가짜로 바꾼다
# 실행: cd backend/ModelServer && .venv/bin/python -m pytest tests
import asyncio
import os

import pytest

import reference_clip
import training


def fake_reference_script(monkeypatch, clips):
    # 가짜 참고 토막 스크립트: 실제로 GPT-SoVITS를 부르지 않고, 받은 결과 폴더에 reference.json만 쓴다
    calls = []

    async def fake_run_command(command, user_uuid, step_name, cwd=None):
        calls.append((command, cwd))
        output_dir = command[-1]
        os.makedirs(output_dir, exist_ok=True)
        reference_clip.write_reference_clips(output_dir, clips)

    monkeypatch.setattr(training, "run_command", fake_run_command)
    return calls


def test_참고_토막은_GPT_SoVITS_폴더에서_그_Python으로_고른다(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GPT_SOVITS_DIR", str(tmp_path / "gpt-sovits"))
    calls = fake_reference_script(monkeypatch, [{"file": "ref_1.wav", "text": "안녕하세요", "language": "ko"}])

    asyncio.run(training.make_reference_clips("user1", os.path.join("user", "user1", "raw")))

    command, cwd = calls[0]
    assert command[0] == os.path.join(str(tmp_path / "gpt-sovits"), "runtime", "python.exe")
    assert command[1].endswith(os.path.join("scripts", "gpt_sovits", "pick_reference.py"))
    assert command[2:] == [str(tmp_path / "user" / "user1" / "raw"), str(tmp_path / "user" / "user1" / "reference")]
    assert cwd == str(tmp_path / "gpt-sovits")
    assert reference_clip.read_reference_clips(training.reference_dir("user1"))[0]["text"] == "안녕하세요"


def test_고른_참고_토막이_없으면_NoReferenceClip(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fake_reference_script(monkeypatch, [])

    with pytest.raises(training.NoReferenceClip):
        asyncio.run(training.make_reference_clips("user1", os.path.join("user", "user1", "raw")))
