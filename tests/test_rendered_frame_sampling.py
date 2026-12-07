"""Exercise render-sampling math without launching or capturing the app."""
from privataph.ui.app import _sample_rendered_frame_colors


class Pixel:
    def __init__(self, color):
        self.color = color

    def ToArgb(self):
        return self.color


class Bitmap:
    def __init__(self, width, height, pixels=None):
        self.Width = width
        self.Height = height
        self.pixels = pixels or {}
        self.reads = 0

    def GetPixel(self, x, y):
        assert 0 <= x < self.Width and 0 <= y < self.Height
        self.reads += 1
        return Pixel(self.pixels.get((x, y), 0))


def test_sampling_detects_sparse_content_missed_by_old_grid():
    pixels = {(x, 2): x for x in (2, 4, 6, 8, 10)}
    assert {pixels.get((x, y), 0) for x in range(0, 256, 16) for y in range(0, 256, 16)} == {0}
    assert len(_sample_rendered_frame_colors(Bitmap(256, 256, pixels))) >= 5


def test_blank_frame_stays_blank():
    assert _sample_rendered_frame_colors(Bitmap(1104, 701)) == {0}


def test_sampling_is_bounded_and_handles_small_frames():
    for width, height in ((1104, 701), (255, 255), (3840, 2160), (2, 2)):
        bitmap = Bitmap(width, height)
        _sample_rendered_frame_colors(bitmap)
        assert 0 < bitmap.reads <= 128 * 128
