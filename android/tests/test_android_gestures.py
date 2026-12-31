import math
import os
import sys
import unittest

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from eternal_android.gestures import (
    Gesture,
    GestureConfig,
    GestureRecognizer,
    TouchEvent,
)
from eternal_android.menu_control import GestureMenuController


def swipe(rec, x1, y1, x2, y2, t=0.0, duration=0.15):
    rec.feed(TouchEvent("down", x1, y1, t))
    return rec.feed(TouchEvent("up", x2, y2, t + duration))


def tap(rec, x=100, y=100, t=0.0):
    rec.feed(TouchEvent("down", x, y, t))
    return rec.feed(TouchEvent("up", x, y, t + 0.1))


class GestureTest(unittest.TestCase):
    def test_swipe_right_and_left(self):
        rec = GestureRecognizer()
        self.assertIs(swipe(rec, 100, 100, 220, 105), Gesture.SWIPE_RIGHT)
        self.assertIs(swipe(rec, 220, 100, 100, 95, t=1), Gesture.SWIPE_LEFT)

    def test_swipe_down_is_back_and_up_is_announce(self):
        rec = GestureRecognizer()
        self.assertIs(swipe(rec, 100, 100, 105, 260), Gesture.SWIPE_DOWN)
        self.assertIs(swipe(rec, 100, 260, 105, 100, t=1), Gesture.SWIPE_UP)

    def test_diagonal_does_not_become_swipe(self):
        rec = GestureRecognizer()
        self.assertIs(swipe(rec, 100, 100, 180, 175), Gesture.TOUCH_UP)

    def test_double_tap(self):
        rec = GestureRecognizer()
        self.assertIs(tap(rec, t=0.0), Gesture.TAP)
        self.assertIs(tap(rec, t=0.25), Gesture.DOUBLE_TAP)

    def test_slow_second_tap_is_not_double(self):
        rec = GestureRecognizer()
        self.assertIs(tap(rec, t=0.0), Gesture.TAP)
        self.assertIs(tap(rec, t=2.0), Gesture.TAP)

    def test_second_finger_has_own_events(self):
        rec = GestureRecognizer()
        self.assertIs(
            rec.feed(TouchEvent("down", 100, 100, 0.0, finger_id=0)),
            Gesture.TOUCH_DOWN,
        )
        self.assertIs(
            rec.feed(TouchEvent("down", 300, 100, 0.05, finger_id=1)),
            Gesture.SECOND_TOUCH_DOWN,
        )
        self.assertIs(
            rec.feed(TouchEvent("up", 300, 100, 0.1, finger_id=1)),
            Gesture.SECOND_TOUCH_UP,
        )
        self.assertIs(
            rec.feed(TouchEvent("up", 240, 100, 0.2, finger_id=0)),
            Gesture.SWIPE_RIGHT,
        )
        self.assertFalse(rec.touching)
        self.assertFalse(rec.second_touching)

    def test_cancel_clears_everything_once(self):
        rec = GestureRecognizer()
        rec.feed(TouchEvent("down", 100, 100, 0.0, finger_id=0))
        rec.feed(TouchEvent("down", 300, 100, 0.05, finger_id=1))
        self.assertIs(
            rec.feed(TouchEvent("cancel", 100, 100, 0.1, finger_id=0)),
            Gesture.CANCELLED,
        )
        self.assertFalse(rec.touching)
        self.assertFalse(rec.second_touching)
        # Cancel repetido / up atrasado não travam nem viram gesto.
        self.assertIsNone(
            rec.feed(TouchEvent("cancel", 100, 100, 0.2, finger_id=0))
        )
        self.assertIsNone(rec.feed(TouchEvent("up", 100, 100, 0.2)))
        # E o reconhecedor volta a funcionar.
        self.assertIs(tap(rec, t=1.0), Gesture.TAP)

    def test_thresholds_scale_with_density(self):
        # 420 dpi: 36 dp = 94,5 px. Deslize de 80 px é curto demais.
        rec = GestureRecognizer(GestureConfig.from_dpi(420))
        self.assertIs(swipe(rec, 0, 100, 80, 100), Gesture.TAP)
        self.assertIs(
            swipe(rec, 0, 100, 200, 100, t=1), Gesture.SWIPE_RIGHT
        )

    def test_slow_drag_is_not_swipe(self):
        rec = GestureRecognizer()
        result = swipe(rec, 100, 100, 300, 100, duration=2.0)
        self.assertIs(result, Gesture.TOUCH_UP)

    def test_nan_events_ignored_and_invalid_config_rejected(self):
        rec = GestureRecognizer()
        self.assertIsNone(rec.feed(TouchEvent("down", math.nan, 0, 0.0)))
        self.assertFalse(rec.touching)
        with self.assertRaises(ValueError):
            GestureConfig(density=0)
        with self.assertRaises(ValueError):
            GestureConfig.from_dpi(math.inf)


class FakeItem:
    def __init__(self, label, action):
        self.label = label
        self.action = action


class FakeMenu:
    """Imita a interface de kart_acessivel.menus.Menu."""

    def __init__(self):
        self.items = [
            FakeItem("Jogar", "play"),
            FakeItem("Configurações", "settings"),
            FakeItem("Sair", "quit"),
        ]
        self.index = 0

    @property
    def current(self):
        return self.items[self.index]

    def move(self, delta):
        self.index = (self.index + delta) % len(self.items)
        return self.current

    def announcement(self):
        return (
            f"Menu principal. Item {self.index + 1} de "
            f"{len(self.items)}: {self.current.label}."
        )


class MenuControlTest(unittest.TestCase):
    def test_gestures_navigate_activate_and_back(self):
        spoken = []
        menu = FakeMenu()
        ctl = GestureMenuController(
            menu, speak=lambda text, interrupt=True: spoken.append(text)
        )
        action = ctl.handle(Gesture.SWIPE_RIGHT)
        self.assertEqual(action.kind, "move")
        self.assertEqual(action.item.action, "settings")
        self.assertIn("Item 2 de 3", spoken[-1])
        ctl.handle(Gesture.SWIPE_LEFT)
        ctl.handle(Gesture.SWIPE_LEFT)  # circular: volta para Sair
        self.assertEqual(menu.current.action, "quit")
        action = ctl.handle(Gesture.DOUBLE_TAP)
        self.assertEqual((action.kind, action.item.action), ("activate", "quit"))
        self.assertEqual(ctl.handle(Gesture.SWIPE_DOWN).kind, "back")
        self.assertEqual(ctl.handle(Gesture.SWIPE_UP).kind, "announce")
        self.assertEqual(ctl.handle(Gesture.TAP).kind, "none")
        self.assertEqual(ctl.handle(Gesture.CANCELLED).kind, "none")
        self.assertEqual(menu.current.action, "quit")  # cancel não move


if __name__ == "__main__":
    unittest.main()
