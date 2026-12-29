# Créditos de áudio — Eternal Cart

A base dos sons do jogo são **arquivos reais** baixados de bibliotecas
públicas de assets de jogos, com licença livre verificada nas páginas
oficiais e nos arquivos `License.txt`/`INFO.txt` dentro dos pacotes
oficiais. **Exceção declarada (correção da Etapa 5A, 27/12/2026):**
dezoito arquivos de sinais curtos de itens/drift/vácuo/raio são
**síntese original do projeto** (`tools/gerar_sons_5a.py`, sem
sample externo; na correção 2 da 5A casco/casco_hit também viraram
síntese original por similaridade espectral medida, e na correção
4 óleo/óleo variantes também, por similaridade nos dois métodos), criados
para cada significado ter timbre próprio e distinguível — linhas
marcadas "síntese original" na tabela. O código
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
  (base), 25/12/2026 (revisão de estúdio) e 26/12/2026 (motor
  multi-banda, abaixo).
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
  `audio.py`. Re-masterização de 25/12/2026 (re-julgamento 6,5/10):
  variantes collision/shield/oil/menu_move/turbo/offroad com RMS e
  centroide casados por inclinação espectral + limitador suave
  (ΔRMS ≤ 0,3 dB, centroide ≤ 1,1x após o codec), loops
  Re-masterização de 25/12/2026 (re-julgamento 8,0/10): `shield_3`
  e `turbo` tinham pico acima do teto de pico do mixer (0,44 FS,
  -7,1 dBFS) e o arquivo inteiro era atenuado ao tocar (RMS tocado
  -18,8/-18,2 dB contra alvos -17,5/-17,3 dB); as mesmas gravações
  reais receberam limitador suave (teto 0,39 FS, ataque 0,5 ms,
  release 15 ms) + makeup (+0,65/+0,40 dB) e reencode Vorbis
  192 kb/s -- RMS tocado medido após o codec -17,49 dB (pico
  -7,51 dBFS) e -17,34 dB (pico -7,48 dBFS), dentro de ±0,5 dB do
  alvo, sem síntese nova e sem mudar a origem/crédito abaixo.
  skid/offroad e as cinco músicas com crossfade circular
  (emenda < 0,01 FS; skid/offroad também fecham a emenda no PCM
  decodificado, porque o Vorbis não preserva o ponto de loop de
  ruído), sinais críticos em famílias tímbricas distintas
  (curva=pluck, ping=vidro, ré=bong, freio=zumbido triplo,
  volta-à-pista=pneu+pluck). Variantes `_2`/`_3`: gravações diferentes do mesmo
  evento (colisão/escudo/óleo) ou trechos/tons da mesma gravação
  real (curva, ping, menu, skid, offroad), sempre casadas.
- **Este arquivo acompanha todos os pacotes do jogo** (.deb, zip
  portátil e instalador do Windows): os créditos CC-BY 3.0 do
  `skid.ogg` e do `engine_real_loop.ogg` são obrigatórios pela
  licença. `CREDITOS_SONS.md` é só um ponteiro para cá.

## Inspiração Top Speed (GPL-3.0)

A linguagem de tons de curva por lado/intensidade, o anúncio de
curva separado da correção de trajetória e o mapa semântico de
sons (Etapa 3, 27/12/2026) foram inspirados no **Top Speed**
(diamondStar35/top_speed, https://github.com/diamondStar35/top_speed),
distribuído sob **GPL-3.0**
(https://www.gnu.org/licenses/gpl-3.0.html), com autorização de
uso declarada por Jonathan. **Nenhum código ou asset de som do
Top Speed foi copiado para o Eternal Cart nesta etapa** — os
sons são as gravações CC0/CC-BY 3.0 abaixo, reprocessadas como
documentado nas tabelas. Se assets/código do Top Speed forem
incorporados no futuro, a atribuição e os termos da GPL-3.0
(incluindo código-fonte correspondente) passam a valer para a
obra derivada distribuída.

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
| `countdown.ogg` | contagem regressiva | Kenney Interface Sounds, `Audio/bong_001.ogg`, CC0 | Etapa 3B: tom 1,40x + camada harmônica 2,80x da mesma gravação (dominante 235->331 Hz, centroide 289->420 Hz, audível em caixa pequena), 0,32 s |
| `go.ogg` | largada | Kenney Digital Audio, `Audio/highUp.ogg`, CC0 | silêncio inicial aparado + masterização |
| `curve.ogg` | bip de curva (pan = lado) | Kenney Interface Sounds, `Audio/pluck_002.ogg`, CC0 | Etapa 3A: tom elevado 1,55x sobre a masterização anterior (dominante ~1510 Hz, centroide ~2003 Hz, fora da banda forte do motor <800 Hz; 0,13 s) + passa-altas 900 Hz |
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
| `oil.ogg` | óleo (variante 1) | **síntese original** (`tools/gerar_sons_5a.py`, correção 4 da 5A; antes Freesound CC0) | splash: glug grave 300 Hz + gotas 1600-3600 Hz, 0,7 s -- longe da passagem de oponente e do vento do vácuo nos dois métodos de similaridade |
| `oil_2.ogg` | óleo (variante 2) | **síntese original** (correção 4 da 5A) | splash variante: glug 270 Hz + gotas, 0,7 s |
| `oil_3.ogg` | óleo (variante 3) | **síntese original** (correção 4 da 5A) | splash variante: glug 330 Hz + gotas, 0,7 s |
| `turbo.ogg` | turbo (variante 1) | Freesound "quick woosh", florianreichelt, CC0 — https://freesound.org/s/683101/ + camada de kart (abaixo) | whoosh 0-0,95 s com camada de motor de kart (passa-altas) + masterização |
| `turbo_2.ogg` | turbo (variante 2) | Freesound "flyBy", BaDoink, CC0 — https://freesound.org/s/536017/ + camada de kart | idem, outro whoosh/trecho de kart |
| `opponent_pass.ogg` | oponente passando (posicional) | Freesound "Indoor Go-Kart", qubodup, CC0 — https://freesound.org/s/189629/ | trecho de kart (mesma gravação da variante 2, outro trecho); o carro em pista molhada saiu por escala/identidade; pan animado em jogo |
| `opponent_pass_2.ogg` | oponente passando (variante 2) | Freesound "Indoor Go-Kart", qubodup, CC0 — https://freesound.org/s/189629/ | recorte de passagem de kart (61,75-63,05 s) + masterização |
| `offroad.ogg` | fora da pista (terra/cascalho) | Freesound "Car driving at fast speed on dirt road", felix.blume, CC0 — https://freesound.org/s/685233/ | recorte + crossfade circular no arquivo e emenda fechada no PCM em jogo (emenda < 0,01 FS) + masterização RMS -19,1 dB/centroide ~2,1 kHz casados |
| `skid.ogg` | derrapagem (pneu cantando) | OpenGameArt, audible-edge (Tom Haigh) via qubodup, **CC-BY 3.0** (acima) | recorte + crossfade circular no arquivo e emenda fechada no PCM em jogo (emenda < 0,01 FS; antes clique de até 0,149 FS a cada volta) + masterização RMS -19,7 dB |
| `engine_kart_loop.ogg` | camada de presença do motor (kart real) | Freesound "Go Kart Racing", qubodup, CC0 — https://freesound.org/s/189622/ | recorte 8,0-10,4 s, passa-altas, centroide ~923 Hz, RMS -17,6 dB no arquivo; em jogo ganho 0,24 (revisão do juiz 7,8/6,8: a camada era dominante, com swell de loop ~0,67 Hz; envelope do composto achatado e camada recuada a tempero de presença) |
| `engine_idle_loop.ogg` | motor, banda de lenta (combustão ~108 Hz) | Freesound "Muscle_Idle.ogg", FreeCarSoundsGaming, CC0 — https://freesound.org/people/FreeCarSoundsGaming/sounds/535038/ | preview HQ público, aparo de padding, passa-altas 35 Hz, loop com crossfade circular, RMS -16,0 dB/pico -8,6 dBFS |
| `engine_mid_loop.ogg` | motor, banda média (combustão ~180 Hz) | Freesound "Revving.ogg", FreeCarSoundsGaming, CC0 — https://freesound.org/people/FreeCarSoundsGaming/sounds/535041/ | idem, RMS -16,0 dB/pico -7,3 dBFS |
| `engine_high_loop.ogg` | motor, banda alta (harmônicos 400/600 Hz) | Freesound "Revving_2.ogg", FreeCarSoundsGaming, CC0 — https://freesound.org/people/FreeCarSoundsGaming/sounds/535040/ | idem, RMS -16,0 dB/pico -7,6 dBFS |
| `engine_real_loop.ogg` | motor, corpo grave (passa-baixas) | OpenGameArt "Car Engine Loop 96kHz, 4s", qubodup, **CC-BY 3.0** (acima) | ver fonte acima |
| motor da moto (Etapa 5D, sem arquivo novo) | motor da Moto Vento Falcão, do jogador e dos oponentes de moto | **remix das gravações já creditadas acima** (bandas CC0 FreeCarSoundsGaming + corpo grave CC-BY 3.0 qubodup + camada de kart CC0 qubodup) | composto próprio gerado em jogo: combustão ~42% mais aguda na mesma velocidade relativa, pesos de banda deslocados para cima, corpo grave recuado, camada de kart/escape dominante e presença reforçada; ré com o mesmo bip duplo de segurança e lenta mais aguda. Não é gravação real de moto e nenhum som do Top Speed foi usado |
| `reverse_beep.ogg` | aviso de ré (sinal único) | Kenney Interface Sounds, `Audio/bong_001.ogg`, CC0 (família do bong, não o vidro do ping) | bong duplo grave (tom 0,72x, dois pulsos); Etapa 3B: tom 1,40x + harmônico 2,80x (centroide 213->352 Hz), RMS alvo -15,0 dB |
| `back_on_track.ogg` | voltou para a pista (sinal único) | pneu real (`skid_3.ogg`, CC-BY 3.0 acima) + Kenney `pluck_002.ogg`, CC0 | chirp de pneu no asfalto + pluck subindo (não reutiliza o som de confirmar do menu), RMS -16,5 dB |
| `brake_warning.ogg` | aviso de freio (sinal único) | Kenney Interface Sounds, `Audio/error_004.ogg`, CC0 | zumbido triplo descendente (tons 0,85/0,80/0,75x) com EQ de harmônicos sobre a mesma gravação (shelf +8 dB acima de 750 Hz, pico em 1150 Hz, corte em 320 Hz, joelho suave): banda 800-2500 Hz de -26,2 para -19,8 dB e 800-1500 Hz de -29,7 para -22,6 dB, RMS -15,8 dB após o codec — família distinta de curva (pluck), ping (vidro) e ré (bong) |
| `curve_announce.ogg` | anúncio de curva chegando (pluck duplo suave, pan = lado) | Kenney Interface Sounds, `Audio/pluck_002.ogg`, CC0 (mesma gravação de `curve_end.ogg`) | Etapa 3A: tom 1,20x, passa-baixas 1800 Hz (centroide ~1129 Hz, 0,39 s) -- timbre distinto da correção única aguda |
| `curve_end.ogg` | fim da curva (sinal único) | Kenney Interface Sounds, `Audio/pluck_002.ogg`, CC0 | pluck duplo centrado, segundo 0,8x do tom |
| `casco.ogg` | casco lançado (Etapa 5A) | **síntese original** (`tools/gerar_sons_5a.py`) | hiss girando dominante 2,6-6,2 kHz + FM médio ~500 Hz com tremolo de 15 Hz (correção 3; centroide 1549 Hz, 16% da energia <=400 Hz -- antes centroide 397 Hz e 86% <=400 Hz, sumia sob o motor) |
| `casco_hit.ogg` | casco acertou (Etapa 5A) | **síntese original** (`tools/gerar_sons_5a.py`) | baque grave 190-85 Hz + clang metálico inarmônico 1240/1870/2510/3320 Hz (correção 2) |
| `recuperacao.ogg` | item recuperação (Etapa 5A, correção 4) | **síntese original** (`tools/gerar_sons_5a.py`) | marimba ascendente 523/659/784/1047 Hz + sub-seno 261 Hz (separa do anúncio de curva nos dois métodos), joelho suave; alvo de normalização/tocado -14,5 dB (`SOUND_TARGET_RMS_DB`) |
| `raio.ogg` | item raio (Etapa 5A, correção/remaster) | **síntese original** (`tools/gerar_sons_5a.py`) | estalo com presença 800-3200 Hz + bong harmônico tremulado; LUFS -15,4, pico verdadeiro -7,0 dBTP, crista 8,4 dB, 18% da energia abaixo de 250 Hz, 55% em 800-2500 Hz |
| `drift_charge.ogg` | drift nível 1 (Etapa 5A, correção) | **síntese original** | dois plucks de madeira 660/880 Hz (distintos do bip de curva) |
| `drift_boost.ogg` | impulso de saída do drift (correção) | **síntese original** | cantada de pneu soltando (squeal 2600-1750 Hz + ruído 2-5 kHz) sobre baque grave (correção 2; similaridade com recuperação 0,94 -> 0,10) |
| `slipstream.ogg` | vácuo de outro kart (correção 4 da 5A) | **síntese original** | vento arejado 1700-4600 Hz com envelope suave, 1,1 s (antes 350-1400 Hz colidia com freio/óleo) |
| `casco_incoming.ogg` | casco vindo atrás (correção 5 da 5A) | **síntese original** | warble grave-médio 420±120 Hz a 9 Hz + hiss tremulado 2800-5200 Hz com presença medida (13,5% da energia acima de 1800 Hz, centroide 1011 Hz; antes ~1%), 0,55 s (alarme contínuo, não três pulsos como o freio) |
| `casco_pass.ogg` | casco cruzou fora da linha, desvio confirmado (correção 4 da 5A) | **síntese original** | whoosh descendente 1200-3000 -> 500-1300 Hz + baque 170 Hz, 0,45 s; centroide 1326 Hz, 7% da energia <=400 Hz (antes 255 Hz, 94% na banda do motor) |
| `drift_charge2.ogg` | drift nível 2 (correção 5A) | **síntese original** | vidro inarmônico desce-e-sobe 1318/988/1975 Hz (correção 2; tier 2 por timbre/contorno, não contagem) |
| `drift_charging.ogg` | drift carregando (correção 5 da 5A) | **síntese original** | tick 220 Hz + clique com presença medida (17,2% da energia em 1800-3500 Hz, centroide 692 Hz; antes 0,1%/267 Hz); RMS alvo -14,5 dB a volume cheio, no jogo volume 0,55->1,0 pela carga (nível honesto declarado) |
| `drift_lost.ogg` | perdeu a carga do drift (correção 5A) | **síntese original** | vidro descendo 880/587 Hz (correção 2; plucks graves colidiam 0,93 com o vento do vácuo) |
| `drift_fail.ogg` | drift não engatou (correção 5A) | **síntese original** | buzz duplo descendo 560/420 Hz + clique de ruído, energia majoritária acima de 400 Hz (correção 2; antes 185 Hz enterrado no motor) |
| `slipstream_boost.ogg` | impulso do vácuo (correção 5A) | **síntese original** | vento arejado alto varrendo 700-4200 Hz + chirp 1150-2050 Hz (correção 2; similaridade com drift_lost 0,95 -> 0,50) |
| `curve_2/3`, `item_near_2/3`, `menu_*_2/3`, `skid_2/3`, `offroad_2/3` | variantes em rodízio | mesmas gravações dos arquivos-base acima | trechos/tons (±5%) da mesma gravação, onset/RMS/centroide casados (ΔRMS ≤ 0,3 dB e centroide ≤ 1,1x medidos após o codec); skid/offroad com crossfade circular + emenda fechada no PCM |

Previews HQ baixados do Freesound (padrão
`https://cdn.freesound.org/previews/<id>/...-hq.mp3` de cada página
acima), em 24-25/12/2026.

## Músicas (`assets/audio/`) — um compositor só

Juhani Junkala, "5 Chiptunes (Action)" (Retro Game Music Pack),
OpenGameArt, **CC0** (página e `INFO.txt` do pacote verificados em
25/12/2026). Modificações: crossfade circular equal-power na emenda do loop (emenda medida < 0,01 FS nos cinco arquivos; antes até 0,071 FS), passa-altas
(120 Hz nos temas de corrida — energia abaixo de 120 Hz caiu de
~75% para ~30%, sem competir com o motor real; 55 Hz em
abertura/resultado) e reencode em Ogg Vorbis. Em tempo de execução:
ganho por contexto (`MUSIC_GAIN`, hierarquia medida em LUFS no
canal: corrida 0,27, ~-27,5 LUFS, ~10 LU abaixo do motor na
máxima; abertura/resultado 0,57 para o pico da música respeitar
o teto de 0,44 FS), máquina de
estados (resultado/pausa não são sobrescritos pelo menu; tema fixo
por corrida) e ducking forte sob a voz.

| Arquivo no jogo | Uso | Faixa original |
|---|---|---|
| `music_intro.ogg` | abertura/logo | "Title Screen" (11,2 s) |
| `music_race_2.ogg` | menu (loop longo, Etapa 3C) | "Level 2" (72,7 s) |
| `music_race_1.ogg` | corrida (rodízio a cada largada) | "Level 1" (74,2 s) |
| `music_race_3.ogg` | corrida (rodízio) | "Level 3" (81,8 s) |
| `music_results.ogg` | resultado/fim de corrida | "Ending" (44,6 s) |

## Motor

Crossfade de bandas de RPM com gravações reais (26/12/2026).
Diagnóstico do motor anterior, reprovado pelo Jonathan jogando
dentro da corrida: a gravação-base de qubodup tem combustão medida
de ~87 Hz (picos 87/522/1004 Hz), não ~999 Hz/~7470 rpm como se
afirmava (999 Hz é harmônico alto); reamostrada a 0,34-0,92, a
combustão ouvida ficava entre ~30 e ~80 Hz -- zumbido subgrave que
nunca acelera, com assobio de kart por cima.

- **Bandas (mesmo carro/microfone lavalier, FreeCarSoundsGaming,
  Freesound, CC0, licença verificada na página de cada som em
  26/12/2026; previews HQ públicos):** lenta `engine_idle_loop.ogg`
  ("Muscle_Idle.ogg" 535038, combustão ~108 Hz), média
  `engine_mid_loop.ogg` ("Revving.ogg" 535041, ~180 Hz) e alta
  `engine_high_loop.ogg` ("Revving_2.ogg" 535040, harmônicos
  400/600 Hz). Masterização: aparo do padding do preview,
  passa-altas 35 Hz, crossfade circular de loop, RMS -16,0 dB,
  pico <= -7,3 dBFS, Vorbis q6.
- **Corpo grave:** `engine_real_loop.ogg` (qubodup, CC-BY 3.0,
  crédito obrigatório acima), passa-baixas 900 Hz, peso 0,55 na
  lenta caindo a 0,25 no giro alto. **Presença:** kart real
  `engine_kart_loop.ogg` (qubodup, CC0), ganho 0,24, reamostrado na
  escala da rotação.
- **Em jogo:** combustão alvo 100 Hz (lenta) -> 250 Hz (máxima) ->
  ~310 Hz (turbo); pesos trapezoidais cruzam as bandas (lenta até
  ~120 Hz, média 120-300, alta acima de 190) com normalização
  equal-power (peso/raiz da soma dos quadrados), cada banda
  reamostrada com FIR anti-alias só para alinhar a combustão à
  alvo. Composto de 1,6 s: envelope lento achatado (sem swell do
  tile), estéreo decorrelacionado da própria gravação (sem mono
  duplicado, soma mono compatível), RMS normalizado medido no
  PCM (-14,5 dB; canal ~-17,4 LUFS na máxima, acima da música
  de corrida ~-27,5 LUFS e abaixo dos críticos/orientação com
  sidechain), crossfade circular equal-power com limitador de
  pico. Tom contínuo em passos de 0,01 derivados da âncora
  aquecida mais próxima (geração em poucos ms; o composto
  inteiro levava 145-254 ms e o tom ficava em escada), reinício
  alinhado em fase e crossfade de ganho igual de 45 ms (sinal
  correlacionado: equal-power somava +3 dB por reinício).
  Hierarquia no canal em LUFS, compensação de vozes por classe
  com piso (secundários whoosh/turbo/item incluídos), pan de
  potência constante, oponente audível até 60 m (atrás com
  transição contínua, sem degrau no cruzamento), sidechain com
  ataque rápido e pré-duck antes do transiente e limitador de
  barramento por orçamento de pico da soma (a soma dos PCMs
  reais clipava a 1,60 no empilhamento extremo): regressão em
  `HierarchyChannelLufsTest` e `AdversarialBusTest`.
  Carga derivada da aceleração muda o timbre (cruzamento de
  bandas, shelf de presença, camada de kart, passa-baixas do
  overrun) com o mesmo RMS alvo, mais +2,4/-4,7 dB no canal.
  Kart de uma marcha só: sem troca de marcha artificial.
  Regressão medida no PCM real em
  `tests/test_audio_engine_studio.py` (RMS/LUFS/f0/centroide/
  envelope/correlação/alias).
- **Ré:** lenta real a 0,90-1,32x (combustão ~97-143 Hz) com o bip
  duplo próprio `reverse_beep.ogg` a cada 0,85 s.

## Etapa 5A e Top Speed

Jonathan autorizou trazer tudo do Top Speed (diamondStar35/top_speed,
GPL-3.0), inclusive assets de sons. Nesta subetapa nenhum arquivo do
Top Speed foi copiado: a cópia de trabalho daquele repositório foi
barrada pela verificação de risco de execução do ambiente, e a
reutilização ficou pendente de aprovação expressa para processar
aquele clone. Os sons novos da 5A são **síntese original do projeto**
(`tools/gerar_sons_5a.py`, sem sample externo), conforme a tabela
de efeitos acima -- nenhum deles é derivação de gravação CC0
desde a correção 2 da 5A, quando casco/casco_hit também saíram
das derivações por similaridade espectral medida. Conceitos de linguagem sonora (um som
por significado, anúncio separado da correção) seguem a inspiração
já creditada na Etapa 3.

## SHA-256 dos arquivos em `assets/audio/`

```
60abdd1dc6701ca95342f1ce1db3a31d6a7bc07c12b49555802adffca987705c  casco_pass.ogg
8868590815e2d174a09a1cfd1b44c8e5fb30d3c7cb2dc716941f0053312a77b6  slipstream_boost.ogg
7e8d857268d689e0068f040285f6f0ed029c2a69bf02d98e98036067bbc16c7e  drift_fail.ogg
0c82915095fddc7ee73cc305421f31ea974412dec609f2365ca5891285ce3a63  drift_lost.ogg
4fe246d50d36b045e272f672f47409e7c0fa6c80a755a8ba25e5cefe4054a779  drift_charging.ogg
ddbdaba80a22935e384c3dc3d488168664cb56e5459bf4e992acf34fa64a562a  drift_charge2.ogg
ccd9bbb6b9460a113f56b4290502c1599ec916684e4d7dfb432f1c2a6cbbe6b4  casco_incoming.ogg
d9b115e714384d5312d98de578e323ab96866675f32e9727258487326192becd  casco.ogg
5bdc69c1db86270a3a0ea2b044642b7cb4f8aa7fb80c4ffa72e4090619cafa25  casco_hit.ogg
1a5832e84cda77352f94fc4064c600bf0484a52b31b1f2d9d57befb67a9c0a2c  recuperacao.ogg
2857480b85aec7dd078f5e5e0ff7f9891d62915659292bc0e43673e7b3970b82  raio.ogg
c5922bb6879828337dfb25bd9824f938a553f657bcdece70aa11bb76bbf1e6b9  drift_charge.ogg
7882f8d38ffdf406f0c7e82601e3fd546f02641ff293757b8815d8f620c33669  drift_boost.ogg
1f0f805aa67f589261ec787bc2bdf35ce7001148375ed7270e4463e50a82141b  slipstream.ogg
23b24d8195e0d198a5b3ff130cd0f8c172fa017d955c238f50b362748245ba3e  back_on_track.ogg
058854a129661dc8f83b3e37b3ebeeee8b349f5bbdc413f7547b72ee2466cef1  brake_warning.ogg
e8185fe78c18693f03949854fdb718cbb51b7e95c793d7a1f35a4999c239c0aa  collision.ogg
33142756b4201613a6e5c42e467801038ebe47a2dc3dbc6934dcad37e54a0297  collision_2.ogg
458f423f1dcf941483645512b72a374fdc04f271d5ae598eec37345eda298c8a  collision_3.ogg
9da9f0965d8ab68a23b22143ae9a725f9a6c147a6a47dbe3eda1fcf4b3c4bd1a  countdown.ogg
51f5cd28d91e2b592b24c8fe1e4f80e1d9b1897d5a9e93a37390cf2d0d30cfa2  curve.ogg
8a8707b06ffd5b4e61d6dac652e13a58cab7fc639087ce88cc6a30cf8db3f206  curve_2.ogg
075eeeff654cd2b9d4793500526e883767fb557d1466ef9c3dc86bb308fad582  curve_3.ogg
4b735a88ba8c961ecbc1b1c1ac78478215ce77dd04addc8668cccf60a75d36ac  curve_announce.ogg
605ea8fe9d55baaa01878c8001a5ae9f2118ccd0e6fe45171d16f02e2397b8e6  curve_end.ogg
21c6b8c4483fa3688fbd7289b4f210361369cfe1291dbc2ef9f4013bcd89ab0a  engine_high_loop.ogg
ef6c3c9d31af4bd21cf53ee641647511fa370dcfa79938ca5127cf9bd6137b85  engine_idle_loop.ogg
e1fbe85446972bcfdf56afa6f06118470abcacdfefd94289b3afbbe6f6f692f9  engine_kart_loop.ogg
8bd253ad02aff7e395d80af96e5340b41bad7c9b44cebe4133a29048c3a11727  engine_mid_loop.ogg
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
d64e47d20842acd35fdf7c9a7130a01982ce501e0bb1063316da8e515dc2265e  menu_move.ogg
5ff59ea6d6f586780b7ae3de824a54b5c8d9c4e0045f27e20fe9b69256293fd4  menu_move_2.ogg
5afd4977d924e7b62d703c255b05d52327670ff7e5a905c0b383cd14923de3f6  menu_move_3.ogg
15cac4ed0238c5792b2a9884c2a6d8c5670534fe59992145114080ed49b0846b  menu_select.ogg
e8d310e8d5f9e656c3a437569c8d005811313a3d826feb39aa5d82b9432eccda  menu_select_2.ogg
f060792b0d8b64dd13213c5c3aef8383d5bbb51e298cb185691f508f3fe0d431  menu_select_3.ogg
d2ad9a7a69b76e52dbe31c129fa853ee5fc544d8b0751ca8d85d11919d5cc0f1  music_intro.ogg
99c749349c729b8ec216e0f88fc6a57284b6f92c3a8a241add3abe895f4f4c96  music_race_1.ogg
682298f8a951fb6407f3114bff35d8d4aa96413fe5bce65d3084f72384b2e545  music_race_2.ogg
92d6b71049eae5b032ae97690eb449afcfb681a0bca4cd28d2cd9b382b92996c  music_race_3.ogg
b5f630e8e4d1cde7c45b6d4ff9a8222791f106a832c636b058905d56af7116c3  music_results.ogg
41e6e11f64c483affc7cff0e3a5550689901ee48aaf239cb007717b38c4cceb7  offroad.ogg
ab443e762df8d17596eb3fcbf08fe4eedace3228fd946db4c9d35662cc14c403  offroad_2.ogg
6d42b615020b094358d66420f6abd78754be49cd430963b242fd6a17fac7e800  offroad_3.ogg
13ad7b59afa65e4d270ecc3e394ec51b2f8136c3d55b06c18163f216e40f79bc  oil.ogg
735e8eebad76a0951391ad209c7a83b090358550fb4777b939f36b37b797f2f0  oil_2.ogg
ed57f3fb8027990d2e105da7a987605b868c9096a97da269004cc13dfeec7841  oil_3.ogg
61e17effdd1eb27eadb0b7b07346e3fdd51a72e1d0d5c05b96c752b325f5bab5  opponent_pass.ogg
b9f2fcbd7c920802d66530df41d45a23a0990b45962f27a7d1575efd9e64faa2  opponent_pass_2.ogg
806fe0a635bed59ab2657e2e9ea3382606d8dce49ea6376cee084f2b92e85848  pause.ogg
ba19965c5079d1c2dee76a1e95f33ff554da931251fa880a45aea42a64da496c  position_down.ogg
6125b92840ce33d2d365b13423c660e52a789d1e9c429f358dc3519b4ea6629b  position_up.ogg
cc58ea8e46d04e820615a562650ca346e60137d89d2b2562470c6aed430265de  reverse_beep.ogg
a72b50e0a8135242f65517c1b2bbd254ad44f2ccd5bbf21323da5757b061467a  shield.ogg
f59dbb1da37350b09aa116cc3924f4d0c1e425d342bf08bb9d20201ff88c0f8c  shield_2.ogg
2d6c40cf3347a1979f43f40157f7eb9209a2725eb94639a675dff18446b86fb4  shield_3.ogg
2167d1b4b7074343be92378beecfafb0b1af674378a54ea0bd7fbe93af0c7681  skid.ogg
c5b856577b8fdd9304c3253be38f5a9c0ada99b05031855bc0c45984abe91042  skid_2.ogg
0616cda5b1d705ea03e7b08d2d98e4394a49c37d85ebcbff5c26eeda6ee6347b  skid_3.ogg
4f456688df4c277b2ddd63fb5b38a94a65107c84dde9adfcca80a5cba3945d05  turbo.ogg
1f1c010f7397c936feab1dea8bbca34f14ba200465b4947551352add8bc09a92  turbo_2.ogg
```
