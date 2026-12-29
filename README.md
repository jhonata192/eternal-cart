# Eternal Cart

Jogo de corrida de kart feito em Python, com gráficos completos para quem enxerga e acessibilidade total para pessoas cegas. Quem enxerga vê a corrida em perspectiva pseudo-3D, com a pista curvando, os karts dos adversários à frente, o seu kart embaixo na tela e um HUD em texto grande com posição, volta, velocidade e item. Quem não enxerga joga só pelo teclado, pelos sons posicionais e pela voz, com suporte a leitor de tela: NVDA e JAWS no Windows e o caminho do Orca/speech-dispatcher no Linux, com o Prism opcional como primeira tentativa quando instalado. Funciona no Windows e no Linux, em dois modos:

- Modo offline: você corre contra oponentes controlados pelo computador, escolhendo pista, veículo (carro ou moto), dificuldade e número de voltas.
- Modo online: você cria ou entra em uma sala com um código de 4 letras, espera os amigos no lobby e corre uma partida sincronizada pela rede, usando um servidor separado que qualquer pessoa pode hospedar.

Durante a corrida, itens clássicos de kart deixam a disputa mais divertida: turbo para acelerar, escudo para se proteger e óleo para atrapalhar quem vem atrás. A posição, a volta atual e os avisos importantes aparecem no HUD e também são falados por voz; os sons posicionais indicam curvas, velocidade, colisões e itens, para você dirigir sem precisar enxergar a tela.

Na primeira abertura, a primeira tela pergunta se você quer ativar as opções de acessibilidade, sim ou não, com o leitor de tela ativo nessa primeira vez para você ouvir a pergunta. A escolha fica salva e pode ser mudada depois nas configurações. A seção 9 explica essa primeira abertura, o Prism opcional, a integração com NVDA, JAWS e Orca, os fallbacks de voz e o que ainda só pode ser confirmado testando com NVDA e Orca reais instalados.

Este documento foi escrito para ser lido com leitor de tela: usa títulos, listas e comandos em texto puro, sem tabelas nem imagens.

## Sumário

1. Requisitos
2. Instalação no Windows
3. Instalação no Linux
4. Como jogar offline
5. Como jogar online
6. Controles completos
7. Sons e o que cada um significa
8. Configurações
9. Acessibilidade: primeira abertura, NVDA, Orca, voz, áudio posicional e tutorial
10. Como rodar os testes
11. Estrutura do projeto
12. Solução de problemas
13. Licença e originalidade

## 1. Requisitos

- Computador com Windows 10 ou mais novo, ou uma distribuição Linux atual.
- Python 3.10 ou mais novo. Para conferir a versão instalada, abra um terminal e rode: `python --version` no Windows, ou `python3 --version` no Linux.
- Biblioteca pygame, instalada automaticamente pelos scripts de instalação deste projeto. É ela que desenha a janela de 1024 por 720, a corrida pseudo-3D e o HUD, lê o teclado e toca os sons posicionais.
- Caixas de som ou fones de ouvido. Fones são recomendados, porque o áudio posicional indica direção pelo lado esquerdo ou direito e pela intensidade do som.
- Para a acessibilidade falada, uma destas opções, conforme o sistema:
  - No Windows, com NVDA ou JAWS: o leitor instalado e aberto, mais uma das pontes opcionais que o install.bat tenta instalar automaticamente: primeiro o Prism, pacote prismatoid, que fala pelo leitor que estiver rodando, NVDA ou JAWS, ou, sem leitor, pela voz SAPI do Windows; e também a accessible-output2, que entrega os textos do jogo para o NVDA falar. O instalador não instala o NVDA nem o JAWS.
  - No Windows, sem NVDA: a biblioteca pyttsx3, que o install.bat também tenta instalar. Ela usa as vozes SAPI já instaladas no próprio Windows, como voz de reserva.
  - No Linux, com Orca: o Orca instalado e ativado pelo sistema, mais o speech-dispatcher, que é o serviço de voz que o Orca usa. Sem o Prism, o jogo fala primeiro por esse serviço, pelo módulo speechd ou pelo comando spd-say, e a accessible-output2 só entra como reserva depois dele. Com o Prism opcional instalado, ele é tentado antes de todos e fala pelo Orca ou, sem Orca, pelo speech-dispatcher.
  - No Linux, sem Orca: o speech-dispatcher ou o programa espeak-ng instalado no sistema, como voz de reserva. Sem nenhuma voz, o jogo roda normalmente pelos sons posicionais, apenas sem fala.
- Para o modo online: conexão de rede entre os jogadores e um computador para hospedar o servidor. O servidor usa só a biblioteca padrão do Python, sem instalar nada a mais.

Sobre as dependências de acessibilidade: o arquivo requirements.txt traz o pygame como única dependência obrigatória, e o prismatoid, a accessible-output2 e o pyttsx3 comentados, como opcionais. Isso é proposital: leitor de tela e voz são recursos centrais, mas dependem do que já está instalado e aberto na máquina do jogador, como o NVDA, o Orca e o speech-dispatcher, e o jogo não deve deixar de instalar ou de abrir se uma dessas peças faltar ou falhar em algum computador. Por isso os instaladores tentam instalar os opcionais mesmo assim e, se a etapa falhar, apenas avisam e continuam, sem abortar: no Windows, o install.bat tenta o prismatoid, depois a accessible-output2 e depois o pyttsx3; no Linux, o install.sh tenta o prismatoid, depois a accessible-output2, e sugere instalar speech-dispatcher e espeak-ng pelo gerenciador de pacotes da distribuição. Essa é a decisão para o Prism: opcional e comentado no requirements.txt, mas tentado pelos instaladores como os outros opcionais; para instalar manualmente, o comando é `pip install prismatoid`, e a variável de ambiente ETERNAL_CART_DISABLE_PRISM=1 desliga o Prism mesmo com ele instalado.

## 2. Instalação no Windows

Passo a passo:

1. Instale o Python 3.10 ou mais novo a partir do site python.org. Durante a instalação, marque a opção "Add python.exe to PATH", para o Windows encontrar o Python pelo nome.
2. Baixe ou copie a pasta completa do Eternal Cart para um lugar fácil, por exemplo a sua pasta de documentos.
3. Abra a pasta do jogo e execute o arquivo install.bat, com dois cliques ou pelo terminal. Ele anuncia cada etapa em texto: procura o Python, confere a versão, cria um ambiente virtual chamado .venv dentro da pasta do jogo, tenta atualizar o pip (se essa atualização falhar, ele avisa e continua, sem abortar), instala o pygame, tenta instalar o Prism opcional, pacote prismatoid, para falar pelo NVDA ou pelo JAWS, tenta instalar a accessible-output2 para falar pelo NVDA e tenta instalar a voz de reserva pyttsx3. Se alguma dessas etapas opcionais falhar, ele avisa e continua, sem abortar a instalação. Nada fora da pasta do jogo é apagado ou alterado.
4. Se você usa o NVDA ou o JAWS, deixe o leitor aberto antes de iniciar o jogo, para o jogo conseguir falar por ele já na primeira tela. O install.bat não instala o NVDA nem o JAWS; ele só instala as pontes prismatoid e accessible-output2 dentro da pasta do jogo.
5. Quando aparecer a mensagem "Instalacao concluida com sucesso", feche a janela pressionando qualquer tecla.
6. Para jogar, execute o arquivo run.bat. Se faltar alguma dependência, ele explica o problema em português e aponta para o install.bat.

Observação: os arquivos .bat mostram as mensagens sem acentos de propósito, para o texto sair correto em qualquer configuração de idioma do Windows e ser lido sem erros pelo leitor de tela.

## 3. Instalação no Linux

Passo a passo:

1. Instale o Python 3.10 ou mais novo e o suporte a ambiente virtual. No Debian e no Ubuntu, o comando é:

   `sudo apt install python3 python3-venv`

2. Para a voz e para o caminho usado pelo Orca, instale também o speech-dispatcher e o espeak-ng:

   `sudo apt install speech-dispatcher espeak-ng`

   O Orca em si é instalado e ativado pelo sistema, nas configurações de acessibilidade da distribuição; o instalador do jogo não instala o Orca.

3. Abra um terminal na pasta do jogo e rode o instalador:

   `./install.sh`

   Ele anuncia cada etapa em texto: procura o Python, confere a versão, cria um ambiente virtual chamado .venv dentro da pasta do jogo, tenta atualizar o pip (se essa atualização falhar, ele avisa e continua, sem abortar, igual ao install.bat), instala o pygame, tenta instalar o Prism opcional, pacote prismatoid, e tenta instalar a accessible-output2 opcional. Se alguma dessas etapas opcionais falhar, ele avisa e continua, sem abortar a instalação, e no final sugere speech-dispatcher e espeak-ng. Se o .venv já existir, ele é reaproveitado, sem apagar nada.
4. Quando aparecer "Instalacao concluida com sucesso", inicie o jogo com:

   `./run.sh`

   Se faltar o pygame, o run.sh explica o problema em português e aponta para o install.sh.

Se os scripts não executarem por falta de permissão, rode uma única vez: `chmod +x install.sh run.sh run_server.sh`.

## 4. Como jogar offline

1. Inicie o jogo com run.bat no Windows ou ./run.sh no Linux. Se você usa leitor de tela, deixe o NVDA ou o Orca aberto antes de iniciar.
2. Só na primeira abertura, a primeira tela pergunta se você quer ativar as opções de acessibilidade, com as opções "Sim, ativar acessibilidade" e "Não, desativar acessibilidade". Nessa primeira vez o leitor de tela fica ativo para você ouvir a pergunta: navegue com as setas para cima e para baixo e confirme com Enter, ou aperte direto S para sim e N para não. A escolha fica salva, a pergunta não aparece nas próximas aberturas e dá para mudar depois nas configurações, como explica a seção 9.
3. No menu principal, use as setas para cima e para baixo, ou W e S, para navegar; cada opção aparece na tela em texto grande e, com a acessibilidade ativada, também é falada. Pressione Enter para confirmar e Esc para voltar.
4. Escolha o modo offline, também chamado de corrida contra o computador.
5. Escolha a pista, depois o veículo e depois a dificuldade dos oponentes, confirmando cada escolha com Enter (Esc volta uma tela). O carro, Carro Lume Kart S (marca fictícia Lume), é o padrão: mais lento de reta, estável e resistente. A moto, Moto Vento Falcão (marca fictícia Vento), é mais rápida, desvia e faz curva mais rápido e tem motor de som mais agudo, mas colisão, óleo, casco e sair da pista custam bem mais nela. A moto é o veículo de especialista: no difícil e para quem está começando, ela pune muito mais o erro que o carro. Ao focar em cada veículo você ouve primeiro o nome, depois um trecho do motor sem fala por cima e em seguida a ficha falada completa (só na primeira vez; a tecla I repete a ficha); a escolha fica salva. Parte dos oponentes do computador corre de moto. O número de voltas vem das configurações.
6. A corrida começa com uma contagem regressiva falada, com bips graves e um bip agudo final de largada. Acelere com a seta para cima ou a tecla W, freie e dê ré com a seta para baixo ou S, e vire com as setas esquerda e direita ou as teclas A e D. Quem enxerga acompanha a pista pseudo-3D, os karts à frente e o HUD com posição, volta, velocidade e item.
7. Preste atenção nos avisos de curva e no som do motor: o tom do motor indica a velocidade e o lado do motor nos fones, esquerda, centro ou direita, indica a sua posição lateral na pista. A seção 7 explica cada som.
8. Ao passar por uma caixa de item, você recebe um de seis itens, cada um com o seu som: turbo (acelera forte na reta), escudo (protege de óleo, casco, raio e colisão), óleo (fica atrás de você para quem passar por ele rodar), casco (lançado à frente em quem vai na sua frente; quem vai na frente ouve o aviso e pode desviar), recuperação (recupera o controle depois de um erro; saudável, vira mini-aderência com mini-impulso, sem bloquear a próxima caixa) e raio (só aparece para quem está atrás e deixa quem está à frente, até 260 metros, mais lento por alguns segundos). Pressione Espaço para usar; a tecla I fala qual item você está guardando. As caixas aparecem mais ou menos a cada vinte segundos de corrida. Quem lidera recebe mais itens de defesa; quem está atrás, mais ajuda para disputar.
9. Drift e vácuo: freio e drift andam juntos — freie antes da curva e segure Shift (ou C) durante ela, seguindo os bipes normalmente; dois plucks de madeira avisam o nível 1 de carga, um vidro brilhante que desce e sobe avisa o nível 2, um tique periódico acompanha a carga, um buzz duplo descendo avisa se o drift não engatar (a voz diz o motivo) e soltar na saída da curva dispara um impulso. Atrás de outro kart, alinhado com ele, um vento crescente avisa que você entrou no vácuo: o kart acelera mais e, sustentando o vácuo por cerca de dois segundos ouvindo o vento subir, ganha um impulso para ultrapassar. Item usado por oponente soa na mesma categoria, mas em tom mais grave: é de outro kart, não seu.
10. A qualquer momento, pressione Tab para ouvir o status completo: sua posição, a volta atual, a velocidade em quilômetros por hora, avisando se é de ré, o tempo de corrida, quem está logo à frente e a quantos metros, quem está logo atrás e a quantos metros, quantos metros faltam para terminar e qual item você tem, ou se está sem item. F3 repete a última fala e F4 cala a fala atual.
11. Ao cruzar a linha de chegada na última volta, o jogo anuncia sua posição final e a classificação completa, e volta ao menu de resultados, onde você pode correr de novo ou voltar ao menu principal com Esc. Na classificação, quem já tinha terminado aparece com o tempo real; o tempo de quem ainda estava na pista quando você terminou é um tempo estimado pelo ritmo daquele oponente, não um tempo medido, e serve só para listar todo mundo em ordem.

## 5. Como jogar online

O modo online tem duas partes: um servidor, que coordena a sala e sincroniza a corrida, e o jogo de cada jogador, que se conecta nesse servidor. Uma pessoa hospeda o servidor e cria a sala; as outras entram digitando só o código da sala. O endereço e a porta do servidor não são digitados na hora de entrar: eles ficam pré-configurados nas Configurações de cada jogador, então quem for entrar precisa conferir, e se for o caso ajustar, o endereço e a porta nas Configurações antes, com os dados que o hospedeiro passar. E atenção: a opção Criar sala do jogo não liga servidor nenhum; ela só cria a sala num servidor que já esteja rodando no endereço configurado.

### 5.1 Hospedar o servidor

1. No computador que vai hospedar, abra um terminal na pasta do jogo e rode:

   `python run_server.py`

   No Linux, use `python3 run_server.py`. Também existem os atalhos run_server.bat e run_server.sh na pasta do jogo.
2. O servidor começa a escutar na porta padrão 8765 e mostra mensagens de texto confirmando que está no ar. Deixe essa janela aberta durante toda a partida; para encerrar o servidor, pressione Ctrl+C nela.
3. O servidor usa só a biblioteca padrão do Python: não precisa do pygame nem de nenhuma instalação extra, então ele pode rodar até em um computador simples ou em um servidor na nuvem.

### 5.2 Descobrir o endereço do servidor

Quem for entrar na sala precisa saber o endereço IP do computador do servidor e a porta, que por padrão é 8765, para deixar esses dados configurados nas Configurações do jogo antes de entrar. Na tela de entrar em sala, o jogo só pede o código de 4 letras.

- Se todos estão na mesma rede, por exemplo no mesmo Wi-Fi de casa, use o IP local do servidor:
  - No Windows: abra o Prompt de Comando, rode `ipconfig` e procure a linha "Endereço IPv4" do adaptador em uso. É um número parecido com 192.168.0.10.
  - No Linux: rode `hostname -I` e use o primeiro endereço mostrado, parecido com 192.168.0.10.
- Se os jogadores estão em casas diferentes, pela internet, é preciso liberar a porta no roteador do hospedeiro, como explicado na próxima seção, e os amigos usam o IP público da conexão dele. O hospedeiro pode descobrir o IP público pesquisando "qual é o meu IP" em um site de busca.

### 5.3 Liberar a porta no roteador e no firewall

Este passo só é necessário para jogar pela internet, com pessoas fora da sua rede local. Na mesma rede, geralmente basta permitir o Python no firewall do computador do servidor.

1. Firewall do computador: na primeira vez que o servidor roda, o Windows pode perguntar se permite que o Python acesse a rede. Permita apenas em redes privadas, se essa opção aparecer. No Linux, se você usa um firewall como o ufw, libere a porta com: `sudo ufw allow 8765/tcp`.
2. Roteador: entre na página de configuração do roteador, procure a seção de redirecionamento de portas, também chamada de port forwarding, e crie uma regra que encaminhe a porta TCP 8765 para o IP local do computador do servidor. Os nomes dos menus variam conforme o modelo do roteador; o manual dele ou o provedor de internet podem ajudar.
3. Aviso de segurança importante: abrir uma porta no roteador expõe o servidor do jogo para a internet inteira enquanto ele estiver rodando. Abra a porta só durante a partida, feche o servidor ao terminar e, se não for jogar online com frequência, remova a regra do roteador depois. Nunca compartilhe senhas nem libere portas que você não conhece. Se preferir não mexer no roteador, joguem todos na mesma rede local ou usem uma rede virtual privada entre amigos.

### 5.4 Criar e entrar em uma sala

1. O hospedeiro inicia o servidor, como na seção 5.1, e depois abre o jogo normalmente. Sem esse servidor rodando, Criar sala não funciona: essa opção não sobe servidor nenhum, ela só conecta no endereço já configurado nas Configurações e cria a sala lá. Se ninguém ligou o servidor, a conexão falha.
2. Antes de criar ou entrar, cada jogador confere nas Configurações o endereço e a porta do servidor. O padrão é 127.0.0.1, porta 8765, que é o próprio computador: isso só serve se o servidor estiver rodando no seu próprio computador. Para jogar no servidor de outra pessoa, troque o endereço nas Configurações pelo IP que ela passar, por exemplo 192.168.0.10, mantendo a porta combinada. Essa configuração fica salva.
3. O hospedeiro, com o servidor já rodando e o endereço configurado apontando para ele, escolhe no menu principal o modo online e depois Criar sala. O jogo não pede endereço nem porta nessa hora.
4. O jogo mostra e fala um código de sala com 4 letras. Passe esse código para os amigos, junto com o endereço IP e a porta do servidor, para eles configurarem nas Configurações deles antes de entrar.
5. Cada amigo abre o jogo, confere endereço e porta nas Configurações, escolhe o modo online e a opção Entrar em sala, e digita só o código de 4 letras. Endereço e porta não são digitados nessa tela.
6. Todos caem no lobby, a sala de espera, que aceita até 8 jogadores. O jogo anuncia quem entrou; Tab fala quem já está na sala, cada convidado aperta Enter para se marcar como pronto e, quando estiver tudo certo, quem criou a sala, o anfitrião, aperta Enter para iniciar a corrida. Depois que a corrida começa, ninguém mais consegue entrar naquela sala.
6. A corrida online funciona igual à offline: mesmos controles, itens e avisos de voz, mas os oponentes são os outros jogadores, com as posições sincronizadas pelo servidor.
7. Se alguém cair da conexão no meio, o jogo avisa por voz. Para sair do lobby, pressione Esc; na corrida online, o primeiro Esc avisa e o segundo sai da corrida.

O protocolo de comunicação entre cliente e servidor está documentado no arquivo PROTOCOLO.md, para quem quiser entender ou criar clientes alternativos.

## 6. Controles completos

Na primeira abertura e nos menus:

- Seta para cima e seta para baixo, ou W e S: navegar pelas opções dos menus. Cada opção é mostrada em texto grande e, com a acessibilidade ativada, falada. Exceção: na primeira tela de acessibilidade, S não navega, ele responde sim direto; ali, navegue com as setas para cima e para baixo e confirme com Enter, ou responda S para sim e N para não.
- Enter: confirmar a opção ou o valor digitado. Na primeira tela, S responde sim e N responde não. Nas configurações, Enter também liga e desliga a acessibilidade no primeiro item.
- Seta para esquerda e seta para direita, ou A e D: ajustar o valor da opção selecionada nas configurações.
- Esc: voltar à tela anterior ou sair da sala. No menu principal, Esc fecha o jogo.
- F2: ligar e desligar a acessibilidade em qualquer tela, exceto na primeira tela de acessibilidade. É o caminho mais rápido para religar a voz se ela for desligada por engano.
- F3: repetir a última fala. F4: calar a fala atual e descartar o que estava pendente, sem apagar a última fala, que o F3 continua podendo repetir.
- F11: alternar a tela cheia.
- Digitação normal de letras e números: preencher campos como nome do jogador, endereço do servidor e código da sala. Backspace apaga o último caractere.

Durante a corrida:

- Seta para cima ou tecla W: acelerar.
- Seta para baixo ou tecla S: frear; segurando com o kart parado, engata a ré, até cerca de 29 quilômetros por hora para trás, e menos fora da pista. A ré tem timbre próprio no motor, um zumbido agudo de engrenagem de ré sobre um grave, que sobe com a velocidade de ré, para você saber que está andando para trás. Acelerar de ré primeiro freia a ré até parar. Virando de ré, o deslocamento lateral inverte, como em um carro de verdade: para a traseira ir para a esquerda, vire para a direita.
- Seta para esquerda ou tecla A: virar para a esquerda.
- Seta para direita ou tecla D: virar para a direita.
- Espaço: usar o item guardado (turbo, escudo, óleo, casco, recuperação ou raio).
- Shift ou C: segurar durante a curva para carregar o drift; soltar na saída para o impulso.
- Tab: falar o status completo da corrida: posição, volta atual, velocidade em quilômetros por hora, avisando se é de ré, tempo de corrida, o oponente logo à frente e a distância dele em metros, o oponente logo atrás e a distância dele, quantos metros faltam para terminar e o item guardado, ou que está sem item. No lobby online, Tab fala o código da sala e quem já entrou.
- Tecla I: falar qual item você está guardando, ou avisar que não há item.
- Tecla P: pausar a corrida offline e abrir o menu de pausa, onde dá para continuar, reiniciar, voltar ao menu ou sair. Corrida online não pausa.
- Tecla R: reiniciar a corrida offline do começo.
- Esc: na corrida offline, abre o menu de pausa; na corrida online, avisa na primeira vez e sai da corrida se você pressionar Esc de novo.
- Enter: confirmar mensagens e telas de resultado.

## 7. Sons e o que cada um significa

Todos os sons foram pensados para informar, não só enfeitar. Com a acessibilidade ativada, eles usam áudio posicional, também chamado de áudio 3D: cada som é posicionado em estéreo conforme o lado de onde vem, esquerda, centro ou direita, e a intensidade ajuda a perceber a distância e a força do aviso. Na prática, isso é panorâmica estéreo com volume, feita para fones de ouvido; não é um efeito binaural completo com frente e trás, então a informação confiável é o lado e a intensidade, não uma posição exata atrás de você. Com a acessibilidade desativada, os sons do jogo continuam, mas sem a voz e sem o posicionamento pensado para dirigir só pelo ouvido.

- Som do motor: contínuo durante a corrida e, com a acessibilidade ativada, posicionado nos fones conforme a sua posição lateral na pista: motor mais no ouvido esquerdo é kart do lado esquerdo da pista, no direito é kart do lado direito e bem no centro é kart no meio da pista. Para voltar ao centro, vire para o lado contrário ao do motor até ele centralizar. Quanto mais agudo e rápido, maior a sua velocidade. Se o tom cai de repente, você bateu, saiu da pista ou freou. De ré, o motor muda de timbre: um zumbido senoidal agudo de engrenagem de ré sobre um grave, que sobe de tom conforme a velocidade de ré aumenta. É um som diferente do motor para a frente, feito para você reconhecer na hora que está andando para trás, e não devagar para a frente; segure a seta para baixo só o necessário e acelere para voltar a andar para a frente.
- Aviso de curva (orientação em malha fechada): bip espaçado de um lado avisa curva chegando daquele lado — prepare-se e freie se estiver rápido; dentro da curva e na linha, um pulso grave contínuo do lado da curva marca o sentido dela o tempo todo, sem depender só da voz; bip rápido quer dizer vire para o lado do bip agora, enquanto ele bipar; se o bip rápido trocar de lado, corrija para o outro lado. Não segure a seta a curva inteira: segurar demais joga o kart para fora pelo lado de dentro. Frear ao ouvir o tom ganha tempo — entrar voando derrapa, cai para abaixo da velocidade segura e a retomada demora mais que a freada; estacionar na zebra segurando cima e lado também perde velocidade. Curvas médias (força a partir de 0,30) e fortes orientam assim, com antecedência proporcional à velocidade; só trechos quase retos ficam em silêncio. Nas curvas fortes a voz também avisa o lado, um tom de freio soa do lado da curva acima da velocidade segura dela, e no fim de toda curva média ou forte um pluck duplo brilhante no centro avisa que a curva acabou — mesmo com outra curva logo em seguida; a voz confirma a reta quando ela vem. Continue se guiando também pelo lado do motor nos fones.
- Contagem regressiva: três apitos graves e um apito agudo final, acompanhados da voz. Acelere só no apito agudo, para não largar queimado.
- Caixa de item coletada: um som brilhante de sininho, seguido da voz anunciando o item recebido.
- Turbo ativado: um sopro crescente de aceleração enquanto o impulso dura.
- Casco: whir girando grave com hiss agudo ao lançar; baque com clang ao acertar. Se um casco vier atrás de você, um alarme grave-médio tremulado repete cada vez mais perto e a voz diz para que lado fugir ("fuja para a esquerda/direita"); fugir para esse lado a tempo desvia do casco, e o som de passagem confirma o desvio do lado em que ele cruzou.
- Recuperação: jingle de retomada ao ativar.
- Raio: estalo com presença e bong harmônico; se cair em você, a voz avisa que você está mais lento por alguns segundos.
- Drift: dois plucks de madeira subindo no nível 1, vidro brilhante desce-e-sobe no nível 2; cantada de pneu soltando com baque no impulso de saída; buzz duplo descendo quando não engata.
- Vácuo: vento crescente, subindo de volume a cada repetição, ao entrar atrás de outro kart, com a voz nomeando de quem é o vácuo; vento arejado alto no impulso de ultrapassagem.
- Item usado: um som curto de ativação ao usar escudo ou óleo com o Espaço, acompanhado da voz confirmando o item. Se você passar pelo óleo de outro jogador, o kart roda e perde o controle por instantes; a voz avisa o que aconteceu, e avisa também se o seu escudo te protegeu do óleo.
- Colisão: uma batida seca ao bater em outro kart, com a voz avisando a colisão; o kart perde um pouco de velocidade e é empurrado para o lado. Não há parede para bater nem som de raspagem: sair do asfalto é o som de fora da pista, abaixo.
- Zebra (borda da pista): nos últimos metros do asfalto, ainda dentro da pista, um ronco mais agudo e baixo soa do lado da borda onde você está, repetindo enquanto você estiver nela e crescendo quanto mais perto da borda. É o aviso de que a pista está acabando daquele lado, antes de sair; o ronco grave de fora da pista, abaixo, é outro som e soa para o lado de voltar.
- Saída de pista: ao sair do asfalto para a grama ou a terra, começa um ronco grave e abafado de terra sob as rodas, contínuo, repetindo enquanto você estiver fora da pista, e a voz avisa o lado de voltar, repetindo o aviso se você continuar fora. Atenção à direção, que é o contrário do motor: esse ronco é panoramizado para o lado do asfalto, o lado para onde você deve virar, então vire para o lado do ronco, e não contra ele. Quanto mais longe do asfalto, mais lateral e mais alto o ronco. Ao voltar ao asfalto, o ronco para e a voz avisa que você está de volta à pista. Fora da pista o kart também perde velocidade, com o motor mais grave.
- Volta completada: uma fanfarra curta, com a voz anunciando a nova volta. A posição não é anunciada nesse momento; mudanças de posição são anunciadas quando acontecem e o Tab fala o status completo, posição, volta, velocidade, tempo, distâncias e item, quando você quiser.
- Última volta: a fanfarra é acompanhada de um aviso de voz especial, para você saber que é a volta decisiva.
- Chegada: fanfarra completa e anúncio da posição final.
- Ganho e perda de posição: um som curto subindo quando você ultrapassa alguém e descendo quando é ultrapassado, para acompanhar a disputa sem precisar perguntar a posição toda hora.
- Oponente por perto: o motor dele e um sopro de vento posicional soam onde ele está de verdade. Colado ao lado, o som é bem lateral, daquele lado; à frente, soa à frente, mais claro e mais alto; atrás de você, vem mais baixo e abafado. Na ultrapassagem o som varre de trás para o lado e para a frente, contando a passagem. A pista tem 14 metros de largura e o pelotão usa a largura toda: oponente deslocado longe à frente soa quase à frente, não ao lado -- lateral de verdade é quem está do seu lado.
- Caixa de item por perto: pings agudos e brilhantes posicionais repetidos enquanto você estiver sem item e a próxima caixa estiver se aproximando. O ping soa do lado onde a caixa está em relação ao seu kart, esquerda, centro ou direita, e o ritmo acelera e o volume sobe conforme você chega nela: vire para o lado do ping para pegá-la. Quando você fica alinhado com a caixa, o ping muda: fica ainda mais agudo, brilhante, centrado e mais rápido — é o sinal de seguir em frente para pegar. Se a caixa estiver bem deslocada para um lado, a voz também avisa, dizendo caixa de item à esquerda ou à direita. Ao passar pela caixa, toca o som de item coletado e a voz anuncia o item.
- Pausa: um som curto ao pausar ou retomar com a tecla P.
- Erro: um som grave e curto quando uma ação não é possível, por exemplo tentar usar um item sem ter nenhum, ou digitar um código de sala inválido.
- Sons de menu: um bip curto que sobe de tom ao navegar, dois bips ascendentes ao confirmar com Enter e dois bips descendentes ao voltar com Esc. Eles acompanham a fala da opção, nunca substituem a voz.
- Ré: o motor tem timbre próprio de ré, um zumbido agudo de engrenagem de ré sobre um grave, que sobe com a velocidade de ré e é bem diferente do motor para a frente; quem enxerga também vê a velocidade de ré no HUD, e o Tab fala a velocidade avisando que é de ré. Se ficar preso ou virado para o lado errado, segure a seta para baixo para dar ré, vire o volante lembrando que de ré o lado inverte, solte e acelere para a frente.
- Classificação final: a fanfarra de chegada acompanha o anúncio da posição final e da classificação completa. O tempo de quem já tinha terminado é o tempo real; o tempo de quem ainda estava na pista quando você terminou é estimado pelo ritmo daquele oponente, não medido.

## 8. Configurações

No menu principal, a opção de configurações permite ajustar, sempre com navegação por setas e confirmação com Enter. As configurações ficam salvas no arquivo config.json, na pasta .kart_acessivel dentro da sua pasta de usuário, e valem para as próximas aberturas:

- Acessibilidade: ativada ou desativada, no primeiro item. É a mesma escolha da primeira abertura: ligando, o jogo fala pelo leitor de tela e pela voz e usa o áudio posicional; desligando, joga-se só pelos gráficos, pelo HUD e pelos sons comuns. Pressione Enter, ou as setas para esquerda e direita, para ligar ou desligar; a mudança vale na hora e fica salva.
- Volume dos efeitos sonoros do jogo.
- Volume da voz sintetizada de reserva. Colocar no zero silencia essas vozes de reserva e o motor de fala do sistema, inclusive quando o Prism fala por ele, mas não silencia o leitor de tela: falando pelo NVDA, pelo JAWS ou pelo Orca, via Prism ou via accessible-output2, quem manda é o volume configurado no próprio leitor, como explica a seção 9.2. Para ficar sem fala de acessibilidade, desligue a acessibilidade no primeiro item, ou aperte F2.
- Velocidade da voz de reserva, para quem prefere os anúncios mais rápidos ou mais calmos. Vale para as vozes de reserva e para o motor de fala do sistema, inclusive via Prism; falando pelo leitor de tela, NVDA, JAWS ou Orca, quem manda é a velocidade do próprio leitor.
- Dificuldade padrão dos oponentes do computador no modo offline: fácil, normal ou difícil.
- Veículo: carro ou moto, o mesmo da tela de preparação offline; Enter ou as setas laterais alternam e a escolha fica salva.
- Número de voltas das corridas. A pista, o veículo e a dificuldade também podem ser escolhidos a cada corrida offline, na tela de preparação.
- Seu nome de jogador, usado no modo online.
- Endereço e porta do servidor online, usados ao criar e ao entrar em sala; o jogo não pede esses dados na hora de entrar, só o código da sala, então deixe-os configurados aqui antes de jogar online. O padrão é o próprio computador, endereço 127.0.0.1, porta 8765, que só funciona com um servidor rodando no seu próprio computador; para o servidor de outra pessoa, coloque aqui o endereço que ela passar.

Para fazer a pergunta da primeira abertura aparecer de novo, apague o arquivo de configurações citado acima, sabendo que isso também apaga as outras configurações salvas, ou edite esse arquivo e troque o valor de accessibility_enabled para null. Sem apagar nada, o caminho normal para mudar de ideia é o primeiro item das configurações.

## 9. Acessibilidade: primeira abertura, NVDA, Orca, voz, áudio posicional e tutorial

O Eternal Cart foi desenhado para ser jogado com ou sem enxergar a tela. Quem enxerga usa os gráficos pseudo-3D e o HUD; quem não enxerga usa teclado, voz ou leitor de tela e áudio posicional. As duas formas mostram a mesma corrida: posição, volta, velocidade, item, curvas, colisões e resultados existem na tela e também são falados ou sonorizados.

### 9.1 Primeira abertura: ativar a acessibilidade, sim ou não

Na primeira vez que o jogo abre, antes do menu principal, a primeira tela pergunta: "Você quer ativar as opções de acessibilidade, com leitor de tela, voz e áudio posicional?" As opções são "Sim, ativar acessibilidade" e "Não, desativar acessibilidade", navegáveis com as setas para cima e para baixo e confirmadas com Enter, ou respondidas direto com S para sim e N para não. Nessa tela o S não navega para baixo como nos outros menus: ele já responde sim.

Nessa primeira vez, a pergunta é falada mesmo que a acessibilidade ainda não tenha sido escolhida: o leitor de tela e a voz ficam ativos só para essa pergunta, para ninguém ficar preso numa tela silenciosa sem saber o que responder. Por isso, se você usa NVDA ou Orca, deixe o leitor aberto antes de abrir o jogo pela primeira vez.

A escolha fica salva nas configurações, no campo accessibility_enabled do arquivo config.json, na pasta .kart_acessivel dentro da sua pasta de usuário. Com a escolha salva, a pergunta não aparece de novo nas próximas aberturas. Para mudar de ideia, entre em Configurações no menu principal: o primeiro item é "Acessibilidade: ativada" ou "Acessibilidade: desativada", e Enter, ou as setas para esquerda e direita, liga ou desliga na hora, salvando a nova escolha. Ao desligar, o jogo ainda fala uma última confirmação e depois para a fala de acessibilidade e o áudio posicional pensado para dirigir pelo ouvido; os gráficos, o HUD e os sons comuns do jogo continuam. Ligar de novo volta a falar pelos caminhos descritos abaixo.

Se você desligar a acessibilidade por engano e ficar sem voz, o caminho mais rápido é apertar F2 em qualquer tela, exceto na primeira tela de acessibilidade: ele religa a acessibilidade e a voz volta confirmando. Sem o F2, há também um caminho contável, sem precisar enxergar a tela: feche e abra o jogo de novo, para ele voltar ao menu principal no primeiro item, e aperte a seta para baixo quatro vezes, Enter e Enter de novo. Contando: o menu principal é Jogar offline, Jogar online, Tutorial, Tutorial detalhado, Configurações e Sair, então quatro vezes para baixo chega em Configurações; o primeiro Enter abre as Configurações, cujo primeiro item é a acessibilidade; o segundo Enter religa a acessibilidade e a voz volta na hora, confirmando. Se você acabou de desligar e ainda está dentro das Configurações, basta apertar Enter de novo no mesmo item.

### 9.2 Prism opcional e NVDA/JAWS no Windows: como a integração funciona

A janela do jogo é desenhada pelo pygame como uma tela gráfica, não como botões e textos nativos do Windows. Por isso o NVDA, sozinho, não consegue navegar pelos menus nem ler o HUD com os comandos de foco e revisão dele: para o NVDA, aquilo é uma imagem. A integração viável em Python, e a que o jogo usa, é o caminho inverso: o próprio jogo entrega cada texto para o leitor falar.

A primeira tentativa, em qualquer sistema, é o Prism, pacote opcional prismatoid, que os instaladores tentam instalar sem abortar se falhar e que também pode ser instalado manualmente com `pip install prismatoid`. Se ele estiver instalado, o jogo tenta falar por ele primeiro: o Prism escolhe o melhor caminho da máquina, falando pelo leitor que estiver rodando, NVDA ou JAWS no Windows e Orca no Linux, com fala e braille quando o leitor oferece, ou, sem leitor, pelo motor de fala do sistema, SAPI no Windows e speech-dispatcher no Linux. Falando pelo leitor via Prism, o volume e a velocidade são os do próprio leitor, e os ajustes do jogo não valem; falando pelo motor do sistema via Prism, os ajustes de volume e velocidade do jogo valem. A variável de ambiente ETERNAL_CART_DISABLE_PRISM=1 desliga o Prism mesmo com ele instalado, e aí valem os caminhos abaixo. Nunca falam dois caminhos juntos pelo mesmo texto: um de cada vez, e se o Prism falhar, o próximo caminho assume.

Sem o Prism, no Windows o jogo usa a biblioteca opcional accessible-output2.

Na prática, funciona assim:

- Com o NVDA aberto, sem o Prism, e a accessible-output2 instalada, o jogo envia os textos dos menus, da primeira tela, da contagem regressiva, dos itens, das voltas, das posições e dos resultados para a saída automática da accessible-output2, que fala pelo NVDA quando ele está rodando.
- A voz, a velocidade e o volume são os que você já configurou no seu leitor, NVDA ou JAWS via Prism, ou NVDA via accessible-output2. O jogo não impõe outra voz por cima da sua; os ajustes de volume e velocidade da voz nas configurações do jogo valem para os fallbacks e para o motor de fala do sistema, inclusive via Prism, não para a fala do leitor.
- Avisos urgentes, como curva forte, colisão e mudança de posição, são enviados com interrupção, para não ficarem esperando atrás de uma fala longa. Quem manda na fila final é o NVDA, então o comportamento exato dessa interrupção só pode ser confirmado com o NVDA real aberto, como diz a seção 9.6.
- Se o NVDA estiver fechado, a mesma accessible-output2 cai para a SAPI, a voz do próprio Windows. Se a accessible-output2 não estiver instalada ou falhar, o jogo tenta o pyttsx3 e depois a SAPI via PowerShell, nessa ordem, sem travar e sem falar em dobro pelo mesmo texto: um caminho de cada vez.
- O instalador não instala o NVDA nem o JAWS. Ele só tenta instalar as pontes prismatoid e accessible-output2 dentro da pasta do jogo, sem abortar se alguma falhar. Para ouvir pelo seu leitor, ele precisa estar instalado e aberto na sua máquina.

### 9.3 Orca no Linux: speech-dispatcher, spd-say e espeak-ng

No Linux acontece algo parecido: o Orca lê aplicativos que expõem seus controles pela acessibilidade do sistema, o AT-SPI, e a tela gráfica do pygame não expõe menus e HUD dessa forma. Então o Orca, sozinho, também não lê a tela do jogo com os comandos de foco e revisão dele.

O caminho viável, e o que o jogo usa, é falar pelo speech-dispatcher, que é o serviço de voz que o Orca usa. O jogo abre a própria conexão com esse serviço, pelo módulo speechd quando ele está disponível ou pelo comando spd-say, pedindo voz em português do Brasil. O resultado prático para quem usa Orca é ouvir o jogo pelo mesmo sintetizador já configurado no sistema, com a voz e a velocidade do seu ambiente, em vez de uma voz estranha por cima. É importante ser preciso: o texto não vai "para dentro do Orca" nem aparece na revisão ou no braille do Orca; vai para o mesmo speech-dispatcher que o Orca usa, numa conexão própria do jogo.

A ordem de tentativas de voz no Linux é: primeiro o Prism, se o pacote opcional prismatoid estiver instalado ou embutido no pacote do jogo, falando pelo Orca ou, sem Orca, pelo speech-dispatcher; o fallback só assume se o Prism estiver indisponível, falhar ao falar ou o silêncio for detectado (backend mudo, leitor/motor indisponível em tempo de execução, volume zero do motor, ou motor que suporta informar se está falando e nunca entra em fala). Aí a ordem é: spd-say, que é o caminho do Orca pelo speech-dispatcher; espeak-ng ou espeak direto; pyttsx3; accessible-output2, só como reserva; e, se nada disso existir, o jogo fica sem fala, mas continua jogável pelos sons posicionais. Nunca dois caminhos falam o mesmo texto juntos.

Para esse caminho funcionar, instale speech-dispatcher e espeak-ng pelo gerenciador de pacotes, como na seção 3, e deixe o Orca ativado nas configurações de acessibilidade da sua distribuição. O instalador do jogo tenta instalar o prismatoid e a accessible-output2 opcionais, sem abortar se falharem, mas não instala o Orca nem o speech-dispatcher, que são peças do sistema.

### 9.4 Ordem completa dos fallbacks de voz

Resumindo, o jogo tenta falar nesta ordem, usando o primeiro caminho que funcionar e descartando um caminho que falhar, inclusive para o mesmo texto, sem travar a corrida:

1. Prism, se o pacote opcional prismatoid estiver instalado ou embutido no pacote do jogo, em qualquer sistema: fala pelo leitor que estiver rodando, NVDA ou JAWS no Windows e Orca no Linux, ou, sem leitor, pelo motor de fala do sistema, SAPI no Windows e speech-dispatcher no Linux. Falando pelo leitor, volume e velocidade são os do leitor; falando pelo motor do sistema, valem os ajustes do jogo. ETERNAL_CART_DISABLE_PRISM=1 desliga esse caminho mesmo com ele instalado. O fallback abaixo só assume se o Prism estiver indisponível, falhar ao falar ou o silêncio for detectado; falando pelo leitor, não há como confirmar o som sem falar por cima dele, então o sucesso reportado pelo Prism é aceito e registrado no log da voz.
2. No Linux: spd-say (speech-dispatcher, o caminho do Orca), depois espeak-ng ou espeak direto, depois pyttsx3, depois accessible-output2 como reserva.
3. No Windows: accessible-output2 (NVDA se estiver rodando, senão SAPI), depois pyttsx3, depois espeak-ng ou espeak, depois SAPI via PowerShell.
4. Silêncio: sem nenhum sintetizador, o jogo continua pelos gráficos, pelo HUD e pelos sons posicionais, e os textos de voz são mostrados no terminal quando ele existe.

Para conferir cada caminho pelo ouvido, rode `eternal-cart --diagnostico-voz` (ou `python main.py --diagnostico-voz`): teste 1 é o Prism, teste 2 o spd-say, teste 3 o espeak-ng e teste 4 o pyttsx3, cada um com uma frase numerada própria, sem abrir o jogo e sem mexer na escolha de acessibilidade salva. O resultado também fica em `~/.kart_acessivel/voz.log`.

### 9.5 Áudio posicional, o áudio 3D do jogo

Com a acessibilidade ativada, os sons importantes são posicionados conforme o lado e a distância: curva à esquerda soa à esquerda, curva à direita soa à direita, e quanto mais longe ou mais fraco o aviso, mais baixo o som. Um som atrás de você soa mais baixo que o mesmo som à frente, na mesma distância, para ajudar a distinguir frente e trás só pelo volume, já que fones estéreo comuns não posicionam frente e trás de verdade. Sons muito distantes somem aos poucos, sem corte brusco.

É um áudio 3D simplificado de audiogame, feito com panorâmica estéreo e volume, não um efeito binaural completo. Fones de ouvido são fortemente recomendados: com caixas de som distantes ou com um fone só, a informação de lado se perde. A seção 7 explica o significado de cada som, incluindo o aviso de curva, o motor, a ré e os sons de item e de posição.

### 9.6 O que já está implementado e o que só o teste com NVDA e Orca reais confirma

Já está implementado no código, e pode ser conferido sem leitor de tela: a pergunta de sim ou não da primeira abertura, com a fala forçada só para essa tela; a escolha salva em accessibility_enabled e o item de acessibilidade nas configurações; a ordem de voz descrita acima, com o Prism tentado primeiro no Windows e no Linux e o fallback (spd-say, espeak-ng, pyttsx3 no Linux) só com Prism indisponível, falha ou silêncio detectado, e importação protegida do prism, da accessible-output2, do speechd e do pyttsx3, de modo que a ausência de qualquer um deles não quebra o jogo; o diagnóstico de voz numerado por caminho; o envio de textos com interrupção para avisos urgentes; e o áudio posicional por lado, distância e frente ou trás. Os instaladores tentam instalar o prismatoid e a accessible-output2 opcionais, e o pyttsx3 no Windows, sem abortar se alguma etapa falhar, o install.sh sugere speech-dispatcher e espeak-ng, e os pacotes da release embutem o Prism no Windows e no Linux.

O que só pode ser confirmado testando com NVDA e Orca reais instalados e abertos, numa máquina de verdade, é o comportamento final na sua configuração:

- Se o Prism enxerga o NVDA ou o JAWS rodando no Windows e o Orca no Linux, e qual caminho ele escolhe com e sem leitor aberto; e se o NVDA instalado aceita a fala enviada pela accessible-output2, com a DLL, a versão e a voz configuradas nele, e se a primeira pergunta é ouvida uma única vez, sem voz dobrada com a SAPI.
- Se o speech-dispatcher está no ar com um sintetizador em português para o Orca, e se a fala do jogo sai pela voz e velocidade esperadas, sem dobrar com o espeak-ng.
- Como cada leitor trata a fila e a interrupção dos avisos urgentes durante a corrida, porque quem manda nessa fila é o leitor, não o jogo.
- Se fechar o NVDA, o JAWS ou o Orca no meio faz o jogo cair para a voz de reserva sem travar, e se reabrir o leitor volta a ser usado numa próxima abertura do jogo.
- O conforto real de jogar assim: velocidade dos anúncios, volume do motor em relação à voz e clareza do lado esquerdo e direito com os seus fones.

Se algo disso não funcionar na sua máquina, a seção 12 traz as verificações mais comuns para NVDA e Orca.

### 9.7 Tutorial e informação sob demanda

- Tutorial: no menu principal, Tutorial é o essencial antes da primeira corrida (6 páginas curtas: controles, freio+drift, itens, vácuo e acessibilidade) e Tutorial detalhado traz o completo sob demanda (13 páginas: primeira abertura, ré, todos os sons, modos e configurações), falado e mostrado em texto grande, página a página. Seta para a direita ou para baixo avança de página, seta para a esquerda ou para cima volta e Esc sai. Recomendamos o essencial na primeira vez, para reconhecer o aviso de curva e os sons dos itens sem a pressão da disputa.
- Informação sob demanda: Tab fala o status completo da corrida, posição, volta, velocidade, tempo, oponente à frente e atrás com as distâncias em metros, metros que faltam e item, e I fala o item guardado, a qualquer momento, sem pausar o jogo. F2 liga e desliga a acessibilidade, F3 repete a última fala e F4 cala a fala atual. Quem enxerga vê as mesmas informações no HUD.
- Texto puro: mensagens de instalação e de erro são texto simples em português, pensadas para leitor de tela. Este README segue o mesmo princípio, sem tabelas nem imagens.

## 10. Como rodar os testes

Os testes automatizados ficam na pasta tests e usam o unittest, que já vem com o Python, sem instalar nada a mais.

1. Abra um terminal na pasta do jogo.
2. No Windows, rode:

   `.venv\Scripts\python.exe -m unittest discover -s tests -v`

3. No Linux, rode:

   `.venv/bin/python -m unittest discover -s tests -v`

A opção -v lista cada teste pelo nome, com o resultado, em texto puro, fácil de acompanhar com leitor de tela. No final, a mensagem "OK" indica que todos passaram; se algo falhar, o nome do teste e o motivo aparecem na saída.

## 11. Estrutura do projeto

- main.py: ponto de entrada do cliente, o jogo em si. É o que run.bat e run.sh executam.
- run_server.py: ponto de entrada do servidor online, na porta padrão 8765. Usa só a biblioteca padrão do Python.
- PROTOCOLO.md: documentação da API de comunicação entre cliente e servidor.
- kart_acessivel: pacote Python com o código do jogo, menus, corrida, sons, voz e rede.
- tests: testes automatizados do projeto.
- requirements.txt: dependências do cliente, pygame obrigatório e prismatoid, accessible-output2 e pyttsx3 opcionais comentados, com a justificativa de cada um.
- install.bat e install.sh: instaladores para Windows e Linux, que criam o ambiente virtual .venv, instalam o pygame e tentam instalar os opcionais de acessibilidade, prismatoid e accessible-output2 nos dois sistemas e pyttsx3 no Windows, sem abortar se eles falharem. O install.sh também sugere speech-dispatcher e espeak-ng.
- run.bat e run.sh: atalhos para iniciar o cliente usando o ambiente virtual.
- run_server.bat e run_server.sh: atalhos para iniciar o servidor.
- README.md: este documento.
- .gitignore: lista de arquivos que o Git deve ignorar, como o ambiente virtual e caches do Python.

## 12. Solução de problemas

### O jogo abre, mas não fala nada

- Primeiro, confira se a acessibilidade está ativada: aperte F2 para ligar, ou vá ao menu principal, Configurações, primeiro item, e pressione Enter para ativar. Quem enxerga vê o estado na tela; a escolha da primeira abertura fica salva, então uma resposta "não" antiga continua valendo até ser mudada ali.
- No Windows, com NVDA ou JAWS: deixe o leitor aberto antes de iniciar o jogo e rode o install.bat de novo, observando as etapas do prismatoid e da accessible-output2. Se alguma avisar falha, instale manualmente com o comando que a própria mensagem sugere, por exemplo `pip install prismatoid`. Lembre que o leitor não lê a tela do jogo sozinho, porque ela é gráfica; é o jogo que envia os textos para o leitor pelo Prism ou pela accessible-output2, como explica a seção 9.2.
- No Windows, sem NVDA: confirme que o pyttsx3 foi instalado, na última etapa do install.bat, e que há alguma voz instalada no Windows, nas configurações de hora e idioma, seção de fala.
- No Linux, com Orca: confirme que o Orca está ativado nas configurações de acessibilidade e que o speech-dispatcher está instalado. Teste no terminal com `spd-say "ola"`: se esse comando falar pela voz do sistema, o jogo tem o caminho do Orca disponível. Lembre que o Orca não lê a tela gráfica do jogo sozinho; o jogo fala pelo speech-dispatcher, o mesmo serviço que o Orca usa, como explica a seção 9.3.
- No Linux, sem Orca: instale speech-dispatcher e espeak-ng com `sudo apt install speech-dispatcher espeak-ng` e teste com `spd-say "ola"` e com `espeak-ng "ola"`.
- Nos dois sistemas: veja nas configurações do jogo se o volume da voz de reserva não está no zero (isso não afeta o leitor de tela, cujo volume é o do próprio leitor, mas silencia o motor de fala do sistema, inclusive via Prism), e confira o volume geral do computador e a saída de áudio selecionada.

### A voz fala em dobro, ou fala com outra voz que não a do meu leitor

Isso costuma significar que o caminho do leitor de tela não foi o escolhido e o jogo caiu para uma voz de reserva, ou que o leitor foi aberto depois do jogo. Feche o jogo, deixe o NVDA, o JAWS ou o Orca aberto, confira se o prismatoid e a accessible-output2 foram instalados rodando o instalador de novo e abra o jogo outra vez. Para comparar com e sem Prism no mesmo computador, defina ETERNAL_CART_DISABLE_PRISM=1 e abra o jogo: aí ele usa os caminhos seguintes, accessible-output2 no Windows e speech-dispatcher no Linux. No Linux, confira também se o speech-dispatcher está instalado, pois sem o Prism ele vem antes da accessible-output2, para o jogo não precisar falar direto pelo espeak-ng, que ignora a voz configurada no Orca. Se mesmo assim dobrar, anote o sistema, a versão do leitor e em que tela aconteceu: esse é um dos comportamentos que só o teste com o leitor real confirma, como diz a seção 9.6.

### Quero responder de novo à pergunta da primeira abertura

Entre em Configurações e mude o primeiro item, acessibilidade ativada ou desativada, com Enter. Só apague o arquivo de configurações se quiser mesmo recomeçar do zero, porque isso apaga também volumes, voltas, dificuldade, nome e servidor salvos.

### O jogo não tem som nenhum

- Confira o volume do sistema e se a saída de áudio certa está selecionada, por exemplo fones em vez de caixas desligadas.
- Feche outros programas que possam estar ocupando o áudio e abra o jogo de novo.
- No Linux, confirme que o sistema de som está funcionando tocando qualquer outro áudio. Se só o jogo ficar mudo, reinstale as dependências rodando o install.sh novamente.
- Veja nas configurações do jogo se o volume dos sons não está no zero.

### Erro dizendo que falta o pygame

Você provavelmente iniciou o jogo sem instalar, ou com outro Python. Rode install.bat no Windows ou ./install.sh no Linux e depois inicie pelo run.bat ou ./run.sh, que usam o ambiente virtual correto.

### Python não encontrado

- No Windows: reinstale o Python marcando "Add python.exe to PATH", feche e abra o terminal de novo e tente outra vez.
- No Linux: instale com `sudo apt install python3 python3-venv` e confira com `python3 --version`.

### Conexão recusada ao entrar na sala online

- Confirme que o servidor está rodando: a janela do run_server.py precisa estar aberta no computador do hospedeiro, mostrando que escuta na porta 8765.
- Confira o endereço IP e a porta configurados nas Configurações de cada jogador; na tela de entrar em sala só se digita o código, então um endereço errado nas Configurações é a causa mais comum. Lembre que o padrão 127.0.0.1 aponta para o próprio computador de cada um, não para o computador do hospedeiro.
- Se todos estão na mesma rede, use o IP local do servidor, que começa geralmente com 192.168, e não o IP público.
- Se é pela internet, confirme que a regra de redirecionamento da porta TCP 8765 existe no roteador do hospedeiro e aponta para o IP local certo, e que o firewall do computador dele permite o Python. Lembre do aviso de segurança da seção 5.3: feche a porta quando não estiver jogando.
- Confira o código da sala: são 4 letras, exatamente como o jogo do hospedeiro anunciou.
- Alguns provedores de internet bloqueiam conexões de entrada ou usam endereços compartilhados, o que impede hospedar em casa. Nesse caso, joguem na mesma rede local ou hospedem o servidor em um computador na nuvem.

### A instalação falhou no meio

- Confira a conexão com a internet, pois o instalador baixa o pygame.
- Rode o instalador de novo: ele reaproveita o ambiente .venv existente e continua de onde parou, sem apagar nada.
- Se o erro persistir, anote a mensagem exata da etapa que falhou; ela indica a causa, como falta do pacote python3-venv no Linux.

## 13. Licença e originalidade

O código, os nomes e as pistas do Eternal Cart são originais do projeto, sem usar personagens ou imagens de terceiros. Os **sons e as músicas não são originais**: são arquivos reais baixados de bibliotecas públicas de assets de jogos (Kenney, OpenGameArt e Freesound), com licença livre verificada — CC0 (domínio público) e, no caso da derrapagem (`skid.ogg`, de audible-edge/Tom Haigh via OpenGameArt) e do motor (`engine_real_loop.ogg`, de qubodup/Iwan Gabovitch via OpenGameArt), CC-BY 3.0 com crédito obrigatório. Fonte, autor, licença, modificações e hash SHA-256 de cada arquivo estão em [`CREDITOS_AUDIO.md`](CREDITOS_AUDIO.md), que acompanha todos os pacotes do jogo (.deb, zip portátil e instalador). As bibliotecas utilizadas, como o pygame, pertencem aos seus respectivos autores e seguem as licenças próprias delas.

A licença de distribuição do Eternal Cart ainda será definida pelo autor do projeto. Até lá, considere o código como material de estudo e uso pessoal, e peça autorização ao autor antes de redistribuir ou vender cópias.
