# Protocolo do servidor online — jogo de kart acessível

Este documento descreve como o cliente do jogo conversa com o servidor
(`kart_acessivel/server.py`, iniciado por `run_server.py`, `run_server.sh`
ou `run_server.bat`). O servidor usa somente a biblioteca padrão do Python.

## Transporte

- **TCP**, porta padrão **8765** (configurável com `--port`; endereço com
  `--host`, padrão `0.0.0.0`, ou seja, todas as redes).
- Cada mensagem é um **objeto JSON em uma única linha**, terminada por
  newline (`\n`), codificada em **UTF-8**.
- Toda mensagem tem o campo `"type"`.
- Linhas vazias são ignoradas (podem servir de keep-alive).
- Mensagens inválidas (JSON quebrado, tipo desconhecido, campos errados)
  recebem uma resposta `error` e **não** derrubam a conexão nem o servidor.
  Mensagens maiores que 64 KiB são recusadas.
- Não há login nem senha: quem tem o código da sala entra nela. Para jogar
  pela internet, libere/redirecione a porta no roteador e no firewall.

## Cliente → servidor

### Criar sala

```json
{"type": "create_room", "name": "Ana", "track_index": 0, "difficulty": "normal", "laps": 3}
```

- `name`: nome do jogador (texto; é limpo e limitado a 24 caracteres).
- `track_index`: índice da pista na lista de pistas do jogo (inteiro válido).
- `difficulty`: `"facil"`, `"normal"` ou `"dificil"` (aceita acentos e
  `easy`/`medium`/`hard`, normalizando para esses três valores).
- `laps`: número de voltas (inteiro, limitado ao intervalo de 1 a 10).
- Quem cria a sala é o **anfitrião**. Não é possível criar/entrar em outra
  sala sem sair da atual (`leave`).

### Entrar em uma sala

```json
{"type": "join_room", "code": "ABCD", "name": "Bruno"}
```

- `code`: código de 4 letras da sala (maiúsculas/minúsculas tanto faz).
- Máximo de **8 jogadores** por sala.
- Entrar depois que a corrida começou é recusado com `error` explicando o
  motivo (o mesmo vale para sala cheia ou código inexistente).

### Ficar pronto

```json
{"type": "ready"}
```

Marca o jogador como pronto na sala de espera. Opcionalmente aceita
`"ready": true/false` para marcar/desmarcar. Todos os jogadores recebem um
`room_update` com o novo estado.

### Iniciar a corrida

```json
{"type": "start"}
```

Somente o **anfitrião** pode iniciar, e basta **1 jogador** na sala —
treino solo online é permitido. Não é obrigatório que todos estejam
prontos. Após o término de uma corrida (`race_finished`), o anfitrião pode
enviar `start` de novo para uma revanche com os mesmos jogadores.

### Enviar comandos (durante a corrida)

```json
{"type": "input", "steer": -0.5, "accelerate": true, "brake": false, "use_item": false}
```

- `steer`: direção, de `-1` (esquerda) a `1` (direita). Valores fora do
  intervalo são limitados; valores inválidos viram `0`.
- `accelerate`, `brake`, `use_item`: booleanos. `brake` freia e, com o
  kart parado (ou já em ré), continua de ré enquanto estiver ativo;
  `accelerate` volta a andar para a frente.
- O servidor guarda o **último** input de cada jogador e o aplica a cada
  tick da simulação (20 vezes por segundo). Envie um novo `input` sempre
  que os comandos mudarem (ou periodicamente, se preferir).
- `use_item` é tratado como "apertou o botão": fica pendente até o próximo
  tick e é consumido nele, mesmo que outro `input` sem item chegue antes.

### Sair da sala

```json
{"type": "leave"}
```

Sai da sala (os demais recebem `room_update`), mas mantém a conexão aberta:
o jogador pode criar ou entrar em outra sala em seguida. Fechar a conexão
tem o mesmo efeito de sair.

### Ping

```json
{"type": "ping"}
```

O servidor responde `{"type": "pong"}`. Útil para testar a conexão e medir
latência.

## Servidor → cliente

### Sala criada

```json
{"type": "room_created", "code": "ABCD", "player_id": "1a2b3c4d", "is_host": true}
```

Em seguida chega também um `room_update` com o estado completo da sala.

### Entrou na sala

```json
{"type": "joined", "code": "ABCD", "player_id": "5e6f7a8b", "is_host": false,
 "room": {"code": "ABCD", "track_index": 0, "difficulty": "normal", "laps": 3,
          "state": "lobby",
          "players": [{"id": "1a2b3c4d", "name": "Ana", "ready": false, "is_host": true},
                      {"id": "5e6f7a8b", "name": "Bruno", "ready": false, "is_host": false}]}}
```

Logo depois, todos na sala (inclusive quem entrou) recebem `room_update`.

### Atualização da sala

```json
{"type": "room_update",
 "room": {"code": "ABCD", "track_index": 0, "difficulty": "normal", "laps": 3,
          "state": "lobby",
          "players": [{"id": "1a2b3c4d", "name": "Ana", "ready": true, "is_host": true}]}}
```

Enviado sempre que algo muda na sala: entrada/saída de jogador, `ready`,
troca de anfitrião, início e fim da corrida. `state` da sala é `"lobby"`
(espera), `"racing"` (corrida em andamento) ou `"finished"` (corrida
encerrada, aguardando revanche ou saída).

### Corrida iniciada

```json
{"type": "race_started", "snapshot": {"state": "countdown", "countdown": 3, "time": 0,
 "players": [{"id": "1a2b3c4d", "name": "Ana", "distance": 0, "lateral": 0,
              "speed": 0, "lap": 1, "position": 1, "item": null, "finished": false}]}}
```

### Estado da corrida (broadcast ~20x/s)

```json
{"type": "state",
 "snapshot": {"state": "racing", "countdown": 0, "time": 12.35,
              "players": [{"id": "1a2b3c4d", "name": "Ana", "distance": 420.5,
                           "lateral": -0.2, "speed": 28.0, "lap": 1,
                           "position": 1, "item": "turbo", "finished": false}]},
 "events": [["item_box", {"item": "turbo"}]]}
```

- `snapshot` é o estado completo da corrida naquele instante (o mesmo
  formato de `race_started`): `state`, `countdown`, `time` e a lista de
  `players` com `id`, `name`, `distance`, `lateral`, `speed`, `lap`,
  `position`, `item` e `finished`.
- `item` é `null` (sem item) ou um destes três valores, exatamente como
  definidos em `kart_acessivel/race.py` (`ITEMS`): `"turbo"`, `"escudo"`
  ou `"oleo"` (sem acento no protocolo; na tela e na voz vira "óleo").
  Qualquer outro valor de item não faz parte do protocolo atual.
- `speed` é a velocidade em metros por segundo; valor negativo indica
  ré (o comando `brake` freia e, com o kart parado, engata a ré).
- `events` contém **somente** os eventos do jogador que está recebendo a
  mensagem, mais os eventos globais da corrida (por exemplo, alguém
  terminou). Cada evento é um par `["nome_do_evento", {detalhes}]`, como
  definido pelo módulo da corrida (`kart_acessivel/race.py`) — por exemplo
  `["item_box", {"item": "escudo"}]`, `["item_used", {"item": "oleo"}]`,
  `["position", {"position": 2}]`, `["lap", {"lap": 2}]`,
  `["finished", {"position": 1, "time": 95.2}]` e, como evento global,
  `["player_finished", {"id": ..., "name": ..., "position": 1}]`.

### Corrida encerrada

```json
{"type": "race_finished",
 "results": [{"id": "1a2b3c4d", "name": "Ana", "position": 1, "time": 95.2},
             {"id": "5e6f7a8b", "name": "Bruno", "position": 2, "time": 101.7}]}
```

`results` vem ordenado por `position`; `time` é o tempo de chegada em
segundos (ou o tempo da corrida, se o jogador não tiver tempo próprio).

### Erro

```json
{"type": "error", "message": "A corrida desta sala já começou; não é possível entrar agora. ..."}
```

A mensagem é um texto em português, pronto para ser falado ao jogador.

### Pong

```json
{"type": "pong"}
```

## Regras e comportamento

- **Códigos de sala**: 4 letras maiúsculas, únicos entre as salas abertas.
- **Capacidade**: até 8 jogadores por sala.
- **Anfitrião**: quem cria a sala. Se o anfitrião sair ou desconectar, o
  jogador mais antigo da sala vira o novo anfitrião (todos recebem
  `room_update`). Sala que fica vazia é apagada e o código deixa de valer.
- **Desconexão durante a corrida**: o jogador é removido da sala e da
  corrida; os demais continuam normalmente.
- **Simulação**: uma thread de tick por sala em corrida, a 20 Hz, com o
  `dt` real entre ticks limitado a 0,1 s (travadas não fazem o kart
  "teleportar"). Uma thread por cliente conectado lê as mensagens.
- **Validação**: nomes são limpos/limitados, `steer` é limitado a
  [-1, 1], voltas a [1, 10], e qualquer campo com tipo errado gera `error`
  ou é tratado como neutro (no caso de `input`, para não gerar spam de
  erros durante a corrida).

## Exemplo de fluxo

1. Ana conecta e envia `create_room` → recebe `room_created` (código
   `ABCD`) e `room_update`. Ela fala o código para o Bruno.
2. Bruno conecta e envia `join_room` com `ABCD` → recebe `joined` e
   `room_update`; Ana também recebe `room_update` vendo o Bruno.
3. Ambos enviam `ready` → `room_update` para os dois.
4. Ana (anfitriã) envia `start` → os dois recebem `room_update`
   (`state: "racing"`) e `race_started`.
5. Durante a corrida, cada um envia `input` quando os comandos mudam e
   recebe `state` ~20 vezes por segundo, com seus eventos.
6. Ao final, os dois recebem `race_finished` com as posições e tempos, e um
   `room_update` com `state: "finished"`. Ana pode enviar `start` de novo
   para revanche, ou cada um envia `leave`/desconecta.
