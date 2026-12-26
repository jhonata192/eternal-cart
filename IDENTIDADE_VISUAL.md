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
- Símbolo (v12): o KART inteiro, de perfil. Capacete branco com
  faixa vermelha e viseira escura em banda curva acompanhando a
  curvatura do capacete, voltada para a frente (sem cunha
  pontuda, que lia como mordida)
  (o capacete tem cerca de um terço da altura do símbolo),
  pescoço e gola visíveis entre o capacete e o ombro, tronco
  inclinado para a frente em macacão vermelho — cor distinta do
  chassi ciano, para o piloto nunca fundir com a carroceria —,
  braço até a luva dourada no aro do volante, com coluna até o
  chassi, banco baixo atrás do tronco (só a borda traseira
  aparece), perna deitada sobre o chassi com a bota na pedaleira,
  chassi baixo de nariz curto, terminando logo à frente da roda
  dianteira, e duas rodas (traseira maior) na mesma linha de
  chão, com vão livre entre elas. Não há arco, trajetória, swoosh
  nem argolas. Até 64 pixels de largura vale um desenho
  simplificado próprio (formas maiores, sem detalhe fino), não
  uma redução do grande. Conferido em folha de tamanhos e em
  cinza: a 128/64/32 lê-se o piloto de kart de perfil; a 16
  restam as massas de cor (capacete claro, tronco vermelho, base
  ciano e duas rodas escuras), sem leitura garantida do kart
  isolado nesse tamanho.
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
- Cor nunca é o único identificador: item tem forma própria, piloto tem
  padrão de pintura, número e capacete próprios, e o jogador tem um
  marcador dourado. Daltonismo não pode apagar quem é quem.

## 2. O sistema de lockups do logo

O logo tem no máximo dois elementos: o símbolo (kart de perfil) e o
nome. Nada de bandeira, linhas de velocidade e kart disputando
espaço. O nome é "ETERNAL" em branco e "CART" em dourado, exatamente
do mesmo tamanho e da mesma fonte, retos e alinhados pela mesma
grade, com contorno suave, extrusão escura e uma régua-base dourada
contínua sob o nome inteiro, pontas alinhadas às bordas do texto —
sem sublinhados partidos bicolores.

Lockups oficiais:

- Principal: símbolo sobre o nome, slogan embaixo. Para divulgação,
  telas de abertura grandes e o fundo ilustrado do menu. Função:
  `draw_logo` em retângulos de proporção intermediária (por exemplo
  1200 por 520 ou 800 por 330). Tamanho mínimo recomendado: 360 de
  largura.
- Compacto horizontal: símbolo à esquerda, só o nome à direita, slogan
  embaixo do nome quando couber legível. É o lockup das faixas largas e
  baixas do jogo: menu principal (540 por 150) e primeira abertura
  (680 por 124, sem slogan, nome maior que a pergunta da tela) na
  janela de 1024 por 720. O símbolo tem a altura do bloco de
  texto (nome e slogan), não a altura inteira da faixa. Função:
  `draw_logo_compact`, ou
  `draw_logo`, que escolhe o compacto sozinho quando a proporção do
  retângulo é de 2,6 para 1 ou mais. Tamanho mínimo recomendado: 300
  por 84.
- Símbolo isolado: kart de perfil, proporção de cerca
  de 1,6 para 1 (altura de 62 por cento da largura). Para ícone,
  avatar, favicon e marca d'água. Função: `draw_symbol`. Até 64
  pixels de largura ela usa automaticamente o desenho simplificado
  próprio (formas maiores, sem detalhe fino).
- Quadrado: símbolo sobre o nome em duas linhas (ETERNAL sobre CART),
  para retângulos quase quadrados. `draw_logo` escolhe esse arranjo
  quando a proporção é menor que 1,25 para 1.

Variantes de cor, pelo parâmetro `variant`:

- "color" (padrão): branco, dourado e ciano sobre fundo escuro. Leva o
  painel azul-marinho embutido por padrão (ver abaixo).
- "light": para fundo claro ou céu, sem painel. ETERNAL em azul-marinho,
  CART em âmbar escuro, símbolo em ciano escuro e âmbar escuro.
- "mono": tinta única escura (monocromático), para impressão, carimbo e
  fundo claro de uma cor só.
- "reversed": tinta única branca (reverso), para fundo escuro de uma cor
  só, sem painel ou com painel.

Regras de uso, sem exceção:

- Slogan nunca abaixo de 25 pixels REAIS de caixa-alta medidos no
  desenho. A freesansbold embutida rende caixa-alta de cerca de
  metade do tamanho nominal, então o mínimo é 50 de fonte nominal
  (`LOGO_MIN_SLOGAN_SIZE`). Se o slogan "CORRIDA ACESSÍVEL PARA
  TODOS" não couber nesse tamanho dentro do retângulo, ele é omitido
  — nunca encolhido nem reduzido por escala depois de renderizado.
  Nos tamanhos reais do menu e da primeira tela ele não cabe honesto
  e some; aparece só nos lockups grandes de divulgação.
- Nunca branco sobre céu, nuvem ou sol sem painel. Branco sobre o céu
  claro do Vale do Eco tem contraste de apenas 1,4 para 1. Por isso a
  variante colorida desenha um painel azul-marinho embutido atrás do
  logo (`panel=True`, padrão): sobre o painel, o branco tem contraste
  de 19 para 1 e o dourado de 11,9 para 1. Sobre fundo já escuro pode
  passar `panel=False`. Sobre fundo claro sem painel, use
  `variant="light"`: azul-marinho sobre branco tem 19 para 1, âmbar
  escuro sobre branco tem 5 para 1 e ciano escuro sobre branco tem
  5,9 para 1.
- Respiro: deixe em volta do lockup uma margem livre de pelo menos 12
  por cento da largura do símbolo (o painel embutido já inclui esse
  respiro por dentro). Não encoste texto, borda de tela ou outro
  desenho no logo.
- Não distorça: o símbolo mantém a proporção de 1,6 para 1 e o nome não é
  esticado. Para caber num espaço diferente, mude o retângulo e deixe
  `draw_logo` escolher o lockup pela proporção.
- Não recolorir fora das variantes e não acrescentar elementos
  ao lockup (nada de arco, trajetória ou faixa sob o símbolo).

O ícone do jogo (`draw_icon`) é o símbolo ocupando 94 por cento da
largura do quadro, centrado, sobre azul-marinho de ponta a ponta,
com moldura discreta a partir de 64 pixels e nenhuma faixa na base.
Em 48, 32 e 16 pixels vale o desenho simplificado próprio. Os
arquivos `assets/icone.png` (512) e `assets/icone-256.png` até
`assets/icone-16.png` são gerados um a um nesses tamanhos.

## 3. Paleta de cores oficial

As cores oficiais ficam na constante `COLORS` de `kart_acessivel/art.py`.
Cada cor tem um papel fixo, para o jogador aprender o significado uma vez
só. Os códigos abaixo são os valores hexadecimais de cada cor.

- Azul-marinho profundo, código 0A0E24: fundo de painéis, HUD e menus.
  É o fundo sobre o qual todo texto importante é escrito.
- Azul-marinho claro, código 161E42: painel elevado, item selecionado.
- Tinta, código 080A16: contorno grosso de karts, itens, logo e texto.
- Branco, código FFFFFF: texto principal e a palavra ETERNAL do logo.
- Texto suave, código CDDAF0: texto secundário e slogan sobre o
  azul-marinho (contraste de 13,5 para 1).
- Dourado, código FFC400: destaque máximo. A palavra CART do logo, a
  régua-base sob o nome, a luva do símbolo, a caixa de item, a borda
  dos painéis e o raio do turbo.
- Dourado escuro, código C48000: sombra e lado escuro das peças douradas.
- Ciano, código 00BAFF: a cor do jogador, do escudo e do chassi do
  símbolo. Quem enxerga acha o próprio kart pelo ciano; o escudo usa
  o mesmo ciano por ser proteção.
- Ciano claro, código 96E6FF: brilho do escudo e detalhes de água e óleo.
- Ciano escuro, código 0069A8, e âmbar escuro, código A85C00: as cores
  da variante "light" do logo, para fundo claro.
- Vermelho, código EB3737: alerta, zebra da pista e fita da caixa de item.
- Verde, código 2ECC71: confirmação e sinal de largada.
- Laranja, código FF7A1A: chama do turbo nos escapamentos.
- Roxo, código 7C5CDC: brilho e borda da poça de óleo.
- Óleo, código 1A1630: o corpo escuro da poça de óleo.
- Asfalto claro, código 3A3C46, e asfalto escuro, código 2E303A: as duas
  faixas alternadas da pista, que dão a sensação de velocidade.
- Faixa da pista, código FAE88C: a linha central tracejada, amarelo claro.

Contraste: texto branco ou dourado sobre o azul-marinho 0A0E24 tem
contraste de 19 para 1 e 11,9 para 1, bem além do mínimo de leitura.
Nunca escreva texto importante sobre céu, grama ou asfalto sem painel
atrás ou contorno escuro grosso; as funções de `art.py` já fazem isso.

### Cores, padrões e números dos pilotos

Cada piloto tem cor de carroceria, capacete e macacão, e também padrão
de pintura, desenho de capacete e número traseiro próprios. A lista
oficial de cores é `KART_COLORS`, a de padrões é `KART_PATTERNS`, na
mesma ordem que o cliente já usa: o índice zero é o jogador e o número
exibido é o índice mais um.

- Índice 0, azul-ciano, código 00AAFF, número 1: o jogador. Faixa
  central branca com chevrons dourados, capacete com faixa branca e
  banda dourada, marcador dourado acima do capacete. É sempre esta cor,
  para quem enxerga se reconhecer na pista e no minimapa.
- Índice 1, vermelho, código EB3737, número 2: faixa diagonal branca.
- Índice 2, laranja, código FF8C00, número 3: banda quadriculada.
- Índice 3, roxo, código 9B50E6, número 4: bolinhas brancas.
- Índice 4, verde, código 28C85A, número 5: duas faixas verticais.
- Índice 5, rosa, código FF5AB4, número 6: ziguezague branco.
- Índice 6, amarelo, código FAD228, número 7: metade clara, metade cor.
- Índice 7, turquesa, código 00C8BE, número 8: três faixas horizontais.
  É o piloto que mais se confundia com o jogador só pela cor; o padrão,
  o capacete listrado e o número 8 separam os dois mesmo para quem não
  distingue azul de turquesa.
- Índice 8, branco, código F0F0F0, número 9: faixa escura e filete
  vermelho.
- Índice 9, verde-limão, código 78C83C, número 10: chamas brancas.

Cor nunca é o único identificador de um piloto: além do padrão e do
número, `draw_kart` aceita o nome do piloto e mostra uma plaquinha
legível ancorada 8 pixels acima do capacete, e a voz anuncia
ultrapassagens e posições pelo nome.

## 4. Tipografia

- Família (v19): Arial no Windows, Liberation Sans no Linux
  (métrica compatível com Arial), DejaVu/Noto como reserva, pela
  função `get_font` (`FONT_STACK` em art.py). É a fonte sans do
  próprio sistema: não se baixa nem se embute fonte de terceiros
  no projeto. A freesansbold embutida do pygame (até a v18) tinha
  desenho apertado, só peso bold de verdade e o "º" ilegível; os
  tamanhos nominais do código, calibrados nela, são convertidos
  por 0,68 em `get_font` para a ocupação na tela não mudar.
- Lettering do logo: sobre essa fonte, o nome ganha contorno suave em
  superamostragem, extrusão escura e a régua-base alinhada sob cada
  palavra, sem inclinação. É desenho, não outra fonte.
- Peso: negrito em títulos, HUD e menus. Texto comum também é grande;
  neste jogo, legibilidade vale mais que elegância.
- Medição honesta: a freesansbold rende caixa-alta de cerca de metade
  do tamanho nominal (fonte 50 desenha letra maiúscula de 25 pixels).
  Por isso os tamanhos desta identidade são declarados em pixels
  REAIS de caixa-alta medidos no desenho de 1024 por 720, com o
  nominal entre parênteses.   reais de caixa-alta medidos no desenho de 1024 por 720, com o
  Sistema da tela inicial (v12), medido na
  fonte renderizada (caixa-alta / altura-x): pergunta 28/21
  (58 bold), título dos cartões 32/24 (64 bold), descrição 27/20
  (54 regular), etiqueta 26/19 (52 regular), selo FOCADO 22
  (44 bold), rodapé 27/20 (54 regular), nota de estado: contexto
  19/14 (38 regular) e solução 22/17 (44 bold). Uma família só
  (Arial/Liberation), dois pesos. Contrastes WCAG medidos:
  descrição focada 11,1 para 1, descrição não focada 12,1 para
  1, etiqueta focada 8,7 para 1, etiqueta não focada 10,1 para 1,
  título focado 11,9 para 1, selo 11,9 para 1, solução da nota
  16,6 para 1. O slogan do logo abaixo de 25 reais de caixa-alta é
  omitido, nunca encolhido.
- Caixa: títulos e rótulos em maiúsculas; frases e nomes de piloto em
  caixa normal, com acentos corretos em português.
- Todo texto sobre fundo colorido leva contorno escuro ou painel
  azul-marinho atrás. Texto branco puro sobre céu claro é proibido.
- Cache de fontes: `get_font` tem cache e ele é invalidado
  automaticamente quando o pygame fecha (`pygame.register_quit`), para
  reutilizar fonte de sessão encerrada não derrubar o processo. O
  cliente não precisa limpar o cache na mão.

## 5. Os karts

O kart é desenhado de trás, como o jogador o vê na corrida pseudo-3D, pela
função `draw_kart`. Vista traseira honesta: volante e viseira ficam
à frente do piloto e não aparecem de costas. O que se vê é capacete
oval com padrão do piloto e borda inferior, pescoço e gola, costas
em macacão azul-marinho — cor distinta da carroceria em todos os
pilotos — com cinto, braços dobrados com cotovelos para fora e
luvas brancas pequenas ao lado do tronco, banco bucket com apoios
laterais, rodas traseiras grandes e expostas com banda de rodagem
e cubos, rodas dianteiras menores e mais altas para dentro,
sidepods, aerofólio com endplates e escapamento único à direita da
placa de número traseira.

- Escala: `scale=1.0` desenha um kart de 248 por 190 pixels medidos
  no retângulo envolvente (248 por 216 no jogador, com o marcador
  dourado acima do capacete). Os oponentes encolhem com a distância,
  na mesma proporção da pista pseudo-3D.
- Posição: `x` é o centro horizontal do kart e `y` é o chão, a base das
  rodas traseiras. É o mesmo ponto que a lógica da corrida já calcula
  para cada oponente, então a integração é direta.
- Identidade: se a cor for uma das oficiais, padrão, capacete e número
  entram sozinhos. Os parâmetros opcionais `pilot_index`, `number` e
  `is_player` forçam a identidade quando a cor não basta. O jogador
  ganha o marcador dourado (seta para baixo) acima da plaquinha ou do
  capacete.
- Curva: o parâmetro `tilt`, em graus de menos 30 a 30, inclina o kart
  para o lado da curva. Positivo inclina para a direita. A sombra no
  chão não gira junto.
- Turbo: `turbo=True` acende chamas longas, cerca de 2,6 vezes as
  antigas, em camadas laranja, dourada e branca, saindo dos
  escapamentos por cima do para-choque, sem nada ocluindo. Elas se
  estendem bem abaixo da linha do chão: quem desenha o kart numa
  superfície em cache precisa de margem inferior generosa (pelo menos
  150 vezes a escala abaixo do chão), senão a chama é cortada. O mesmo
  turbo é anunciado por voz e pelo som de sopro.
- Escudo: `shield=True` desenha uma bolha ciano translúcida com brilho em
  volta do kart inteiro. A voz anuncia quando o escudo protege do óleo.
- Óleo: `spin=True`, ou o ângulo em graus, gira o kart como quem rodou na
  poça. A plaquinha com o nome não gira junto, para continuar legível.
- Nome: `name` mostra a plaquinha com o nome do piloto ancorada 8 pixels
  acima do capacete, com borda na cor do kart (dourada e mais grossa
  para o jogador). Em kart muito pequeno, abaixo da escala 0.32, a
  plaquinha some sozinha para não virar borrão; padrão e número
  continuam identificando o piloto até escalas menores.

## 6. Itens, caixa de item e poça de óleo

Os três itens têm forma e cor próprias, para serem reconhecidos pela forma
e não só pela cor. Os ícones são desenhados por `draw_item_icon`, a caixa
da pista por `draw_item_box` e a poça da pista por `draw_oil_puddle`.

- Turbo: raio dourado com contorno escuro e linhas de velocidade ciano à
  esquerda. Borda do espaço de item em dourado.
- Escudo: escudo ciano com miolo ciano claro e cruz branca no centro, o
  sinal universal de proteção. Borda do espaço de item em ciano.
- Óleo: poça irregular de contorno com lobos, corpo escuro, borda roxa,
  brilho oleoso e respingos. Nada de gota em forma de pin nem elipse
  perfeita de disco voador. Borda do espaço de item em roxo. A poça na
  pista usa a mesma forma irregular, com o parâmetro `seed` variando o
  contorno entre poças.
- Espaço vazio: painel azul-marinho com um ponto de interrogação claro.
  É o que o HUD mostra quando o jogador não guarda item nenhum; a tecla I
  fala o mesmo por voz.
- Caixa de item: cubo dourado pseudo-3D grande, ocupando quase todo o
  tamanho pedido, com fita vermelha cruzada, ponto de interrogação
  branco bem grande, sombra no chão e halo suave em degradê. O parâmetro
  `pulse` anima o halo; passe o tempo em segundos para ela respirar.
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

O horizonte é baixo e dessaturado: as silhuetas de montanha e colina são
misturadas à névoa (`fog`) do tema e uma faixa de névoa cobre a linha do
horizonte, para o fundo não competir com a pista. O céu é desenhado em
degradê linha a linha, sem banding. Não há placa fixa de seta no fundo:
direção de curva é informação da corrida, anunciada por voz e som, não
enfeite permanente apontando sempre para o mesmo lado.

- Vale do Eco, índice 0: dia verde entre colinas. Céu azul vivo, sol alto
  amarelo claro, colinas verdes, grama verde em duas faixas, terra marrom,
  zebra vermelha e branca, árvores redondas com copas e tamanhos
  variados e arbustos. É a pista de aprender, e o visual é o mais claro
  e calmo dos três.
- Serra da Neblina, índice 1: entardecer roxo na montanha. Céu roxo
  escuro descendo para laranja, sol baixo alaranjado, picos triangulares
  de verdade, faixas de neblina atravessando a serra, pinheiros e
  pedras, grama verde escura, terra acinzentada, zebra vermelha e
  branca. O clima é técnico e fechado, como as curvas da pista.
- Circuito do Farol, índice 2: pôr do sol à beira-mar. Céu azul descendo
  para pêssego, sol baixo, mar azul com marolas encostado no horizonte à
  esquerda, costa de areia com espuma na beira da água, um farol de
  verdade sobre a costa (torre listrada vermelha e branca, galeria,
  lanterna acesa e feixe de luz varrendo), areia no lugar da grama,
  zebra azul e branca e palmeiras inclinadas. É a pista rápida das
  retas longas, e o visual é aberto e luminoso.

A função `draw_background` desenha o fundo inteiro de uma pista: degradê
do céu, sol com brilho, nuvens, mar e costa quando houver, silhuetas e
névoa do horizonte, chão em faixas alternadas e o cenário no horizonte,
tudo com paralaxe a partir do parâmetro `offset`. A estrada em si —
asfalto, zebra, faixa central, karts, caixas e poças — o cliente desenha
por cima, a partir da linha do horizonte, que por padrão fica a 37 por
cento da altura da tela. Nos menus, passe o tempo como `offset` e o fundo
se move sozinho, devagar, atrás do logo.

## 8. HUD, menus e telas

- Painel padrão: `draw_hud_panel` desenha o painel azul-marinho
  praticamente opaco (alfa mínimo de 242, mesmo se o cliente pedir
  menos), com cantos arredondados e borda dourada, com título opcional
  em maiúsculas douradas no topo. É o fundo de HUD, menus, lobby, pausa
  e resultados. Texto de menu nunca fica sobre céu ou grama vazando
  pelo painel.
- HUD da corrida: posição grande à esquerda, volta e tempo no centro,
  velocidade grande à direita, espaço de item com `draw_item_icon` e o
  minimapa de progresso. Todo número do HUD também é falado pela tecla
  Tab, e mudança de posição, última volta e chegada são anunciadas na
  hora, por voz e som.
- Menus: cena hero noturna com `draw_hero_scene` ao fundo, logo
  compacto sem painel no menu principal (540 por 150, direto sobre
  o céu azul-marinho da cena), opções em texto grande sobre painel
  opaco, opção selecionada com destaque dourado e seta ou moldura
  bem visível. Cada opção também é falada ao navegar; o destaque
  visual nunca substitui a fala.
- Contagem regressiva e avisos: números e palavras enormes no centro da
  tela, com contorno escuro, acompanhados dos bips e da voz. Última volta
  e chegada ganham a faixa quadriculada de `draw_checkered_strip`.
- Resultados: painel com a classificação em texto grande, o kart do
  jogador em destaque com `draw_kart` e a posição final falada por voz.
- Tela inicial (v12), descrição conferida item a item no print de
  1024 por 720 e só afirmando o que os testes medem em pixel:
  cena hero noturna em perspectiva estilizada (as bordas retas da
  pista, prolongadas, se encontram acima do horizonte; não é
  ponto de fuga único no horizonte), sem estrelas, morros,
  árvores, arquibancada, pilha de pneus nem filetes neon, e
  opaca (alfa 255 em todos os pixels). A direção da corrida é
  para longe da câmera. Grade desencontrada com a profundidade
  real: o kart 1, vermelho e pole position, está longe e
  pequeno, centro x 685, rodas em y 388, perto da linha; o
  kart 2, amarelo, está atrás dele, à esquerda, centro x 572,
  rodas em y 414; o kart 3, azul e protagonista, é o último dos
  três, grande em primeiro plano à direita, centro x 815, rodas
  em y 430. Topos dos capacetes escalonados (y 318, 304 e 278).
  Câmera 3/4 traseira leve, a mesma nos três karts: vê-se o lado
  esquerdo de cada um — uma roda dianteira com cubo metálico
  visível acima do pneu traseiro esquerdo (pixel metálico medido
  no render final dos três), o bico em cunha entre a roda e o
  banco e o arco esquerdo do volante espiando à esquerda do
  banco, com a luva esquerda sobre ele; a roda dianteira direita
  e a viseira ficam ocultas atrás do banco, do motor e do pneu
  traseiro e não são desenhadas. A bitola dianteira projetada é
  menor que a traseira, e a dianteira visível passa atrás do
  pneu traseiro esquerdo abaixo do topo dele (oclusão declarada).
  Eixo e braço de suspensão aparecem no vão entre o banco e a
  roda dianteira. Motor recolhido à direita do banco, bloco
  aletado com escapamento de boca pequena (diâmetro de 14
  unidades) acima do pneu traseiro, sem sobrepor caixa de roda
  nenhuma e com suporte curto até o motor, sem poste pela face
  do pneu. Piloto sentado: banco com encosto e abas visíveis dos
  dois lados do tronco, pescoço curto e gola entre o capacete e
  os ombros, costas em macacão de cor distinta da carroceria
  (azul-marinho nos karts 1 e 3, roxo no 2) sem faixa branca
  central, braços convergindo para a frente — esquerdo até a
  luva sobre o aro, direito com a luva parcialmente oculta atrás
  do tronco — e luvas sem anel ou círculo interno. Capacetes
  ovais de 72 por 64 em gradiente contínuo de muitos degraus
  (pelo menos 8 degraus de luminância no terço esquerdo do
  kart 3, nenhum platô maior que 4 pixels fora da faixa, medido
  em teste), escuro à esquerda e claro à direita, brilho
  mascarado dentro da elipse e borda quente à direita. Vagas
  pintadas com a borda dianteira à frente do topo das rodas
  dianteiras (140 vezes a escala à frente do chão): nos karts 1
  e 2 os segmentos dianteiros aparecem dos dois lados do banco;
  no kart 3 a borda dianteira (y 324) fica atrás do banco e o
  que se vê é laterais e traseira. A borda dianteira da vaga do
  kart 1 fica em y 339, 17 pixels abaixo da linha de chegada
  quadriculada (y 308 a 322, só dentro do asfalto), e a traseira
  da vaga do kart 3 termina em y 442, inteira acima da
  prateleira da interface (y 448). Zebra de segmentos alternados
  vermelho fosco e branco fora do asfalto e tracejado das
  faixas. Pórtico em treliça aberta sobre a linha, pés em y 324
  com bases de concreto claro inteiras além da borda externa da
  zebra dos dois lados (x 513 a 559 e 883 a 929), fração visível
  de cada base medida por render diferencial com meta de pelo
  menos 70 por cento da caixa, poste contínuo até o pé e painel
  central de luzes: três acesas (disco cheio com núcleo claro) e
  duas apagadas (anel vazado), distinguíveis sem depender só da
  cor. Cerca no horizonte à direita, do poste do pórtico até a
  borda. Uma fonte de luz só: o refletor à direita, com a base
  recuada em y 386 inteira fora da zebra, cone em gradiente
  descendo das luminárias e pousando na poça quente no asfalto
  entre os karts 2 e 3 (mediana da região visível com R menos B
  positivo e luminância bem acima do asfalto fora dela, medido
  em teste por mediana de região, nunca ponto único), borda
  quente à direita e sombra projetada para a esquerda, além do
  contato sob os pneus; o kart mais longe é o mais escuro.
  Pneus traseiros com volume: ombro afunilado, banda em
  gradiente, parede externa com um contorno só e sulcos até o
  contato (cerca de 17 por cento dos pixels do pneu do kart 3
  abaixo de luminância 25). Placa de número montada por hastes
  no para-choque. Coluna esquerda: logo, pergunta e nota
  secundária de estado sempre presente (com voz detectada,
  confirma; sem voz sintetizada, orienta para o leitor de tela —
  os dois estados conferidos em prints separados, com diferença
  medida na região da nota), painel de 432 por 108 com borda
  direita em x 468, sem invadir a pista, ícone de informação
  (não alerta), contexto menor e solução em negrito. No menu
  principal o painel de opções tem 470 de largura e termina em
  x 518: não engole mais o kart 2 nem o poste esquerdo do
  pórtico — capacete, banco e roda dianteira do kart 2 e os
  karts 1 e 3 ficam visíveis à direita do painel; só a vaga
  pintada do kart 2 e a borda esquerda da base do pórtico
  passam atrás dele. Cartões SIM/NÃO de geometria fixa (460 por
  144, x 36 e 528, y 492) nos dois estados, ícones na mesma base
  óptica; o não focado tem fundo e textos próprios mais claros,
  sem véu por cima. Foco: um anel dourado grosso único, selo
  SELECIONADO inteiro acima do cartão e do anel (selo em y 440 a
  476, anel a partir de y 482, folga de 6 pixels) e cartão
  focado mais claro com contraste alto medido (descrição focada
  11,1 para 1). Rodapé em grade uniforme: margens de 36 dos dois
  lados e vãos iguais de 94 entre os três comandos, medidos na
  geometria, setas dentro da cápsula. Prints de validação sempre
  identificados pelo estado: os dois focos em tamanho cheio, o
  estado sem voz, cinza e 50/25 por cento com o SIM focado, mais
  folha do símbolo em 320/192/128/64/32/16 e ícone em
  128/64/48/32/16.
## 9. Guia de integração para o desenvolvedor do cliente

Importe uma vez, no cliente:

    from kart_acessivel import art

O import é leve: `art.py` só importa o pygame dentro das funções de
desenho, então importar o módulo não abre janela nem exige pygame
instalado. As constantes `COLORS`, `KART_COLORS`, `KART_COLOR_NAMES`,
`KART_PATTERNS`, `TRACK_THEMES` e `ITEM_NAMES` podem ser lidas a
qualquer momento.

Chamadas por tela, na janela lógica de 1024 por 720:

- Janela: o jogo já chama `pygame.display.set_icon` na abertura,
  com superfície desenhada por `art.draw_icon` ou carregada de
  `assets/icone-64.png`, com ícone interno de reserva.
- Primeira abertura: `art.draw_hero_scene(tela)` e o lockup compacto
  sem painel e sem slogan em (36, 6, 680, 124), maior que a pergunta
  da tela; os cartões SIM/NÃO e o rodapé vivem abaixo da prateleira
  da cena (448), como descrito na seção 8.
- Menu principal: cena hero noturna com `art.draw_hero_scene` e
  lockup compacto sem painel em (30, 18, 540, 150). Opções do menu
  sobre painel opaco à esquerda. Não peça alfa baixo para o
  painel: o mínimo aplicado é 242.
- Escolha de pista: um cartão por pista com
  `art.draw_background` no tema dela em miniatura, o nome em texto grande
  e a descrição falada ao selecionar. O tema pode ser passado por índice,
  pelo nome da pista ou pelo dicionário de `TRACK_THEMES`.
- Corrida: `art.draw_background(tela, tema, offset=distancia)` a cada
  quadro, depois a estrada pseudo-3D usando `tema["asphalt"]`,
  `tema["rumble"]` e `tema["dirt"]` nas faixas, as poças de óleo com
  `art.draw_oil_puddle(tela, retangulo, seed=indice_da_poca)` (não
  desenhe elipse própria), as caixas com
  `art.draw_item_box(tela, x, y, tamanho, pulse=tempo)`, os oponentes com
  `art.draw_kart(tela, x, y, escala, art.KART_COLORS[indice],
  name=nome, tilt=curva, turbo=..., shield=..., spin=...)` do mais longe
  para o mais perto, o kart do jogador por último e o HUD por cima de
  tudo, com `art.draw_hud_panel` e `art.draw_item_icon(tela, retangulo,
  item_guardado)`. Padrão, número, capacete e marcador do jogador entram
  sozinhos a partir da cor; `pilot_index` e `is_player` existem para
  quando a cor não for uma das oficiais.
- Cache de superfícies: se o cliente desenha o kart numa superfície em
  cache, a margem abaixo do chão precisa comportar as chamas do turbo
  (pelo menos 150 vezes a escala) e a margem acima precisa comportar
  plaquinha e marcador do jogador (pelo menos 90 vezes a escala acima
  do chão, mais a altura da plaquinha). Com margem menor, chama e
  marcador são cortados na borda da superfície.
- Lobby online: painel com o código da sala em texto enorme, lista de
  jogadores com um kart pequeno de cada cor ao lado do nome e o estado
  pronto ou esperando em texto, sempre falado também.
- Pausa e resultados: painel central com `art.draw_hud_panel`, opções ou
  classificação em texto grande e, nos resultados,
  `art.draw_checkered_strip` no topo do painel.
- Fontes: use `art.get_font(tamanho)` em vez de criar fonte nova a cada
  quadro; ela já tem cache (invalidado sozinho no fechamento do pygame)
  e devolve a tipografia oficial.

Cuidados para não quebrar a acessibilidade:

- Nunca mostre uma informação só no desenho. Se entrar um aviso visual
  novo, entre junto o anúncio por voz ou o som correspondente.
- Nunca dependa só da cor: item tem forma, piloto tem padrão, número,
  capacete e nome, opção selecionada tem moldura e fala, posição é
  número grande e falado.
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

- `logo.png`, 1200 por 520, fundo transparente: lockup principal com
  painel embutido, pronto para divulgação sobre qualquer fundo.
- `logo-compacto.png`, 1160 por 316: lockup compacto horizontal.
- `logo-simbolo.png`, 800 por 464, fundo transparente: só o kart
  de perfil.
- `logo-claro.png`, 1160 por 316, fundo transparente: variante para
  fundo claro, sem painel.
- `logo-mono.png`, 1160 por 316, fundo transparente: variante
  monocromática escura.
- `logo-reverso.png`, 1160 por 316: variante reversa branca sobre
  azul-marinho.
- `icone.png`, 512 por 512, e `icone-256.png`, `icone-128.png`,
  `icone-64.png`, `icone-48.png`, `icone-32.png` e `icone-16.png`:
  ícone do jogo em cada escala, com desenho simplificado próprio
  em 48, 32 e 16.
- `kart-azul.png` até `kart-verde-limao.png`, 440 por 360, fundo
  transparente: um kart de cada piloto, com padrão, capacete e número.
- `kart-azul-turbo.png`, 440 por 580 (canvas alto para as chamas), e
  `kart-azul-escudo.png`, 480 por 400: o kart do jogador com as chamas
  do turbo e com a bolha do escudo.
- `item-turbo.png`, `item-escudo.png` e `item-oleo.png`, 256 por 256:
  os ícones dos três itens, já sobre o painel do HUD.
- `caixa-de-item.png`, 256 por 256, fundo transparente: a caixa dourada.
- `fundo-menu.png`, 1024 por 720: cena hero noturna com o logo
  compacto sobre o céu, como no menu principal.
- `fundo-vale-do-eco.png`, `fundo-serra-da-neblina.png` e
  `fundo-circuito-do-farol.png`, 1024 por 720: o fundo de cada pista.

O conjunto inteiro fica bem abaixo de 2 megabytes. Se alguma cor, forma
ou tema mudar em `art.py`, rode o script de novo e os PNGs acompanham.

## 11. Kart 3D e HUD da corrida (v13)

A identidade do kart na corrida 3D segue a mesma regra da cena
hero e do logo: três massas separadas por luminância, nunca um
bloco da cor do piloto. Capacete claro com banda e faixa na cor
do piloto escurecida (no kart de carroceria quase branca,
capacete azul-marinho com banda branca), macacão na cor do
piloto levada ao azul-marinho com faixa do acento nas costas,
carroceria na cor do piloto com número e padrão próprios.
Aerofólio carbono com pontas e filete no acento (dourado no
jogador, branco nos oponentes), faixa colorida no centro da
banda do pneu e sombra de contato escura em duas elipses
aninhadas, para o kart pousar na pista em vez de flutuar.

No HUD, posição e velocidade nunca cortam o topo do glifo, os
marcadores da barra de progresso ficam dentro da barra, a linha
do jogador na classificação tem fundo próprio com barra dourada
e o painel de item sempre mostra uma linha de status (escudo,
turbo, tecla de uso ou onde pegar item). Prints de avaliação em
`prints-v13/` (primeira tela, menu e corrida com HUD).

## 11b. Design v14 (correção da reprovação 5,2/10)

- Primeira tela: cartões SIM/NÃO sempre desenhados (mesmo sem
  menu montado — o print v13 sem cartões foi erro de captura e
  a tela não pode sair 40% vazia), nota com fonte que cabe no
  painel e hero próprio (amanhecer, luzes verdes, outra ordem
  de cores), diferente do hero noturno do menu.
- Teclas consistentes em todas as telas: "Setas" (não setas
  desenhadas numa tela e texto noutra) e keycaps ciano em tudo,
  sem mistura dourado/ciano nos F2/F3/F4.
- HUD com hierarquia: posição e velocidade primárias; volta e
  tempo secundários sem rótulos redundantes; progresso colado
  na faixa superior; "POSIÇÕES" só com a janela em volta do
  jogador (4 linhas); item compacto com status.
- Kart do jogador com anatomia de trás: ombros acima do banco
  menor, braços grossos, apoio de cabeça, grade do motor,
  lanterna, difusor, eixo e escapamentos; asa carbono estreita
  sem moldura dourada; placa de número discreta (0,32x0,26),
  sem competir com a posição do HUD; câmera 3/4 traseira,
  mais alta e recuada, como no hero.
- Oponentes legíveis à distância: plaquinha maior com posição
  e nome, borda na cor do piloto; capacete, lanterna e faixa
  do pneu emissivos (identidade não vira cinza de sombra).
- Cena 3D conectada à identidade: Vale do Eco em marinho,
  ciano e verde profundo (paleta do hero), não azul/verde
  saturados de outro jogo.
- Prints em `prints-v14/` (15 arquivos: primeira tela SIM/NÃO,
  com/sem voz, cinza, 50%, 800x600, 1280x900; menu; contagem;
  HUD; item; Serra; Farol), gerados do jogo real por
  `tools/gerar_prints_v14.py`.

## 11c. Design v15 (correção da reprovação 6,1/10)

- Noite de corrida unificada: menu, hero e as três pistas são
  marinho/ciano/dourado sob refletor e lua. Vale do Eco ciano,
  Serra da Neblina roxa com neve e neblina, Circuito do Farol
  costeiro com mar escuro, reflexo da lua e feixe do farol.
  Luzes de borda neon na pista, refletores, banners e
  arquibancada com público são a arte de cenário de cada pista.
- Antialiasing SSAA na cena 3D: medium ~1,0x efetivo, high
  1,6x com smoothscale (teto de buffer de 2048 px); o auto
  preserva a resolução efetiva ao trocar de degrau.
- Identidade fixa por piloto (`art.PILOT_IDENTITIES`): Luna
  vermelha placa 2, Theo laranja placa 3, Mia roxa 4, Rafa
  verde 5, Ivy rosa 6, Nico amarelo 7, Bia turquesa 8, Otto
  branco 9 — mesma cor no menu, hero, corrida, lobby e
  classificação, online inclusive (cor por id, nunca pela
  ordem do snapshot ou pela posição). O jogador não tem
  número: placa marinho com estrela dourada, para o "1" não
  ser lido como posição. Oponentes têm macacão, banda do
  capacete, faixa da asa, lanterna e faixa do pneu saturados
  na cor do piloto em todos os LODs.
- HUD com semântica: barra "VELOCIDADE" com marcas 0/turbo e
  zona de turbo dourada; "PROGRESSO DA CORRIDA" com percentual
  e marcas de volta. Contagem é semáforo + número sobre véu
  translúcido (grade e pista visíveis). Item vazio é chip
  compacto que não tapa oponentes; com item, painel completo.
- Menu cheio: ícones por item e cartões das três pistas com
  céu noturno e selo da pista salva. Primeira tela explica sem
  contradição quem lê a tela (leitor do jogador ou voz do
  jogo) e quando a voz entra.
- Caixas de item legíveis: cubo marinho com moldura dourada,
  núcleo ciano, "?" branca nas faces, brilho no chão e
  overlay com disco escuro, anel dourado e halo.
- Prints em `prints-v15/` (15 arquivos, qualidade high/SSAA,
  semente fixa), gerados do jogo real por
  `tools/gerar_prints_v15.py`. Testes em
  `tests/test_design_v15.py`.


## 11d. Design v16 (correção da reprovação 6,3/10)

- Velocímetro sem colisão: rótulo VELOCIDADE e legenda
  "zona turbo" (com amostra dourada) na coluna esquerda,
  número + km/h na direita, barra na base — retângulos
  disjuntos por construção (`_speed_cluster_layout`, testado
  até com 4 dígitos). Na v15 o número cobria o rótulo.
- HUD enxuto, sem redundância: progresso virou faixa fina de
  marcadores (sem rótulo nem percentual), classificação sem
  título e item vazio sem painel (o painel só aparece com
  item/escudo/turbo). Plaquinha do oponente só com o nome:
  ordinal só na classificação, número do kart só na placa
  traseira (único por piloto, segmentos finos com respiro
  para 5/6 não lerem 8).
- Capacete da corrida igual ao do menu: claro com faixa
  central larga na cor do piloto descendo as costas e pelo
  topo, em todos os LODs.
- Identidade de pista presente na corrida: farol listrado
  com feixe no horizonte do Circuito do Farol (além do farol
  3D a cada ~360 m), bancos de neblina e lua maior na Serra
  da Neblina (névoa começa mais perto, teto de visibilidade
  preservado). Cartões do menu com mini-cena de cada pista
  (refletores/árvores, lua/neblina/pinheiros, farol/mar),
  um foco só na tela (pista salva é selo dourado, sem borda
  de foco) e nome/selo sempre ajustados à largura do cartão.
- Contagem compacta no topo-centro (semáforo + número +
  PREPARE-SE lado a lado, 104 px), sem cobrir grade e pista;
  placa de curva fincada com poste, base e sombra no
  acostamento, fora dos painéis do HUD.
- Prints em `prints-v16/` (21 arquivos: primeira tela, menu
  e corrida em 1024x720, 800x600, 1280x900 e 50%, qualidade
  high/SSAA, semente fixa), gerados do jogo real por
  `tools/gerar_prints_v16.py`. Testes em
  `tests/test_design_v16.py`.

## 11e. Design v17 (correção das reprovações 6,8/10 e 74/100)

- Dígitos da placa em traços finos com diagonais e contadores
  abertos (a grade 3x5 cheia lia espelhada: 3 virava "E", 4
  perdia a haste, 2/5 se confundiam), placa maior e teste que
  renderiza o kart de costas e amostra os pixels projetados —
  não só a malha. Decalque desenha depois da placa no painter.
- Piloto com corpo: faixa do capacete em segmentos tangentes
  seguindo a esfera (sem placa plana nem caixa no topo),
  protetores de orelha, queixeira, viseira envolvente, ombros
  largos com ombreiras, braços para fora com cotovelo visível,
  macacão escuro distinto da carroceria e asa baixa/estreita.
- Telas de escolha com fundo próprio (a cena hero vazava entre
  os cartões) e cartão alto que ocupa a tela: cena em escala
  uniforme (sem esticar), linha de selo própria (chip "PISTA 1
  DE 3" + SALVA/ATUAL com visto, nunca sobre o desenho),
  resumo curto inteiro, barras de característica rotuladas
  (Curvas/Retas, Velocidade/Agressividade) e barra de ação.
- Plaquinha com regra única: só kart à frente entre 2,5 e
  30 m, no máximo 3 (os mais próximos); colidiu, não desenha —
  sem pilha, sem nome maior que o kart longe.
- Ícones do menu superamostrados e inequívocos (bandeira
  quadriculada, globo com duas pessoas, livro com volante,
  engrenagem de dentes retos, porta entreaberta com seta),
  sempre visíveis. Mini cartões com nome completo da pista,
  cena maior e selo SALVA com visto.
- Pistas com identidade forte: Vale com anéis do eco grandes,
  arquibancada e vaga-lumes; Serra com picos nevados, pinheiros
  largos, rocha com neve e neblina; Farol com torre listrada,
  feixe sobre o mar, boias grandes e palmeiras — no cartão, no
  horizonte e no cenário 3D (segundo objeto também do elenco).
- HUD sem resíduos: LARGADA/CHEGADA em colunas próprias,
  ranking com recorte e contagem de quem ficou fora, raio na
  legenda do turbo, item sem moldura dupla, aviso de curva em
  chip discreto (sem losango 2D duplicando a placa 3D) e um
  selo de ré só.
- Prints em `prints-v17/` (23 arquivos, incluindo escolha de
  pista/dificuldade), gerados por `tools/gerar_prints_v17.py`.
  Testes em `tests/test_design_v17.py`.

## 11f. Design v19 (correção da reprovação 86/100 da v18)

- Contagem sem colisão por construção: semáforo, número e
  "PREPARE-SE!" medidos e centrados como conjunto
  (`_countdown_parts`, testado disjunto), pílula entre os
  painéis do HUD, abaixo do progresso e acima da grade.
- Item sem truncar: painel de 264 px, nome em destaque e ação
  como tecla desenhada [Espaço] + "usar" (a v18 cortava para
  "Espaço: ...").
- Estados com um vocabulário só em todas as telas: FOCADO =
  anel branco + pílula branca com seta (onde o Enter age);
  SALVA = pílula dourada com visto (o que está gravado, pista
  e dificuldade). Sem "SELECIONADO"/"ATUAL" competindo, título
  do cartão focado não muda de cor e a barra de ação é branca.
- HUD interpretável: POSIÇÃO/VOLTA/TEMPO/VELOCIDADE rotulam
  cada número, volta é "1 de 3", progresso diz "volta 2",
  "volta 3" e "% do percurso", classificação tem título e
  recorte por extenso ("mostrando 4º a 7º de 8", "3 à frente ·
  1 atrás") e a legenda é "zona turbo: 151+".
- Kart sem cara de protótipo: sem asa de F1 (lábio baixo na
  traseira), decalque sobre o lábio (não flutuando atrás do
  capacete), mangas na cor do kart, macacão legível, ombros
  com volume, para-lamas flush com o pneu, lanterna vermelha
  de ponta a ponta e sem dentes de difusor. No hero: ombros
  redondos, braços grossos, luvas na cor do kart, faixa do
  macacão, gola larga e borda inferior do capacete.
- Mini cartões com pictograma grande por pista (anéis do eco,
  picos com lua, farol com feixe) em vez de cena recortada em
  faixa ilegível; cabeçalho "PISTA SALVA" e selo SALVA em
  pílula, borda igual nos três.
- Tipografia Arial (Windows) / Liberation Sans (Linux, métrica
  compatível), regular e bold reais, em toda a interface —
  sai a freesansbold embutida, de desenho apertado, peso único
  e "º" ilegível. Barra de comandos encolhe rótulo/vão até
  caber, nunca vaza.
- Prints em `prints-v19/`, gerados por
  `tools/gerar_prints_v19.py`. Testes em
  `tests/test_design_v19.py`.

## 11g. Design v21 (correção da reprovação 93/100 da v20)

- Piloto como no hero/menu, dentro do orçamento de faces
  (600/350/124): tronco na cor do piloto levada ao marinho,
  ombros redondos, pescoço de pele, braço superior claro
  descendo para fora, cotovelo, antebraço, luva no aro do
  volante (volante nos LODs 0 e 1), faixa das costas na cor
  do kart e para-choque metálico. Saem o macacão cinza-bloco,
  a laje de ombros e os blocos pretos sob o capacete.
- Pistas distintas: Vale teal sob refletores com portal do
  eco sobre a pista a cada ~200 m e arquibancada iluminada
  com letreiro; Serra violeta com picos nevados grandes e
  bancos de neblina fortes sobre o horizonte e a pista;
  Farol com mar dos dois lados (calçadão), farol inteiro à
  direita fora da classificação e feixe forte em gradiente.
- Caixas de item menores e apoiadas no chão (sombra + anel
  dourado), topo abaixo dos capacetes, overlay compacto.
- Etiquetas consistentes: todo oponente perto (-6 a +30 m,
  ao lado inclusive) ganha "número nome", até 4, com desvio
  de colisão e das zonas do HUD em vez de sumir.
- Progresso sem cápsula de preenchimento: trilho com sulco,
  marcadores inequívocos e percentual em tag colada no
  losango. HUD mais leve (cabeçalho, progresso, classificação
  e item compactos) sem perder informação.
- Menu: ícone escalado dentro da pílula de seleção (mastro
  não atravessa bordas), subtítulo em todos os cartões de
  pista (SALVA é selo no canto) e Vale como ondas de som/eco
  com arquibancada, não alvo abstrato.
- Cinza: velocidade com hachuras opostas na zona turbo,
  rival identificado por número/nome (chip e etiqueta), não
  só por cor. Prints em `prints-v21/` (30 arquivos, com
  cinza por pista), testes em `tests/test_design_v21.py`.


## 11h. Design v22 (correção da reprovação 94/100 da v21)

- Anatomia visível no print ampliado, não só na malha: braços
  cilíndricos sombreados em V aberto (ombro → cotovelo fora do
  para-lama com cotoveleira clara → antebraço subindo → luva
  grande com chevron no aro alto e claro do volante), tronco
  estreito e claro, pescoço de pele, sem barras de ombreira e
  sem blocos pretos sob o capacete. LOD0 e LOD1, mesmo
  orçamento de faces (600/350/124).
- Caixas de item com volume: cubo marinho sombreado, moldura
  dourada fina sombreada, filete ciano e "?" branco em traços
  nas quatro faces verticais (nunca espelhado, sem disco 2D),
  apoiadas no chão com sombra e anel dourado grandes, topo
  abaixo dos capacetes; em cinza, painel escuro/moldura
  média/"?" branco.
- Serra com neblina de verdade: terreno violeta, fog 3D mais
  perto e forte, faixa e bancos de neblina sobre picos mais
  baixos, lua menor entre os picos. Farol com feixe forte em
  camadas sobre o mar/lua e sem bloco cinza do farol 3D sob a
  classificação. Vale com arquibancada em volume (lateral,
  degraus, escadas, colunas, público com cabeça/ombros) e
  portal do eco com postes grossos, diagonais e travessa larga.
- Etiquetas: todo oponente próximo até 48 m ganha
  "número · nome", até 4, junto ao kart (lugares ordenados
  pela distância ao topo do capacete, guia curta até ele).
- Estilo aproximado do hero: pneu sulcado girando, manga/luva
  sombreadas (não emissivas), contornos e acabamento no kart.
- Ressalvas: tag de progresso curta ("3%") com o significado
  na legenda, pílula SALVA na borda do mini cartão sem cobrir
  o pictograma, classificação mais translúcida e zona turbo
  com hachura em X, distinta da diagonal da velocidade.
- Prints em `prints-v22/` (36 arquivos: os 30 estados/tamanhos/
  cinza/50% + caixas/etiquetas e ampliações de piloto, caixas,
  Mia/Ivy e etiquetas), gerados por
  `tools/gerar_prints_v22.py`. Testes em
  `tests/test_design_v22.py`.

## 11i. Design v23 (correção da reprovação 93/100 da v22)

- Anatomia com evidência na ampliação: volante grande com aro
  claro fora da silhueta do tronco/capacete, luvas saturadas
  segurando as laterais do aro com chevron branco grande,
  cotovelo esférico escuro articulado fora do para-lama,
  mangas quase brancas tingidas e tronco pastel estreito
  (Mia/Ivy idem, sem braço da cor do kart), gola fechando o
  pescoço — sem blocos escuros nem fragmentos sob o capacete.
- Caixas cúbicas convincentes: inclinadas para a câmera, com
  topo claro, lateral média e frontal escura (valores
  forçados, volume também em cinza), "?" nas faces e no topo,
  moldura fina recuada das quinas, sombra larga e anéis
  branco/dourado destacados; topo abaixo dos capacetes.
- Pistas: Serra com neblina forte velando horizonte, picos e
  lua (fog 3D desde 13 m, véu em gradiente e bancos opacos);
  Farol com feixe volumétrico de queda suave sem borda dura e
  lua fora do feixe; Vale com arquibancada escalonada (cinco
  fileiras recuando, parede lateral em escada, público com
  cabeça/ombros, cobertura com espessura e letreiro) e portal
  com diagonais grossas em X.
- Etiquetas em escala por distância (Luna/Theo distantes
  menores que Mia/Ivy), guia curta e sem invadir o capacete.
- Pneus traseiros mais largos e para fora, sulco em chevron
  claro legível na corrida; classificação translúcida de
  verdade (alpha 206, alto contraste opaco).
- Prints em `prints-v23/` (40 arquivos, com ampliações de
  piloto, caixas, Mia/Ivy, etiquetas, pneu, Serra, Farol e
  Vale), gerados por `tools/gerar_prints_v23.py`. Testes em
  `tests/test_design_v23.py`.

## 11j. Design v25 (correção da reprovação 93/100 da v24)

- Volante de verdade, baixo e à frente do tronco: aro completo
  (centro na altura do peito, topo abaixo do centro do
  capacete, arco inferior sob o tronco), raios, cubo e coluna;
  luvas escuras centradas no tubo com dedos individuais e
  chevron branco legível também em Mia/Ivy (LOD1). Sem
  triângulo marcador sobre o capacete do jogador.
- Farol sem lua no quadro; feixe longo volumétrico (sprite
  gaussiano em cache, queda suave até zero na ponta, sem borda
  dura nem corte pelo topo/HUD) em todas as resoluções e em
  cinza. Serra sem bordas duras: véu de neblina em sino,
  nuvens e picos borrados, encostas veladas sem faixas
  diagonais de fase/faceta, horizonte em gradiente.
- Mia inteira no enquadramento da Serra em todas as
  resoluções; painel de classificação com largura medida pelo
  texto ("fora da lista: …" e cabeçalho com margem dos dois
  lados).
- Ressalvas: "?" do topo da caixa mais alongado e moldura mais
  recuada/fina (sem mini-poste na quina); pneu com faixas fora
  do centro para o chevron não ler como seta.
- Prints em `prints-v25/` (49 arquivos, com ampliações de
  piloto, Mia/Ivy, caixas, etiquetas, pneu, Serra/Mia, Farol,
  Vale, hero e painel; corrida em 1280×900, 800×600, 50% e
  cinza), gerados por `tools/gerar_prints_v25.py`. Testes em
  `tests/test_design_v25.py`. Sem commit até o juiz passar de
  95/100 (acúmulo v17–v25).

## 11k. Design v26 (correção da reprovação 94/100 da v25)

- Volante/piloto refeitos na projeção da câmera da corrida:
  capacete menor e mais alto (centro 1,54, raio 0,32), tronco
  largo em macacão marinho (cor do piloto levada ao
  azul-marinho, como o hero) com ombros/pescoço/gola entre
  capacete e aro — tronco visível, capacete sem flutuar. Anel
  COMPLETO baixo à frente do tronco (centro y=0,76, raio
  externo 0,68; topo projeta abaixo da base do capacete, nunca
  atrás dele), banda clara com filete escuro, raios
  horizontal/vertical/diagonais, cubo dourado e coluna
  metálica grossa descendo até a frente do chassi. Luvas
  escuras centradas no tubo lateral (o tubo entra por cima da
  mão e sai por baixo), dedos na metade superior e chevron
  branco grande CENTRADO na luva — legível também em Mia/Ivy
  e sobre o rosa claro. Lábio traseiro e lanterna mais baixos
  para não cortarem tronco/coluna. No hero do menu, os arcos
  laterais do aro aparecem além do banco exatamente onde as
  luvas seguram; barra do "Você" com respiro dos dois lados.
- Farol: feixe gaussiano curvo de verdade — abertura crescendo
  com dist**1,45 (isofotas curvas, nenhuma borda reta; a
  descida do eixo não compensa mais a abertura no topo),
  núcleo+halo gaussianos e sprite alto para o feixe morrer
  antes da borda em todos os lados. Nuvens viram borrões
  radiais de alfa baixo sem base reta (no Farol, altas e
  fracas, longe do feixe); lua continua fora do quadro.
- Serra com véu de neblina de verdade: encostas em cor única
  emissiva (sem sombreamento por faceta nem fase — acabam as
  faixas diagonais), montanhas/pinheiros do horizonte em
  camadas borradas e quase da cor da neblina, picos
  arredondados borrados, bancos de borrões radiais (sem
  festão), gradiente céu→chão longo sem linha horizontal,
  fog mais cedo/fechado e lua SEM disco — só halo e núcleo
  gaussiano velados pelos bancos.
- Ressalvas: "?" da caixa com arco curto e ponto branco grande
  separado da haste e da moldura dourada (não lê mais "2");
  sulco do pneu em faixa diagonal única atravessando a banda,
  sem vértice no centro (não lê seta, não compete com a placa
  de CURVA).
- Prints em `prints-v26/` (49 arquivos, mesmos estados/
  resoluções/cinza/50% e ampliações da v25), gerados por
  `tools/gerar_prints_v26.py`. Testes em
  `tests/test_design_v26.py` (geometria, projeção do anel
  abaixo do capacete e pixels do feixe). Sem commit até o
  juiz passar de 95/100 (acúmulo v17–v26).

## 12. Originalidade

A identidade do Eternal Cart é original deste projeto: nome, símbolo,
logo, paleta, padrões dos pilotos, karts, itens, caixas, cenários e
fundos foram criados por código para este jogo. Não há personagens,
símbolos ou imagens de terceiros (a tipografia é a fonte
sans do próprio sistema operacional), e nada que remeta a franquias
existentes de corrida de kart. Qualquer pessoa pode copiar, modificar e
redistribuir esta arte junto com o jogo, nos termos da licença do projeto.
