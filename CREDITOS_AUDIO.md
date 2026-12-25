# Créditos de áudio — Eternal Cart

Todos os sons do jogo são **arquivos reais** baixados de bibliotecas
públicas de assets de jogos, com licença livre verificada nas páginas
oficiais e nos arquivos `License.txt`/`INFO.txt` dentro dos pacotes
oficiais. **Nenhum efeito é sintetizado ou gerado por código.** O código
(`kart_acessivel/audio.py`) só carrega os arquivos de `assets/audio/`,
aplica ganho de mixagem, panorâmica/volume posicional (com
passa-baixas de um polo por distância, atraso interaural e Doppler
por objeto) e, no motor, ajuste de tom por reamostragem da gravação
real conforme a velocidade.

**Identidade sonora única (revisão de estúdio de 25/12/2026,
re-julgamento 5,0/10 + feedback direto do Jonathan jogando — o motor
anterior não soava motor de carro real): kart/carro real + arcade
chiptune, escala de kart.** O motor é gravação real de carro
(qubodup, CC-BY 3.0, abaixo) com kart real (CC0) em nível comparável;
derrapagem, colisão, óleo, escudo, turbo, passagem e fora-da-pista
são gravações de campo na mesma cadeia de masterização; interface,
power-ups e jingles são da Kenney; **toda a música é de um compositor
só** (Juhani Junkala). Removidos nessa revisão: as bandas de motor
quase senoidais `engine_loop_1..5.wav`, a passagem de carro em pista
molhada (fora da escala de kart) e qualquer som com dois
significados (ré, volta-à-pista e fim-de-curva ganharam sinais
próprios: `reverse_beep`, `back_on_track`, `curve_end`).

- **Datas do download e da verificação de licenças:** 24/12/2026
  (base) e 25/12/2026 (revisão de estúdio).
- **Licença:** Creative Commons Zero (CC0 1.0, domínio público) — uso
  pessoal e comercial livre, crédito não obrigatório —, **exceto
  `skid.ogg` (derrapagem) e `engine_real_loop.ogg` (motor), CC-BY
  3.0**, cujos créditos são obrigatórios e estão dados abaixo. Nenhum som é NC, ND ou sem licença. Os créditos são
  dados mesmo assim, por justiça e para rastreabilidade. Textos:
  https://creativecommons.org/publicdomain/zero/1.0/ e
  https://creativecommons.org/licenses/by/3.0/
- **Masterização de estúdio (25/12/2026, re-julgamento):** cadeia
  única em todos os efeitos — passa-altas (DC/subgrave fora:
  `collision_2` tinha 25,5% da energia abaixo de 20 Hz, hoje 0%),
  onset aparado no transiente, duração/RMS/centroide casados entre
  variantes (onset < 10 ms, RMS ±0,5 dB), balanceamento L/R
  (`menu_move` era 2,9 dB à esquerda, hoje < 0,1 dB), compressão
  suave + limitador com pico ≤ -6 dBFS no PCM tocado, fades de
  4/25 ms. RMS de cada evento em `SOUND_TARGET_RMS_DB` no
  `audio.py`. Variantes `_2`/`_3`: gravações diferentes do mesmo
  evento (colisão/escudo/óleo) ou trechos/tons da mesma gravação
  real (curva, ping, menu, skid, offroad), sempre casadas.
- **Este arquivo acompanha todos os pacotes do jogo** (.deb, zip
  portátil e instalador do Windows): os créditos CC-BY 3.0 do
  `skid.ogg` e do `engine_real_loop.ogg` são obrigatórios pela
  licença. `CREDITOS_SONS.md` é só um ponteiro para cá.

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

- **qubodup (Iwan Gabovitch)** — "Car Engine Loop 96kHz, 4s"
  (`engine_real_loop.ogg`, motor do jogo), **CC-BY 3.0** (a página
  oferece CC-BY 3.0 / GPL 3.0; usamos sob CC-BY 3.0):
  https://opengameart.org/content/car-engine-loop-96khz-4s — arquivo:
  https://opengameart.org/sites/default/files/engine-loop.7z
  (`engine-loop-1-normalized.wav`, motor de carro real a ~7470 rpm,
  pico de combustão ~999 Hz medido pelo autor).
  Crédito exigido: "Car Engine Loop 96kHz, 4s" by qubodup
  (Iwan Gabovitch), via OpenGameArt, CC-BY 3.0
  (https://creativecommons.org/licenses/by/3.0/). Modificações:
  passa-altas 45 Hz, masterização RMS -14,1 dB/pico ≤ -7 dB,
  balanceamento, loop com crossfade circular; em jogo, trecho
  estável de 1,4 s reamostrado pelo tom da velocidade + camada de
  kart real.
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
| `countdown.ogg` | contagem regressiva | Kenney Interface Sounds, `Audio/bong_001.ogg`, CC0 | cauda com ecos do próprio bong (0,42 s), passa-altas 140 Hz + masterização |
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
| `opponent_pass.ogg` | oponente passando (posicional) | Freesound "Indoor Go-Kart", qubodup, CC0 — https://freesound.org/s/189629/ | trecho de kart (mesma gravação da variante 2, outro trecho); o carro em pista molhada saiu por escala/identidade; pan animado em jogo |
| `opponent_pass_2.ogg` | oponente passando (variante 2) | Freesound "Indoor Go-Kart", qubodup, CC0 — https://freesound.org/s/189629/ | recorte de passagem de kart (61,75-63,05 s) + masterização |
| `offroad.ogg` | fora da pista (terra/cascalho) | Freesound "Car driving at fast speed on dirt road", felix.blume, CC0 — https://freesound.org/s/685233/ | recorte em loop com crossfade + masterização |
| `skid.ogg` | derrapagem (pneu cantando) | OpenGameArt, audible-edge (Tom Haigh) via qubodup, **CC-BY 3.0** (acima) | recorte 0,4-1,6 s com fades + masterização |
| `engine_kart_loop.ogg` | camada de presença do motor (kart real) | Freesound "Go Kart Racing", qubodup, CC0 — https://freesound.org/s/189622/ | recorte 8,0-10,4 s, passa-altas, centroide ~923 Hz, loop circular, RMS -17,6 dB, nível comparável ao motor (-3,6 dB relativos) |
| `engine_real_loop.ogg` | motor (base) | OpenGameArt "Car Engine Loop 96kHz, 4s", qubodup, **CC-BY 3.0** (acima) | ver fonte acima |
| `reverse_beep.ogg` | aviso de ré (sinal único) | Kenney Interface Sounds, `Audio/glass_003.ogg`, CC0 (mesma origem do ping) | bip duplo grave (tom 0,72x, dois pulsos) — padrão/tom distintos do ping de item |
| `back_on_track.ogg` | voltou para a pista (sinal único) | Kenney Interface Sounds, `confirmation_001.ogg` + `pluck_002.ogg`, CC0 | montagem das duas gravações (confirmação + nota aguda) |
| `curve_end.ogg` | fim da curva (sinal único) | Kenney Interface Sounds, `Audio/pluck_002.ogg`, CC0 | pluck duplo centrado, segundo 0,8x do tom |
| `curve_2/3`, `item_near_2/3`, `menu_*_2/3`, `skid_2/3`, `offroad_2/3` | variantes em rodízio | mesmas gravações dos arquivos-base acima | trechos/tons (±5%) da mesma gravação, onset/RMS/centroide casados; skid/offroad em loop circular |

Previews HQ baixados do Freesound (padrão
`https://cdn.freesound.org/previews/<id>/...-hq.mp3` de cada página
acima), em 24-25/12/2026.

## Músicas (`assets/audio/`) — um compositor só

Juhani Junkala, "5 Chiptunes (Action)" (Retro Game Music Pack),
OpenGameArt, **CC0** (página e `INFO.txt` do pacote verificados em
25/12/2026). Modificações: crossfade circular na emenda do loop, passa-altas
(120 Hz nos temas de corrida — energia abaixo de 120 Hz caiu de
~75% para ~30%, sem competir com o motor real; 55 Hz em
abertura/resultado) e reencode em Ogg Vorbis. Em tempo de execução:
ganho por contexto (`MUSIC_GAIN`: abertura ~-19,6 dB RMS, menu
~-23,4 dB, corrida ~-26,7 dB, resultado ~-21,3 dB), máquina de
estados (resultado/pausa não são sobrescritos pelo menu; tema fixo
por corrida) e ducking forte sob a voz.

| Arquivo no jogo | Uso | Faixa original |
|---|---|---|
| `music_intro.ogg` | abertura/logo e menu (menu mais baixo) | "Title Screen" (11,2 s) |
| `music_race_1.ogg` | corrida (rodízio a cada largada) | "Level 1" (74,2 s) |
| `music_race_2.ogg` | corrida (rodízio) | "Level 2" (72,7 s) |
| `music_race_3.ogg` | corrida (rodízio) | "Level 3" (81,8 s) |
| `music_results.ogg` | resultado/fim de corrida | "Ending" (44,6 s) |

## Motor

Gravação real de motor de carro + kart real, nenhuma banda
sintetizada (feedback direto do Jonathan jogando em 25/12/2026: o
motor anterior, de bandas quase senoidais de 59-76 Hz com camada
decorativa a -9,3 dB, não soava motor de carro de verdade — as
bandas `engine_loop_1..5.wav` foram removidas).

- **Base:** `engine_real_loop.ogg` — "Car Engine Loop 96kHz, 4s" de
  qubodup (Iwan Gabovitch), OpenGameArt, **CC-BY 3.0** (crédito
  obrigatório acima): motor de carro de verdade a ~7470 rpm
  (combustão ~999 Hz), 4 s estáveis (RMS uniforme ±0,1 dB).
- **Presença:** `engine_kart_loop.ogg` — kart de verdade (qubodup,
  Freesound, CC0) mixado em nível comparável (-3,6 dB RMS relativos
  à base), raspado de escape na escala do kart.
- **Em jogo:** trecho estável de 1,4 s da base reamostrado pelo tom
  da velocidade (marcha lenta fator 0,34 ≈ 2540 rpm, máxima 0,92 ≈
  6870 rpm, turbo até 1,18 ≈ 8820 rpm), camada de kart no mesmo
  fator, composto fechado com crossfade circular — emenda medida
  pior caso 0,0020 FS em toda a grade -0,6..1,5 (ré incluída),
  pico ≤ -6,4 dBFS, RMS composto ~-16,0 dB, centroide 188 Hz
  (lenta) a 695 Hz (turbo). Crossfade de 140 ms entre tomes.
- **Ré:** o mesmo motor real em tom baixo (fator 0,30-0,44) com o
  bip duplo próprio `reverse_beep.ogg` a cada 0,85 s — sinal único,
  nunca o ping de item.

## SHA-256 dos arquivos em `assets/audio/`

```
fb858f5216dbfdd37bde689eb7690cd33040294dfabae0717bc79be742b2d114  back_on_track.ogg
90d08e6d3732d153a5be4a859b44496643c2e8c2892cf2c17426d4836fd9c3d7  collision.ogg
5d94c40a4fdb58771579b0e1c71dcbab688a0518655f154b6f4da153a52a91e0  collision_2.ogg
9267fa7996f6ca534d38860f3c5161f67df5442f9f1100f564e81d2201740f90  collision_3.ogg
107f4bf0e7d814184f657260bf55884cc6f1e9be2c2e5cfe4bd7a10bf7b6c970  countdown.ogg
d73dbb26fe4adea1fbcf533aafc00a110f9a0779dd7a671ca8d9c9908d6e7089  curve.ogg
4bf44822ed604e75999b9e16cee4a071892ee3fbe6b731d752939d336e3cceb9  curve_2.ogg
c810286a3feb2bf359885c21cd3b38bbab41f1d17de8d06fd586edf248057b08  curve_3.ogg
605ea8fe9d55baaa01878c8001a5ae9f2118ccd0e6fe45171d16f02e2397b8e6  curve_end.ogg
e1fbe85446972bcfdf56afa6f06118470abcacdfefd94289b3afbbe6f6f692f9  engine_kart_loop.ogg
7e71b5b107e7dab03c84f12cb154741506efe7bb4869f66b30d471c5575f92d5  engine_real_loop.ogg
f76e2ef982506eb0b17b25b529afb5cdd33f97ba1f7c1a133b3aea49a09fa56a  error.ogg
9e41fecb2d25e66bd757cf4fc6cc020bc3cc730e7cc5b87f95b32a56dee81a62  finish.ogg
49b0f8d5bb34baf8ff856cbb670b6261bc1e5c0289b160d911feef48d9528fbb  go.ogg
73af0ec5fcfb360ff92cbc3705e62c582535605229e2cb33b117dcc9bdb06e29  item_box.ogg
8a926158764f75da976ba6c2bba9561ab70c69b3c7567e0a1f95727340de9d63  item_near.ogg
9a4813a58fd1bdff5536eec087d8cb7cc881687ad94b6f9d6cb26368add4d361  item_near_2.ogg
78fac6969f9fc7e463e0d2c313dd263b667678f3f6b3a3c3d5e50ee6683a7534  item_near_3.ogg
99c1ba5ef2d16066ea13383592647f4201265b8da27c1ce7b07e29a939e8b431  item_used.ogg
6046afb5d1b05afaa24444034adb687cbb93f52e8f76fd7b038fbf5a8a7f8d9b  lap.ogg
06b60ce74289668a2e6003300c9a836675a4b4fc2f7d0a838145e3351f094eed  menu_back.ogg
5c599b80bb72c40a8723fa58121df4c246b76981d8db00d186839496caf9112e  menu_back_2.ogg
f6b35e4188abec475da9535a32d6d44d3297e5c83a4be8c3ce9fb59caf0a272e  menu_back_3.ogg
872679e9a0b139c6d65acb5ec16efbd4295e2a5e6fea9f8c65c9b0237a4e3bea  menu_move.ogg
abbb4a55326ed2715fc5bf4e799e83285ee62233124d620e2e1895e25f4bba3d  menu_move_2.ogg
9299f487a6cd6d8136a907aefed6a90ebeac93bb9a179840efb8b5fbd99e0f6c  menu_move_3.ogg
15cac4ed0238c5792b2a9884c2a6d8c5670534fe59992145114080ed49b0846b  menu_select.ogg
e8d310e8d5f9e656c3a437569c8d005811313a3d826feb39aa5d82b9432eccda  menu_select_2.ogg
f060792b0d8b64dd13213c5c3aef8383d5bbb51e298cb185691f508f3fe0d431  menu_select_3.ogg
7f2f3f9d16f522773e7a8f2d8424411d70d4c3d5507d6ec94b19cf51c3f2ab0a  music_intro.ogg
a425c78392334ae2dbbe6c273d579ac04e4bb1db50a35cf30ce3f694ff7da3a3  music_race_1.ogg
db1b74c4390feaa2e9b06718ef28534ae56c80aaec3f14de151477f2780f1e2e  music_race_2.ogg
903b348dc5f92e3ac6e1cdf3be3dfd51c51b23e950945cd73d9a1ff89e1baff1  music_race_3.ogg
8013ad01af9a04e0a678a4fb04a69ad4a18c6c18b738e91be4fbc97c6951f2ea  music_results.ogg
974fda9a7280ea17fcfae9261c1f6c0cd8e30e97250a3277971acb8d8cd59226  offroad.ogg
1e94b291de9080c0cd2f84a8691d5ef2745f0bce0f0dc17edaee8b96da831632  offroad_2.ogg
cbc6418f77fd6743bc08e2632f8665d616998ee185db0b834099d3680c11ea1a  offroad_3.ogg
f106411fb730afd0418227046adf4fd98b571317fd0fc3e2844fd1296fbb1d2f  oil.ogg
5dec6c0caee0e314c6ade41c51c74fe5553de3ba310554aff4c1520840cd36cf  oil_2.ogg
1af3debc128280b6abe6cff3df7d6e800c7e1e6e3c6255e61116d3ecfc3f822f  oil_3.ogg
61e17effdd1eb27eadb0b7b07346e3fdd51a72e1d0d5c05b96c752b325f5bab5  opponent_pass.ogg
b9f2fcbd7c920802d66530df41d45a23a0990b45962f27a7d1575efd9e64faa2  opponent_pass_2.ogg
806fe0a635bed59ab2657e2e9ea3382606d8dce49ea6376cee084f2b92e85848  pause.ogg
ba19965c5079d1c2dee76a1e95f33ff554da931251fa880a45aea42a64da496c  position_down.ogg
6125b92840ce33d2d365b13423c660e52a789d1e9c429f358dc3519b4ea6629b  position_up.ogg
74f5473b7629afd8933fbd4f8713947a4b4d69bac2f01bb39f50c736d20f8daa  reverse_beep.ogg
e8dd67c8b66fcdc847f1830feb9a6691dc9e8969d4b13789b65f93198736e2f2  shield.ogg
2904a9ad4559e6e1e0befa8b3cbfc85ca6ff886a1f7a4d018e3d9a1f253367bc  shield_2.ogg
bc042972ab6bb5453def9928ca77d0b6262b72a2a1da7dcbfe332b254c78664c  shield_3.ogg
4623ca7f657970b68c0fb9aabb87468fd485719a706595745905afb6ac8b7c10  skid.ogg
905e894680c1fecd2311cd2ac300d87baaf041cef3f082c4dd0c51d139d18f7f  skid_2.ogg
b6af30e40ad44f7bb3a2676c3a34802668e224fb1195ec556180b492874846ea  skid_3.ogg
bdf138a0bcfd0aa47cb2c3be2e3e02bfcf0cbc341e01f2f752dc4a0b2aa2e8cc  turbo.ogg
235a07080d49cd330507636db0c3f20769ea3ab101a47caa3c2febf015873cea  turbo_2.ogg
```
