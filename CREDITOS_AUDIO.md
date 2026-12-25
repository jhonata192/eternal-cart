# Créditos de áudio — Eternal Cart

Todos os sons do jogo são **arquivos reais** baixados de bibliotecas
públicas de assets de jogos, com licença livre verificada nas páginas
oficiais e nos arquivos `License.txt` dentro dos pacotes oficiais.
**Nenhum efeito é sintetizado ou gerado por código.** O código
(`kart_acessivel/audio.py`) só carrega os arquivos de `assets/audio/`,
aplica ganho de mixagem, panorâmica/volume posicional e, no motor,
troca de banda de loop e ajuste de tom por reamostragem da gravação.

- **Data do download e da verificação de licenças:** 24/12/2026.
- **Licença de todos os sons abaixo:** Creative Commons Zero (CC0 1.0,
  domínio público) — uso pessoal e comercial livre, crédito não
  obrigatório. Os créditos são dados mesmo assim, por justiça e para
  rastreabilidade. Texto da licença:
  https://creativecommons.org/publicdomain/zero/1.0/
- **Modificações:** salvo indicação na coluna "Modificações", cada
  arquivo é a cópia **sem alteração** do original, apenas renomeado.
  Dois sons são recortes com fade de gravações longas (turbo e
  offroad), indicados na tabela. Em tempo de execução o jogo aplica
  ganho/pan e, no motor, reamostragem para o tom da velocidade — isso
  não altera os arquivos.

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
| `menu_move.ogg` | mover foco no menu | `Audio/rollover1.ogg` | UI Audio | nenhuma (renomeado) |
| `menu_select.ogg` | confirmar opção | `Audio/confirmation_001.ogg` | Interface Sounds | nenhuma |
| `menu_back.ogg` | voltar no menu | `Audio/back_002.ogg` | Interface Sounds | nenhuma |
| `countdown.ogg` | contagem regressiva | `Audio/bong_001.ogg` | Interface Sounds | nenhuma |
| `go.ogg` | largada | `Audio/highUp.ogg` | Digital Audio | nenhuma |
| `curve.ogg` | bip de curva (pan = lado) | `Audio/pluck_002.ogg` | Interface Sounds | nenhuma |
| `item_box.ogg` | pegou caixa de item | `Audio/powerUp9.ogg` | Digital Audio | nenhuma |
| `item_used.ogg` | item usado | `Audio/phaserUp2.ogg` | Digital Audio | nenhuma |
| `turbo.ogg` | turbo ativado | `Audio/thrusterFire_000.ogg` | Sci-fi Sounds | recorte de 1,0 s (a partir de 0,5 s da gravação de 5 s) com fade-in de 0,08 s e fade-out de 0,35 s, reencodado em Ogg Vorbis |
| `collision.ogg` | colisão | `Audio/explosionCrunch_000.ogg` | Sci-fi Sounds | nenhuma |
| `offroad.ogg` | fora da pista | `Audio/spaceEngineLow_000.ogg` | Sci-fi Sounds | recorte de 0,55 s (a partir de 1,0 s da gravação de 5 s) com fades de 0,03/0,13 s e volume −4 dB, reencodado em Ogg Vorbis |
| `lap.ogg` | volta completada | `Audio/8-Bit jingles/jingles_NES05.ogg` | Music Jingles | nenhuma |
| `finish.ogg` | fim da corrida / vitória | `Audio/8-Bit jingles/jingles_NES00.ogg` | Music Jingles | nenhuma |
| `position_up.ogg` | ganhou posição | `Audio/8-Bit jingles/jingles_NES09.ogg` | Music Jingles | nenhuma |
| `position_down.ogg` | perdeu posição | `Audio/8-Bit jingles/jingles_NES10.ogg` | Music Jingles | nenhuma |
| `pause.ogg` | pausa/retomar | `Audio/toggle_001.ogg` | Interface Sounds | nenhuma |
| `error.ogg` | ação inválida | `Audio/error_004.ogg` | Interface Sounds | nenhuma |
| `opponent_pass.ogg` | oponente passando (posicional) | `Audio/doorOpen_000.ogg` | Sci-fi Sounds | nenhuma |
| `item_near.ogg` | item por perto (posicional) | `Audio/glass_003.ogg` | Interface Sounds | nenhuma |

Autor de todos os efeitos acima: **Kenney (Kenney Vleugels)**,
https://kenney.nl — licença **CC0 1.0**.

## Motor

Seis loops reais de motor de corrida, do mais grave ao mais agudo
(fundamental medida indicada; o jogo escolhe a banda mais próxima do
tom da velocidade e reamostra o restante):

| Arquivo no jogo | Fundamental | Arquivo original | Download oficial | Autor / licença |
|---|---|---|---|---|
| `engine_loop_1.wav` | ~62 Hz | `loop_1.wav` | https://opengameart.org/sites/default/files/loop_1_0.wav | domasx2, CC0 1.0 |
| `engine_loop_2.wav` | ~67 Hz | `loop_2.wav` | https://opengameart.org/sites/default/files/loop_2_0.wav | domasx2, CC0 1.0 |
| `engine_loop_3.wav` | ~70 Hz | `loop_3.wav` | https://opengameart.org/sites/default/files/loop_3_0.wav | domasx2, CC0 1.0 |
| `engine_loop_4.wav` | ~73 Hz | `loop_4.wav` | https://opengameart.org/sites/default/files/loop_4_0.wav | domasx2, CC0 1.0 |
| `engine_loop_5.wav` | ~75 Hz | `loop_5.wav` | https://opengameart.org/sites/default/files/loop_5_0.wav | domasx2, CC0 1.0 |
| `engine_loop_6.wav` | ~86 Hz | `loop_0.wav` | https://opengameart.org/sites/default/files/loop_0.wav | domasx2, CC0 1.0 |
| `engine_reverse.ogg` | — (zumbido mecânico) | `Audio/engineCircular_000.ogg` | pack Sci-fi Sounds (zip acima) | Kenney, CC0 1.0 |

`engine_reverse.ogg` é o loop da **ré**: um zumbido mecânico contínuo,
de timbre bem diferente do motor para frente e tocado mais baixo, para
a ré ser inconfundível só pelo ouvido. Sem modificações no arquivo.

## SHA-256 dos arquivos em `assets/audio/`

Para conferir integridade/proveniência (os arquivos sem modificação
têm o mesmo hash dos originais baixados):

```
4b597d658d0ae101f0a030fbeea5fc3a4292ab85f017470a8254a8e7959cbd69  collision.ogg
d21d0f0b782445db579d11e2506b24cd1ac9d664ee33aeaf807761aa7b6fd710  countdown.ogg
c977fe249ff42d1c93a552b33abc13a8399df3879fa510475426e5c4bbac1da9  curve.ogg
0bc6bf7e1ad33d347ed805b4f2b55d1f79e38f892006f98acbe85a3177ff77a2  engine_loop_1.wav
e26bef6f1804670aba02b6b9a8c5485cf05a6a1e902a5a50c098230ace49967f  engine_loop_2.wav
015aee5cd2dec394b28ff0994360c780cfbe29c3cddfb16dba8df81b4a68eea2  engine_loop_3.wav
fadf4420104d9273e6cc0a1c4583d863937af382382866251fc2b8dc005f9369  engine_loop_4.wav
e0c65476764931770e46308dec744a196d8ecf996f8c7675f125805d28609b34  engine_loop_5.wav
69d74b106509037ce547429e4c3f9ae906b0fffe88d0bb8b3b5a8b0cfc239048  engine_loop_6.wav
8ab85f9fa85e9e692287f98acb36b9ac3ba15313b007c039055e286b736f4e3a  engine_reverse.ogg
0b574cea597d96507e782ae9764f88482ce49f46e931e57054bf7150047f2d69  error.ogg
1010c9b566d6c090ff03a4aaaf7439e26eb4cc4f20373800d0b7e6a9057b795d  finish.ogg
cbc1c3c7ccf5d7903818144a4c3f5b2ed2385095792f29d8d7c76360ba4fa559  go.ogg
7dfa3198ab951f09bee096bcd08db6faafcdb57a6bf416c91e1fa9a8321076e5  item_box.ogg
9a6f16e3c2eff6fe5d017a4755a28306b14555728831cd00d70308e8f9689566  item_near.ogg
8f158744623b8d7a6d68aec5ba0716b8edd76a7461646071120c81f81dc54792  item_used.ogg
f488e856ca7e01df286c7e3edc853bfa7bfde91e1d39754f611bda2e844ef37d  lap.ogg
61581c58194e3f19f531072edabbc344204c7e0a2887b8ededce4357bcf09195  menu_back.ogg
4eb47e2e1540c44847b47a89825e21335c820a4e54cacf8c4c1eb5100e36af42  menu_move.ogg
063564703b6094d70718a3e787a55cc9141611e4ecd6b6637f8828f79b4a8c3a  menu_select.ogg
2b759c8556e5cd391ade048beeea85e659a768c5b3a6682dca599f870f4c4d76  offroad.ogg
5b7e07eccd4413ad9ef3720c2d14f9cc699f4c50111e9b2f48bd60e6f1a164c3  opponent_pass.ogg
ca1d2dde5f0b286abac4f070e23edab8f30927c8a533665cdf2ac6492a415e49  pause.ogg
9fb44945db139fcb2ea16ed786d8aff1b44ca6a749828bc433ad19f383de7e1c  position_down.ogg
4924318115351d89bb69ab719e514933cc7ecac2947570824ed97d162508819e  position_up.ogg
502e9718868d5b98ac1ac64e1aed2ae4dc596610516d9f5b2a42ba451f3c879f  turbo.ogg
```
