# Protocolo do servidor online — jogo de kart acessível

Este documento descreve como o cliente do jogo conversa com o servidor
(`kart_acessivel/server.py`, iniciado por `run_server.py`, `run_server.sh`
ou `run_server.bat` — os dois scripts preferem o Python do ambiente
virtual `.venv`, se ele existir). O servidor usa somente a biblioteca
padrão do Python.

## Transporte

- **TCP sobre IPv4**, porta padrão **8765** (configurável com `--port`;
  endereço com `--host`, padrão `0.0.0.0`, ou seja, todas as redes IPv4).
  **Endereços IPv6 não são aceitos**: o cliente conecta em um endereço
  IPv4 (ex.: `192.168.0.10`) ou em um nome que resolva para IPv4, e o
  servidor só escuta em IPv4.
- Cada mensagem é um **objeto JSON em uma única linha**, terminada por
  newline (`\n`), codificada em **UTF-8**.
- Toda mensagem tem o campo `"type"`.
- Linhas vazias são ignoradas (podem servir de keep-alive).
- Mensagens inválidas (JSON quebrado, tipo desconhecido, campos errados)
  recebem uma resposta `error` e **não** derrubam a conexão nem o servidor.
  Uma mensagem maior que 64 KiB é descartada com **um único** `error`, e o
  servidor ressincroniza na próxima quebra de linha (o restante da linha
  gigante não gera erros novos; a mensagem seguinte é lida normalmente).
- Não há login nem senha: quem tem o código da sala entra nela. Para jogar
  pela internet, libere/redirecione a porta no roteador e no firewall.
  Os limites básicos descritos em "Limites e proteção" valem também (e
  principalmente) nesse caso.

## Versão do protocolo (handshake)

A versão atual do protocolo é a **1**. Ao conectar, o cliente atualizado
envia o handshake e o servidor confirma:

```json
{"type": "hello", "version": 1}
{"type": "hello_ack", "version": 1}
```

- `create_room` e `join_room` também carregam o campo `"version"`.
- Se a versão informada for diferente da do servidor (no `hello` ou na
  criação/entrada em sala), o servidor responde `error` explicando a
  incompatibilidade ("Versão do protocolo incompatível: ... Atualize o
  jogo (ou o servidor) para a mesma versão") e **encerra a conexão**.
- Cliente antigo, que não envia `hello` nem `version`, continua aceito:
  ele fala a mesma versão 1, só sem o campo. Do mesmo modo, o cliente
  atual ignora o erro de "tipo desconhecido" que um servidor antigo
  devolve ao `hello` e segue usando o restante do protocolo.

## Cliente → servidor

### Handshake

```json
{"type": "hello", "version": 1}
```

Ver "Versão do protocolo" acima. O `NetClient` envia isso sozinho ao
conectar.

### Criar sala

```json
{"type": "create_room", "name": "Ana", "track_index": 0, "difficulty": "normal", "laps": 3, "version": 1}
```

- `name`: nome do jogador (texto; é limpo e limitado a 24 caracteres).
- `track_index`: índice da pista na lista de pistas do jogo (inteiro válido).
- `difficulty`: `"facil"`, `"normal"` ou `"dificil"` (aceita acentos e
  `easy`/`medium`/`hard`, normalizando para esses três valores).
  **A dificuldade não tem efeito na corrida online** — não há pilotos do
  computador no modo online. Ela é guardada na sala e informada aos
  convidados (no estado da sala e no snapshot) apenas como informação;
  quem escolhe a pista e as voltas é o anfitrião, e é isso que vale para
  todos.
- `laps`: número de voltas (inteiro, limitado ao intervalo de 1 a 10).
- Quem cria a sala é o **anfitrião**. Não é possível criar/entrar em outra
  sala sem sair da atual (`leave`).

### Entrar em uma sala

```json
{"type": "join_room", "code": "ABCD", "name": "Bruno", "version": 1}
```

- `code`: código de 4 letras da sala (maiúsculas/minúsculas tanto faz).
- Máximo de **8 jogadores** por sala.
- Entrar **durante** a corrida (`state: "racing"`) é recusado com `error`
  explicando o motivo (o mesmo vale para sala cheia ou código
  inexistente). Depois que a corrida termina (`state: "finished"`,
  aguardando revanche), entrar é **permitido**: o novo jogador recebe
  `joined` com o estado da sala, todos recebem `room_update` e ele já
  participa da revanche que o anfitrião iniciar (entra com `ready`
  desmarcado, como qualquer jogador na espera).
- Tentativas que falham são contadas (por conexão e por IP): estourado o
  limite, novas tentativas são recusadas com `error` pedindo para aguardar
  alguns segundos. Ver "Limites e proteção".

### Ficar pronto / desmarcar pronto

```json
{"type": "ready", "ready": true}
{"type": "ready", "ready": false}
```

Marca (`true`) ou desmarca (`false`) o jogador como pronto na sala de
espera. Sem o campo `"ready"`, vale `true`. Todos os jogadores recebem um
`room_update` com o novo estado. No cliente, é
`NetClient.send_ready()` / `NetClient.send_ready(False)`. Ao fim de uma
corrida o servidor zera o pronto de todos, então na revanche cada um marca
pronto de novo (desmarcar também funciona).

### Iniciar a corrida

```json
{"type": "start"}
```

Somente o **anfitrião** pode iniciar, e basta **1 jogador** na sala —
treino solo online é permitido. Não é obrigatório que todos estejam
prontos. Após o término de uma corrida (`race_finished`), o anfitrião pode
enviar `start` de novo para uma revanche na mesma pista e voltas, com quem
estiver na sala — inclusive quem entrou depois do fim da corrida anterior
(ver "Entrar em uma sala").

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
  tick da simulação (20 vezes por segundo). **Envie `input`
  periodicamente** durante a corrida (o jogo envia a 20 Hz): se ficarem
  **2 segundos sem input novo**, o comando volta ao **neutro**
  (sem acelerar, sem frear, direção reta) em vez de repetir o último para
  sempre — um cliente travado não fica acelerando sozinho.
- `use_item` é tratado como "apertou o botão": fica pendente até o próximo
  tick e é consumido nele, mesmo que outro `input` sem item chegue antes.
- `seq` (opcional, inteiro crescente por jogador): input com `seq` menor
  ou igual ao último aceito é **ignorado** (anti-replay — comando velho
  repetido não reaplica). O `NetClient` numera sozinho. Inputs acima de
  60/s por jogador são descartados em silêncio (o jogo envia a 20 Hz).
  A simulação é **autoritativa no servidor**: o cliente só manda comando,
  nunca posição/velocidade, então não há como teleportar o kart.

### Sair da sala

```json
{"type": "leave"}
```

Sai da sala (os demais recebem `room_update`), mas mantém a conexão aberta:
o jogador pode criar ou entrar em outra sala em seguida. Saída proposital
(`leave`, ou `NetClient.close()`, que manda `leave` antes) libera a vaga
**na hora** — inclusive a migração de anfitrião, se quem saiu era ele.

### Retomar a vaga após uma queda (reconexão)

```json
{"type": "resume", "code": "ABCD", "player_id": "1a2b3c4d",
 "resume_token": "...", "resume_id": "<nonce do episódio>",
 "version": 1}
{"type": "abandon_resume", "code": "ABCD", "player_id": "1a2b3c4d",
 "resume_token": "...", "resume_id": "<nonce do episódio>",
 "version": 1}
```

Se a conexão **cair sem aviso** (queda de rede, Wi-Fi, processo morto),
o servidor guarda a vaga, o kart e o cargo de anfitrião por
`reconnect_grace` segundos (padrão **30 s**): os demais veem o jogador
com `"connected": false` no `room_update` e o kart dele fica neutro
durante a queda. Para retomar, o cliente reconecta e envia `resume` com
o `resume_token` recebido em `room_created`/`joined` (só o dono recebe;
o servidor guarda apenas o hash). A resposta é `resumed` com a sala, o
estado e — se a corrida estiver rolando — o snapshot atual, além de um
**token novo**. A retomada é **idempotente de verdade**: cada
episódio de reconexão tem um `resume_id` (nonce do cliente, igual em
todas as retentativas) e o token do episódio é derivado por HMAC
(sala + jogador + episódio + token apresentado; o servidor guarda só
hashes). Se o `resumed` atrasar/se perder depois de o token já ter
rodado, a retentativa com o token anterior + o mesmo `resume_id`
retoma recebendo **o mesmo token já emitido**, sem rodar de novo —
rodar a cada duplicado invalidava o token guardado pelo cliente.
Duplicado atrasado do mesmo episódio chegando com a sessão já viva
não faz takeover nem roda o token: responde `error` com código
`resume_in_progress` (retentável, não conta como falha) e a sessão
continua; a retentativa só assume a vaga quando a conexão anterior
caiu de fato (graça). Token anterior sem o `resume_id` (replay) é
recusado com `resume_expired`, e duplicado de episódio antigo, fora
de ordem depois de um episódio novo, também não derruba a sessão. A
validade do token anterior tem teto de 60 s. `room_created`/`joined`/
`resumed` trazem `reconnect_grace` e `reconnect_window` (detecção do
servidor + graça, sempre finitos; padrão 30 s + 30 s = **60 s**): o
orçamento de retentativas do cliente segue a janela (com teto de
120 s), porque a graça só começa quando o servidor percebe a queda,
depois de o cliente perceber. Fechar de propósito durante a retomada
(`NetClient.close()`, orçamento total de 1,2 s para leave + join +
abandono) envia `abandon_resume` (token atual, ou anterior +
`resume_id`) numa conexão nova: a vaga é liberada na hora (resposta
`left`), sem segurar a sala pelo resto da graça, e um `resume` em voo
com esses tokens não a ressuscita. `resume` e `abandon_resume` são
atômicos entre si no servidor: quem chega primeiro vence por inteiro
(abandonou, o resume é barrado; retomou, o abandono libera a vaga
nova pelo token anterior + episódio). Se a corrida **terminou**
enquanto o jogador estava em graça, o `resumed` traz `state: "finished"`,
o snapshot final e `results`/`dnf` da classificação (o `NetClient`
reemite isso como `race_finished` na fila, para o jogo mostrar o
resultado pelo caminho normal). Quem não termina e sai no meio —
graça expirada, `leave` ou corte por lentidão — continua nos
`results` como DNF (`"dnf": true`, `"time": null`), ordenado entre os
DNF pela distância alcançada. Token errado conta no mesmo
limite anti-força-bruta do `join_room`. Expirada a graça sem retomada, o
jogador é removido de verdade e o anfitrião migra. Cliente cortado pelo
servidor por ser lento demais (não lê os estados) **não** ganha graça.
O `NetClient` faz isso sozinho: enfileira `reconnecting` ao cair,
`reconnected` ao retomar (para o jogo anunciar por voz) e só enfileira
`disconnected` se a retomada falhar de vez. Um **watchdog** detecta
conexão half-open/travada mesmo sem fechamento do socket: silêncio
total, `ping` sem `pong` ou estados da corrida parados por mais de
10 s declaram a conexão morta e disparam a reconexão (sondagem com
`ping` a partir de 4 s de silêncio). Se o cliente reconectar antes de
o servidor perceber a queda, o `resume` com token válido faz
*takeover* da vaga ainda marcada como conectada e derruba a conexão
antiga. No servidor, silêncio de 15 s durante a corrida (sem
input/ping) derruba a conexão para a graça, e quem para de confirmar
(ACK) é tratado como queda (graça), diferente do leitor lento que
confirma mas não lê (corte sem graça).

### Ping

```json
{"type": "ping"}
```

O servidor responde `{"type": "pong"}`. Com carimbo —
`{"type": "ping", "t": 123.456}` — a resposta devolve o mesmo `t` e
`server_time_ms`, e o cliente mede a latência (RTT): o `NetClient`
mantém `latency_ms`/`jitter_ms` suavizados e pinga a cada ~2 s durante
a corrida, além do ping de manutenção a cada ~25 s na sala de espera.
Os snapshots de `race_started`/`state` trazem `seq` crescente e
`server_time_ms`; estado com `seq` que não avança é descartado pelo
cliente, e estados atrasados na fila são coalescidos no `poll()`
(preservando os eventos) para a narração não ficar para trás.

## Servidor → cliente

### Handshake confirmado

```json
{"type": "hello_ack", "version": 1}
```

### Sala criada

```json
{"type": "room_created", "code": "ABCD", "player_id": "1a2b3c4d", "is_host": true, "version": 1,
 "room": {"code": "ABCD", "track_index": 0, "difficulty": "normal", "laps": 3,
          "state": "lobby", "host_id": "1a2b3c4d",
          "players": [{"id": "1a2b3c4d", "name": "Ana", "ready": false, "is_host": true}]}}
```

Em seguida chega também um `room_update` com o estado completo da sala.

### Entrou na sala

```json
{"type": "joined", "code": "ABCD", "player_id": "5e6f7a8b", "is_host": false, "version": 1,
 "room": {"code": "ABCD", "track_index": 0, "difficulty": "normal", "laps": 3,
          "state": "lobby", "host_id": "1a2b3c4d",
          "players": [{"id": "1a2b3c4d", "name": "Ana", "ready": false, "is_host": true},
                      {"id": "5e6f7a8b", "name": "Bruno", "ready": false, "is_host": false}]}}
```

É aqui que o convidado fica sabendo a **pista (`track_index`), as voltas
(`laps`) e a dificuldade** escolhidas pelo anfitrião — no `NetClient`,
nos atributos `room_track_index`, `room_laps` e `room_difficulty` (e no
dicionário `room`). Logo depois, todos na sala (inclusive quem entrou)
recebem `room_update`.

### Atualização da sala

```json
{"type": "room_update",
 "room": {"code": "ABCD", "track_index": 0, "difficulty": "normal", "laps": 3,
          "state": "lobby", "host_id": "1a2b3c4d",
          "players": [{"id": "1a2b3c4d", "name": "Ana", "ready": true, "is_host": true}]}}
```

Enviado sempre que algo muda na sala: entrada/saída de jogador, `ready`,
troca de anfitrião, início e fim da corrida. `state` da sala é `"lobby"`
(espera), `"racing"` (corrida em andamento) ou `"finished"` (corrida
encerrada, aguardando revanche ou saída). `host_id` é o id do anfitrião
atual e cada jogador traz seu `is_host`: **se o anfitrião sair, o jogador
mais antigo vira anfitrião** e o `room_update` avisa todos — o
`NetClient` atualiza `is_host` a partir dele, então o novo anfitrião já
pode iniciar a corrida/revanche.

### Corrida iniciada

```json
{"type": "race_started", "snapshot": {"state": "countdown", "countdown": 3, "time": 0,
 "track_index": 0, "laps": 3, "difficulty": "normal", "code": "ABCD",
 "dnf_timeout": 60.0, "finish_deadline_in": null,
 "players": [{"id": "1a2b3c4d", "name": "Ana", "distance": 0, "lateral": 0,
              "speed": 0, "lap": 1, "position": 1, "item": null,
              "finished": false, "dnf": false}]}}
```

O snapshot sempre traz `track_index`, `laps` e `difficulty` da sala: o
convidado deve usar **esses** valores (não os das suas configurações) para
montar a pista e contar as voltas.

### Estado da corrida (broadcast ~20x/s)

```json
{"type": "state",
 "snapshot": {"state": "racing", "countdown": 0, "time": 12.35,
              "track_index": 0, "laps": 3, "difficulty": "normal",
              "code": "ABCD", "dnf_timeout": 60.0,
              "finish_deadline_in": null,
              "players": [{"id": "1a2b3c4d", "name": "Ana", "distance": 420.5,
                           "lateral": -0.2, "speed": 28.0, "lap": 1,
                           "position": 1, "item": "turbo",
                           "finished": false, "dnf": false}]},
 "events": [["item_box", {"item": "turbo"}]]}
```

- `snapshot` é o estado completo da corrida naquele instante (o mesmo
  formato de `race_started`): `state`, `countdown`, `time`,
  `track_index`, `laps`, `difficulty`, `code`, `dnf_timeout`,
  `finish_deadline_in` e a lista de `players` com `id`, `name`,
  `distance`, `lateral`, `speed`, `lap`, `position`, `item`, `finished`
  e `dnf`.
- `dnf_timeout` é o prazo (segundos) que os demais têm para terminar
  depois que o primeiro chega (60 por padrão; `null` se desligado no
  servidor). `finish_deadline_in` é quanto falta desse prazo (`null`
  enquanto ninguém terminou ou depois que a corrida encerrou).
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
  `["finished", {"position": 1, "time": 95.2}]` e, como eventos globais,
  `["player_finished", {"id": ..., "name": ..., "position": 1}]`,
  `["finish_deadline", {"seconds": 60.0}]` (o primeiro terminou e o prazo
  dos demais começou) e `["dnf_timeout", {"dnf": [ids], "seconds": 60.0}]`
  (o prazo acabou). Quem foi cortado pelo prazo também recebe o evento
  próprio `["dnf", {"position": 2, "reason": "timeout"}]`.

### Corrida encerrada

```json
{"type": "race_finished",
 "results": [{"id": "1a2b3c4d", "name": "Ana", "position": 1, "time": 95.2, "dnf": false},
             {"id": "5e6f7a8b", "name": "Bruno", "position": 2, "time": null, "dnf": true}],
 "snapshot": {"state": "finished", "...": "..."},
 "dnf": ["5e6f7a8b"]}
```

`results` vem ordenado por `position`; `time` é o tempo de chegada em
segundos. A corrida encerra quando **todos terminam** ou quando **acaba o
prazo após o primeiro terminar** (60 s por padrão, configurável no
servidor com `--dnf-timeout` ou `KartServer(dnf_timeout=...)`; `0`/`None`
desliga o prazo). Quem não terminou dentro do prazo é **DNF**: vem depois
de quem terminou (ordenado pela posição/distância na pista no momento do
corte), com `"dnf": true` e `"time": null`, e o snapshot final marca
`"dnf": true` nesses jogadores com `state: "finished"` — assim um jogador
parado/AFK não trava o fim da corrida para os outros. Em seguida chega um
`room_update` com `state: "finished"` e o pronto de todos zerado, pronto
para a revanche.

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
  `room_update` com `host_id`/`is_host` novos). Sala que fica vazia é
  apagada e o código deixa de valer.
- **Pista e voltas**: valem as do anfitrião para todos; o convidado as
  recebe no `joined`, em todo `room_update` e em todo snapshot
  (`track_index`/`laps`/`difficulty`).
- **Dificuldade**: apenas informativa no online, sem efeito na corrida
  (não há pilotos do computador).
- **Fim da corrida e DNF**: todos terminam, ou acaba o prazo após o
  primeiro terminar (padrão 60 s) e os restantes são DNF. Ver
  "Corrida encerrada".
- **Desconexão durante a corrida**: o jogador é removido da sala e da
  corrida; os demais continuam normalmente. Se o primeiro a terminar
  desconectar, o prazo dos demais continua valendo e ele continua nos
  `results` finais, com a posição e o tempo da chegada.
- **Simulação**: uma thread de tick por sala em corrida, a 20 Hz, com
  passo fixo de 1/20 s e recuperação de atraso: se o sistema acordar a
  thread tarde (carga, escalonador), os ticks atrasados rodam em seguida
  (até 4 por vez; atraso maior é descartado, sem o kart "teleportar"),
  mantendo a taxa média do broadcast em ~20 Hz. O snapshot de cada tick é
  serializado uma única vez para todos os jogadores. Uma thread de
  leitura e uma de envio por cliente conectado; o envio passa por fila
  limitada com buffer de socket pequeno, então um cliente lento não trava
  o broadcast da sala e é desconectado em poucos segundos.
- **Validação**: nomes são limpos/limitados, `steer` é limitado a
  [-1, 1], voltas a [1, 10], e qualquer campo com tipo errado gera `error`
  ou é tratado como neutro (no caso de `input`, para não gerar spam de
  erros durante a corrida).

## Limites e proteção (uso na internet)

Valores padrão; todos configuráveis no construtor de `KartServer`
(`run_server.py` expõe `--dnf-timeout`, `--max-connections` e
`--max-rooms`):

| Limite | Padrão | O que acontece ao estourar |
| --- | --- | --- |
| Conexões simultâneas (`max_connections`) | 64 | A conexão nova recebe `error` "Servidor lotado..." e é fechada. |
| Salas simultâneas (`max_rooms`) | 32 | `create_room` recebe `error` "Servidor lotado...". |
| Mensagens por segundo, por conexão (`max_messages_per_second`) | 120 | O excesso é descartado (com um `error` de aviso no máximo a cada 5 s). Input a 20 Hz cabe folgado. |
| Tentativas de entrar que falham (`join_failure_limit` por conexão, `join_ip_failure_limit` por IP, janela `join_failure_window`) | 5 / 20 em 60 s | Novas tentativas de `join_room` são recusadas com `error` pedindo para aguardar os segundos restantes da janela (a espera não se prorroga com tentativas recusadas). Isso dificulta adivinhar o código de 4 letras por força bruta. |
| Ociosidade (`idle_timeout`) | 30 s sem nenhuma mensagem | `error` de ociosidade e desconexão. O `NetClient` sonda com `ping` após ~4 s de silêncio, então jogador esperando na sala não cai. Durante a corrida, 15 s de silêncio derrubam a conexão para a graça de retomada (watchdog half-open). |
| Input velho (`input_timeout`) | 2 s sem input novo | O comando volta ao neutro. |
| Queda sem aviso (`reconnect_grace`) | 30 s de graça | Vaga/kart/anfitrião guardados para `resume` com token; depois, remoção e migração de anfitrião. Saída proposital não tem graça. |
| Flood de input | 60 inputs/s por jogador | Excesso descartado; `seq` repetido/antigo também é ignorado (anti-replay). |
| Envio por cliente (`send_timeout`) | 2 s | Cliente que não lê (ou lê devagar demais) é desconectado em poucos segundos: o buffer de envio do socket é pequeno (16 KiB, para não absorver minutos de estados no kernel), a fila de saída é limitada (64 mensagens ≈ 3,2 s de estados), no Linux a janela TCP fechada do cliente é detectada e corta a conexão sem esperar o timeout, e o broadcast dos outros não espera por ele. |
| Linha gigante | 64 KiB | Um único `error`, descarte até a próxima quebra de linha e ressincronização. |
| Prazo de DNF (`dnf_timeout`) | 60 s após o 1º terminar | Corrida encerra com DNF dos restantes. |

## Exemplo de fluxo

1. Ana conecta (handshake `hello`/`hello_ack`) e envia `create_room` →
   recebe `room_created` (código `ABCD`) e `room_update`. Ela fala o
   código para o Bruno.
2. Bruno conecta e envia `join_room` com `ABCD` → recebe `joined` (já com
   pista/voltas da sala) e `room_update`; Ana também recebe `room_update`
   vendo o Bruno.
3. Ambos enviam `ready` → `room_update` para os dois. Se alguém mudar de
   ideia, `ready` com `"ready": false` desmarca.
4. Ana (anfitriã) envia `start` → os dois recebem `room_update`
   (`state: "racing"`) e `race_started`, com `track_index`/`laps` no
   snapshot.
5. Durante a corrida, cada um envia `input` periodicamente (20 Hz) e
   recebe `state` ~20 vezes por segundo, com seus eventos.
6. Quando o primeiro termina, os demais têm o prazo de DNF (60 s) para
   terminar — o evento global `finish_deadline` avisa e
   `finish_deadline_in` conta no snapshot.
7. Ao final, os dois recebem `race_finished` com posições, tempos e DNFs,
   e um `room_update` com `state: "finished"` e pronto zerado. Nesse
   ponto outra pessoa pode entrar na sala com o mesmo código e já
   participar da revanche. Ana pode
   enviar `start` de novo para revanche, ou cada um envia
   `leave`/desconecta. Se Ana sair antes, Bruno vira anfitrião pelo
   `room_update` e pode iniciar ele mesmo.
