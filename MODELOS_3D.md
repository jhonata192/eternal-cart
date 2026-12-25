# Modelos 3D do Eternal Cart

Este documento é o guia dos modelos 3D reais do Eternal Cart, que
substituem o desenho pseudo-3D (sprites vistos de trás) por geometria
tridimensional de verdade: vértices, faces triangulares, cor por face
e normais, prontos para um renderizador OpenGL ou por software.

Tudo é modelado por código, no arquivo `kart_acessivel/models3d.py`,
a partir de primitivas escritas no próprio projeto (caixas chanfradas,
cilindros, esferas, cones, toros, extrusões, lofts e tubos). Não há
nenhum modelo, textura ou asset de terceiros: as malhas são originais
e redistribuíveis junto com o jogo. O módulo só usa a biblioteca
padrão do Python — importar não exige pygame, numpy nem janela aberta,
então funciona igual no Windows e no Linux e pode ser testado sem tela.

Este documento foi escrito para ser lido com leitor de tela: títulos e
listas em texto puro, sem tabelas nem imagens. Os números de
triângulos e dimensões citados são os do LOD 0 (detalhe total),
conferidos no `manifest.json` gerado.

## 1. Convenções de todos os modelos

- Unidade: metro. Um kart tem 2,07 metros de comprimento.
- Eixos: mais X para a direita, mais Y para cima, menos Z para a
  frente (convenção do OpenGL, cuja câmera padrão olha para menos Z).
  O bico do kart fica em Z negativo; a traseira e o aerofólio, em Z
  positivo. Placas, arquibancada e pórtico encaram mais Z, ou seja,
  encaram quem vem atrás deles na pista.
- Origem: centro do modelo no plano do chão. Y igual a zero é o solo
  e nada fica abaixo disso (a poça de óleo é plana, entre 1 e 4
  centímetros de altura para não brigar com o asfalto).
- Faces: só triângulos, com os vértices em sentido anti-horário
  vistos de fora. Com `glEnable(GL_CULL_FACE)` e `glFrontFace(GL_CCW)`
  o descarte de faces traseiras funciona sem inverter nada; num
  renderizador por software, descarte a face cuja normal aponta para
  longe da câmera.
- Cor: RGBA de inteiros de 0 a 255, uma por face. Quase tudo é opaco;
  só as sombras projetadas dos itens flutuantes são translúcidas.
- Pivôs: peça móvel é malha separada cuja origem local é o próprio
  pivô (o centro do eixo da roda, o centro da caixa de item). A
  posição do pivô no espaço do modelo vem em `model.pivots`.

Atenção à convenção do `render3d.py`: o motor 3D por software do jogo
usa frente para mais Z e um kart maior. A seção 7 explica a ponte
pronta entre os dois formatos; não misture as convenções na mão.

## 2. O kart e os dez pilotos

`build_kart(pilot_index, lod)` devolve um `Model` com cinco peças:

- `body`: tudo que não gira — carroceria em loft do bico à traseira,
  sidepods com entrada de ar, carenagem dianteira, para-choques
  tubulares, assoalho e difusor, eixos, braços de suspensão e
  amortecedores, banco com encosto e apoio de cabeça, tanque,
  volante com aro, cubo e raios, pedais, espelhos, motor com aletas
  de refrigeração e tampa na cor do piloto, dois escapamentos curvos
  com ponteira, aerofólio traseiro com perfil de asa e endplates, e o
  piloto completo: pernas, sapatilhas, tronco de macacão com faixa,
  braços até o volante, luvas brancas, pescoço e capacete com viseira
  fumê e queixeira.
- `wheel_fl`, `wheel_fr`, `wheel_rl`, `wheel_rr`: as quatro rodas,
  cada uma em coordenadas locais com origem no centro do eixo. A roda
  tem pneu com perfil arredondado, blocos de banda de rodagem (é o
  que mostra a roda girando), aro com raios dos dois lados, cubo na
  cor do piloto, porcas e disco de freio. Como ela é simétrica, a
  mesma malha serve para os dois lados sem espelhar.

Pivôs das rodas, em metros no espaço do kart: dianteiras em
x mais ou menos 0,47, y 0,165, z menos 0,62 (raio 0,165, largura
0,13); traseiras em x mais ou menos 0,50, y 0,205, z mais 0,58
(raio 0,205, largura 0,19). O y do pivô é igual ao raio, então a roda
toca o chão sem flutuar nem afundar, inclusive esterçada e girando.

Dimensões do kart inteiro: 1,25 metro de largura contando as rodas,
1,13 de altura até o topo do capacete e 2,07 de comprimento contando
os para-choques. Triângulos por kart: de 9.586 a 10.884 no LOD 0,
de 7.391 a 8.624 no LOD 1 e de 5.392 a 6.668 no LOD 2, conforme o
padrão do piloto.

### Identidade sem depender da cor

`pilot_index` de 0 a 9 segue a mesma ordem de `art.KART_COLORS`
(0 é o jogador, azul-ciano, número 1). Cada piloto tem, em geometria:

- cor de carroceria, capacete e macacão;
- padrão de pintura em relevo no bico, nos sidepods e no painel
  traseiro: faixa central com chevrons dourados, diagonal,
  quadriculado, bolinhas, faixas duplas, ziguezague, metade clara,
  faixas horizontais, faixa escura com filete vermelho e chamas;
- desenho de capacete próprio (faixas, bolinhas, quadriculado,
  chamas), visível também de trás, que é como o jogador vê os
  oponentes;
- número em relevo na placa circular traseira e na dianteira, com
  dígitos modelados em sete segmentos — o número 10 do verde-limão
  entra com dois dígitos.

Daltonismo não apaga quem é quem também em 3D. E o gráfico continua
nunca sendo o único canal: posição, volta, item e estado são
anunciados por voz e som posicional, como no resto do jogo.

Parâmetros opcionais: `color` e `number` forçam cor e número fora da
paleta (por exemplo, um kart de cor livre no online).

## 3. Caixa de item, itens e poça de óleo

- `build_item_box(lod)`: caixa dourada de 0,85 metro com fita
  vermelha cruzada e ponto de interrogação branco em relevo nas
  quatro faces laterais, então lê de qualquer ângulo. Peças: `box`,
  com origem no centro do cubo e pivô a 0,85 metro do chão, e
  `shadow`, o disco de sombra no chão. O renderizador gira a peça
  `box` em Y e oscila o pivô para o efeito de flutuação; a sombra
  não gira. São 1.848 triângulos no LOD 0.
- `build_item("turbo", lod)`: raio dourado extrudado com linhas de
  velocidade ciano e anel dourado em volta. 416 triângulos.
- `build_item("escudo", lod)`: escudo ciano extrudado com miolo
  claro, cruz branca e anel ciano. 432 triângulos.
- `build_item("oleo", lod)`: lata roxa com tampa, rótulo e gota de
  óleo em relevo na frente e atrás. 304 triângulos.
- `build_oil_puddle(lod, seed, radius)`: a poça que fica na pista,
  disco irregular escuro com brilho roxo e respingos, contorno variado
  pela `seed`. Com o raio padrão ela mede cerca de 2,7 por 2,0
  metros. 128 triângulos.

Os três itens flutuam como a caixa: peça `item` com pivô a 0,70 metro
e peça `shadow` no chão. Cada item tem forma própria, não só cor,
igual aos ícones do `art.py`. Os apelidos `boost`, `shield` e `oil`
também funcionam; nome desconhecido levanta `ValueError`.

## 4. Cenário das três pistas

Todos devolvem `Model` de uma peça só, chamada `body`, com origem no
chão. Os que têm `seed` variam de forma determinística: a mesma seed
dá sempre o mesmo modelo, então a pista não muda entre aberturas.

- `build_tree(lod, seed, height)`: árvore redonda do Vale do Eco,
  tronco com galhos e copa em bolas verdes. Altura padrão 4,6 metros,
  1.680 triângulos.
- `build_pine(lod, seed, height)`: pinheiro da Serra da Neblina,
  cones verdes empilhados. Altura padrão 6,2 metros, 326 triângulos.
- `build_palm(lod, seed, height, lean)`: palmeira do Circuito do
  Farol, tronco curvo em segmentos, folhas em arco com seção em V e
  cocos. Altura padrão 5,4 metros, 648 triângulos.
- `build_bush(lod, seed, radius)`: arbusto baixo de beira de pista,
  770 triângulos. `build_rock(lod, seed, radius)`: pedra facetada
  apoiada no chão, 120 triângulos.
- `build_sign(lod, kind)`: placa de sinalização azul com postes,
  2,3 metros de largura e 2,43 de altura. `kind` é `curve_right`,
  `curve_left` (três chevrons dourados apontando para o lado da
  curva) ou `straight` (seta branca para cima). Encara mais Z.
  Direção de curva continua anunciada por voz e bip; a placa é a
  versão visual da mesma informação.
- `build_lighthouse(lod, height)`: o farol do Circuito do Farol,
  torre listrada vermelha e branca com porta, janelas, galeria com
  grade, lanterna acesa e telhado. Altura padrão 13 metros,
  1.492 triângulos.
- `build_mountain(lod, seed, height, radius, snow)`: montanha
  facetada de fundo, verde embaixo, rocha no meio e neve no topo.
  Padrão de 26 metros de altura e 30 de raio, 198 triângulos.
  Juntar várias em arco, com seeds e alturas diferentes, fecha o
  horizonte das pistas.
- `build_grandstand(lod, width, rows, seed)`: arquibancada de 26
  metros de largura com degraus, assentos ciano e dourados, torcida
  colorida, parede de fundo, cobertura inclinada e faixa ciano e
  dourada na frente. Encara mais Z. São 3.480 triângulos no LOD 0;
  no LOD 2 a torcida some e restam 432.
- `build_cone(lod)`: cone de trânsito laranja com faixa branca,
  0,77 metro, 188 triângulos.
- `build_tire_stack(lod, count, color)`: pilha de pneus de proteção
  alternando cor e preto, 1.200 triângulos com três pneus.
- `build_barrier(lod, length)`: barreira de blocos alternados
  vermelho e branco, 3 metros por padrão, 160 triângulos.
- `build_start_gantry(lod, width, height)`: pórtico de largada em
  treliça atravessando a pista no eixo X, faixa quadriculada e
  semáforo com as três luzes, encarando mais Z. Padrão de 13 metros
  de largura e 6,2 de altura da viga, 2.696 triângulos.
- `build_lamp_post(lod, height)`: poste de iluminação com braço para
  mais X e luminária acesa, 284 triângulos.
- `build_flag_pole(lod, height, color)`: mastro com bandeira
  quadriculada ondulando em geometria, para mais X, 472 triângulos.

## 5. API para o desenvolvedor gráfico

Importe uma vez:

    from kart_acessivel import models3d

Construir modelo é trabalho de abertura, não de quadro: um kart em
LOD 0 leva cerca de um décimo de segundo para construir. Construa os
dez pilotos e o cenário uma vez, guarde em cache e desenhe as malhas
guardadas a cada quadro.

### Mesh e Model

- `Mesh` é uma malha: `vertices` (tupla de pontos x, y, z em
  metros), `faces` (tupla de trios de índices), `colors` (RGBA por
  face), `normals` (normal unitária de cada face, para sombreamento
  flat), `vertex_normals` (média por vértice, para sombreamento
  suave), `triangle_count`, `bounding_box()` e `dimensions()`.
- `Mesh.transformed(matriz)` e `Mesh.translated(x, y, z)` devolvem
  malha nova transformada, sem mexer na original.
- `Mesh.to_arrays()` devolve listas planas prontas para OpenGL:
  `positions`, `normals` e `colors` já expandidos por face (cor e
  normal flat funcionam sem atributo por face) e `indices`. Com
  `smooth=True`, as normais são as médias por vértice.
- `Model` é o modelo completo: `parts` (nome para `Mesh` em
  coordenadas locais da peça), `pivots` (nome para posição do pivô),
  `triangle_count`, `part_world(nome)` (peça já no lugar),
  `merged()` (tudo numa malha só, para render estático e exportação),
  `bounding_box()` e `dimensions()`.
- `Mesh.to_obj()` e `Model.to_obj()` exportam Wavefront OBJ com
  materiais MTL por cor e vértices soldados. É o que o
  `tools/generate_models.py` grava em `assets/models/detalhado/`.

### Matrizes

Matrizes 4 por 4 são tuplas de 16 floats em ordem de coluna
(column-major), como o OpenGL espera: `mat_identity`,
`mat_translation`, `mat_rotation_x`, `mat_rotation_y`,
`mat_rotation_z`, `mat_scale`, `mat_mul` (aplica o segundo argumento
primeiro) e `mat_apply`. Ângulos em radianos.

Animar o kart é compor matrizes por peça:

    kart = models3d.build_kart(pilot_index, lod=lod)
    base = models3d.mat_mul(
        models3d.mat_translation(x, y, z),
        models3d.mat_rotation_y(rumo))
    desenhar(kart.parts["body"], base)
    for nome in ("wheel_fl", "wheel_fr", "wheel_rl", "wheel_rr"):
        esterco = angulo_volante if nome.startswith("wheel_f") else 0.0
        matriz = models3d.mat_mul(base, models3d.mat_mul(
            models3d.mat_translation(*kart.pivots[nome]),
            models3d.mat_mul(models3d.mat_rotation_y(esterco),
                             models3d.mat_rotation_x(giro_da_roda))))
        desenhar(kart.parts[nome], matriz)

O giro da roda é a distância percorrida dividida pelo raio dela
(0,165 na frente, 0,205 atrás). O esterço entra por fora do giro:
primeiro gira a roda no eixo dela, depois esterça o conjunto.

### Catálogo

- `list_models()` lista os nomes canônicos.
- `build_model(nome, **kwargs)` constrói pelo nome, em inglês ou
  português: `build_model("kart", pilot_index=3, lod=1)`,
  `build_model("farol")`, `build_model("item", name="turbo")`,
  `build_model("placa", kind="curve_left")`.
- `catalog(lod)` devolve os metadados dos 32 modelos (os dez karts,
  caixa, três itens, poça e todo o cenário): nome, descrição, peças,
  pivôs, triângulos, dimensões e bounding box. É a fonte do
  `manifest.json`.

### LOD

`lod` é 0 (detalhe total), 1 (médio) ou 2 (leve). O que muda:
segmentos de cilindros e esferas, blocos de banda de rodagem e raios
das rodas, torcida da arquibancada, treliça do pórtico, detalhes
finos como porcas e respiros do capacete. Identidade do piloto
(padrão, capacete, número) fica em todos os LODs.

`lod_for_distance(distancia_em_metros)` recomenda: LOD 0 até 18
metros, LOD 1 até 45, LOD 2 além disso. Orçamento honesto: dez karts
em LOD 0 são cerca de 100 mil triângulos por quadro — tranquilo para
GPU, demais para rasterizador de CPU. Em software, use LOD por
distância, descarte o que está longe ou fora da câmera e reserve o
detalhe total para o kart do jogador e os vizinhos próximos.

## 6. Arquivos gerados

    python tools/generate_models.py

grava em `assets/models/` os modelos leves do `render3d.py` (OBJ e
MTL, como já era) e em `assets/models/detalhado/` os 32 modelos
deste documento (OBJ e MTL por modelo, mais o `manifest.json`).
Opções: `--lod 1` ou `--lod 2` para o detalhado mais leve,
`--source render3d` ou `--source models3d` para uma fonte só,
`--only kart-azul,farol` para regerar modelos específicos sem apagar
o resto do manifesto, e `--output PASTA` para outra pasta.

O conjunto detalhado em LOD 0 soma cerca de 118 mil triângulos e
4 megabytes de arquivos. O jogo não depende deles: a fonte oficial é
o código. Se um modelo mudar em `models3d.py`, rode o script de novo
e os arquivos acompanham.

## 7. Ponte para o render3d.py

O motor por software do jogo (`kart_acessivel/render3d.py`) usa outra
convenção: frente para mais Z, kart de cerca de 2,9 metros e malha no
formato vértices mais faces com cor e material. A ponte pronta:

- `to_render3d_mesh(modelo_ou_malha, scale=1.0, flip_z=True)`
  converte girando 180 graus em Y (sem espelhar o desenho nem
  inverter o winding) e escalando. Um `Model` entra fundido em
  posição de repouso; para peças móveis, converta peça a peça.
- `kart_for_render3d(pilot_index, lod)` devolve o kart detalhado
  pronto: `body` convertido e escalado por `RENDER3D_KART_SCALE`
  (1,4, para casar o comprimento com o kart do renderizador),
  `wheels` com a malha local de cada roda e `wheel_layout` no mesmo
  formato de `render3d.WHEEL_LAYOUT` — use esse layout, não o do
  renderizador, porque a roda detalhada é proporcionalmente menor
  (raio traseiro escalado de 0,29 metro, contra 0,42).
- Faces translúcidas viram cor opaca escura na conversão, porque o
  rasterizador por software não faz blending.

Aviso de desempenho para quem for ligar os modelos detalhados na
corrida por software: o kart detalhado em LOD 2 tem de 5.392 a 6.668
triângulos, contra cerca de 528 polígonos do kart leve do
`render3d.py`. Sem LOD por distância e descarte, o quadro não fecha
em CPU. O uso recomendado é: detalhado perto da câmera e nos menus,
leve longe — ou detalhado em tudo numa futura versão com GPU, para a
qual o `to_arrays()` já entrega os buffers prontos.

## 8. Originalidade e acessibilidade

Nome, karts, pilotos, padrões, itens, caixa, cenário e farol foram
modelados por código para este jogo. Não há personagens, símbolos ou
modelos de terceiros, e nada que remeta a franquias existentes de
corrida de kart. Qualquer pessoa pode copiar, modificar e
redistribuir estes modelos junto com o jogo, nos termos da licença do
projeto.

Regras que os modelos respeitam, iguais às do `art.py`: o gráfico
nunca é o único canal de informação; cor nunca é o único
identificador (padrão, capacete, número e forma do item carregam a
identidade); e tudo que aparece em 3D — curva, item, posição, estado
do semáforo — continua anunciado por voz ou som posicional para quem
joga sem enxergar.
