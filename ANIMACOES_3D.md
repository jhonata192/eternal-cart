# Animações 3D do Eternal Cart

Animações dos carros, da pista e do céu, geradas por código a partir
dos modelos procedurais de `kart_acessivel/models3d.py` (ver
`MODELOS_3D.md`). Nenhum asset de terceiros: malhas, cores e
movimentos são do próprio projeto.

## Como gerar

Na raiz do repositório:

    python3 tools/gerar_animacoes_3d.py --saida assets/animacoes

Isso grava quatro arquivos GLB (glTF binário 2.0, cor por vértice,
sem texturas), que abrem no Blender, Godot, Unity e em
visualizadores glTF. Os GLBs não ficam versionados porque são
grandes e regeneráveis; o gerador e os testes ficam.

## O que tem em cada arquivo

### eternal-cart-carros-animacoes.glb

Três karts sobre um trecho de pista. Rodas são nós separados
(`wheel_fl`, `wheel_fr`, `wheel_rl`, `wheel_rr`) e giram no eixo;
as dianteiras também esterçam nas curvas.

- `parado_motor`: vibração leve de motor ligado.
- `acelerar`: arranca, carroceria inclina para trás, rodas giram.
- `frear`: mergulho de freada e desaceleração.
- `curva_esquerda` e `curva_direita`: esterço, rolagem da
  carroceria e deslocamento lateral.
- `drift`: traseira escorregando, contraesterço.
- `turbo`: tremida, inclinação e rodas muito rápidas.
- `colisao_giro`: impacto, salto leve e giro completo.
- `vitoria_pulo`: pulinhos de comemoração.
- `corrida_tres_karts`: os três karts disputando posição.

### eternal-cart-pista-animacoes.glb

Trecho de pista com asfalto, zebras, linha de largada, pórtico,
caixas de item, itens, bandeiras, árvores, pinheiros, palmeiras,
arquibancada, farol, montanhas, cones, pilhas de pneus, placa e
postes.

- `largada_semaforo`: luzes vermelha, amarela e verde acendendo em
  sequência no pórtico.
- `caixas_e_itens_girando`: caixas de item e itens flutuando e
  girando.
- `bandeiras_ondulando`: mastros balançando com o vento.
- `vento_nas_arvores`: árvores, pinheiros e palmeiras balançando.
- `farol_girando`: feixe do farol varrendo a pista.

### eternal-cart-ceu-animacoes.glb

Cúpula de céu em degradê sobre a pista, sol, lua, nuvens, estrelas,
arco-íris e pássaros com asas articuladas.

- `nuvens_passando`: nuvens atravessando o céu.
- `sol_nascendo`: sol subindo e estrelas sumindo.
- `por_do_sol`: sol descendo, lua e estrelas aparecendo.
- `noite_estrelas`: estrelas cintilando e lua atravessando.
- `passaros_voando`: bando voando com batida de asas.
- `arco_iris`: arco-íris surgindo sobre a pista.

### eternal-cart-cena-completa.glb

Pista, céu e três karts juntos.

- `corrida_completa`: karts correndo com caixas girando, bandeiras
  e árvores ao vento, nuvens e pássaros passando.
- `largada`: semáforo do pórtico na cena completa.

## Convenções

As mesmas de `MODELOS_3D.md`: metro, mais Y para cima, frente do
kart para menos Z, chão em Y igual a zero. Animações são canais
glTF de translação, rotação (quaternion) e escala com interpolação
linear, amostrados a 20 quadros por segundo (30 nas rodas e asas).

Acessibilidade: como no resto do jogo, o gráfico não é o único
canal. Posição, curva, item e estado continuam anunciados por voz
e som posicional; estas animações são a versão visual da mesma
informação, para quem enxerga acompanhar a corrida.
