# Identidade visual do Eternal Cart

Este documento define a identidade visual do Eternal Cart (com C-A-R-T), o
jogo de corrida de kart em Python para Windows e Linux, feito para pessoas
cegas e videntes jogarem juntas. Ele também é o guia de integração para
quem desenvolve o cliente: quais funções chamar em cada tela e como não
quebrar a acessibilidade ao desenhar.

Tudo é desenhado por código, com formas do pygame, no arquivo
`kart_acessivel/art.py`. Não há nenhuma imagem de terceiros, nenhum asset
de outra empresa e nenhuma fonte baixada: a arte é original, gerada pelo
próprio projeto e pode ser redistribuída junto com o jogo. Os PNGs da
pasta `assets/` são só um subproduto dessa arte, para divulgação e ícone;
o jogo não depende deles para funcionar.

Este documento foi escrito para ser lido com leitor de tela: usa títulos e
listas em texto puro, sem tabelas nem imagens.

## 1. O conceito

- Nome: Eternal Cart. "Eternal" é a corrida que nunca acaba, a vontade de
  correr mais uma volta; "Cart" é o kart, escrito com C de propósito.
- Frase de assinatura: "Corrida acessível para todos". Ela resume o jogo:
  quem enxerga vê a corrida pseudo-3D completa e quem não enxerga dirige
  pelo som posicional e pela voz, na mesma corrida.
- Espírito visual: arcade alegre e direto. Formas grandes, cores saturadas,
  contorno escuro grosso em tudo, texto enorme. Nada de detalhe miúdo que
  só aparece de perto: se um elemento importa para a corrida, ele é grande
  e tem contraste alto.
- Regra de ouro da acessibilidade: o gráfico nunca é o único canal. Tudo
  que aparece na tela — posição, volta, velocidade, item, turbo, escudo,
  óleo, curva, chegada — também é falado pela voz, anunciado pelo leitor
  de tela ou indicado por som posicional. A arte é a versão visual da
  mesma informação, nunca uma informação exclusiva de quem enxerga.

## 2. O logo

O logo é desenhado por código pela função `draw_logo` e tem quatro partes,
de cima para baixo:

- Bandeira quadriculada preta e branca ondulando, como bandeira de chegada
  ao vento.
- O nome em letras maiúsculas bem grossas: "ETERNAL" em branco e "CART" em
  dourado, com contorno escuro e sombra, para ler de longe sobre qualquer
  fundo (céu, grama ou azul-marinho).
- Três linhas de velocidade, em ciano, dourado e vermelho, encurtando de
  cima para baixo.
- Um kart azul-ciano visto de trás, o kart do jogador, e embaixo a frase
  "CORRIDA ACESSÍVEL PARA TODOS" em letras claras com contorno.

O arquivo `assets/logo.png` é esse logo com fundo transparente, em
1200 por 520 pixels, pronto para divulgação. O arquivo `assets/icone.png`
é a versão quadrada de 512 por 512: kart do jogador com turbo sobre fundo
azul-marinho, bandeira quadriculada no topo e moldura dourada, para ícone
de atalho ou do executável.

## 3. Paleta de cores oficial

As cores oficiais ficam na constante `COLORS` de `kart_acessivel/art.py`.
Cada cor tem um papel fixo, para o jogador aprender o significado uma vez
só. Os códigos abaixo são os valores hexadecimais de cada cor.

- Azul-marinho profundo, código 0A0E24: fundo de painéis, HUD e menus.
  É o fundo sobre o qual todo texto importante é escrito.
- Azul-marinho claro, código 161E42: painel elevado, item selecionado.
- Tinta, código 080A16: contorno grosso de karts, itens, logo e texto.
- Branco, código FFFFFF: texto principal e a palavra ETERNAL do logo.
- Texto suave, código CDDAF0: texto secundário sobre o azul-marinho.
- Dourado, código FFC400: destaque máximo. A palavra CART do logo, a
  caixa de item, a borda dos painéis e o raio do turbo.
- Dourado escuro, código C48000: sombra e lado escuro das peças douradas.
- Ciano, código 00BAFF: a cor do jogador e do escudo. Quem enxerga acha o
  próprio kart pelo ciano; o escudo usa o mesmo ciano por ser proteção.
- Ciano claro, código 96E6FF: brilho do escudo e detalhes de água e óleo.
- Vermelho, código EB3737: alerta, zebra da pista e fita da caixa de item.
- Verde, código 2ECC71: confirmação e sinal de largada.
- Laranja, código FF7A1A: chama do turbo nos escapamentos.
- Roxo, código 7C5CDC: brilho e borda da poça de óleo.
- Óleo, código 1A1630: o corpo escuro da poça de óleo.
- Asfalto claro, código 3A3C46, e asfalto escuro, código 2E303A: as duas
  faixas alternadas da pista, que dão a sensação de velocidade.
- Faixa da pista, código FAE88C: a linha central tracejada, amarelo claro.

Contraste: texto branco ou dourado sobre o azul-marinho 0A0E24 tem
contraste altíssimo, acima de 12 para 1, bem além do mínimo de leitura.
Nunca escreva texto importante sobre céu, grama ou asfalto sem painel
atrás ou contorno escuro grosso; as funções de `art.py` já fazem isso.

### Cores dos karts

Cada piloto tem uma cor de carroceria, capacete e macacão. A lista oficial
é `KART_COLORS`, na mesma ordem que o cliente já usa: o índice zero é o
jogador. Os nomes em português ficam em `KART_COLOR_NAMES`, para a voz
poder anunciar a cor e para nomear os arquivos de prévia.

- Índice 0, azul-ciano, código 00AAFF: o jogador. É sempre esta cor, para
  quem enxerga se reconhecer na pista e no minimapa.
- Índice 1, vermelho, código EB3737.
- Índice 2, laranja, código FF8C00.
- Índice 3, roxo, código 9B50E6.
- Índice 4, verde, código 28C85A.
- Índice 5, rosa, código FF5AB4.
- Índice 6, amarelo, código FAD228.
- Índice 7, turquesa, código 00C8BE.
- Índice 8, branco, código F0F0F0.
- Índice 9, verde-limão, código 78C83C.

Cor nunca é o único identificador de um piloto: `draw_kart` aceita o nome
do piloto e mostra uma plaquinha legível acima do capacete, e a voz
anuncia ultrapassagens e posições pelo nome.

## 4. Tipografia

- Família: a fonte padrão do sistema, pedida ao pygame com
  `SysFont(None, tamanho, bold=True)` pela função `get_font`. Ela existe
  no Windows e no Linux sem baixar nada, o que mantém o jogo leve e
  redistribuível. Não embuta fonte de terceiros no projeto.
- Peso: negrito em títulos, HUD e menus. Texto comum também é grande;
  neste jogo, legibilidade vale mais que elegância.
- Tamanhos de referência na janela lógica de 1024 por 720: título de tela
  por volta de 84, número grande do HUD (posição e velocidade) por volta
  de 64 a 84, opção de menu por volta de 44, texto de apoio por volta de
  32 a 36 e rótulo pequeno nunca abaixo de 25.
- Caixa: títulos e rótulos em maiúsculas; frases e nomes de piloto em
  caixa normal, com acentos corretos em português.
- Todo texto sobre fundo colorido leva contorno escuro ou painel
  azul-marinho atrás. Texto branco puro sobre céu claro é proibido.

## 5. Os karts

O kart é desenhado de trás, como o jogador o vê na corrida pseudo-3D, pela
função `draw_kart`. A silhueta é propositalmente simples e reconhecível de
longe: rodas traseiras grandes, carroceria larga com faixa branca central,
para-choque com dois escapamentos, aerofólio, piloto de macacão e capacete
na cor do kart, com faixa branca e luvas brancas.

- Escala: `scale=1.0` desenha um kart de cerca de 200 por 155 pixels. O
  kart do jogador fica perto de 1.0, embaixo na tela; os oponentes
  encolhem com a distância, na mesma proporção da pista pseudo-3D.
- Posição: `x` é o centro horizontal do kart e `y` é o chão, a base das
  rodas. É o mesmo ponto que a lógica da corrida já calcula para cada
  oponente, então a integração é direta.
- Curva: o parâmetro `tilt`, em graus de menos 30 a 30, inclina o kart
  para o lado da curva. Positivo inclina para a direita.
- Turbo: `turbo=True` acende chamas laranja, douradas e brancas nos dois
  escapamentos. O mesmo turbo é anunciado por voz e pelo som de sopro.
- Escudo: `shield=True` desenha uma bolha ciano translúcida com brilho em
  volta do kart inteiro. A voz anuncia quando o escudo protege do óleo.
- Óleo: `spin=True`, ou o ângulo em graus, gira o kart como quem rodou na
  poça. A plaquinha com o nome não gira junto, para continuar legível.
- Nome: `name` mostra a plaquinha com o nome do piloto acima do capacete,
  com borda na cor do kart. Em kart muito pequeno, abaixo da escala 0.32,
  a plaquinha some sozinha para não virar borrão.

## 6. Itens e caixa de item

Os três itens têm forma e cor próprias, para serem reconhecidos pela forma
e não só pela cor. Os ícones são desenhados por `draw_item_icon` e a caixa
da pista por `draw_item_box`.

- Turbo: raio dourado com contorno escuro e linhas de velocidade ciano à
  esquerda. Borda do espaço de item em dourado.
- Escudo: escudo ciano com miolo ciano claro e cruz branca no centro, o
  sinal universal de proteção. Borda do espaço de item em ciano.
- Óleo: gota roxa caindo sobre uma poça escura com brilho roxo e bolhas
  ciano claras. Borda do espaço de item em roxo.
- Espaço vazio: painel azul-marinho com um ponto de interrogação claro.
  É o que o HUD mostra quando o jogador não guarda item nenhum; a tecla I
  fala o mesmo por voz.
- Caixa de item: cubo dourado pseudo-3D com fita vermelha e um ponto de
  interrogação branco bem grande, com brilho pulsante atrás. O parâmetro
  `pulse` anima o brilho; passe o tempo em segundos para ela respirar.
  Na corrida, a caixa também é indicada por pings posicionais, então quem
  não enxerga a encontra pelo ouvido.

Os nomes internos dos itens são os mesmos da lógica da corrida: "turbo",
"escudo" e "oleo". Os apelidos "boost", "shield" e "oil" também funcionam
em `draw_item_icon`, e qualquer outro valor cai no espaço vazio.

## 7. As três pistas e seus temas

Cada pista tem um tema visual completo na constante `TRACK_THEMES`, na
mesma ordem das pistas do jogo. Um tema traz céu em degradê, cor e altura
do sol, montanha, colina, duas faixas de grama ou areia, duas faixas de
terra, duas faixas de asfalto, as duas cores da zebra, cor de destaque,
névoa do horizonte, tipo de cenário e mar quando houver. As chaves de céu,
sol, montanha, colina, grama, terra, cenário e mar são as mesmas que o
cliente já consome; asfalto, zebra, destaque e névoa são as chaves novas
que completam o tema.

- Vale do Eco, índice 0: dia verde entre colinas. Céu azul vivo, sol alto
  amarelo claro, colinas verdes, grama verde em duas faixas, terra marrom,
  zebra vermelha e branca, árvores redondas e placas de curva. É a pista
  de aprender, e o visual é o mais claro e calmo dos três.
- Serra da Neblina, índice 1: entardecer roxo na montanha. Céu roxo
  escuro descendo para laranja, sol baixo alaranjado, montanhas roxas,
  grama verde escura, terra acinzentada, zebra vermelha e branca e
  pinheiros. O clima é técnico e fechado, como as curvas da pista.
- Circuito do Farol, índice 2: pôr do sol à beira-mar. Céu azul descendo
  para pêssego, sol baixo, mar azul encostado no horizonte à esquerda,
  areia no lugar da grama, zebra azul e branca e palmeiras. É a pista
  rápida das retas longas, e o visual é aberto e luminoso.

A função `draw_background` desenha o fundo inteiro de uma pista: degradê
do céu, sol com brilho, nuvens, mar quando houver, montanhas e colinas em
silhueta, chão em faixas alternadas e o cenário no horizonte, tudo com
paralaxe a partir do parâmetro `offset`. A estrada em si — asfalto, zebra,
faixa central, karts, caixas e poças — o cliente desenha por cima, a
partir da linha do horizonte, que por padrão fica a 37 por cento da altura
da tela. Nos menus, passe o tempo como `offset` e o fundo se move sozinho,
devagar, atrás do logo.

## 8. HUD, menus e telas

- Painel padrão: `draw_hud_panel` desenha o painel azul-marinho
  translúcido com cantos arredondados e borda dourada, com título
  opcional em maiúsculas douradas no topo. É o fundo de HUD, menus,
  lobby, pausa e resultados.
- HUD da corrida: posição grande à esquerda, volta e tempo no centro,
  velocidade grande à direita, espaço de item com `draw_item_icon` e o
  minimapa de progresso. Todo número do HUD também é falado pela tecla
  Tab, e mudança de posição, última volta e chegada são anunciadas na
  hora, por voz e som.
- Menus: fundo da pista com `draw_background`, logo com `draw_logo` no
  menu principal, opções em texto grande sobre painel, opção selecionada
  com destaque dourado e seta ou moldura bem visível. Cada opção também é
  falada ao navegar; o destaque visual nunca substitui a fala.
- Contagem regressiva e avisos: números e palavras enormes no centro da
  tela, com contorno escuro, acompanhados dos bips e da voz. Última volta
  e chegada ganham a faixa quadriculada de `draw_checkered_strip`.
- Resultados: painel com a classificação em texto grande, o kart do
  jogador em destaque com `draw_kart` e a posição final falada por voz.

## 9. Guia de integração para o desenvolvedor do cliente

Importe uma vez, no cliente:

    from kart_acessivel import art

O import é leve: `art.py` só importa o pygame dentro das funções de
desenho, então importar o módulo não abre janela nem exige pygame
instalado. As constantes `COLORS`, `KART_COLORS`, `KART_COLOR_NAMES`,
`TRACK_THEMES` e `ITEM_NAMES` podem ser lidas a qualquer momento.

Chamadas por tela, na janela lógica de 1024 por 720:

- Primeira abertura e menu principal: `art.draw_background(tela, 0,
  offset=tempo)` para o fundo vivo do Vale do Eco e
  `art.draw_logo(tela, (112, 26, 800, 330))` para o logo. Opções do menu
  sobre `art.draw_hud_panel(tela, retangulo, title="Menu")`.
- Escolha de pista: um cartão por pista com
  `art.draw_background` no tema dela em miniatura, o nome em texto grande
  e a descrição falada ao selecionar. O tema pode ser passado por índice,
  pelo nome da pista ou pelo dicionário de `TRACK_THEMES`.
- Corrida: `art.draw_background(tela, tema, offset=distancia)` a cada
  quadro, depois a estrada pseudo-3D usando `tema["asphalt"]`,
  `tema["rumble"]` e `tema["dirt"]` nas faixas, as caixas com
  `art.draw_item_box(tela, x, y, tamanho, pulse=tempo)`, os oponentes com
  `art.draw_kart(tela, x, y, escala, art.KART_COLORS[indice],
  name=nome, tilt=curva, turbo=..., shield=..., spin=...)` do mais longe
  para o mais perto, o kart do jogador por último e o HUD por cima de
  tudo, com `art.draw_hud_panel` e `art.draw_item_icon(tela, retangulo,
  item_guardado)`.
- Lobby online: painel com o código da sala em texto enorme, lista de
  jogadores com um kart pequeno de cada cor ao lado do nome e o estado
  pronto ou esperando em texto, sempre falado também.
- Pausa e resultados: painel central com `art.draw_hud_panel`, opções ou
  classificação em texto grande e, nos resultados,
  `art.draw_checkered_strip` no topo do painel.
- Fontes: use `art.get_font(tamanho)` em vez de criar fonte nova a cada
  quadro; ela já tem cache e devolve a tipografia oficial.

Cuidados para não quebrar a acessibilidade:

- Nunca mostre uma informação só no desenho. Se entrar um aviso visual
  novo, entre junto o anúncio por voz ou o som correspondente.
- Nunca dependa só da cor: item tem forma, kart tem nome, opção
  selecionada tem moldura e fala, posição é número grande e falado.
- Não reduza os tamanhos de referência da seção 4 nem troque o fundo
  azul-marinho dos painéis por fundo claro atrás de texto branco.
- Não carregue os PNGs de `assets/` dentro do jogo. A arte procedural é a
  fonte oficial; assim o jogo roda igual com ou sem a pasta de assets, e
  qualquer ajuste de cor ou forma vale para o jogo e para os PNGs ao
  mesmo tempo, bastando regerar os assets.
- Mantenha a ordem de desenho da corrida: fundo, estrada, objetos do mais
  longe para o mais perto, kart do jogador, HUD. É essa ordem que faz a
  perspectiva pseudo-3D funcionar para quem enxerga, sem mudar nada do
  que quem não enxerga ouve.

## 10. Assets gerados e como regerar

O script `tools/generate_assets.py` gera os PNGs da pasta `assets/`
usando as mesmas funções de `art.py`. Ele roda sem janela, com o SDL em
modo dummy, no Windows e no Linux:

    python tools/generate_assets.py

Arquivos gerados, todos desenhados por código e redistribuíveis:

- `logo.png`, 1200 por 520, fundo transparente: o logo oficial.
- `icone.png`, 512 por 512: ícone quadrado do jogo.
- `kart-azul.png` até `kart-verde-limao.png`, 440 por 360, fundo
  transparente: um kart de cada uma das dez cores oficiais.
- `kart-azul-turbo.png` e `kart-azul-escudo.png`: o kart do jogador com
  as chamas do turbo e com a bolha do escudo.
- `item-turbo.png`, `item-escudo.png` e `item-oleo.png`, 256 por 256:
  os ícones dos três itens, já sobre o painel do HUD.
- `caixa-de-item.png`, 256 por 256, fundo transparente: a caixa dourada.
- `fundo-menu.png`, 1024 por 720: fundo do menu principal, com logo,
  estrada e três karts.
- `fundo-vale-do-eco.png`, `fundo-serra-da-neblina.png` e
  `fundo-circuito-do-farol.png`, 1024 por 720: o fundo de cada pista.

O conjunto inteiro fica bem abaixo de 2 megabytes. Se alguma cor, forma
ou tema mudar em `art.py`, rode o script de novo e os PNGs acompanham.

## 11. Originalidade

A identidade do Eternal Cart é original deste projeto: nome, logo, paleta,
karts, itens, caixas, cenários e fundos foram criados por código para este
jogo. Não há personagens, símbolos, fontes ou imagens de terceiros, e nada
que remeta a franquias existentes de corrida de kart. Qualquer pessoa pode
copiar, modificar e redistribuir esta arte junto com o jogo, nos termos da
licença do projeto.
