"""Controle de menus por gestos, reaproveitando os menus falados.

Trabalha por duck typing sobre o Menu de kart_acessivel/menus.py
(move(delta), current, announcement()), sem importar o pacote do jogo:
assim o módulo é testável isolado e não quebra o desktop.

Gestos (definição do Juan): deslizar para a direita avança um item,
para a esquerda volta um item, dois toques entram no item atual e
arrastar para baixo volta à tela anterior. Deslizar para cima repete
o anúncio do item atual (proposta, para quem perdeu a fala).
Cancelamento de toque não move nem ativa nada.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional

from .gestures import Gesture


@dataclass(frozen=True)
class MenuAction:
    kind: str  # 'move', 'activate', 'back', 'announce' ou 'none'
    item: Any = None
    announcement: str = ""


class GestureMenuController:
    def __init__(
        self,
        menu: Any,
        speak: Optional[Callable[..., None]] = None,
    ) -> None:
        self.menu = menu
        self.speak = speak

    def announce(self, interrupt: bool = True) -> str:
        text = self.menu.announcement()
        if self.speak is not None:
            try:
                self.speak(text, interrupt=interrupt)
            except TypeError:
                self.speak(text)
        return text

    def handle(self, gesture: Gesture) -> MenuAction:
        if gesture is Gesture.SWIPE_RIGHT:
            self.menu.move(1)
            return MenuAction("move", self.menu.current, self.announce())
        if gesture is Gesture.SWIPE_LEFT:
            self.menu.move(-1)
            return MenuAction("move", self.menu.current, self.announce())
        if gesture is Gesture.DOUBLE_TAP:
            return MenuAction("activate", self.menu.current, "")
        if gesture is Gesture.SWIPE_DOWN:
            return MenuAction("back", None, "")
        if gesture is Gesture.SWIPE_UP:
            return MenuAction("announce", self.menu.current, self.announce())
        # TAP, TOUCH_DOWN/UP, CANCELLED, segundo dedo: nada no menu.
        return MenuAction("none", self.menu.current, "")
