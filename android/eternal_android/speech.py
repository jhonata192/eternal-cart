"""Camada de fala do Android via Prism, com fallback silencioso.

Prism (ethindp/prism; pacote Python prismatoid, módulo prism) no
Android usa o leitor de tela em execução, como o TalkBack, ou o TTS
do Android, exigindo Android 8/API 26 ou superior.

Cuidados de implementação já pesquisados:
- o app precisa incluir o arquivo de biblioteca do Prism preservando
  o manifesto mesclado, senão o contexto da aplicação não inicializa;
- a inicialização do backend de fala NÃO pode rodar na thread
  principal: ela espera um callback da thread principal e trava até
  dar timeout. Por isso a criação roda numa thread separada aqui.

Se o Prism não estiver disponível (desktop, build sem a biblioteca,
erro de inicialização), a fala cai para um fallback registrável e o
jogo continua abrindo. Nunca dois caminhos falando juntos.
"""

from __future__ import annotations

import threading
from typing import Any, Callable, Optional


class AndroidSpeech:
    def __init__(
        self,
        fallback: Optional[Callable[[str], None]] = None,
        init_timeout: float = 5.0,
    ) -> None:
        self.fallback = fallback
        self.init_timeout = init_timeout
        self.backend: Any = None
        self.backend_name = "fallback"
        self.last_error: Optional[str] = None
        self.spoken_fallback: list[str] = []

    def initialize(self) -> bool:
        """Tenta criar o backend Prism fora da thread principal."""
        result: dict[str, Any] = {}

        def _create() -> None:
            try:
                import prism  # type: ignore

                create = getattr(prism, "create_best", None)
                if create is None:
                    raise AttributeError("prism.create_best não encontrado")
                result["backend"] = create()
            except Exception as exc:  # Prism ausente ou falhou: fallback
                result["error"] = f"{type(exc).__name__}: {exc}"

        worker = threading.Thread(target=_create, daemon=True)
        worker.start()
        worker.join(self.init_timeout)
        if worker.is_alive():
            self.last_error = "timeout ao inicializar o Prism"
            return False
        if "backend" not in result:
            self.last_error = result.get("error", "Prism indisponível")
            return False
        self.backend = result["backend"]
        self.backend_name = "prism"
        return True

    def speak(self, text: str) -> bool:
        if not text:
            return False
        if self.backend is not None:
            for method in ("speak", "output", "say"):
                fn = getattr(self.backend, method, None)
                if callable(fn):
                    try:
                        fn(text)
                        return True
                    except Exception as exc:
                        self.last_error = f"{type(exc).__name__}: {exc}"
                        break
            self.backend = None
            self.backend_name = "fallback"
        self.spoken_fallback.append(text)
        if self.fallback is not None:
            self.fallback(text)
        return False
