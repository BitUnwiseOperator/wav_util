import copy
import io
import mmap
import wave
from collections.abc import Buffer, Callable

import pytest

from main import InvalidWavError, Wav

FRAMES = bytes(range(16))


def make_wav(frames: bytes = FRAMES) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(frames)
    return out.getvalue()


def test_from_buffer_parses_header() -> None:
    wav = Wav.from_buffer(make_wav())
    assert wav.header.num_channels == 2
    assert wav.header.bits_per_sample == 16
    assert wav.header.sample_rate == 8000
    assert wav.header.data_size == len(FRAMES)


def test_data_returns_sample_bytes() -> None:
    wav = Wav.from_buffer(make_wav())
    assert bytes(wav.data()) == FRAMES


def test_from_buffer_rejects_invalid_wav() -> None:
    with pytest.raises(InvalidWavError):
        _ = Wav.from_buffer(b"not a wav file at all")


def test_init_parses_like_from_buffer() -> None:
    data = make_wav()
    assert Wav(data).header == Wav.from_buffer(data).header


@pytest.mark.parametrize(
    "construct", [Wav, Wav.from_buffer], ids=["init", "from_buffer"]
)
def test_construction_releases_buffer_on_invalid_wav(
    construct: Callable[[Buffer], Wav],
) -> None:
    owner = bytearray(b"not a wav file at all")
    with pytest.raises(InvalidWavError) as exc_info:
        _ = construct(owner)
    owner.extend(b"!")
    assert exc_info.traceback


def test_copy_raises() -> None:
    wav = Wav(make_wav())
    with pytest.raises(TypeError, match="cannot be copied"):
        _ = copy.copy(wav)


def test_data_after_close_raises() -> None:
    wav = Wav.from_buffer(make_wav())
    wav.close()
    with pytest.raises(ValueError, match="released"):
        _ = wav.data()


def test_close_is_idempotent() -> None:
    wav = Wav.from_buffer(make_wav())
    wav.close()
    wav.close()


def test_mmap_cannot_close_while_wav_open() -> None:
    data = make_wav()
    with mmap.mmap(-1, len(data)) as m:
        m[:] = data
        wav = Wav.from_buffer(m)
        with pytest.raises(BufferError):
            m.close()
        wav.close()


def test_context_manager_releases_mmap() -> None:
    data = make_wav()
    m = mmap.mmap(-1, len(data))
    m[:] = data
    with Wav.from_buffer(m) as wav:
        assert bytes(wav.data()) == FRAMES
    m.close()
    assert m.closed


def test_context_manager_releases_on_exception() -> None:
    m = mmap.mmap(-1, len(make_wav()))
    m[:] = make_wav()
    with pytest.raises(RuntimeError), Wav.from_buffer(m):
        raise RuntimeError
    m.close()
    assert m.closed
