# Créditos de áudio — Eternal Cart

Todos os sons do jogo são **arquivos reais** baixados de bibliotecas
públicas de assets de jogos, com licença livre verificada nas páginas
oficiais e nos arquivos `License.txt`/`INFO.txt` dentro dos pacotes
oficiais. **Nenhum efeito é sintetizado ou gerado por código.** O código
(`kart_acessivel/audio.py`) só carrega os arquivos de `assets/audio/`,
aplica ganho de mixagem, panorâmica/volume posicional (com
passa-baixas por distância, atraso interaural e Doppler) e, no motor,
troca de banda de loop, ajuste de tom por reamostragem da gravação e
camada de presença de kart real.

**Identidade sonora (revisão de estúdio de 25/12/2026): kart real +
arcade chiptune.** Eventos físicos são gravações de campo (motor,
derrapagem, colisão, óleo, escudo de metal, turbo, passagem, fora da
pista); interface, power-ups e jingles são da Kenney; **toda a música é
de um compositor só** (Juhani Junkala). Os sons sci-fi da versão
anterior (explosão como colisão, campo de força, slime, propulsor e o
zumbido da ré, do pack Sci-fi Sounds) e as músicas de dois compositores
diferentes (Pixel Sprinter/Zane Little e Menu Music/mrpoly) foram
**removidos** nessa revisão.

- **Datas do download e da verificação de licenças:** 24/12/2026
  (base) e 25/12/2026 (revisão de estúdio).
- **Licença:** Creative Commons Zero (CC0 1.0, domínio público) — uso
  pessoal e comercial livre, crédito não obrigatório —, **exceto
  `skid.ogg` (derrapagem), CC-BY 3.0**, cujo crédito é obrigatório e
  está dado abaixo. Nenhum som é NC, ND ou sem licença. Os créditos são
  dados mesmo assim, por justiça e para rastreabilidade. Textos:
  https://creativecommons.org/publicdomain/zero/1.0/ e
  https://creativecommons.org/licenses/by/3.0/
- **Masterização de estúdio (25/12/2026):** todos os efeitos foram
  masterizados no arquivo (compressão suave + limitador, pico
  ≤ ~-1 dB) para o RMS alvo de cada evento, documentado em
  `SOUND_TARGET_RMS_DB` no `audio.py` (colisão -12,5 dB, curva
  -14,5 dB, menu move/select nivelados em -18/-17 dB etc.). Recortes
  têm fades curtos; variantes em rodízio (`_2`/`_3`) são gravações
  diferentes do mesmo evento. Em tempo de execução o jogo aplica
  ganho/pan/ducking/rodízio de tom e, no motor, reamostragem — isso
  não altera os arquivos.
- **Este arquivo acompanha todos os pacotes do jogo** (.deb, zip
  portátil e instalador do Windows): o crédito do `skid.ogg`
  (CC-BY 3.0) é obrigatório pela licença. `CREDITOS_SONS.md` é só um
  ponteiro para cá.

## Fontes

### Kenney (kenney.nl) — autor: Kenney Vleugels / Kenney, CC0

Packs oficiais baixados em 24/12/2026 (o `License.txt` de cada zip
declara "License (Creative Commons Zero, CC0)"):

| Pack | Página oficial | Zip oficial baixado |
|---|---|---|
| Interface Sounds (1.0) | https://kenney.nl/assets/interface-sounds | https://kenney.nl/media/pages/assets/interface-sounds/fa43c1dd4d-1677589452/kenney_interface-sounds.zip |
| UI Audio | https://kenney.nl/assets/ui-audio | https://kenney.nl/media/pages/assets/ui-audio/490d233f68-1677590494/kenney_ui-audio.zip |
| Digital Audio | https://kenney.nl/assets/digital-audio | https://kenney.nl/media/pages/assets/digital-audio/216eac4753-1677590265/kenney_digital-audio.zip |
| Music Jingles | https://kenney.nl/assets/music-jingles | https://kenney.nl/media/pages/assets/music-jingles/f37e530b9e-1677590399/kenney_music-jingles.zip |

### OpenGameArt

- **domasx2** — "racing car engine sound loops" (loops de motor),
  CC0: https://opengameart.org/content/racing-car-engine-sound-loops
- **audible-edge (Tom Haigh)**, enviado por qubodup — "Car tire squeal
  skid loop" (`skid.ogg`), **CC-BY 3.0**:
  https://opengameart.org/content/car-tire-squeal-skid-loop — arquivo:
  https://opengameart.org/sites/default/files/tires_squal_loop.wav
  Crédito exigido: "Car tire squeal skid loop" by audible-edge (Tom
  Haigh), via OpenGameArt, CC-BY 3.0
  (https://creativecommons.org/licenses/by/3.0/).
- **Juhani Junkala** — "5 Chiptunes (Action)" / Retro Game Music Pack
  (toda a música), CC0, com `INFO.txt` do autor no pacote declarando a
  licença: https://opengameart.org/content/5-chiptunes-action —
  arquivo:
  https://opengameart.org/sites/default/files/5%20Action%20Chiptunes%20By%20Juhani%20Junkala.zip

### Freesound (freesound.org) — gravações de campo CC0

Licença "Creative Commons 0" verificada na página de cada som. O
download do arquivo original no Freesound exige login; os arquivos
foram obtidos do preview público em alta qualidade (HQ) do próprio
Freesound (a mesma gravação comprimida) e recortados/masterizados como
indicado nas tabelas.

## Efeitos (`assets/audio/`)

| Arquivo no jogo | Som | Origem (autor, licença) | Modificações |
|---|---|---|---|
| `menu_move.ogg` | mover foco no menu | Kenney UI Audio, `Audio/rollover1.ogg`, CC0 | compressão + masterização (RMS -18 dB) |
| `menu_select.ogg` | confirmar opção | Kenney Interface Sounds, `Audio/confirmation_001.ogg`, CC0 | masterização (RMS -17 dB, nivelado com o move) |
| `menu_back.ogg` | voltar no menu | Kenney Interface Sounds, `Audio/back_002.ogg`, CC0 | masterização |
| `countdown.ogg` | contagem regressiva | Kenney Interface Sounds, `Audio/bong_001.ogg`, CC0 | masterização |
| `go.ogg` | largada | Kenney Digital Audio, `Audio/highUp.ogg`, CC0 | silêncio inicial aparado + masterização |
| `curve.ogg` | bip de curva (pan = lado) | Kenney Interface Sounds, `Audio/pluck_002.ogg`, CC0 | reamostrado para 0,78x do tom (~975 Hz, distinto do ping de item) + masterização |
| `item_box.ogg` | pegou caixa de item | Kenney Digital Audio, `Audio/powerUp9.ogg`, CC0 | silêncio inicial aparado + masterização |
| `item_used.ogg` | item usado | Kenney Digital Audio, `Audio/phaserUp2.ogg`, CC0 | silêncio inicial aparado + masterização |
| `item_near.ogg` | item por perto (posicional) | Kenney Interface Sounds, `Audio/glass_003.ogg`, CC0 | masterização |
| `pause.ogg` | pausa/retomar | Kenney Interface Sounds, `Audio/toggle_001.ogg`, CC0 | masterização |
| `error.ogg` | ação inválida | Kenney Interface Sounds, `Audio/error_004.ogg`, CC0 | masterização |
| `lap.ogg` | volta completada | Kenney Music Jingles, `jingles_NES05.ogg`, CC0 | silêncio aparado + masterização |
| `finish.ogg` | fim da corrida | Kenney Music Jingles, `jingles_NES00.ogg`, CC0 | masterização |
| `position_up.ogg` / `position_down.ogg` | ganhou/perdeu posição | Kenney Music Jingles, `jingles_NES09/10.ogg`, CC0 | silêncio aparado + masterização |
| `collision.ogg` | colisão (variante 1) | Freesound "Collision", qubodup, CC0 — https://freesound.org/s/332058/ | masterização (RMS -12,5 dB) |
| `collision_2.ogg` | colisão (variante 2) | Freesound "Car Crash (with Glass)", magnuswaker, CC0 — https://freesound.org/s/592388/ | recorte 0-1,15 s com fade + masterização |
| `collision_3.ogg` | colisão (variante 3) | Freesound "Fast Collision", qubodup, CC0 — https://freesound.org/s/332056/ | masterização |
| `shield.ogg` | escudo (variante 1) | Freesound "Metallic Clang", jasonLON, CC0 — https://freesound.org/s/125404/ | recorte 0-1,0 s + masterização |
| `shield_2.ogg` | escudo (variante 2) | Freesound "clang_metal_(hit)", Godowan, CC0 — https://freesound.org/s/240463/ | recorte de um clang (0,28-1,28 s) + masterização |
| `shield_3.ogg` | escudo (variante 3) | Freesound "Metallic clang", tomwilkinson, CC0 — https://freesound.org/s/568786/ | recorte 0,45-1,45 s + masterização |
| `oil.ogg` | óleo (variante 1) | Freesound "water splash", VacekH, CC0 — https://freesound.org/s/189504/ | recorte 0-1,1 s + masterização |
| `oil_2.ogg` | óleo (variante 2) | Freesound "water_splash_10shots", vibe_crc, CC0 — https://freesound.org/s/50623/ | recorte de um respingo (1,68-2,48 s) + masterização |
| `oil_3.ogg` | óleo (variante 3) | Freesound "Water Splash", CountryRoadFilms, CC0 — https://freesound.org/s/449005/ | recorte 6,62-7,62 s + masterização |
| `turbo.ogg` | turbo (variante 1) | Freesound "quick woosh", florianreichelt, CC0 — https://freesound.org/s/683101/ + camada de kart (abaixo) | whoosh 0-0,95 s com camada de motor de kart (passa-altas) + masterização |
| `turbo_2.ogg` | turbo (variante 2) | Freesound "flyBy", BaDoink, CC0 — https://freesound.org/s/536017/ + camada de kart | idem, outro whoosh/trecho de kart |
| `opponent_pass.ogg` | oponente passando (posicional) | Freesound "Passing Car (Wet road)", Breviceps, CC0 — https://freesound.org/s/462862/ | recorte da passagem (1,85-3,15 s) + masterização |
| `opponent_pass_2.ogg` | oponente passando (variante 2) | Freesound "Indoor Go-Kart", qubodup, CC0 — https://freesound.org/s/189629/ | recorte de passagem de kart (61,75-63,05 s) + masterização |
| `offroad.ogg` | fora da pista (terra/cascalho) | Freesound "Car driving at fast speed on dirt road", felix.blume, CC0 — https://freesound.org/s/685233/ | recorte em loop com crossfade + masterização |
| `skid.ogg` | derrapagem (pneu cantando) | OpenGameArt, audible-edge (Tom Haigh) via qubodup, **CC-BY 3.0** (acima) | recorte 0,4-1,6 s com fades + masterização |
| `engine_kart_loop.ogg` | camada de presença do motor | Freesound "Go Kart Racing", qubodup, CC0 — https://freesound.org/s/189622/ | recorte 8,0-10,4 s, passa-altas 280 Hz, loop com crossfade de 0,4 s, RMS -19 dB |

Previews HQ baixados do Freesound (padrão
`https://cdn.freesound.org/previews/<id>/...-hq.mp3` de cada página
acima), em 24-25/12/2026.

## Músicas (`assets/audio/`) — um compositor só

Juhani Junkala, "5 Chiptunes (Action)" (Retro Game Music Pack),
OpenGameArt, **CC0** (página e `INFO.txt` do pacote verificados em
25/12/2026). Modificações: crossfade circular de 0,1 s na emenda do
loop, normalização de pico (-2,5 dB antes do encode) e reencode em Ogg
Vorbis. Em tempo de execução: ganho audível por contexto
(`MUSIC_GAIN`: abertura ~-19 dB RMS, menu ~-23 dB, corrida ~-25 dB,
resultado ~-20 dB) e ducking forte sob a voz.

| Arquivo no jogo | Uso | Faixa original |
|---|---|---|
| `music_intro.ogg` | abertura/logo e menu (menu mais baixo) | "Title Screen" (11,2 s) |
| `music_race_1.ogg` | corrida (rodízio a cada largada) | "Level 1" (74,2 s) |
| `music_race_2.ogg` | corrida (rodízio) | "Level 2" (72,7 s) |
| `music_race_3.ogg` | corrida (rodízio) | "Level 3" (81,8 s) |
| `music_results.ogg` | resultado/fim de corrida | "Ending" (44,6 s) |

## Motor

Cinco loops reais de motor de corrida (domasx2, OpenGameArt, CC0), do
mais grave ao mais agudo (fundamental remedida por FFT/autocorrelação;
o jogo escolhe a banda mais próxima do tom da velocidade — marcha
lenta ~62 Hz, máxima ~185 Hz, turbo ~225 Hz — e reamostra o restante,
com o tom final subindo monotonicamente). O sexto loop do pacote
(`loop_0.wav`) foi removido: a fundamental real dele é **42,9 Hz** (os
~86 Hz antes registrados eram o 2º harmônico), mais grave que a marcha
lenta. Cada loop leva camadas de oitava (x2) e terça (x3) da própria
gravação e, em tempo de execução, a camada de presença de kart real
(`engine_kart_loop.ogg`, acima). A **ré** não tem arquivo próprio: é a
banda mais grave reamostrada para baixo com o bip de item por cima a
cada ~0,85 s (aviso sonoro de ré), gerada em tempo de execução.

| Arquivo no jogo | Fundamental | Arquivo original | Autor / licença |
|---|---|---|---|
| `engine_loop_1.wav` | 59,5 Hz | `loop_1.wav` (https://opengameart.org/sites/default/files/loop_1_0.wav) | domasx2, CC0 1.0 |
| `engine_loop_2.wav` | 64,5 Hz | `loop_2.wav` (https://opengameart.org/sites/default/files/loop_2_0.wav) | domasx2, CC0 1.0 |
| `engine_loop_3.wav` | 70,2 Hz | `loop_3.wav` (https://opengameart.org/sites/default/files/loop_3_0.wav) | domasx2, CC0 1.0 |
| `engine_loop_4.wav` | 72,3 Hz | `loop_4.wav` (https://opengameart.org/sites/default/files/loop_4_0.wav) | domasx2, CC0 1.0 |
| `engine_loop_5.wav` | 76,3 Hz | `loop_5.wav` (https://opengameart.org/sites/default/files/loop_5_0.wav) | domasx2, CC0 1.0 |

## SHA-256 dos arquivos em `assets/audio/`

```
5243356b1bf0ecac6d47cfdd98efd12f3379546fea08eddfd3d132e402475db8  collision.ogg
92b015ff2c0d7ac2b8fa96a720575dfc52b38a4f9dbd323eae0598051f765aa5  collision_2.ogg
741fa06e0ea8e69ac0622b37ada66129a26a1d902fc3b0d59e7b6e65f8507932  collision_3.ogg
61be78a7419e2b71117f5c5efbc7278ec8a9519b3574c0871818dcb69794a030  countdown.ogg
ecb331c24e5ee57180c73c26065125ca0700784a6f28420b4627f27b80db878c  curve.ogg
8ba2e939e2638335aaa7b0927387be364137296495d1e0caaecc2bd1257a0a47  engine_kart_loop.ogg
9e6645ee485d51e1fd8510018020c87cb239779d1b7eb9a7238ed02a720d3af9  engine_loop_1.wav
5bbff13956bd3881d1f5c91b343ea251d9ad3ee5b263d45d08993b8d469d7af7  engine_loop_2.wav
5b7094a36d07a1d870377cb592fafce9d3cf4873cfc52a35918e5af21f9f0b55  engine_loop_3.wav
8fe04cf986c9d8075c1802eee981d058e249c5b2a6e3f868c2d61579629c3c19  engine_loop_4.wav
90cc94f91b4cf0ae590647dd313ad5db0b18ce35d663ecb9c2f6741fa39b2f05  engine_loop_5.wav
69ba32331c2305035824f20dcb0b91ce97ddcdcdeee1add509e88216f24bc6d9  error.ogg
270423b1b1ec7e7834189dfd76b881b17cf75048454de23e8520a884bbc894cc  finish.ogg
3ef714d639dbec2dfa0383faaeaaf8200f560a928c3887fab77e6b456dcd20b3  go.ogg
1f7f9e7e8895434ea7400b2c646319bfda12c48aeee7872cd367166574807d15  item_box.ogg
eb09409f5d9a20d80fa91f31f5a5599b5a0e469e7e93038e802bb177e2e5f9c7  item_near.ogg
9ebc3a4752b88cb186764fa54905dbfa5318908fa07f8da90c9efce281422437  item_used.ogg
19bfc948365a6bbfbefe22b74df4266b4b210b29f42f14de512bbe69d938d8b6  lap.ogg
6eec70a5d21cbbb1b0c9adeee8245217819ba77da158dfa684e0fe0a7acd4f11  menu_back.ogg
3413f7655a9abb0bcc4f527e1d5706fe1379345fac44bf4634dea0bb2e97a2ad  menu_move.ogg
5cc522a57e6e55bd7fd4e9b9cf4f99860c45cd55b1daefe754fa1f136f08adc0  menu_select.ogg
cdd4166dfcf881a04dac6e9845821e87587faf1db6b1c23e1a0a60df895a1e34  music_intro.ogg
50e0f89e2be48b400ffcd15ac8e60ed118457cfa7b7221f497936df2b9dc1335  music_race_1.ogg
4059bdbc740358e4644fceb8d9471bb8073233a0d65db3486969a881823804f1  music_race_2.ogg
3417b0f019c50332853795f561ef6f6161e7c1a8be90e6578885d3713de8b5cf  music_race_3.ogg
cfce80ae36d0dbf132b415f573a5e0e687d4cae0b6f508b6ae9e324b36839c4a  music_results.ogg
7143cf393e05d38868e64b4c2556f0a261aeb8af4f1c4155167d5d361a12e6b9  offroad.ogg
0d5292aae438a0200a51e8bf62934eda7b9e878197b0d60ae135811d4c0755fb  oil.ogg
423c5c699e955dd7f957cbdc68127f75b077b08136875907a5ee8e70c5ec73d0  oil_2.ogg
fd21355e9d08735570358917d68efbdb39a6d16c12d7c0dcae38eb7877065bfa  oil_3.ogg
1c6153a7eadf812786cb5d9ac0040682825a243a836db47547571f85e4d72ded  opponent_pass.ogg
4551d9cb46db03057146de237d8a2d7819d71599f4fe6c78765d182de7fe0ea0  opponent_pass_2.ogg
c817fa8b3e82148e1d30c21435aeed6850f2eec8f701ef03d5c7418c02da133f  pause.ogg
d9fb80f1d7496f27c635b4d349bd84455697de19db12b5cf6c0557911f21e7aa  position_down.ogg
5664f62ddc5ba35462d63e967b1665aaf30fe95e65761d3a1c2e0c20f4e23bd1  position_up.ogg
73995fe93ce7595417dd7e771848296404f7e1fe9566be6dfb04d5fb72ab5a84  shield.ogg
9a587b611b224e78b00415b98e605a3d50b7ca63912b95432267ca9b37b2cf04  shield_2.ogg
cb0caf71af644d627761c894fed0b997dbd6e3a8d3da5710fe9188c0c23fef59  shield_3.ogg
6cbc933a0d9f48672af3f8bfb777af0e531d397ac5803b882b9486dc59902676  skid.ogg
6399fdba53c78a03728e578305a63a63ccf546e79d102f90835ad79a77e82206  turbo.ogg
dda6035dc192d9d1abdba2bd6cd57ae83082def424638c4245bf632ed3047f2f  turbo_2.ogg
```
