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
- Não há login nem senha. Salas públicas aparecem na lista de partidas
  (`list_rooms`); o código de 4 letras é só o identificador interno que
  o cliente devolve ao escolher um item da lista — o jogador não digita
  IP nem código no fluxo novo. Sala criada com `"private": true` fica
  fora da lista, recebe código de **6 letras** e só entra quem tiver
  o código. Privacidade ilegível/conflitante (`private: "talvez"`,
  `private: true` + `visibility: "public"`) é recusada com
  `invalid_private` e **nenhuma sala é criada** — fail-closed, nunca
  vira pública por engano. Para jogar pela
  internet, libere/redirecione a porta no roteador e no firewall. Os
  limites básicos descritos em "Limites e proteção" valem também (e
  principalmente) nesse caso.

## Servidor fixo (placeholder)

O cliente futuro vai trazer o endereço do servidor **embutido e não
editável pelo jogador**: "Jogar online" conecta direto nele e lista as
partidas. Enquanto o servidor definitivo não é subido, o placeholder é

```text
servidor-eternal-cart.invalid:8765
```

(constante `PUBLIC_SERVER_PLACEHOLDER` em `kart_acessivel/server.py`,
também anunciada no `hello_ack` e no `room_list`). O domínio `.invalid`
é reservado e nunca resolve, então ninguém conecta nele por engano:
quando o servidor real estiver no ar, troca-se o placeholder pelo
endereço real na etapa do cliente. Este servidor escuta onde for
iniciado (`--host`/`--port`, padrão `0.0.0.0:8765`).

## Versão do protocolo (handshake)

A versão atual do protocolo é a **1**. Ao conectar, o cliente atualizado
envia o handshake e o servidor confirma:

```json
{"type": "hello", "version": 1}
{"type": "hello_ack", "version": 1,
 "capabilities": ["list_rooms", "public_rooms", "private_rooms",
                  "lobby", "admin_start", "spectator",
                  "spectate_switch", "spectator_promotion",
                  "promotion_queue"],
 "public_server_placeholder": "servidor-eternal-cart.invalid:8765",
 "max_players": 8, "max_spectators": 16,
 "room_idle_timeout": 3600.0, "race_timeout": 3600.0}
```

- `list_rooms`, `create_room`, `join_room` e `spectate` também carregam
  o campo `"version"` quando o cliente o informa. As mensagens novas
  são aditivas: a versão continua **1** e cliente antigo segue aceito.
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

### Listar partidas

```json
{"type": "list_rooms", "version": 1}
```

Resposta `room_list` com as salas **públicas**, ordenadas lobby (para
jogar) → `finished` (revanche) → `racing` (assistir); dentro do
estado, quem dá para entrar como jogador primeiro, depois
fila/espectador, por último a cheia; mais antiga primeiro. Cada item
traz `code` (identificador interno), `name`, `state`, `joinable_as`
(`"player"`, `"spectator"` — corrida em andamento ou jogadores
lotados, entra na fila — ou `null` se cheia), `track_index`/
`track_name`, `laps`, `difficulty`, `admin_name`/`admin_connected`,
`player_count`/`max_players`, `spectator_count`/`max_spectators`,
`queue_count`, `players`, `spectators` (com `wants_player`/
`queue_position`) e `label`:
texto pronto para leitura em voz alta (Prism/leitor de tela), ex.:
"Corrida da Ana, aguardando o admin iniciar. Pista Vale do Eco, 3
voltas. 2 de 8 jogadores." Pode ser pedido fora ou dentro de uma sala
(atualizar a lista); entrar em outra sala exige `leave` antes.
Anti-amplificação: respiro de 0,2 s por conexão **e teto de 30
listas aceitas por IP em janela deslizante de 10 s** (reconexão em
paralelo do mesmo IP não zera o limite; abrir "Jogar online" e
atualizar de vez em quando fica muito abaixo). Estourado, `error`
código `rate_limited` com a espera em segundos na mensagem falável
e em `retry_after_seconds`; tentativa barrada não prorroga a espera.
O resumo serializado fica em cache de 0,25 s, invalidado a cada
mudança de sala (criar/entrar/sair/`ready`/início/fim).

### Criar sala (virar admin)

```json
{"type": "create_room", "name": "Ana", "room_name": "Corrida da Ana", "track_index": 0, "difficulty": "normal", "laps": 3, "vehicle": "carro", "version": 1}
```

- `name`: nome do jogador (texto; é limpo e limitado a 24 caracteres).
- `track_index`: índice da pista na lista de pistas do jogo (inteiro válido).
- `difficulty`: `"facil"`, `"normal"` ou `"dificil"` (aceita acentos e
  `easy`/`medium`/`hard`, normalizando para esses três valores).
  **A dificuldade vale na física da corrida online** (assistência
  lateral do fácil), igual ao cue de orientação do cliente — não há
  pilotos do computador no modo online. Ela é guardada na sala e
  informada aos convidados (no estado da sala e no snapshot); quem
  escolhe a pista, as voltas e a dificuldade é o anfitrião, e é isso
  que vale para todos.
- `laps`: número de voltas (inteiro, limitado ao intervalo de 1 a 10).
- `vehicle` (opcional, Etapa 5D): `"carro"` ou `"moto"`, o veículo
  de quem cria a sala. Ausente = cliente antigo, corre de carro;
  outro valor → `error` `invalid_vehicle`, sem criar sala. O
  veículo vale na física online e volta no estado da sala e no
  snapshot de cada jogador (`vehicle`).
- `room_name` (opcional): nome público da sala na lista (limpo, até 40
  caracteres; padrão "Sala de <nome>"). `private: true` (opcional;
  também `is_private`, `visibility: "private"/"public"` e `public`
  invertido; aceita bool, 0/1 e "true"/"sim"/"false"/"não") tira a
  sala da lista pública e gera código de 6 letras. Valor ilegível ou
  campos conflitantes → `error` `invalid_private`, sem criar sala.
- Quem cria a sala é o **admin/dono** (anfitrião; `is_admin`/`is_host`
  no `room_created`, `admin_id`/`host_id` na sala) e **só ele inicia**
  a corrida. Não é possível criar/entrar em outra sala sem sair da
  atual (`leave`).

### Entrar em uma sala (da lista)

```json
{"type": "join_room", "code": "ABCD", "name": "Bruno", "vehicle": "moto", "version": 1}
```

O `code` vem do item escolhido em `list_rooms` (o jogador não digita).
`vehicle` é opcional, igual ao `create_room`: ausente = carro
(cliente antigo), `"carro"`/`"moto"` válidos, outro valor →
`error` `invalid_vehicle` sem entrar na sala. Espectador também
guarda a escolha, para quando for promovido a jogador.
O **papel é decidido pelo estado da sala**:

- `lobby` (não iniciada) ou `finished` (aguardando revanche) **com
  vaga**: entra como **jogador** (`role: "player"`) no lobby,
  aguardando o admin iniciar. Máximo de **8 jogadores**.
- `racing` (em andamento) **ou jogadores lotados**: entra como
  **espectador na fila de promoção** (`role: "spectator"`,
  `wants_player: true`, `queue_position` 1-based e `message` falável
  com a posição), já recebendo o snapshot atual no `joined` (em
  corrida), uma mensagem `spectating` com o piloto assistido (o
  líder, por padrão) e os `state` da corrida (com `queue_position`).
  Máximo de **16 espectadores**; cheio → `error` código
  `spectator_full`.
- `role: "spectator"` explícito é espectador **voluntário**: assiste
  mesmo no lobby e **não** entra na fila nem é promovido, salvo
  `wants_player: true`. Com `wants_player: true` e **vaga de jogador
  aberta** no `lobby`/`finished`, entra direto como **jogador** (não
  fica na fila com vaga livre); em corrida ou com jogadores lotados,
  fica na fila como acima. `role: "player"` durante a corrida é
  recusado com código `race_in_progress` (kart não entra no meio da
  corrida) e com jogadores lotados com `room_full`. Papel inválido →
  `invalid_role`; sala inexistente → `room_not_found`; já estar numa
  sala → `already_in_room`.
- **Fila sem fura-fila**: a promoção acontece sempre que abre vaga
  fora de corrida — fim da corrida, saída/expiração/abandono de
  jogador, retomada e até antes de um recém-chegado entrar ou do
  admin iniciar — em ordem de entrada entre quem está **online**.
  Espectador offline em graça é **pulado** por quem está online atrás
  dele (não segura vaga nem promove na frente) e promove ao retomar
  se houver vaga; quem não couber segue na fila. Promovido recebe
  `role_changed` com texto falável. A `queue_position` falada conta
  só quem está **online** à frente (offline pulado não infla a
  posição); `queue_count` conta a fila inteira.
- Só falha de **adivinhação** conta p/ força bruta (código
  inexistente, token errado), por conexão e por IP. Falha legítima
  de estado (`room_full`, `spectator_full`, `race_in_progress`,
  `room_closed`, papel inválido) **não conta**. Estourado o limite, o
  lockout barra sala **privada/inexistente** com `rate_limited`
  (mesma resposta, sem oráculo de existência); sala **pública** da
  lista continua entrando — o código dela é público e quem divide o
  IP com quem errou não fica travado fora. Ver "Limites e proteção".

### Alternar o piloto assistido (espectador)

```json
{"type": "spectate", "direction": "next"}
{"type": "spectate", "direction": "previous"}
{"type": "spectate", "target_id": "5e6f7a8b"}
```

Só espectador. `next`/`previous` giram entre os pilotos na ordem da
corrida (posição atual), com volta completa; `target_id` escolhe direto;
sem campos, só confirma o alvo atual. Resposta `spectating` com
`spectating_id`, `target` (`id`, `name`, `position`, `lap`, `speed`,
`distance`, `finished`, `connected`), `target_number`/`target_count`,
snapshot atual, `wants_player`/`queue_position` e `message` pronta
para falar: "Assistindo Bruno, posição 2 de 2, volta 1 de 3. Você
está na posição 1 da fila para jogar." Erros têm código: `not_spectator`,
`invalid_direction`, `target_not_found`, `no_players`. Se o piloto
assistido sair, o servidor troca para o líder e avisa com `spectating`
`reason: "target_left"`. Nos `state` do espectador, `events` são os do
piloto assistido mais os globais — é isso que o cliente narra.

### Ficar pronto / desmarcar pronto

```json
{"type": "ready", "ready": true}
{"type": "ready", "ready": false}
```

Marca (`true`) ou desmarca (`false`) o jogador como pronto na sala de
espera. Espectador não marca pronto (`error` código
`spectator_cannot_ready`). Sem o campo `"ready"`, vale `true`. Todos os jogadores recebem um
`room_update` com o novo estado. No cliente, é
`NetClient.send_ready()` / `NetClient.send_ready(False)`. Ao fim de uma
corrida o servidor zera o pronto de todos, então na revanche cada um marca
pronto de novo (desmarcar também funciona).

### Iniciar a corrida

```json
{"type": "start"}
```

Somente o **admin** pode iniciar (`error` código `not_admin` para os
demais jogadores, `spectator_cannot_start` para espectador), e basta
**1 jogador** na sala — treino solo online é permitido. Não é
obrigatório que todos estejam prontos. Após o término de uma corrida
(`race_finished`), o admin pode
enviar `start` de novo para uma revanche na mesma pista e voltas, com quem
estiver na sala — inclusive quem entrou depois do fim da corrida anterior
(ver "Entrar em uma sala").

### Enviar comandos (durante a corrida)

```json
{"type": "input", "steer": -0.5, "accelerate": true, "brake": false, "use_item": false, "drift": false}
```

- `steer`: direção, de `-1` (esquerda) a `1` (direita). Valores fora do
  intervalo são limitados; valores inválidos viram `0`.
- `accelerate`, `brake`, `use_item`, `drift`: booleanos. `drift`
  (Etapa 5A) é o Shift/C segurado: o servidor simula a carga e o
  impulso do drift autoritativamente, igual ao offline. `brake` freia e, com o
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
o jogador pode criar ou entrar em outra sala em seguida. O servidor
confirma com `{"type": "left"}`: o `NetClient.close()` só assume a vaga
liberada com essa confirmação e, sem ela, parte para o `abandon_resume`
autenticado. Saída proposital libera a vaga **na hora** — inclusive a
migração de anfitrião, se quem saiu era ele.

### Retomar a vaga após uma queda (reconexão)

```json
{"type": "resume", "code": "ABCD", "player_id": "1a2b3c4d",
 "resume_token": "...", "resume_id": "<nonce do episódio>",
 "resume_proof_commit": "<sha256 do segredo 0 do episódio>",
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
estado, o `role` (jogador ou espectador, com `spectating_id`, fila e
promoção preservados; espectador que retoma em corrida recebe também
`spectating` do alvo) e — se a corrida estiver rolando — o snapshot
atual, além de um **token novo**. A retomada é **idempotente de verdade**: cada episódio de reconexão tem
um `resume_id` (nonce do cliente, igual em todas as retentativas), um
segredo de episódio que nunca vai ao servidor e o token do episódio
derivado por HMAC (sala + jogador + episódio + token apresentado; o
servidor guarda só hashes). Se o `resumed` atrasar/se perder depois de o
token já ter rodado, a retentativa com o token anterior + o mesmo
`resume_id` recebe `error` com código `resume_challenge` e
`proof_index`, revela o segredo daquele índice (uso único; o servidor
guardava só o `sha256` dele, enviado como `resume_proof_commit` na
primeira tentativa, junto do compromisso do próximo índice) e retoma
recebendo **o mesmo token já emitido**, sem rodar de novo. Token
anterior + `resume_id` capturados, sem o segredo do episódio, **não**
fazem takeover da vaga offline nem abandonam a sessão viva; revelação
capturada já foi consumida. Cliente antigo, sem prova, só tem a
retentativa imediata (token anterior válido por 20 s) — e esse
invariante é imposto pelo servidor: se uma retentativa provada não
trouxer o compromisso do próximo índice (omitido ou inválido), a
validade do token anterior encolhe na hora para os 20 s legados,
nunca fica janela longa sem prova guardada; e re-comprometer a
revelação recém-consumida (`resume_proof_commit` igual ao `sha256`
dela, ou ao compromisso anterior) também é inválido: encolhe para
20 s e esgota a cadeia — o replay dessa revelação em
`abandon_resume`/`resume` não derruba nem retoma a sessão viva, nem
pelo caminho legado sem prova; só episódio novo com o token atual
abre cadeia nova. Duplicado atrasado do
mesmo episódio chegando com a sessão já viva não faz takeover nem
roda o token: a prova vem **antes** da resposta (o duplicado recebe
`resume_challenge`, revela o segredo do índice — consumido e
rotacionado como na retomada — e só então recebe `error` com código
`resume_in_progress`, retentável e sem contar como falha, com
`retry_after`, estimativa até a sessão viva ser declarada morta se
for tentativa abandonada half-open, e `resume_deadline_in`, validade
restante do token anterior). O `resume_challenge` não traz prazo nem
estado da vaga: quem não provou não aprende o prazo, e flood de
duplicados sem prova para no challenge, sem roubar a resposta do
legítimo (o throttle de duplicados é por conexão, e duplicado
provado sempre responde). O próprio `resume_challenge` tem
throttle por conexão com coalescência: repetidos em rajada viram
uma única resposta final atrasada no máximo 0,1 s, sem barrar o
legítimo nem vazar prazo. O `NetClient` honra o `retry_after` e
estende o orçamento até esse prazo, com teto **duro** de 120 s do
episódio (connect, espera do `resumed` e challenges param nele).
Tentativa inválida que estoura o limite anti-força-bruta recebe
`error` com código `rate_limited`, `retry_after` e
`resume_deadline_in` (horizonte de retentativa: espera + margem, sem
vazar a validade da vaga). Token
anterior sem o `resume_id` (replay) é recusado com `resume_expired`, e
duplicado de episódio antigo, fora de ordem depois de um episódio novo,
também não derruba a sessão. Envelope de configuração coerente: a
detecção de queda em sala é garantida em até 30 s (watchdog de silêncio
de 30 s no lobby/`finished` e 15 s na corrida, mesmo com
`idle_timeout=None` ou gigante; `idle_timeout` menor só encurta), a
graça é limitada a 80 s e a janela total (detecção + graça) a 110 s.
`room_created`/`joined`/`resumed` trazem `reconnect_grace` e
`reconnect_window` (sempre finitos; padrão 30 s + 30 s = **60 s**): o
orçamento de retentativas do cliente segue a janela + 5 s (máx. 115 s),
e o token anterior com prova vale janela + 5 s, cobrindo a retentativa
que só pousa perto do fim do orçamento. Fechar de propósito durante a
retomada (`NetClient.close()`, prazo total **duro** de 1,2 s para leave
confirmado + shutdown + join + abandono, com etapas patológicas em
threads daemon e abandono no IP do par já conhecido, sem DNS novo)
envia `abandon_resume` (token atual, ou anterior + `resume_id` + prova)
numa conexão nova: a vaga é liberada na hora (resposta `left`), sem
segurar a sala pelo resto da graça, e um `resume` em voo com esses
tokens não a ressuscita. Repetir o `abandon_resume` (ou abandonar depois
de um `leave` já processado cuja confirmação se perdeu) também responde
`left`. `resume` e `abandon_resume` são atômicos entre si **por vaga**
(lock da vaga; flood de duplicados numa vaga não serializa as outras, e
throttle de duplicados é por conexão, não por vaga): quem chega
primeiro vence por inteiro (abandonou, o resume é barrado; retomou, o
abandono libera a vaga nova pelo token anterior + episódio + prova). Se a corrida **terminou**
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
{"type": "hello_ack", "version": 1, "capabilities": ["list_rooms", "..."],
 "public_server_placeholder": "servidor-eternal-cart.invalid:8765",
 "max_players": 8, "max_spectators": 16}
```

### Lista de partidas

```json
{"type": "room_list", "count": 1, "server_time_ms": 0,
 "rooms": [{"code": "ABCD", "name": "Corrida da Ana", "state": "lobby",
            "joinable_as": "player", "track_name": "Vale do Eco",
            "laps": 3, "admin_name": "Ana", "player_count": 1,
            "max_players": 8, "spectator_count": 0, "max_spectators": 16,
            "label": "Corrida da Ana, aguardando o admin iniciar. ..."}]}
```

### Sala criada

```json
{"type": "room_created", "code": "ABCD", "player_id": "1a2b3c4d", "is_host": true,
 "is_admin": true, "role": "player", "is_spectator": false, "version": 1,
 "room": {"code": "ABCD", "track_index": 0, "difficulty": "normal", "laps": 3,
          "state": "lobby", "host_id": "1a2b3c4d",
          "players": [{"id": "1a2b3c4d", "name": "Ana", "ready": false, "is_host": true}]}}
```

Em seguida chega também um `room_update` com o estado completo da sala.

### Entrou na sala

```json
{"type": "joined", "code": "ABCD", "player_id": "5e6f7a8b", "is_host": false,
 "is_admin": false, "role": "player", "is_spectator": false,
 "spectating_id": null, "snapshot": null, "version": 1,
 "room": {"code": "ABCD", "track_index": 0, "difficulty": "normal", "laps": 3,
          "state": "lobby", "host_id": "1a2b3c4d",
          "players": [{"id": "1a2b3c4d", "name": "Ana", "ready": false, "is_host": true},
                      {"id": "5e6f7a8b", "name": "Bruno", "ready": false, "is_host": false}]}}
```

É aqui que o convidado fica sabendo a **pista (`track_index`), as voltas
(`laps`) e a dificuldade** escolhidas pelo admin (no dicionário `room`).
Entrando como espectador, `role` é `"spectator"`, `spectating_id` é o
piloto assistido, `wants_player`/`queue_position`/`message` dizem a
posição na fila (ou que é só assistir) e `snapshot` traz a corrida
atual; em seguida chega `spectating`. Logo depois, todos na sala (inclusive quem entrou e os
espectadores) recebem `room_update`.

### Piloto assistido / troca de papel / sala encerrada

```json
{"type": "spectating", "code": "ABCD", "spectating_id": "5e6f7a8b",
 "target": {"id": "5e6f7a8b", "name": "Bruno", "position": 2, "lap": 1},
 "target_number": 2, "target_count": 2, "snapshot": {"...": "..."},
 "reason": "switched", "message": "Assistindo Bruno, posição 2 de 2, volta 1 de 3."}
{"type": "role_changed", "code": "ABCD", "role": "player",
 "message": "A corrida acabou e você entrou no lobby como jogador. ..."}
{"type": "room_closed", "code": "ABCD", "reason": "players_left",
 "message": "Todos os jogadores saíram e a sala foi encerrada. ..."}
```

`room_closed` vai para espectadores quando o último jogador sai sem
fila online p/ promover (corrida em andamento ou só espectador
voluntário), e para todos quando o TTL de sala ociosa estoura
(`reason: "idle_timeout"`): a sala é apagada e o cliente volta para
a lista de partidas. Se a fila online promove alguém no
lobby/`finished`, a sala sobrevive com o promovido; fila **offline**
em graça mantém a sala esperando a retomada/TTL — inclusive se o
último jogador sair **no meio da corrida**: a corrida abandonada
volta p/ o `lobby`, a vaga offline é preservada (ao retomar, promove
se houver vaga) e quem está **online na fila promove a
jogador/admin no lobby reaberto** — quem não couber (ou é espectador
voluntário) fica na sala, sem ser ejetado perdendo o lugar.

### Atualização da sala

```json
{"type": "room_update",
 "room": {"code": "ABCD", "track_index": 0, "difficulty": "normal", "laps": 3,
          "state": "lobby", "host_id": "1a2b3c4d",
          "players": [{"id": "1a2b3c4d", "name": "Ana", "ready": true, "is_host": true}]}}
```

Enviado sempre que algo muda na sala (jogadores **e** espectadores
recebem): entrada/saída, `ready`, troca de admin, início e fim da
corrida. P/ churn (entrar/sair/`ready`/retomar em loop) não virar
amplificação de broadcast, `room_update` é **coalescido por sala**:
no máximo 1 a cada 0,5 s por participante, com a atualização final
garantida ao fim do intervalo (estado mais recente); início e fim
de corrida são imediatos. O dicionário da sala traz `name`,
`private`, `track_name`, `admin_id`/`host_id`,
`admin_name`/`admin_connected`, contagens (inclusive
`queue_count`), `joinable_as`, `players` (com
`role`/`is_admin`/`connected`) e `spectators` (com `spectating_id`,
`wants_player`, `queue_position`). `state` é `"lobby"` (espera),
`"racing"` (em andamento) ou `"finished"` (aguardando revanche).
**Se o admin sair/expirar, o jogador ONLINE mais antigo vira admin**
(espectador nunca, offline nunca) e já pode iniciar a
corrida/revanche; sem jogador online, o cargo fica vago e o próximo
jogador online a entrar/retomar/promover assume. Admin que só caiu
mantém o cargo durante a graça, mas **ao fim da corrida admin
offline migra** p/ o online mais antigo (a revanche não trava; se
ele retomar depois, volta como jogador comum).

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
montar a pista e contar as voltas. Espectador também recebe
`race_started` (com `role: "spectator"` e `spectating_id`) seguido de
`spectating`.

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
  `finish_deadline_in`, a lista de `players` com `id`, `name`,
  `distance`, `lateral`, `speed`, `lap`, `position`, `item`, `finished`,
  `dnf` e os estados da Etapa 5A (`shield_time`, `boost_time`,
  `boost_factor`, `boost_source`, `spin_time`, `grip_time`,
  `slow_time`, `drifting`, `drift_charge`, `drift_tier`, `drift_cooldown`,
  `slipstream_time`, `slipstream_factor`, `slide`), além de `pools`
  (poças de óleo com `owner`) e `projectiles` (cascos em voo com
  `id`/`projectile_id` -- uid sequencial estável do projétil,
  correções 7/9 da 5A; o evento `casco_incoming` traz o mesmo
  `projectile_id`, e é ele que distingue dois/três cascos na
  fala fundida. **Escopo do id (correção 9): a corrida/sala.**
  O contador começa em 1 em cada corrida (revanche inclusive)
  e ids podem repetir entre salas simultâneas ou corridas
  diferentes -- não é unicidade global. Isso basta porque o
  cliente só está numa sala por vez e reseta o estado de
  fusão ao entrar na corrida; dentro da sala, cada projétil
  (e cada poça de óleo, `pools[].id`) tem id distinto.
  Mesma seed gera os mesmos ids/eventos/snapshot em qualquer
  processo. `owner` e `speed`). Cliente novo aceita
  servidor antigo sem `projectile_id` (sem inventar contagem)
  e com id grande estilo `id()` (distinção preservada, sem
  clamp que funde identidades). Id numérico serializado como
  string normaliza para o mesmo projétil do int (`5`, `"5"`,
  `"005"`, padding de qualquer comprimento e `5.0` são o
  mesmo; correção 10), e distância/marco negativos de
  `casco_incoming` são desconhecidos, nunca "colado". `results`/`dnf` fora do
  formato (não-lista, entradas não-dict) são normalizados pelo
  cliente para lista capada/`None`, nunca guardados crus. Eventos de item são roteados por `id` do
  jogador, nunca por nome.
- `dnf_timeout` é o prazo (segundos) que os demais têm para terminar
  depois que o primeiro chega (60 por padrão; `null` se desligado no
  servidor). `finish_deadline_in` é quanto falta desse prazo (`null`
  enquanto ninguém terminou ou depois que a corrida encerrou).
- `item` é `null` (sem item) ou um destes seis valores, exatamente como
  definidos em `kart_acessivel/race.py` (`ITEMS`): `"turbo"`, `"escudo"`,
  `"oleo"`, `"casco"`, `"recuperacao"` ou `"raio"` (sem acento no
  protocolo; na tela e na voz viram "óleo"/"recuperação").
  Qualquer outro valor de item não faz parte do protocolo atual.
- `speed` é a velocidade em metros por segundo; valor negativo indica
  ré (o comando `brake` freia e, com o kart parado, engata a ré).
- `events` contém **somente** os eventos do jogador que está recebendo a
  mensagem — para espectador, os do **piloto assistido** (a mensagem
  traz `role: "spectator"` e `spectating_id`) — mais os eventos globais
  da corrida (por exemplo, alguém terminou). Cada evento é um par `["nome_do_evento", {detalhes}]`, como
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
{"type": "error", "code": "room_full", "message": "A sala está cheia (máximo de 8 jogadores). ..."}
```

A mensagem é um texto em português, pronto para ser falado ao jogador;
`code` é o identificador estável para o cliente decidir sem ler o texto
(`room_not_found`, `room_full`, `spectator_full`, `race_in_progress`,
`not_admin`, `not_spectator`, `target_not_found`, `rate_limited`,
`invalid_private`, `invalid_role`, `too_many_connections`,
`too_many_rooms`, `server_full`, ...).

### Pong

```json
{"type": "pong"}
```

## Regras e comportamento

- **Lista de partidas**: salas públicas em `list_rooms`, com `label`
  falável e `joinable_as`; código público de 4 letras é identificador
  interno único entre as salas abertas (sala `private`, código de 6
  letras, fica fora da lista; privacidade ilegível não cria sala).
- **Capacidade**: até 8 jogadores e 16 espectadores por sala.
- **Admin**: quem cria a sala; só ele inicia. Se o admin sair ou a graça
  expirar, o jogador **online** mais antigo vira o novo admin — nunca
  um offline (todos recebem `room_update` com `admin_id`/`host_id`
  novos); sem online, o próximo online assume. Ao fim da corrida,
  admin offline também migra. Sala sem jogadores e sem fila online p/
  promover é apagada; espectadores recebem `room_closed` e voltam
  para a lista — salvo fila offline em graça, que preserva a sala
  (no meio da corrida, ela volta p/ o lobby e a fila online
  promove/mantém o lugar).
- **Espectador/fila**: entra em corrida em andamento ou com jogadores
  lotados, alterna o piloto com `spectate`, não tem
  kart/`ready`/`start` e o `input` dele é ignorado. Quem caiu de
  espectador por estado/lotação está na **fila de promoção** (ordem
  de entrada, online primeiro na prática: offline é pulado e promove
  ao retomar com vaga; recém-chegado nunca fura a fila) e vira
  jogador quando abre vaga/fim da corrida (`role_changed`).
  Espectador voluntário explícito só assiste; com
  `wants_player: true` e vaga aberta fora de corrida, entra direto
  como jogador. Se o último jogador sair no meio da corrida com
  fila offline em graça, a sala volta p/ o lobby, a vaga offline
  é preservada e a fila online promove/mantém o lugar no lobby
  reaberto (sem `room_closed`). Queda
  de espectador também tem graça/`resume`, com papel, fila e alvo
  preservados.
- **Pista e voltas**: valem as do admin para todos; o convidado as
  recebe no `joined`, em todo `room_update` e em todo snapshot
  (`track_index`/`laps`/`difficulty`).
- **Dificuldade**: vale na física da corrida online (assistência
  lateral do fácil) e no cue do cliente; não há pilotos do computador.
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
(`run_server.py` expõe `--dnf-timeout`, `--max-connections`,
`--max-rooms`, `--max-connections-per-ip`, `--max-rooms-per-ip`,
`--room-idle-timeout` e `--race-timeout`). **Envelope de
configuração**: todo parâmetro numérico fora do envelope é limitado
na construção (ou rejeitado limpo, no caso da porta fora de
0–65535 ou fracionária — `Fraction`/`Decimal` só convertem exatos,
nunca truncam em silêncio) — `send_timeout` até 30 s,
`max_connections`/`max_rooms` e tetos por IP até 1024,
`max_messages_per_second` até 10000, limites de join até 1000 em
janela de até 3600 s, `dnf_timeout` até 600 s, `input_timeout` até
60 s, `idle_timeout` entre 10 s (piso, acima do ping de manutenção
de ~4 s) e 3600 s, `room_idle_timeout`/`race_timeout` até 86400 s,
graça até 80 s. Higiene: `max_*` zero/negativo vira o padrão (não
1; `None` continua desligando teto por IP) e `idle_timeout`
negativo/bool/NaN/lixo vira o padrão de 30 s (só `None`/`0`
desligam de propósito, fora de sala). Configuração extrema (ex.:
`send_timeout=1e12`, `max_connections=10**18`) nunca derruba a
thread de accept — e erro transitório de accept
(`ECONNABORTED`/`ECONNRESET`/`EMFILE`) também não: registra em log
e repete após pausa curta; só para no `stop()` ou socket de escuta
inválido (`EBADF`/`EINVAL`):

| Limite | Padrão | O que acontece ao estourar |
| --- | --- | --- |
| Conexões simultâneas (`max_connections`) | 64 | A conexão nova recebe `error` código `server_full` e é fechada. |
| Conexões por IP (`max_connections_per_ip`) | 24 | Um IP só (cabe uma sala cheia de 8+16 atrás de NAT) não ocupa o servidor inteiro: a conexão nova recebe `error` código `too_many_connections` e é fechada. `None` desliga. |
| Salas simultâneas (`max_rooms`) | 32 | `create_room` recebe `error` código `server_full`. |
| Salas por IP responsável (`max_rooms_per_ip`) | 4 salas vivas | Um IP não cria/ocupa todas as salas: `create_room` recebe `error` código `too_many_rooms`. A sala conta contra o criador enquanto ele estiver nela; se ele sair/expirar, a cota passa p/ o admin atual (ou participante mais antigo que ficou) — o criador é liberado e quem herdou a sala é quem conta no teto. Sala **reservada** em criação concorrente já conta na cota (reserva atômica: rajada de `create_room` do mesmo IP não fura o teto). `None` desliga. |
| Lista de partidas (`list_rooms`) | 30 aceitas por IP em 10 s (janela deslizante) + 0,2 s por conexão | Reconectar/listar em loop do mesmo IP p/ amplificar a resposta recebe `error` código `rate_limited` com espera em segundos (mensagem falável + `retry_after_seconds`); tentativa barrada não prorroga a espera. Resumo em cache de 0,25 s invalidado a cada mudança de sala. |
| Churn de entrada (`create_room`/`join_room` bem-sucedidos) | 6 por conexão e 36 por IP em 30 s | Entrar/sair em loop p/ amplificar broadcast/snapshot recebe `error` código `rate_limited`. Falha legítima de estado/código errado não consome entrada; `resume` com token correto nunca é barrado. `room_update` ainda é coalescido a 1 a cada 0,5 s por sala (atualização final garantida; início/fim de corrida imediatos). |
| TTL de sala ociosa (`room_idle_timeout`) | 3600 s sem atividade da sala no lobby/`finished` | Sala abandonada é encerrada com `room_closed` `reason: "idle_timeout"` p/ todos e sai da lista. Atividade = entrar/sair/`ready`/retomar/promover/fim de corrida; `ping` sozinho não renova. Corrida em andamento é isenta (vale a duração máxima). Com vaga offline em graça, o TTL nunca expira a sala antes de a graça acabar (piso = `reconnect_grace`), mesmo com `room_idle_timeout` menor que a graça. `None`/`0` desliga. |
| Duração máxima da corrida (`race_timeout`) | 3600 s | Corrida que ninguém termina não segura sala/tick para sempre: quem não terminou é DNF (`reason: "race_timeout"`) e encerra. `None`/`0` desliga. |
| Mensagens por segundo, por conexão (`max_messages_per_second`) | 120 | O excesso é descartado (com um `error` de aviso no máximo a cada 5 s). Input a 20 Hz cabe folgado. Ações caras têm teto próprio por conexão (`spectate` 10/s; `ready` 10 em 10 s); `ready` sem mudança não gera broadcast. |
| Força bruta de código/token (`join_failure_limit` por conexão, `join_ip_failure_limit` por IP, janela `join_failure_window`) | 5 / 20 em 60 s | Só código inexistente/token errado conta — falha legítima (`room_full`, `race_in_progress` etc.) não. Estourado, `join_room` em sala privada/inexistente é recusado com `rate_limited` aguardando a janela (a espera não se prorroga); sala pública da lista continua entrando e token de retomada correto nunca é barrado. Código privado tem 6 letras. |
| Ociosidade (`idle_timeout`) | 30 s sem nenhuma mensagem | `error` de ociosidade e desconexão. O `NetClient` sonda com `ping` após ~4 s de silêncio, então jogador esperando na sala não cai. Durante a corrida, 15 s de silêncio derrubam a conexão para a graça de retomada (watchdog half-open). Em sala, o watchdog garante a detecção em 30 s (lobby/`finished`) ou 15 s (corrida) mesmo com `idle_timeout=None`/gigante; fora de sala, `None`/`0` desliga o prazo. |
| Input velho (`input_timeout`) | 2 s sem input novo | O comando volta ao neutro. |
| Queda sem aviso (`reconnect_grace`) | 30 s de graça (máx. 80 s; janela total máx. 110 s) | Vaga/kart/anfitrião guardados para `resume` com token; depois, remoção, promoção da fila e migração de anfitrião p/ jogador online. Saída proposital não tem graça. |
| Flood de input | 60 inputs/s por jogador | Excesso descartado; `seq` repetido/antigo também é ignorado (anti-replay). |
| Envio por cliente (`send_timeout`) | 2 s | Cliente que não lê (ou lê devagar demais) é desconectado em poucos segundos: o buffer de envio do socket é pequeno (16 KiB, para não absorver minutos de estados no kernel), a fila de saída é limitada (64 mensagens ≈ 3,2 s de estados), no Linux a janela TCP fechada do cliente é detectada e corta a conexão sem esperar o timeout, e o broadcast dos outros não espera por ele. |
| Linha gigante | 64 KiB | Um único `error`, descarte até a próxima quebra de linha e ressincronização. |
| Prazo de DNF (`dnf_timeout`) | 60 s após o 1º terminar | Corrida encerra com DNF dos restantes. |

## Exemplo de fluxo (novo)

1. Ana conecta no servidor fixo (handshake `hello`/`hello_ack` com
   capacidades) e envia `create_room` com `room_name` → recebe
   `room_created` como admin e `room_update`. A sala aparece na lista.
2. Bruno conecta, envia `list_rooms`, ouve/escolhe "Corrida da Ana,
   aguardando o admin iniciar..." e o cliente envia `join_room` com o
   código interno do item → `joined` como jogador no lobby e
   `room_update` para todos. Ninguém digitou IP nem código.
3. Bruno marca `ready`; Ana (admin) envia `start` → `room_update`
   (`racing`) e `race_started` para os jogadores.
4. Carla conecta no meio, lista as partidas, escolhe a corrida em
   andamento → `joined` como espectadora com snapshot, `spectating`
   assistindo o líder e `state` a ~20 Hz com os eventos dele. Com
   `spectate` `next`/`previous` ela alterna o piloto e ouve quem passou
   a assistir.
5. Inputs a 20 Hz, prazo de DNF e `race_finished` como antes —
   espectadora também recebe o resultado. Em seguida ela recebe
   `role_changed`: virou jogadora no lobby da revanche.
6. Ana inicia a revanche já com a Carla jogando; ou cada um envia
   `leave` (se abrir vaga com gente na fila, o próximo da fila
   promove na hora, sem recém-chegado furar). Se Ana sair antes,
   Bruno — jogador online mais antigo — vira admin pelo
   `room_update` e pode iniciar ele mesmo. Se todos os jogadores
   saírem sem fila online p/ promover, espectadores online recebem
   `room_closed` (fila offline em graça preserva a sala no lobby,
   com a fila online promovendo/mantendo o lugar).
