"""Testes v13: identidade do kart 3D legível de trás.

Bloqueantes medidos no print da corrida (julgamento sênior sem
aliviar): capacete, macacão e carroceria na mesma cor do piloto
(bloco monocromático), aerofólio como placa da cor do kart,
pneu como bloco preto e sombra de contato com a luminância do
asfalto (kart flutuando). A v13 separa as três massas por
luminância, como a cena hero e o logo já faziam.
"""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from kart_acessivel import render3d  # noqa: E402


def _lum(color):
    return 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]


def _colors(mesh, material):
    return {face.color for face in mesh.faces
            if face.material == material}


class KartIdentityV13Test(unittest.TestCase):
    def test_helmet_suit_body_separated_by_luminance(self):
        # Todos os pilotos, nos três LODs: capacete claro (ou
        # marinho no kart branco), macacão escuro, carroceria na
        # cor do piloto — nenhuma massa funde com a vizinha.
        colors = render3d._kart_colors()
        for index, body in enumerate(colors):
            for lod in range(3):
                mesh = render3d.build_kart_mesh(
                    color=body, color_index=index, lod=lod)
                helmet = _colors(mesh, "capacete")
                suit = _colors(mesh, "macacao")
                self.assertTrue(helmet and suit)
                for h in helmet:
                    if _lum(body) > 205:  # kart branco inverte
                        self.assertLess(_lum(h), 80, (index, lod, h))
                    else:
                        self.assertGreater(_lum(h), 220, (index, lod, h))
                        # Banda na cor do piloto escurecida: visível
                        # sobre o capacete claro até no amarelo.
                        band = _colors(mesh, "capacete-padrao")
                        self.assertTrue(band)
                        for b in band:
                            self.assertLess(_lum(b), _lum(h) - 60,
                                            (index, lod, b))
                for s in suit:
                    # v26: macacao marinho (cor do piloto levada
                    # ao azul-marinho, como o hero) — bem mais
                    # ESCURO que a carroceria saturada; o pastel
                    # claro da v23 sumia atras do volante e o
                    # tronco nem aparecia (juiz 94/100).
                    self.assertLess(_lum(s), _lum(body) - 25,
                                    (index, lod, s))
                    self.assertNotEqual(s, tuple(body[:3]))

    def test_wing_is_carbon_not_body_color(self):
        for index, body in enumerate(render3d._kart_colors()):
            for lod in range(3):
                mesh = render3d.build_kart_mesh(
                    color=body, color_index=index, lod=lod)
                wing = _colors(mesh, "aerofolio")
                self.assertTrue(wing)
                for w in wing:
                    self.assertLess(_lum(w), 60, (index, lod, w))
                    self.assertNotEqual(w, tuple(body[:3]))

    def test_tire_stripe_and_face_budgets(self):
        for lod in range(3):
            mesh = render3d.build_kart_mesh(lod=lod, include_wheels=True)
            self.assertLessEqual(
                len(mesh.faces), render3d.KART_LOD_FACE_BUDGETS[lod],
                f"LOD{lod} estourou o orçamento de faces")
            stripe = _colors(mesh, "pneu-faixa")
            if lod < 2:
                # Faixa dourada do jogador quebra o bloco preto.
                self.assertIn(render3d._GOLD, stripe)
            else:
                self.assertFalse(stripe)


if __name__ == "__main__":
    unittest.main()
