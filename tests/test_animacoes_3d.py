"""Testes do gerador de animações 3D (carros, pista e céu)."""
import importlib.util
import json
import math
import struct
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "gerar_animacoes_3d", ROOT / "tools" / "gerar_animacoes_3d.py")
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)


def read_glb(path):
    data = Path(path).read_bytes()
    magic, version, total = struct.unpack_from("<III", data, 0)
    assert magic == 0x46546C67 and version == 2 and total == len(data)
    js_len, js_type = struct.unpack_from("<II", data, 12)
    assert js_type == 0x4E4F534A
    gltf = json.loads(data[20:20 + js_len])
    bin_off = 20 + js_len
    bin_len, bin_type = struct.unpack_from("<II", data, bin_off)
    assert bin_type == 0x004E4942
    assert bin_off + 8 + bin_len == total
    return gltf


class TestAnimacoes3D(unittest.TestCase):
    def test_cenas_e_animacoes_esperadas(self):
        esperado = {
            "eternal-cart-carros-animacoes.glb": {
                "parado_motor", "acelerar", "frear", "curva_esquerda",
                "curva_direita", "drift", "turbo", "colisao_giro",
                "vitoria_pulo", "corrida_tres_karts"},
            "eternal-cart-pista-animacoes.glb": {
                "largada_semaforo", "caixas_e_itens_girando",
                "bandeiras_ondulando", "vento_nas_arvores", "farol_girando"},
            "eternal-cart-ceu-animacoes.glb": {
                "nuvens_passando", "sol_nascendo", "por_do_sol",
                "noite_estrelas", "passaros_voando", "arco_iris"},
            "eternal-cart-cena-completa.glb": {"corrida_completa", "largada"},
        }
        self.assertEqual(set(gen.BUILDERS), set(esperado))
        for filename, nomes in esperado.items():
            scene = gen.BUILDERS[filename]()
            self.assertEqual({n for n, _ in scene.animations}, nomes, filename)
            self.assertGreater(len(scene.nodes), 10)
            self.assertGreater(sum(m.triangle_count for m in scene.meshes), 1000)

    def test_canais_validos(self):
        for builder in gen.BUILDERS.values():
            scene = builder()
            for nome, channels in scene.animations:
                self.assertTrue(channels, nome)
                for node, path, times, values in channels:
                    self.assertTrue(0 <= node < len(scene.nodes), nome)
                    self.assertIn(path, ("translation", "rotation", "scale"))
                    self.assertEqual(len(times), len(values), nome)
                    self.assertTrue(all(b > a for a, b in zip(times, times[1:])))
                    for v in values:
                        self.assertTrue(all(math.isfinite(c) for c in v))
                        if path == "rotation":
                            self.assertAlmostEqual(
                                math.sqrt(sum(c * c for c in v)), 1.0, places=5)

    def test_glb_gerado_eh_valido(self):
        with tempfile.TemporaryDirectory() as tmp:
            for filename, builder in gen.BUILDERS.items():
                scene = builder()
                path = gen.write_glb(scene, Path(tmp) / filename)
                gltf = read_glb(path)
                self.assertEqual(gltf["asset"]["version"], "2.0")
                self.assertEqual(len(gltf["nodes"]), len(scene.nodes))
                self.assertEqual(len(gltf["animations"]), len(scene.animations))
                blob_len = gltf["buffers"][0]["byteLength"]
                for view in gltf["bufferViews"]:
                    self.assertLessEqual(
                        view["byteOffset"] + view["byteLength"], blob_len + 3)
                for acc in gltf["accessors"]:
                    self.assertLess(acc["bufferView"], len(gltf["bufferViews"]))
                for anim in gltf["animations"]:
                    for chan in anim["channels"]:
                        self.assertLess(chan["target"]["node"], len(gltf["nodes"]))


if __name__ == "__main__":
    unittest.main()
