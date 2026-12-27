# Testes do Eternal Cart

Suíte de testes automatizados do jogo, usando só a biblioteca padrão do
Python (`unittest`). Não precisa de placa de som, sintetizador de voz
nem interface gráfica: tudo roda headless e em silêncio, no Windows e
no Linux. Só o smoke da camada gráfica (`test_game_smoke.py`) usa o
pygame — com drivers SDL `dummy`, sem abrir janela — e pula com motivo
claro se ele não estiver instalado.

## Como rodar

A partir da raiz do projeto (a pasta que contém `kart_acessivel/` e
`tests/`):

```sh
python3 -m unittest discover -s tests -v
```

No Windows, se `python3` não existir, use `py -m unittest discover -s tests -v`.

Para rodar um arquivo só:

```sh
python3 -m unittest discover -s tests -p "test_track_race.py" -v
python3 -m unittest discover -s tests -p "test_audio_config_menus.py" -v
python3 -m unittest discover -s tests -p "test_accessibility.py" -v
python3 -m unittest discover -s tests -p "test_online.py" -v
python3 -m unittest discover -s tests -p "test_game_smoke.py" -v
python3 -m unittest discover -s tests -p "test_balance.py" -v
python3 -m unittest discover -s tests -p "test_speech_queue.py" -v
```

## O que cada arquivo cobre

- `test_track_race.py` — pistas (`get_tracks`, `Track.curve_at`,
  `lap_length`), contagem regressiva, corrida offline simulada até o fim
  com direção simples (voltas, posição, avisos de curva, caixas e uso de
  item), física de acelerar/frear/virar/fora da pista, dificuldades e
  determinismo com `seed`.
- `test_audio_config_menus.py` — geração de tons PCM (`generate_tone`:
  tamanho, formato estéreo 16-bit, frequência, volume), panorâmica
  esquerda/direita (`pan_pcm`), `Speech` e `SoundBank` sem backend de
  áudio (não lançam exceção), `Settings` salvar/carregar/validar e menus
  falados (navegação circular, `announcement`, construtores de menu e
  `TUTORIAL_PAGES`).
- `test_accessibility.py` — acessibilidade de ponta a ponta sem
  leitor de tela real: `Settings.accessibility_enabled`
  (`None` na primeira abertura, `True`/`False` depois, persistido em
  JSON e tolerante a arquivo antigo ou valor estranho), menu
  sim/não da primeira abertura e item `settings_accessibility` nas
  configurações, `Speech` com `backend_name`, `set_enabled` e
  `speak(..., force=True)` falando mesmo desligado (a pergunta da
  primeira tela) sem lançar exceção sem TTS, áudio posicional
  (`positional_gain` e `SoundBank.play_positional`: lado, distância,
  atrás mais baixo que na frente) e ré em `step_kart` (freio parado
  anda para trás com limite, acelerar sai da ré).
- `test_online.py` — `OnlineRace` (jogadores, contagem, inputs,
  `snapshot`, óleo, colisão, chegada) e integração de verdade:
  `KartServer` em `127.0.0.1` com porta efêmera (`port=0`), dois
  `NetClient` na mesma sala (criar, entrar, ready, start, inputs,
  mensagens `state` com os dois jogadores avançando), código de sala
  errado gerando `error`, desconexão de um jogador sem derrubar o outro
  nem o servidor, e o protocolo TCP/JSON por linha via socket puro
  (`ping`/`pong`, mensagens inválidas). Também a migração de
  anfitrião refletida no `NetClient.is_host` de quem fica (e o novo
  anfitrião iniciando a corrida), a pista/voltas do anfitrião
  acessíveis ao convidado (sala, `room_track_index`/`room_laps` e
  snapshot) e desmarcar o `ready` pela API do cliente.
- `test_game_smoke.py` — smoke headless da camada de jogo
  (`game.py`/`main.py`/`run_server.py`): importação e `--help` sem
  janela, primeira tela de acessibilidade sem config salva (falada com
  `force=True`, sem gravar escolha), responder S/N persistindo no
  `config.json` de um `HOME` temporário, reabertura respeitando a
  escolha (desligada = nenhuma fala de menu; ligada = menu anunciado)
  e o smoke de frames (`--smoke`) entrando na corrida e saindo com 0.
  A voz é um gravador falso: nenhum teste fala de verdade.
- `test_balance.py` — equilíbrio da Etapa 1 no jogo real: piloto
  audível (bip de curva + tom de freio, `tools/balance_etapa1.py`),
  dt=1/60, 7 oponentes e voltas padrão (2), cobrando as metas por
  perfil x dificuldade (fácil acolhe o novato e frear vence
  nunca-frear; normal disputado e vencível; difícil exige
  especialista), itens sem decidir sozinhos, turbo que realmente
  ganha distância e duração rumo a 2–3 min.
- `test_speech_queue.py` — fila de fala e saturação de áudio: teto de
  anúncios pendentes com descarte do mais antigo de menor prioridade,
  ordem por prioridade, coalescência por chave e de repetições
  idênticas, expiração (TTL) sem falar, `interrupt` descartando
  pendentes menores, ducking durante a fala e o teto de motores
  posicionais (roubo só do canal do oponente mais distante, liberação
  ao afastar/`stop_all`).

## Observações

- Os testes online usam apenas `localhost` e portas efêmeras; nada é
  exposto na rede e nenhum servidor precisa estar rodando antes.
- A contagem regressiva online dura 3 segundos de relógio real, então a
  suíte inteira leva alguns segundos. Os timeouts de rede são curtos e
  clientes/servidor são sempre fechados no `tearDown`.
- Os testes de áudio simulam a ausência de TTS/pygame para garantir
  silêncio mesmo numa máquina com som; a degradação graciosa é o
  comportamento esperado do jogo sem áudio.
- O smoke gráfico isola `HOME`/`USERPROFILE` num diretório temporário
  e restaura o ambiente: a config do jogador de verdade nunca é lida
  nem escrita pela suíte.
