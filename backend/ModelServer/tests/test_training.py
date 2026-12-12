# 학습 파이프라인(training.py) 중 학습 없이 확인할 수 있는 부분을 확인한다
# 실행: cd backend/ModelServer && .venv/bin/python -m pytest tests
import asyncio
import os

import numpy as np
import pytest
import soundfile as sf

import reference_clip
import training


def write_tone(path, frequency_hz, seconds=1.0, sample_rate=44100):
    times = np.arange(int(seconds * sample_rate)) / sample_rate
    sf.write(path, 0.5 * np.sin(2 * np.pi * frequency_hz * times), sample_rate)


def energy_ratio_above(audio, sample_rate, frequency_hz):
    power = np.abs(np.fft.rfft(audio)) ** 2
    frequencies = np.fft.rfftfreq(len(audio), 1 / sample_rate)
    return power[frequencies > frequency_hz].sum() / power.sum()


def test_녹음_여러_개를_원래_음질_그대로_합친다(tmp_path):
    # 앱 녹음(44,100Hz)에 15kHz 소리를 넣는다. 22,050Hz로 합치면 11kHz 위가 잘려 사라진다 (#74)
    write_tone(tmp_path / "1.wav", 15000)
    write_tone(tmp_path / "2.wav", 15000)

    combined_path = asyncio.run(training.combine_audio("test-user", str(tmp_path), ["1.wav", "2.wav"]))

    combined_audio, sample_rate = sf.read(combined_path)
    assert sample_rate == 44100
    assert len(combined_audio) == 2 * 44100
    assert energy_ratio_above(combined_audio, sample_rate, 11000) > 0.99


def test_샘플레이트가_다른_녹음은_첫_녹음에_맞춰_합친다(tmp_path):
    write_tone(tmp_path / "1.wav", 440, sample_rate=44100)
    write_tone(tmp_path / "2.wav", 440, sample_rate=48000)

    combined_path = asyncio.run(training.combine_audio("test-user", str(tmp_path), ["1.wav", "2.wav"]))

    combined_audio, sample_rate = sf.read(combined_path)
    assert sample_rate == 44100
    assert len(combined_audio) == 2 * 44100


def test_합치다_실패하면_에러를_올리고_녹음을_지우지_않는다(tmp_path):
    # 예전에는 print만 하고 None을 돌려줘서 UVR이 파일 없이 실행됐다 (#111)
    write_tone(tmp_path / "1.wav", 440)
    (tmp_path / "2.wav").write_bytes(b"not audio")

    with pytest.raises(Exception):
        asyncio.run(training.combine_audio("test-user", str(tmp_path), ["1.wav", "2.wav"]))

    # 다시 시도할 수 있게 녹음은 그대로 남는다
    assert (tmp_path / "1.wav").exists()
    assert (tmp_path / "2.wav").exists()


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
