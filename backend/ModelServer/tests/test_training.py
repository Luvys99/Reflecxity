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


def write_model_files(model_dir):
    os.makedirs(model_dir, exist_ok=True)
    for name in training.MODEL_FILES:
        open(os.path.join(model_dir, name), "w").close()


def fake_finetune_script(monkeypatch, makes_model):
    # 가짜 미세 학습 스크립트: makes_model이면 모델 폴더에 파일을 만든다
    calls = []

    async def fake_run_command(command, user_uuid, step_name, cwd=None):
        calls.append((command, cwd))
        if makes_model:
            write_model_files(command[3])

    monkeypatch.setattr(training, "run_command", fake_run_command)
    return calls


def test_미세_학습은_GPT_SoVITS_폴더에서_녹음_폴더와_모델_폴더를_넘겨_부른다(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GPT_SOVITS_DIR", str(tmp_path / "gpt-sovits"))
    calls = fake_finetune_script(monkeypatch, makes_model=True)

    asyncio.run(training.fine_tune("user1", os.path.join("user", "user1", "raw")))

    command, cwd = calls[0]
    assert command[0] == os.path.join(str(tmp_path / "gpt-sovits"), "runtime", "python.exe")
    assert command[1].endswith(os.path.join("scripts", "gpt_sovits", "finetune.py"))
    assert command[2:] == [
        str(tmp_path / "user" / "user1" / "raw"),
        str(tmp_path / "user" / "user1" / "model"),
        "user1",
    ]
    assert cwd == str(tmp_path / "gpt-sovits")
    assert training.has_model("user1")


def test_미세_학습이_모델을_못_만들면_NotEnoughSpeech(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fake_finetune_script(monkeypatch, makes_model=False)

    with pytest.raises(training.NotEnoughSpeech):
        asyncio.run(training.fine_tune("user1", os.path.join("user", "user1", "raw")))


def test_다시_학습하면_이전_모델을_먼저_지운다(tmp_path, monkeypatch):
    # 다시 학습이 모델 없이 끝났는데 옛 모델이 남아 있으면 TTS가 옛 목소리로 읽는다
    monkeypatch.chdir(tmp_path)
    write_model_files(training.model_dir("user1"))
    fake_finetune_script(monkeypatch, makes_model=False)

    with pytest.raises(training.NotEnoughSpeech):
        asyncio.run(training.fine_tune("user1", os.path.join("user", "user1", "raw")))
    assert not training.has_model("user1")
