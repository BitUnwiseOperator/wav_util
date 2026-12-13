from array import array
from collections.abc import Buffer

import pytest

from main import ByteView


@pytest.mark.parametrize(
    ("offset", "size", "expected"),
    [
        (0, 2, b"ab"),
        (1, 2, b"bc"),
        (2, 2, b"cd"),
        (0, 4, b"abcd"),
        (4, 0, b""),
    ],
)
def test_read_at_returns_requested_bytes(
    offset: int, size: int, expected: bytes
) -> None:
    wav = ByteView(b"abcd")
    assert bytes(wav.read_at(offset, size)) == expected


@pytest.mark.parametrize(
    "buf",
    [b"abcd", bytearray(b"abcd"), memoryview(b"abcd")],
    ids=["bytes", "bytearray", "memoryview"],
)
def test_read_at_accepts_byte_buffers(buf: Buffer) -> None:
    assert bytes(ByteView(buf).read_at(1, 2)) == b"bc"


def test_read_at_counts_offsets_in_bytes_for_multibyte_items() -> None:
    wav = ByteView(array("h", [1, 2, 3, 4]))
    assert wav.read_at(0, 2).nbytes == 2


@pytest.mark.parametrize(
    ("offset", "size"),
    [
        (2, 10),
        (4, 1),
        (-2, 1),
    ],
    ids=["past-end", "at-end", "negative-offset"],
)
def test_read_at_out_of_range_raises_index_error(offset: int, size: int) -> None:
    wav = ByteView(b"abcd")
    with pytest.raises(IndexError, match="out of range"):
        _ = wav.read_at(offset, size)


def test_read_at_negative_size_raises_value_error() -> None:
    wav = ByteView(b"abcd")
    with pytest.raises(ValueError, match="negative size"):
        _ = wav.read_at(0, -1)


@pytest.mark.parametrize(
    ("buf", "expected"),
    [(b"", 0), (b"abcd", 4), (array("h", [1, 2, 3]), 6)],
    ids=["empty", "bytes", "multibyte-items"],
)
def test_len_is_size_in_bytes(buf: Buffer, expected: int) -> None:
    assert len(ByteView(buf)) == expected


def test_release_unlocks_owner_buffer() -> None:
    owner = bytearray(b"abcd")
    view = ByteView(owner)
    view.release()
    owner.extend(b"ef")
    assert owner == b"abcdef"


def test_release_is_idempotent() -> None:
    view = ByteView(b"abcd")
    view.release()
    view.release()


def test_read_at_after_release_raises() -> None:
    view = ByteView(b"abcd")
    view.release()
    with pytest.raises(ValueError, match="released"):
        _ = view.read_at(0, 1)


def test_context_manager_returns_self_and_releases_on_exit() -> None:
    owner = bytearray(b"abcd")
    with ByteView(owner) as view:
        assert bytes(view.read_at(0, 2)) == b"ab"
    owner.extend(b"ef")
    assert owner == b"abcdef"


def test_context_manager_releases_on_exception() -> None:
    owner = bytearray(b"abcd")
    with pytest.raises(RuntimeError), ByteView(owner):
        raise RuntimeError
    owner.extend(b"ef")
    assert owner == b"abcdef"
