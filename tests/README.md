# Testes do Eternal Cart

Suíte de testes automatizados do jogo, usando só a biblioteca padrão do
Python (`unittest`). Não precisa de pygame, placa de som, sintetizador de
voz nem interface gráfica: tudo roda headless e em silêncio, no Windows e
no Linux.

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
python3 -m unittest discover -s tests -p "test_online.py" -v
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
- `test_online.py` — `OnlineRace` (jogadores, contagem, inputs,
  `snapshot`, óleo, colisão, chegada) e integração de verdade:
  `KartServer` em `127.0.0.1` com porta efêmera (`port=0`), dois
  `NetClient` na mesma sala (criar, entrar, ready, start, inputs,
  mensagens `state` com os dois jogadores avançando), código de sala
  errado gerando `error`, desconexão de um jogador sem derrubar o outro
  nem o servidor, e o protocolo TCP/JSON por linha via socket puro
  (`ping`/`pong`, mensagens inválidas).

## Observações

- Os testes online usam apenas `localhost` e portas efêmeras; nada é
  exposto na rede e nenhum servidor precisa estar rodando antes.
- A contagem regressiva online dura 3 segundos de relógio real, então a
  suíte inteira leva alguns segundos. Os timeouts de rede são curtos e
  clientes/servidor são sempre fechados no `tearDown`.
- Os testes de áudio simulam a ausência de TTS/pygame para garantir
  silêncio mesmo numa máquina com som; a degradação graciosa é o
  comportamento esperado do jogo sem áudio.
