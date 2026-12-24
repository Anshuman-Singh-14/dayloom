"""Checks that Windows accepts our glass, on a window that is never shown."""

import ctypes

import pytest

from dayloom.glass import BlurLayer, set_clear


@pytest.fixture
def make_window():
    made = []
    create = ctypes.windll.user32.CreateWindowExW

    def make():
        made.append(create(0, "STATIC", "", 0, 0, 0, 9, 9, 0, 0, 0, 0))
        return made[-1]

    yield make
    for hwnd in made:
        ctypes.windll.user32.DestroyWindow(hwnd)


@pytest.fixture
def window(make_window):
    return make_window()


def test_a_window_can_be_clear_and_solid_again(window):
    assert set_clear(window, True)
    assert set_clear(window, False)
    assert not set_clear(0, True)


def test_the_blur_can_have_any_strength(window):
    layer = BlurLayer(window)
    for percent in (0, 30, 100):
        layer.set_strength(percent)
        assert layer._picture.Opacity == pytest.approx(percent / 100)


def test_the_blur_can_be_rounded_in_more_than_one_window(make_window):
    for layer in [BlurLayer(make_window()), BlurLayer(make_window())]:
        layer.round_corners(50, 600, 255)
        assert layer._picture.Clip.Geometry.CornerRadius.X == 50
