"""Plot frame and tick marks found in hand-drawn images."""

import numpy as np

from reader import Frame, find_frame, find_ticks


def boxed(thickness=1):
    """White 200x220 (rows x cols); spines whose inner lines are row 20,
    row 180, column 30, column 200, each ``thickness`` px growing outward."""
    img = np.full((200, 220), 255, dtype=np.uint8)
    t = thickness
    img[20 - t + 1 : 21, 30 - t + 1 : 201 + t - 1] = 0  # top
    img[180 : 180 + t, 30 - t + 1 : 201 + t - 1] = 0  # bottom
    img[20 - t + 1 : 180 + t, 30 - t + 1 : 31] = 0  # left
    img[20 - t + 1 : 180 + t, 200 : 200 + t] = 0  # right
    return img


def test_frame_is_the_inner_line_of_each_spine():
    assert find_frame(boxed()) == Frame(left=30, top=20, right=200, bottom=180)
    assert find_frame(boxed(3)) == Frame(left=30, top=20, right=200, bottom=180)


def test_frame_without_top_and_right_spines():
    # Only the left and bottom spines (a common style): the frame closes at
    # the ends of those two lines.
    img = np.full((200, 220), 255, dtype=np.uint8)
    img[180, 30:201] = 0
    img[20:181, 30] = 0
    assert find_frame(img) == Frame(left=30, top=20, right=200, bottom=180)


def test_a_dark_marker_cluster_is_not_a_spine():
    img = boxed()
    img[90:96, 60:66] = 0
    assert find_frame(img) == Frame(left=30, top=20, right=200, bottom=180)


def test_outward_ticks_on_both_axes():
    img = boxed(2)
    for c in (40, 80, 120, 160):
        img[182:187, c] = 0  # below the bottom spine (rows 180-181)
    for r in (30, 100, 170):
        img[r, 24:29] = 0  # left of the left spine (columns 29-30)
    img[195, 100:110] = 0  # a tick label further down, not touching
    frame = find_frame(img)
    xt, yt = find_ticks(img, frame)
    assert xt == [40, 80, 120, 160]
    assert yt == [170, 100, 30]  # bottom first: ordered by increasing value


def test_two_px_wide_ticks_report_their_centre():
    img = boxed()
    img[181:185, 50:52] = 0
    img[181:185, 150:152] = 0
    img[60, 25:30] = 0
    img[140, 25:30] = 0
    xt, yt = find_ticks(img, find_frame(img))
    assert xt == [50.5, 150.5]
    assert yt == [140, 60]


def test_specks_touching_the_spine_are_not_ticks():
    # JPEG ringing leaves single dark pixels just outside a spine; a tick
    # mark reaches further out.
    img = boxed()
    for c in (50, 150):
        img[181:186, c] = 0
    img[181, 70] = 0
    img[181, 71] = 0
    img[100, 29] = 0
    for r in (60, 140):
        img[r, 25:30] = 0
    xt, yt = find_ticks(img, find_frame(img))
    assert xt == [50, 150]
    assert yt == [140, 60]
