# Créditos de áudio — Eternal Cart

Todos os sons do jogo são **arquivos reais** baixados de bibliotecas
públicas de assets de jogos, com licença livre verificada nas páginas
oficiais e nos arquivos `License.txt` dentro dos pacotes oficiais.
**Nenhum efeito é sintetizado ou gerado por código.** O código
(`kart_acessivel/audio.py`) só carrega os arquivos de `assets/audio/`,
aplica ganho de mixagem, panorâmica/volume posicional e, no motor,
troca de banda de loop e ajuste de tom por reamostragem da gravação.

- **Data do download e da verificação de licenças:** 24/12/2026.
- **Licença dos sons abaixo:** Creative Commons Zero (CC0 1.0,
  domínio público) — uso pessoal e comercial livre, crédito não
  obrigatório —, **exceto `skid.ogg` (derrapagem), CC-BY 3.0**, cujo
  crédito é obrigatório e está dado na tabela e na seção de fontes.
  Nenhum som é NC, ND ou sem licença. Os créditos são dados mesmo
  assim, por justiça e para rastreabilidade. Textos das licenças:
  https://creativecommons.org/publicdomain/zero/1.0/ e
  https://creativecommons.org/licenses/by/3.0/
- **Modificações:** salvo indicação na coluna "Modificações", cada
  arquivo é a cópia **sem alteração** do original, apenas renomeado.
  Há recortes com fade de gravações longas (turbo, offroad,
  opponent_pass e skid), ganho ajustado (shield, oil), silêncio
  inicial aparado (go, item_box, item_used), silêncio inicial e
  final aparado (lap, position_up, position_down), reamostragem de tom
  (curve, para diferenciar do ping de item), compressão de dinâmica
  (menu_move), reforço de médios (collision; turbo com camada do
  whoosh real de opponent_pass), crossfade de emenda do loop da ré
  (engine_reverse) e camadas de harmônicos da própria gravação nos
  loops do motor — tudo indicado nas tabelas. Em tempo de execução o
  jogo aplica ganho/pan/ducking e, no motor, reamostragem para o tom
  da velocidade — isso não altera os arquivos.
- **Este arquivo acompanha todos os pacotes do jogo** (.deb, zip
  portátil e instalador do Windows): o crédito do `skid.ogg`
  (CC-BY 3.0) é obrigatório pela licença. `CREDITOS_SONS.md` é só um
  ponteiro para cá.

## Fontes

### Kenney (kenney.nl) — autor: Kenney Vleugels / Kenney

Packs oficiais baixados (o `License.txt` de cada zip declara
"License (Creative Commons Zero, CC0)"; as páginas dos packs também
marcam "CC0 License"):

| Pack | Página oficial | Zip oficial baixado |
|---|---|---|
| Interface Sounds (1.0) | https://kenney.nl/assets/interface-sounds | https://kenney.nl/media/pages/assets/interface-sounds/fa43c1dd4d-1677589452/kenney_interface-sounds.zip |
| UI Audio | https://kenney.nl/assets/ui-audio | https://kenney.nl/media/pages/assets/ui-audio/490d233f68-1677590494/kenney_ui-audio.zip |
| Digital Audio | https://kenney.nl/assets/digital-audio | https://kenney.nl/media/pages/assets/digital-audio/216eac4753-1677590265/kenney_digital-audio.zip |
| Sci-fi Sounds (1.0) | https://kenney.nl/assets/sci-fi-sounds | https://kenney.nl/media/pages/assets/sci-fi-sounds/6b296f9ecf-1677589334/kenney_sci-fi-sounds.zip |
| Music Jingles | https://kenney.nl/assets/music-jingles | https://kenney.nl/media/pages/assets/music-jingles/f37e530b9e-1677590399/kenney_music-jingles.zip |

### OpenGameArt — autor: domasx2

Obra: **"racing car engine sound loops"** (loops de motor de carro de
corrida feitos pelo autor a partir de uma gravação em domínio público).
Página oficial: https://opengameart.org/content/racing-car-engine-sound-loops
(licença CC0 indicada na página). Arquivos baixados diretamente do
OpenGameArt (URLs na tabela do motor abaixo).

## Efeitos (`assets/audio/`)

| Arquivo no jogo | Som | Arquivo original | Pack (Kenney, CC0) | Modificações |
|---|---|---|---|---|
| `menu_move.ogg` | mover foco no menu | `Audio/rollover1.ogg` | UI Audio | compressão suave de dinâmica + ganho (RMS 0,049 → 0,081, pico 0,90), reencodado em Ogg Vorbis |
| `menu_select.ogg` | confirmar opção | `Audio/confirmation_001.ogg` | Interface Sounds | nenhuma |
| `menu_back.ogg` | voltar no menu | `Audio/back_002.ogg` | Interface Sounds | nenhuma |
| `countdown.ogg` | contagem regressiva | `Audio/bong_001.ogg` | Interface Sounds | nenhuma |
| `go.ogg` | largada | `Audio/highUp.ogg` | Digital Audio | silêncio inicial aparado (corte em 0,132 s, ~14 ms antes do ataque; fade-in de 3 ms), reencodado em Ogg Vorbis |
| `curve.ogg` | bip de curva (pan = lado) | `Audio/pluck_002.ogg` | Interface Sounds | reamostrado para 0,78x do tom (~1250 → ~975 Hz), para diferenciar do ping de item (~1975 Hz), reencodado em Ogg Vorbis |
| `item_box.ogg` | pegou caixa de item | `Audio/powerUp9.ogg` | Digital Audio | silêncio inicial aparado (corte em 0,122 s; fade-in de 3 ms), reencodado em Ogg Vorbis |
| `item_used.ogg` | item usado | `Audio/phaserUp2.ogg` | Digital Audio | silêncio inicial aparado (corte em 0,068 s; fade-in de 3 ms), reencodado em Ogg Vorbis |
| `turbo.ogg` | turbo ativado | `Audio/thrusterFire_000.ogg` + whoosh de `opponent_pass.ogg` (Breviceps, Freesound, CC0) | Sci-fi Sounds + Freesound | recorte de 1,0 s do propulsor com fades, com camada do whoosh real de passagem por baixo (reforço de médios 300 Hz–4 kHz: 1% → 46% da energia), reencodado em Ogg Vorbis |
| `collision.ogg` | colisão | `Audio/explosionCrunch_000.ogg` | Sci-fi Sounds | reforço de médios/agudos (shelf acima de ~700 Hz; energia 300 Hz–4 kHz: 10% → 18%) e normalização de pico, reencodado em Ogg Vorbis |
| `offroad.ogg` | fora da pista (terra/cascalho) | "Car driving at fast speed on dirt road" (gravação de campo) | Freesound, autor felix.blume, CC0 | recorte de 1,7 s a partir de 30 s, loop com crossfade de 0,45 s nas pontas e ganho, reencodado em Ogg Vorbis |
| `lap.ogg` | volta completada | `Audio/8-Bit jingles/jingles_NES05.ogg` | Music Jingles | silêncio inicial/final aparado (corte em 0,021–0,856 s; primeiro quadro acima de −60 dB em 0,033 s, guarda de 12 ms antes do ataque e de 20 ms após o último quadro acima de −60 dB, em 0,836 s; fade-in de 3 ms e fade-out de 5 ms), reencodado em Ogg Vorbis 192 kb/s |
| `finish.ogg` | fim da corrida / vitória | `Audio/8-Bit jingles/jingles_NES00.ogg` | Music Jingles | nenhuma |
| `position_up.ogg` | ganhou posição | `Audio/8-Bit jingles/jingles_NES09.ogg` | Music Jingles | silêncio inicial/final aparado (corte em 0,038–0,409 s; primeiro quadro acima de −60 dB em 0,050 s, guarda de 12 ms antes do ataque e de 20 ms após o último quadro acima de −60 dB, em 0,389 s; fade-in de 3 ms e fade-out de 5 ms), reencodado em Ogg Vorbis 192 kb/s |
| `position_down.ogg` | perdeu posição | `Audio/8-Bit jingles/jingles_NES10.ogg` | Music Jingles | silêncio inicial/final aparado (corte em 0,020–0,390 s; primeiro quadro acima de −60 dB em 0,032 s, guarda de 12 ms antes do ataque e de 20 ms após o último quadro acima de −60 dB, em 0,370 s; fade-in de 3 ms e fade-out de 5 ms), reencodado em Ogg Vorbis 192 kb/s |
| `pause.ogg` | pausa/retomar | `Audio/toggle_001.ogg` | Interface Sounds | nenhuma |
| `error.ogg` | ação inválida | `Audio/error_004.ogg` | Interface Sounds | nenhuma |
| `opponent_pass.ogg` | oponente passando (posicional) | "Passing Car (Wet road)" (gravação de campo) | Freesound, autor Breviceps, CC0 | recorte de 1,85–3,15 s (trecho da passagem) com fades, reencodado em Ogg Vorbis; whoosh grave-médio confirmado por medição (91% da energia entre 300 Hz e 4 kHz, centroide ~1 kHz) |
| `shield.ogg` | escudo ativado/bloqueio | `Audio/forceField_000.ogg` | Sci-fi Sounds (Kenney, CC0) | ganho reduzido (×0,55), reencodado em Ogg Vorbis |
| `oil.ogg` | óleo/respingo | `Audio/slime_000.ogg` | Sci-fi Sounds (Kenney, CC0) | ganho ×1,4 com limitador, reencodado em Ogg Vorbis |
| `skid.ogg` | derrapagem (pneu cantando) | `tires_squal_loop.wav` | OpenGameArt, audible-edge (Tom Haigh), enviado por qubodup, **CC-BY 3.0** | recorte de 0,4–1,6 s com fades e ganho ×0,75, reencodado em Ogg Vorbis |
| `item_near.ogg` | item por perto (posicional) | `Audio/glass_003.ogg` | Interface Sounds | nenhuma no arquivo; audibilidade até os 90 m de disparo vem do ganho/curva posicional em `audio.py` |

Autor dos efeitos Kenney acima: **Kenney (Kenney Vleugels)**,
https://kenney.nl — licença **CC0 1.0**. Exceções (gravações reais):
`offroad.ogg` e `opponent_pass.ogg` são do Freesound (CC0, abaixo) e
`skid.ogg` é CC-BY 3.0 (abaixo).

### Freesound (freesound.org) — gravações de campo CC0

Licença "Creative Commons 0" verificada na página de cada som em
24/12/2026. O download do arquivo original no Freesound exige login;
os arquivos foram obtidos do preview público em alta qualidade (HQ)
do próprio Freesound, que é a mesma gravação comprimida, e depois
recortados como indicado na tabela.

| Arquivo no jogo | Obra / autor | Página oficial | Preview baixado |
|---|---|---|---|
| `opponent_pass.ogg` | "Passing Car (Wet road)", de Breviceps | https://freesound.org/people/Breviceps/sounds/462862/ | https://cdn.freesound.org/previews/462/462862_9159316-hq.mp3 |
| `offroad.ogg` | "Car driving at fast speed on dirt road", de felix.blume | https://freesound.org/people/felix.blume/sounds/685233/ | https://cdn.freesound.org/previews/685/685233_1661766-hq.mp3 |

### OpenGameArt — derrapagem (CC-BY 3.0, crédito obrigatório)

Obra: **"Car tire squeal skid loop"**, de **audible-edge (Tom Haigh)**,
enviada por qubodup. Página oficial:
https://opengameart.org/content/car-tire-squeal-skid-loop (licença
CC-BY 3.0 indicada na página). Arquivo baixado:
https://opengameart.org/sites/default/files/tires_squal_loop.wav
Crédito exigido pela licença: "Car tire squeal skid loop" by
audible-edge (Tom Haigh), via OpenGameArt, CC-BY 3.0
(https://creativecommons.org/licenses/by/3.0/).

## Músicas (`assets/audio/`)

Temas reais baixados do OpenGameArt, licença **CC0** verificada na
página oficial de cada obra em 24/12/2026 (crédito dado mesmo assim):

| Arquivo no jogo | Uso | Obra / autor | Página oficial | Arquivo baixado | Modificações |
|---|---|---|---|---|---|
| `music_intro.ogg` | abertura/logo, até a primeira solicitação (pergunta de acessibilidade) ser respondida | "Pixel Sprinter", de Zane Little Music | https://opengameart.org/content/pixel-sprinter | https://opengameart.org/sites/default/files/pixel_sprinter_loop_0.ogg | nenhuma (renomeado; é a versão loop do autor, 34,3 s) |
| `music_menu.ogg` | loop discreto do menu (mais baixo que o intro) | "Menu Music", de mrpoly | https://opengameart.org/content/menu-music | https://opengameart.org/sites/default/files/awesomeness.wav | reencodado de WAV para Ogg Vorbis (47,7 s, loopável); sem corte |

Em tempo de execução a música toca em streaming, com ganho baixo
(intro 0,35 e menu 0,22 sobre o volume mestre dos efeitos — respeita
a configuração de volume/mudo) e ducking forte sob a voz do leitor
de tela, para nunca atrapalhar a fala.

## Motor

Cinco loops reais de motor de corrida, do mais grave ao mais agudo
(fundamental remedida por FFT/autocorrelação em 24/12/2026; o jogo
escolhe a banda mais próxima do tom da velocidade e reamostra o
restante, com o tom final subindo monotonicamente). O sexto loop do
pacote original (`loop_0.wav`, antes `engine_loop_6.wav`) foi
**removido do jogo**: a fundamental real dele é **42,9 Hz** (os
~86 Hz antes registrados eram o 2º harmônico), mais grave que a
marcha lenta — como banda "mais aguda" fazia o motor cair uma oitava
ao acelerar. Cada loop abaixo ainda leva, mixadas, camadas de oitava
(x2, ganho 0,20) e de terça (x3, ganho 0,08) **da própria gravação**,
para o motor (quase senoidal grave) não sumir em caixa de notebook;
nenhum som novo foi sintetizado.

| Arquivo no jogo | Fundamental | Arquivo original | Download oficial | Autor / licença |
|---|---|---|---|---|
| `engine_loop_1.wav` | 59,5 Hz | `loop_1.wav` | https://opengameart.org/sites/default/files/loop_1_0.wav | domasx2, CC0 1.0 |
| `engine_loop_2.wav` | 64,5 Hz | `loop_2.wav` | https://opengameart.org/sites/default/files/loop_2_0.wav | domasx2, CC0 1.0 |
| `engine_loop_3.wav` | 70,2 Hz | `loop_3.wav` | https://opengameart.org/sites/default/files/loop_3_0.wav | domasx2, CC0 1.0 |
| `engine_loop_4.wav` | 72,3 Hz | `loop_4.wav` | https://opengameart.org/sites/default/files/loop_4_0.wav | domasx2, CC0 1.0 |
| `engine_loop_5.wav` | 76,3 Hz | `loop_5.wav` | https://opengameart.org/sites/default/files/loop_5_0.wav | domasx2, CC0 1.0 |
| `engine_reverse.ogg` | — (zumbido mecânico) | `Audio/engineCircular_000.ogg` | pack Sci-fi Sounds (zip acima) | Kenney, CC0 1.0 |

`engine_reverse.ogg` é o loop da **ré**: um zumbido mecânico contínuo,
de timbre bem diferente do motor para frente e tocado mais baixo, para
a ré ser inconfundível só pelo ouvido. Modificação: crossfade de
emenda do loop (250 ms do fim misturados no início, 5,00 → 4,75 s;
salto na emenda 0,118 → 0,005), reencodado em Ogg Vorbis.

## SHA-256 dos arquivos em `assets/audio/`

Para conferir integridade/proveniência (os arquivos sem modificação
têm o mesmo hash dos originais baixados):

```
36096b525f693ed62f0febc6a6de16cd2c6dad4ec444a52143feb87786af58d4  collision.ogg
d21d0f0b782445db579d11e2506b24cd1ac9d664ee33aeaf807761aa7b6fd710  countdown.ogg
b25da015e6cb9ffc38e47af3a1544115c5a78c92119c80e5e4ca509fb846affc  curve.ogg
9e6645ee485d51e1fd8510018020c87cb239779d1b7eb9a7238ed02a720d3af9  engine_loop_1.wav
5bbff13956bd3881d1f5c91b343ea251d9ad3ee5b263d45d08993b8d469d7af7  engine_loop_2.wav
5b7094a36d07a1d870377cb592fafce9d3cf4873cfc52a35918e5af21f9f0b55  engine_loop_3.wav
8fe04cf986c9d8075c1802eee981d058e249c5b2a6e3f868c2d61579629c3c19  engine_loop_4.wav
90cc94f91b4cf0ae590647dd313ad5db0b18ce35d663ecb9c2f6741fa39b2f05  engine_loop_5.wav
d281552f61e5292d570259fc867d5ee2886a2417cc368b0550d4fffc6076515d  engine_reverse.ogg
0b574cea597d96507e782ae9764f88482ce49f46e931e57054bf7150047f2d69  error.ogg
1010c9b566d6c090ff03a4aaaf7439e26eb4cc4f20373800d0b7e6a9057b795d  finish.ogg
7b3c6ac5c32ef57b8ff28aa9a330d273dc896ed836187ca2d7ad6afec5a44006  go.ogg
398a0371d9064a5c3644a52711d245f06ce4cebe997e7846c396a076fd45adbf  item_box.ogg
9a6f16e3c2eff6fe5d017a4755a28306b14555728831cd00d70308e8f9689566  item_near.ogg
e457d41c8ecd3bfee8f5c597b03b9e69aeccb26a66eeedb1bbc0541fbebaccf3  item_used.ogg
cf09d31b18814bc3f42c2178f70c82128cf2bccea234a01681bae4f19a6bf64c  lap.ogg
61581c58194e3f19f531072edabbc344204c7e0a2887b8ededce4357bcf09195  menu_back.ogg
22b22b48f7245f06d98babcaa00be9a84e4f567348084dc7ffed0f3fd0d37bbd  menu_move.ogg
063564703b6094d70718a3e787a55cc9141611e4ecd6b6637f8828f79b4a8c3a  menu_select.ogg
d42b0c4076b98a21dc08196107d8a5ec662e773ee11ff0f5efec863c2f28422b  music_intro.ogg
d6477f4ebfeec304a9ff1cdbeec743cf01057a5f37169586f246a23eba4e6c27  music_menu.ogg
ed13eaf10a217c892bc97f688b1b312bd4df4d6a2f19c7b6775124736051419a  offroad.ogg
be1afd85055bd42c6c3b26bf63dcd3aa5964ce69d34d031767bf94b6cf3608e1  oil.ogg
198fe94b0810b7b81e6e6242befc326d47f37f8e8c521bfc37a822bfe9a13760  opponent_pass.ogg
ca1d2dde5f0b286abac4f070e23edab8f30927c8a533665cdf2ac6492a415e49  pause.ogg
d8c2344a6a7fc024d70603019dad372dea208d7877e3c435c04751361b8e94ed  position_down.ogg
683072045d125ef2c2dfd468a1bc6f10f91373525831c5e509b3fb4df4bc1e27  position_up.ogg
9e427d8067c05460fc3314a47a0cb65ef187735994e196b52410aefe11f78809  shield.ogg
e1cc6e6b18b96ed74e9220ab30e3834f47e3eb1688be280a56d993cdc498713f  skid.ogg
afc930d5e17d3c53d1af5fcf9ac6c6df820a8ca000468617afa32227c548dbba  turbo.ogg
```
