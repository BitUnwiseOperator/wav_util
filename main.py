import struct
from array import array
from collections.abc import Buffer
from dataclasses import dataclass
from typing import Self, final


class ByteView:
    """A bounds-checked, zero-copy, byte-addressed view over a C-contiguous buffer.

    Release it, or use it as a context manager, so the buffer's owner can
    close or resize it.
    """

    def __init__(self, buf: Buffer) -> None:
        """Wraps a buffer in a byte-addressed view without copying it.

        Args:
            buf: Any object supporting the buffer protocol.

        Raises:
            TypeError: If buf is not C-contiguous.
            ValueError: If buf is a released memoryview or a closed mmap.
        """
        self._buf: memoryview = memoryview(buf).cast("B")

    def __len__(self) -> int:
        """Returns the buffer size in bytes.

        Raises:
            ValueError: If the view has been released.
        """
        return len(self._buf)

    def read_at(self, offset: int, size: int) -> memoryview:
        """Returns a view of size bytes starting at offset.

        Args:
            offset: Byte offset to start reading from.
            size: Number of bytes to read.

        Returns:
            A zero-copy view into the underlying buffer.

        Raises:
            ValueError: If size is negative, or the view has been released.
            IndexError: If offset is negative or the read extends past the
                end of the buffer.
        """
        if size < 0:
            raise ValueError(f"negative size: {size}")
        if offset < 0 or offset + size > len(self._buf):
            raise IndexError(
                f"read of {size} bytes at {offset} out of range ({len(self._buf)})"
            )
        return self._buf[offset : offset + size]

    def release(self) -> None:
        """Releases the view over the buffer. Safe to call more than once."""
        self._buf.release()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()


class InvalidWavError(ValueError):
    pass


@dataclass(frozen=True)
class WavHeader:
    audio_format: int
    num_channels: int
    sample_rate: int
    byte_rate: int
    block_align: int
    bits_per_sample: int
    data_offset: int
    data_size: int


PCM = 1
_FMT_PCM_SIZE = 16


def parse_wav(src: ByteView) -> WavHeader:
    size = len(src)
    if size < 12:
        raise InvalidWavError(f"file too short for RIFF header: {size} bytes")
    riff, riff_size, wave = struct.unpack("<4sI4s", src.read_at(0, 12))
    if riff != b"RIFF" or wave != b"WAVE":
        raise InvalidWavError(f"not a RIFF/WAVE file: {riff!r} {wave!r}")
    # we need to add the 8 bytes from the CHUNKID and the CHUNKSIZE
    end = 8 + riff_size
    if end > size:
        raise InvalidWavError(
            f"RIFF size {riff_size} exceeds file size {size}: file is truncated"
        )
    fmt: tuple[int, int, int, int, int, int] | None = None
    data: tuple[int, int] | None = None
    offset = 12
    while offset + 8 <= end:
        chunk_id, chunk_size = struct.unpack("<4sI", src.read_at(offset, 8))
        body = offset + 8
        if body + chunk_size > end:
            raise InvalidWavError(
                f"chunk {chunk_id!r} at {offset} overruns RIFF data: file is truncated"
            )
        if chunk_id == b"fmt ":
            if chunk_size < _FMT_PCM_SIZE:
                raise InvalidWavError(f"fmt chunk too short: {chunk_size} bytes")
            fmt = struct.unpack("<HHIIHH", src.read_at(body, _FMT_PCM_SIZE))
        elif chunk_id == b"data":
            data = (body, chunk_size)
        # Chunks are word-aligned: an odd-sized chunk is followed by one pad byte.
        offset = body + chunk_size + (chunk_size & 1)

    if fmt is None:
        raise InvalidWavError("missing fmt chunk")
    if data is None:
        raise InvalidWavError("missing data chunk")

    audio_format, num_channels, sample_rate, byte_rate, block_align, bits = fmt
    data_offset, data_size = data
    if audio_format != PCM:
        raise InvalidWavError(f"unsupported audio format {audio_format}: only PCM")
    if num_channels == 0 or sample_rate == 0 or bits == 0:
        values = f"{num_channels}, {sample_rate}, {bits}"
        raise InvalidWavError(
            f"channels, sample rate and bits per sample must be nonzero: {values}"
        )
    expected_align = num_channels * ((bits + 7) // 8)
    if block_align != expected_align:
        raise InvalidWavError(
            f"block align {block_align} != channels * bytes per sample {expected_align}"
        )
    if byte_rate != sample_rate * block_align:
        expected_rate = sample_rate * block_align
        raise InvalidWavError(
            f"byte rate {byte_rate} != sample rate * block align {expected_rate}"
        )
    if data_size % block_align != 0:
        raise InvalidWavError(
            f"data size {data_size} is not a multiple of block align {block_align}"
        )

    return WavHeader(
        audio_format=audio_format,
        num_channels=num_channels,
        sample_rate=sample_rate,
        byte_rate=byte_rate,
        block_align=block_align,
        bits_per_sample=bits,
        data_offset=data_offset,
        data_size=data_size,
    )


@final
class Wav:
    """A validated WAV object with a header attribute and a method to access the data in the buffer.

    Note:
        WAV (RIFF) is little-endian; RIFX is big-endian.

    Attributes:
        header: A WavHeader obj (see above) that contains the header data from the buffer.

    """

    def __init__(self, buf: Buffer) -> None:
        """Wraps a buffer without copying it and validates its WAV header.

        Args:
            buf: Any C-contiguous object supporting the buffer protocol.

        Raises:
            InvalidWavError: If the buffer is not a valid PCM WAV file.
            TypeError: If buf is not C-contiguous.
            ValueError: If buf is a released memoryview or a closed mmap.
        """
        view = ByteView(buf)
        try:
            header = parse_wav(view)
        except BaseException:
            view.release()
            raise
        self._view: ByteView = view
        self.header: WavHeader = header

    @classmethod
    def from_buffer(cls, buf: Buffer) -> Self:
        """Equivalent to Wav(buf).

        Args:
            buf: Any C-contiguous object supporting the buffer protocol.

        Returns:
            A Wav whose header is consistent with the buffer.

        Raises:
            InvalidWavError: If the buffer is not a valid PCM WAV file.
            TypeError: If buf is not C-contiguous.
            ValueError: If buf is a released memoryview or a closed mmap.
        """
        return cls(buf)

    def data(self) -> memoryview:
        """Returns the sample data as a zero-copy view.

        The returned view keeps the buffer exported until it is released,
        even after close().

        Returns:
            The bytes of the data chunk.

        Raises:
            ValueError: If the Wav has been closed.
        """
        return self._view.read_at(self.header.data_offset, self.header.data_size)

    def close(self) -> None:
        """Releases the view over the buffer. Safe to call more than once."""
        self._view.release()

    def __copy__(self) -> Self:
        """Refuses to copy: a copy would share, and could release, this view.

        Raises:
            TypeError: Always.
        """
        raise TypeError("Wav owns its buffer view and cannot be copied")

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def main():
    wav: ByteView = ByteView(buf=array("h", [1, 2, 3, 4]))
    print(wav)


if __name__ == "__main__":
    main()
