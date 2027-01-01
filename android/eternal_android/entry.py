"""Ponto de entrada Android, sem quebrar o jogo desktop.

Monta as peças (gestos por densidade, menu, corrida/inclinação,
sensor, fala Prism/TTS em thread única) e oferece ``--check`` para
conferir a configuração sem aparelho -- o CI roda isso e falha se
quebrar. Nada aqui é importado pelo main.py desktop, e o APK executa
este caminho (android/main.py vira o main.py da árvore montada por
android/stage_app.py), nunca o main.py desktop da raiz.

Estratégia TalkBack decidida nesta frente (aguardando aprovação do
Juan/Jhonata e prova no aparelho): gestos próprios com o TalkBack
suspenso durante o jogo. Com o TalkBack ligado, deslize/toque duplo
são gestos dele e podem nunca chegar ao SDL; o Android não dá ao app
um modo de toque direto que contorne o leitor. Suspenso o TalkBack, o
jogo fala por conta própria via Prism Android (SDK oficial) ou TTS. A primeira
tela falada precisa ensinar a suspender/retomar o TalkBack (atalho de
acessibilidade, ex.: segurar os dois botões de volume) antes de
qualquer menu -- sem isso o jogador cego fica preso fora ou dentro
do jogo. Isso é proposta documentada, não prova: só o teste em
aparelho com TalkBack ligado e suspenso confirma.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import threading
import queue

_HERE = os.path.dirname(os.path.abspath(__file__))
_ANDROID_DIR = os.path.dirname(_HERE)
for _path in (_ANDROID_DIR, os.path.dirname(_ANDROID_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from eternal_android.app_loop import FIRST_SCREEN_SPEECH, AndroidApp, run_loop  # noqa: E402
from eternal_android.error_log import (  # noqa: E402
    log_notice_for,
    write_error_log,
    write_session_log,
)  # noqa: E402
from eternal_android.gestures import GestureConfig, GestureRecognizer  # noqa: E402
from eternal_android.race_control import RaceController  # noqa: E402
from eternal_android.sensor import PlyerAccelerometer  # noqa: E402
from eternal_android.speech import AndroidSpeech  # noqa: E402
from eternal_android.tts_fallback import AndroidTtsFallback  # noqa: E402

TALKBACK_STRATEGY = (
    "gestos próprios com TalkBack suspenso durante o jogo; "
    "fala do jogo via Prism/TTS; primeira tela ensina suspender/retomar"
)



def screen_density_dpi() -> float:
    """Dpi da tela quando o SDL/pygame estiver de pé; 160 sem janela."""
    try:
        import pygame

        pygame.display.init()
        sizes = pygame.display.get_desktop_sizes()
        # pygame não expõe dpi de forma portátil; sem leitura real,
        # 160 dpi (density 1) é o padrão seguro e o --check avisa.
        _ = sizes
    except Exception:
        pass
    return 160.0


def build_components(dpi: float = 160.0, on_stage=None) -> dict:
    # Voz: Prism Android oficial (AAR arm64 + wheel arm64) primeiro;
    # reserva REAL: TTS do Android via ponte Java TtsBridge, sem
    # proxy PythonJavaClass (classloader) e sem silencio.
    speech = AndroidSpeech(
        fallback=AndroidTtsFallback(on_stage=on_stage),
        on_stage=on_stage,
        defer_prism=True,
    )
    return {
        "speech": speech,
        "gestures": GestureRecognizer(GestureConfig.from_dpi(dpi)),
        "race": RaceController(),
        "sensor": PlyerAccelerometer(),
        "orientation": "landscape",
        "min_android_api": 26,
        "target_android_api": 34,
        "arch": "arm64-v8a",
        "talkback_strategy": TALKBACK_STRATEGY,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="eternal-cart-android")
    parser.add_argument(
        "--check",
        action="store_true",
        help="monta os componentes e mostra a configuração, sem abrir janela",
    )
    parser.add_argument(
        "--dpi", type=float, default=160.0, help="dpi da tela para os gestos"
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    _stage_queue = queue.Queue()
    def _stage_writer():
        while True:
            first = _stage_queue.get()
            if first is None:
                return
            lines = [first]
            try:
                while len(lines) < 50:
                    lines.append(_stage_queue.get(timeout=0.25))
            except queue.Empty:
                pass
            try:
                write_session_log("".join(lines))
            except Exception:
                pass
    threading.Thread(target=_stage_writer, daemon=True).start()
    def stage(message: str) -> None:
        # Log assincrono em lote: MediaStore sincrono a cada gesto
        # (consulta+abre+escreve+fecha, varias vezes por toque)
        # era o delay dos gestos/menus no aparelho.
        _stage_queue.put(f"etapa: {message}\n")

    session_path = None
    log_notice = ""
    if not args.check:
        session_path = write_session_log("Eternal Cart Android iniciando (abertura segura: log antes de som/musica/Prism/graficos)")
        log_notice = log_notice_for(session_path)
        stage(f"inicio; log em {session_path}")
        stage("antes de montar componentes (fala TTS/gestos/sensor; Prism adiado)")
    try:
        components = build_components(dpi=args.dpi, on_stage=None if args.check else stage)
        if not args.check:
            stage("componentes montados")
    except ValueError as exc:
        print(f"configuração inválida: {exc}", file=sys.stderr)
        return 2
    speech = components["speech"]
    if args.check:
        # Sobe a thread de voz e enfileira um anúncio: prova que a
        # fila/thread funcionam sem travar a thread principal. Sem
        # Prism neste ambiente, cai no TTS limitado e logado.
        speech.initialize()
        speech.speak("Eternal Cart Android, verificação.", interrupt=True)
        print("Eternal Cart Android: componentes montados")
        print(f"orientação: {components['orientation']}")
        print(
            f"API Android: mínima {components['min_android_api']}, "
            f"alvo {components['target_android_api']}, "
            f"arquitetura {components['arch']}"
        )
        print(f"gestos: limiares em dp, densidade {args.dpi / 160.0:.3f}")
        print(f"fala: thread única, backend {speech.backend_name}")
        print("logs: Documentos/Eternal Cart (MediaStore.Files, sem Android/data)")
        print(f"TalkBack: {components['talkback_strategy']}")
        print(
            "corrida: segurar dedo acelera, inclinação vira, "
            "freio 2º dedo, item deslizar p/ cima, pausa deslizar "
            "p/ baixo, status toque duplo; menu completo, música, "
            "sons e gráficos 2D ligados"
        )
        speech.shutdown()
        return 0
    # Loop real: sem ele o processo terminava sozinho e o app
    # "abria e fechava" no aparelho (teste de 29/12/2026).
    try:
        stage("antes de importar pygame")
        import pygame
        stage("pygame importado; antes de montar app/menu/configuracoes")
        app = AndroidApp(
            speech,
            components["gestures"],
            log_notice=log_notice,
            on_stage=stage,
            race_controller=components["race"],
            sensor=components["sensor"],
        )
        speech.on_speaking = app.speech_audio_state
        speech.on_speaking = app.speech_audio_state

        def _start_speech() -> None:
            # Só depois da janela e do primeiro flip: nenhuma
            # espera de fala segura a presplash na tela.
            stage("inicializando fala TTS (pontes Java na thread principal; Prism adiado)")
            speech.prewarm_java_bridges()
            speech.initialize()
            stage("fala inicializada (thread de pé)")

        stage("app/menu montados; antes do loop SDL")
        result = run_loop(
            pygame, app, on_stage=stage, on_first_flip=_start_speech
        )
        write_session_log("Eternal Cart Android encerrado normalmente")
        return result
    except BaseException as exc:  # nunca fechar em silêncio
        path = write_error_log(exc)
        try:
            speech.initialize()
            speech.speak(
                "Erro no Eternal Cart. O aplicativo vai fechar. "
                + log_notice_for(path),
                interrupt=True,
            )
            import time

            time.sleep(3)
        except Exception:
            pass
        print(f"erro: {exc!r}; log em {path}", file=sys.stderr)
        return 1
    finally:
        speech.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
