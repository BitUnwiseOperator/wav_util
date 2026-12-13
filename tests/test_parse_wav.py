import io
import struct
import wave

import pytest

from main import ByteView, InvalidWavError, WavHeader, parse_wav


def chunk(chunk_id: bytes, body: bytes) -> bytes:
    pad = b"\x00" if len(body) % 2 else b""
    return chunk_id + struct.pack("<I", len(body)) + body + pad


def fmt_body(
    audio_format: int = 1,
    num_channels: int = 2,
    sample_rate: int = 44100,
    byte_rate: int | None = None,
    block_align: int | None = None,
    bits_per_sample: int = 16,
) -> bytes:
    align = (
        num_channels * ((bits_per_sample + 7) // 8)
        if block_align is None
        else block_align
    )
    rate = sample_rate * align if byte_rate is None else byte_rate
    return struct.pack(
        "<HHIIHH", audio_format, num_channels, sample_rate, rate, align, bits_per_sample
    )


def riff(*chunks: bytes, form: bytes = b"WAVE", magic: bytes = b"RIFF") -> bytes:
    body = form + b"".join(chunks)
    return magic + struct.pack("<I", len(body)) + body


def parse(data: bytes) -> WavHeader:
    return parse_wav(ByteView(data))


def test_parses_canonical_header() -> None:
    header = parse(riff(chunk(b"fmt ", fmt_body()), chunk(b"data", bytes(8))))
    assert header == WavHeader(
        audio_format=1,
        num_channels=2,
        sample_rate=44100,
        byte_rate=176400,
        block_align=4,
        bits_per_sample=16,
        data_offset=44,
        data_size=8,
    )


def test_matches_stdlib_wave_output() -> None:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(bytes(20))
    data = out.getvalue()

    header = parse(data)

    with wave.open(io.BytesIO(data), "rb") as r:
        assert header.num_channels == r.getnchannels()
        assert header.bits_per_sample == r.getsampwidth() * 8
        assert header.sample_rate == r.getframerate()
        assert header.data_size == r.getnframes() * header.block_align
    assert data[header.data_offset : header.data_offset + header.data_size] == bytes(20)


def test_skips_unknown_chunks_and_odd_padding() -> None:
    data = riff(
        chunk(b"fmt ", fmt_body()),
        chunk(b"LIST", b"abc"),
        chunk(b"data", bytes(4)),
    )
    header = parse(data)
    assert header.data_offset == 12 + 24 + 12 + 8
    assert header.data_size == 4


def test_accepts_fmt_chunk_with_extension_bytes() -> None:
    header = parse(
        riff(chunk(b"fmt ", fmt_body() + b"\x00\x00"), chunk(b"data", bytes(4)))
    )
    assert header.data_offset == 12 + 26 + 8


VALID_FMT = chunk(b"fmt ", fmt_body())
VALID_DATA = chunk(b"data", bytes(8))


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"RIFF", "too short"),
        (riff(VALID_FMT, VALID_DATA, magic=b"RIFX"), "not a RIFF/WAVE"),
        (riff(VALID_FMT, VALID_DATA, form=b"AVI "), "not a RIFF/WAVE"),
        (riff(VALID_FMT, VALID_DATA)[:-4], "exceeds file size"),
        (
            riff(VALID_FMT, b"data" + struct.pack("<I", 100) + bytes(8)),
            "overruns",
        ),
        (riff(chunk(b"fmt ", bytes(14)), VALID_DATA), "fmt chunk too short"),
        (riff(VALID_DATA), "missing fmt"),
        (riff(VALID_FMT), "missing data"),
        (riff(chunk(b"fmt ", fmt_body(audio_format=3)), VALID_DATA), "only PCM"),
        (riff(chunk(b"fmt ", fmt_body(num_channels=0)), VALID_DATA), "nonzero"),
        (riff(chunk(b"fmt ", fmt_body(sample_rate=0)), VALID_DATA), "nonzero"),
        (riff(chunk(b"fmt ", fmt_body(bits_per_sample=0)), VALID_DATA), "nonzero"),
        (riff(chunk(b"fmt ", fmt_body(block_align=3)), VALID_DATA), "block align"),
        (riff(chunk(b"fmt ", fmt_body(byte_rate=1)), VALID_DATA), "byte rate"),
        (riff(VALID_FMT, chunk(b"data", bytes(6))), "not a multiple"),
    ],
    ids=[
        "too-short",
        "rifx",
        "not-wave",
        "riff-size-exceeds-file",
        "chunk-overruns",
        "fmt-too-short",
        "missing-fmt",
        "missing-data",
        "non-pcm",
        "zero-channels",
        "zero-sample-rate",
        "zero-bits",
        "bad-block-align",
        "bad-byte-rate",
        "partial-frame",
    ],
)
def test_rejects_invalid_files(data: bytes, message: str) -> None:
    with pytest.raises(InvalidWavError, match=message):
        _ = parse(data)


def test_invalid_wav_error_is_value_error() -> None:
    assert issubclass(InvalidWavError, ValueError)
