from app.utils.win32 import Rect
from app.window.island import ease_out_quint, interpolate


def test_rect_contains_points_inside_only():
    rect = Rect(10, 10, 110, 60)

    assert rect.contains(10, 10)
    assert rect.contains(109, 59)
    assert not rect.contains(110, 30)  # borda direita é exclusiva


def test_interpolate_goes_from_start_to_end():
    collapsed = Rect(735, 12, 1185, 72)
    peek = Rect(560, 12, 1360, 232)

    assert interpolate(collapsed, peek, 0) == collapsed
    assert interpolate(collapsed, peek, 1) == peek
    assert interpolate(collapsed, peek, 0.5) == Rect(648, 12, 1272, 152)


def test_easing_starts_fast_and_ends_exactly_at_one():
    assert ease_out_quint(0) == 0
    assert ease_out_quint(1) == 1
    assert ease_out_quint(0.5) > 0.9  # já percorreu quase tudo na metade do tempo
