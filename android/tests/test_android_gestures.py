import os
import sys
import unittest

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from eternal_android.gestures import Gesture, GestureRecognizer, TouchEvent
from eternal_android.menu_control import GestureMenuController


def swipe(rec, x1, y1, x2, y2, t=0.0):
    rec.feed(TouchEvent("down", x1, y1, t))
    return rec.feed(TouchEvent("up", x2, y2, t + 0.15))


def tap(rec, x=100, y=100, t=0.0):
    rec.feed(TouchEvent("down", x, y, t))
    return rec.feed(TouchEvent("up", x, y, t + 0.1))


class GestureTest(unittest.TestCase):
    def test_swipe_right_and_left(self):
        rec = GestureRecognizer()
        self.assertIs(swipe(rec, 100, 100, 220, 105), Gesture.SWIPE_RIGHT)
        self.assertIs(swipe(rec, 220, 100, 100, 95, t=1), Gesture.SWIPE_LEFT)

    def test_swipe_down_is_back(self):
        rec = GestureRecognizer()
        self.assertIs(swipe(rec, 100, 100, 105, 260), Gesture.SWIPE_DOWN)

    def test_diagonal_does_not_become_swipe(self):
        rec = GestureRecognizer()
        result = swipe(rec, 100, 100, 180, 175)
        self.assertIs(result, Gesture.TOUCH_UP)

    def test_double_tap(self):
        rec = GestureRecognizer()
        self.assertIs(tap(rec, t=0.0), Gesture.TAP)
        self.assertIs(tap(rec, t=0.25), Gesture.DOUBLE_TAP)

    def test_slow_second_tap_is_not_double(self):
        rec = GestureRecognizer()
        self.assertIs(tap(rec, t=0.0), Gesture.TAP)
        self.assertIs(tap(rec, t=2.0), Gesture.TAP)

    def test_second_finger_ignored(self):
        rec = GestureRecognizer()
        rec.feed(TouchEvent("down", 100, 100, 0.0, finger_id=0))
        self.assertIsNone(
            rec.feed(TouchEvent("down", 300, 100, 0.05, finger_id=1))
        )
        self.assertIsNone(
            rec.feed(TouchEvent("up", 300, 100, 0.1, finger_id=1))
        )
        self.assertIs(
            rec.feed(TouchEvent("up", 240, 100, 0.2, finger_id=0)),
            Gesture.SWIPE_RIGHT,
        )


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
        ctl = GestureMenuController(menu, speak=spoken.append)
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
        self.assertEqual(ctl.handle(Gesture.TAP).kind, "none")


if __name__ == "__main__":
    unittest.main()
