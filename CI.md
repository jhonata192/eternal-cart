# Integração contínua (CI) do Eternal Cart

![CI](https://github.com/jhonata192/eternal-cart/actions/workflows/ci.yml/badge.svg)

O CI é a verificação automática que roda no GitHub a cada `push` e a cada
pull request, usando o GitHub Actions. Ele serve para descobrir cedo se
uma mudança quebrou o jogo no Windows ou no Linux, sem depender de alguém
testar manualmente nos dois sistemas.

A configuração fica em [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

> **Releases:** além deste CI, cada commit na `main` gera uma release
> automática com os cinco pacotes de Windows/Linux (jogo portátil
> `.zip`, instalador `.exe` e servidor `.exe` para Windows; `.deb` do
> jogo — autossuficiente, com Python/pygame embutidos, sem depender
> de `python3-pygame` — e `.deb` do servidor para Linux) e, quando o
> build de macOS dá certo, mais dois pacotes de macOS arm64 (jogo
> `.app` e servidor, em `.zip`, assinatura ad-hoc). O macOS tem
> isolamento de falha: se ele falhar, a release sai só com os cinco.
> A release só é publicada se os testes passarem. O pipeline fica em
> [`.github/workflows/release.yml`](.github/workflows/release.yml) e
> está documentado no [`RELEASE.md`](RELEASE.md).

## Em quais sistemas roda

São 4 combinações principais mais o job de similaridade, todos rodando em paralelo:

| Sistema | Python |
| --- | --- |
| Linux (`ubuntu-latest`) | 3.11 e 3.12 |
| Windows (`windows-latest`) | 3.11 e 3.12 |
| Similaridade (`ubuntu-latest`) | 3.12, com numpy + ffmpeg |

Cada combinação tem no máximo 15 minutos para terminar (na prática leva
poucos minutos). Se um sistema falhar, os outros continuam até o fim, para
dar para saber se o problema é só do Windows, só do Linux ou de todos.
Se chegar um push novo no mesmo branch — ou um commit novo no mesmo pull
request — enquanto o CI ainda roda, a execução antiga é cancelada e só a
mais nova conta. O CI tem permissão apenas de leitura do repositório: ele
não altera código, não cria commit e não publica nada.

## O que o CI roda, passo a passo

Em cada uma das 4 combinações principais, nesta ordem:

1. **Baixa o código** do commit ou do pull request.
2. **Instala o Python** da versão da combinação, com cache do pip para as
   próximas execuções serem mais rápidas.
3. **Confere a sintaxe dos módulos Python** com `py_compile`: `main.py`,
   `run_server.py`, todos os módulos de `kart_acessivel/` e os arquivos de
   `tests/`. Um erro de sintaxe reprova aqui, antes de qualquer teste.
4. **Confere a sintaxe dos scripts shell** com `bash -n` (só no Linux):
   `install.sh`, `run.sh`, `run_server.sh`, `packaging/build_deb.sh` e
   `packaging/build_macos.sh`.
5. **Instala as dependências** do `requirements.txt` — na prática, o
   pygame. As dependências opcionais (`accessible-output2`, `pyttsx3`)
   ficam de fora, como já acontece no `requirements.txt`.
6. **Roda os testes automatizados**: `python -m unittest discover -s tests -v`.
   O job separado de similaridade instala numpy e ffmpeg e roda os
   testes de similaridade/presença de áudio das correções 2 a 6 da
   5A (`SimilaridadeTest`, `SimilaridadeResidualTest`,
   `SimilaridadeDoisMetodosTest`, `PresencaAudioTest` e
   `SimilaridadePresencaTest`) sem skip: o job **falha se qualquer
   teste pular** (antes eles pulavam silenciosamente sem essas
   ferramentas, e as correções 2/3 nem entravam no job).
   É a suíte descrita em [`tests/README.md`](tests/README.md): pistas,
   corrida, áudio, configurações, menus, acessibilidade e o modo online
   (servidor e clientes em `localhost`, com portas temporárias).
7. **Smoke test do jogo**: `python main.py --smoke`, que abre o jogo de
   verdade, joga alguns frames sozinho e sai imprimindo `SMOKE OK`.
   Como as máquinas do CI não têm tela nem placa de som, o SDL roda com
   drivers falsos (`SDL_VIDEODRIVER=dummy` e `SDL_AUDIODRIVER=dummy`):
   nada aparece e nada toca, mas o código do jogo executa de ponta a
   ponta. A pasta do usuário também é temporária (variável `HOME` no
   Linux, `USERPROFILE` no Windows), para o teste nunca ler nem gravar
   a configuração `~/.kart_acessivel/config.json` de ninguém — inclusive
   a pergunta da primeira abertura é respondida só em memória.

Se qualquer passo falhar, aquela combinação fica vermelha e o CI inteiro
é considerado reprovado.

## Como ver o resultado no GitHub

- **Num pull request:** logo abaixo da descrição aparece a lista de
  verificações ("Checks"), com uma linha por combinação, por exemplo
  `ubuntu-latest / Python 3.12`. Verde é aprovado, vermelho é reprovado.
  Clicando em "Details" (Detalhes) de uma linha, abre o registro completo
  da execução, passo a passo — é lá que aparece a mensagem de erro de um
  teste que falhou.
- **Num push:** na página do repositório, abra a aba **Actions**. Cada
  execução aparece com o nome do commit, o branch e o resultado. Clicando
  numa execução, dá para ver as 4 combinações e abrir o registro de cada
  uma. Também dá para clicar no símbolo de aprovado/reprovado ao lado de
  um commit na lista de commits.
- O selo (badge) no topo deste arquivo mostra o resultado da execução
  mais recente no branch principal.

## Como rodar o mesmo na sua máquina

A partir da raiz do projeto (a pasta que contém `main.py`), com Python
3.11 ou 3.12 instalado:

### Linux

```sh
python3 -m pip install -r requirements.txt

# Sintaxe dos scripts shell
bash -n install.sh
bash -n run.sh
bash -n run_server.sh
bash -n packaging/build_deb.sh
bash -n packaging/build_macos.sh

# Testes automatizados
python3 -m unittest discover -s tests -v

# Smoke test sem janela nem som, com pasta de usuário temporária
HOME="$(mktemp -d)" SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
  python3 main.py --smoke
```

### Windows (PowerShell)

```powershell
py -m pip install -r requirements.txt

# Testes automatizados
py -m unittest discover -s tests -v

# Smoke test sem janela nem som, com pasta de usuário temporária
$env:SDL_VIDEODRIVER = "dummy"
$env:SDL_AUDIODRIVER = "dummy"
$env:USERPROFILE = Join-Path $env:TEMP "eternal-cart-home"
New-Item -ItemType Directory -Force -Path $env:USERPROFILE | Out-Null
py main.py --smoke
```

Nos dois sistemas, o smoke test terminando com `SMOKE OK: Eternal Cart
rodou sem erros.` e os testes terminando com `OK` significam o mesmo que
o CI verde. A conferência de sintaxe com `py_compile` é opcional localmente,
porque os testes e o smoke já importam os módulos — ela existe no CI para
pegar erro de sintaxe num módulo que nenhum teste importa.

## Limitações: o que o CI não testa

CI verde **não** significa "testado por um jogador". Em especial:

- **Leitor de tela de verdade não é testado.** Não há NVDA no Windows do
  CI nem Orca no Linux do CI, e as bibliotecas opcionais de fala
  (`accessible-output2`, `pyttsx3`) nem são instaladas. Os testes cobrem a
  lógica de acessibilidade (pergunta da primeira abertura, menus falados,
  `Speech` sem backend não quebra), mas se a fala sai de verdade pelo
  NVDA/Orca, na velocidade e no momento certos, só um teste manual com o
  leitor ligado confirma.
- **Não é o Windows nem o Linux de um jogador.** São máquinas virtuais
  limpas do GitHub, sem placa de som, sem janela (drivers SDL falsos),
  sem teclado/gamepad de verdade e sem os programas que um jogador tem
  instalados. Desempenho, latência de áudio, foco da janela, antivírus,
  permissões e instaladores (`install.bat`/`install.sh` só têm a sintaxe
  conferida, não são executados) ficam fora.
- **O áudio posicional não é ouvido por ninguém.** Os testes conferem os
  cálculos de lado, distância e volume, e o smoke gera os sons em silêncio,
  mas se dá para dirigir só ouvindo — a experiência central do jogo — só
  jogando de verdade se sabe.
- **Rede de verdade não é testada.** O modo online é exercitado apenas em
  `localhost`, entre processos na mesma máquina. Firewall, NAT, latência e
  um servidor hospedado de verdade não entram no CI.
- **Só Python 3.11 e 3.12.** O jogo aceita Python 3.10 ou mais novo, mas o
  CI não cobre o 3.10 nem versões futuras.

Resumindo: o CI garante que o código compila, que a suíte de testes passa
e que o jogo abre e roda alguns frames nos dois sistemas. A validação de
acessibilidade e de jogabilidade continua sendo manual, com NVDA/Orca e
jogadores reais.
