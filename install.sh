#!/usr/bin/env bash
# Eternal Cart - instalador para Linux/macOS.
# Cria um ambiente virtual .venv nesta pasta e instala as dependencias.
# Nao apaga nem altera nada fora da pasta do jogo.
set -e

cd "$(dirname "$0")" || exit 1

echo "=== Eternal Cart: instalacao ==="
echo

echo "Etapa 1 de 7: procurando o Python 3..."
if ! command -v python3 >/dev/null 2>&1; then
    echo "Erro: Python 3 nao encontrado."
    echo "Instale o Python 3.10 ou mais novo pelo gerenciador de pacotes"
    echo "da sua distribuicao, por exemplo: sudo apt install python3 python3-venv"
    exit 1
fi
python3 --version

echo
echo "Etapa 2 de 7: conferindo a versao do Python (minimo 3.10)..."
if ! python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"; then
    echo "Erro: sua versao do Python e antiga demais. Instale a 3.10 ou mais nova."
    exit 1
fi
echo "Versao do Python aprovada."

echo
echo "Etapa 3 de 7: criando o ambiente virtual .venv..."
if [ -x ".venv/bin/python" ]; then
    echo "O ambiente .venv ja existe; ele sera reaproveitado, sem apagar nada."
else
    if ! python3 -m venv .venv; then
        echo "Erro ao criar o ambiente virtual."
        echo "No Debian/Ubuntu, instale o pacote do venv e tente de novo:"
        echo "  sudo apt install python3-venv"
        exit 1
    fi
    echo "Ambiente virtual criado."
fi

echo
echo "Etapa 4 de 7: atualizando o pip dentro do ambiente virtual..."
if ! .venv/bin/python -m pip install --upgrade pip; then
    echo "Aviso: nao foi possivel atualizar o pip. Continuando mesmo assim..."
fi

echo
echo "Etapa 5 de 7: instalando as dependencias do jogo (pygame)..."
if ! .venv/bin/python -m pip install -r requirements.txt; then
    echo "Erro ao instalar as dependencias."
    echo "Confira sua conexao com a internet e rode o install.sh de novo."
    exit 1
fi

echo
echo "Etapa 6 de 7: tentando instalar o Prism opcional, pacote prismatoid..."
echo "Ele e opcional: se estiver instalado, o jogo tenta falar por ele"
echo "primeiro, pelo Orca ou pelo speech-dispatcher. Se falhar, a"
echo "instalacao continua e valem os outros caminhos de voz, sem abortar."
if .venv/bin/python -m pip install prismatoid; then
    echo "prismatoid instalado. Para desligar o Prism mesmo instalado,"
    echo "defina a variavel de ambiente ETERNAL_CART_DISABLE_PRISM=1."
else
    echo "Aviso: o prismatoid nao foi instalado. Isso nao impede o jogo"
    echo "de abrir; a voz pode vir do speech-dispatcher, do"
    echo "accessible-output2 ou do espeak-ng. Para tentar de novo depois:"
    echo "  .venv/bin/python -m pip install prismatoid"
fi

echo
echo "Etapa 7 de 7: tentando instalar o leitor de tela opcional accessible-output2..."
echo "No Linux ele e so reserva: o speech-dispatcher, caminho do Orca,"
echo "vem antes dele. E opcional: se falhar, a instalacao continua e o"
echo "jogo usa speech-dispatcher/spd-say ou espeak-ng como voz."
if .venv/bin/python -m pip install "accessible-output2>=0.17"; then
    echo "accessible-output2 instalado."
else
    echo "Aviso: o accessible-output2 nao foi instalado. Isso nao impede"
    echo "o jogo de abrir; a voz pode vir do speech-dispatcher ou do"
    echo "espeak-ng do sistema. Para tentar de novo depois:"
    echo "  .venv/bin/python -m pip install accessible-output2"
fi

echo
echo "=== Instalacao concluida com sucesso! ==="
echo "Para jogar, rode: ./run.sh"
echo
echo "Dica de acessibilidade no Linux: para a voz do jogo e para o"
echo "caminho usado pelo Orca, instale speech-dispatcher e espeak-ng:"
echo "  sudo apt install speech-dispatcher espeak-ng"
echo "O Orca em si e instalado/ativado pelo sistema (configuracoes de"
echo "acessibilidade da distribuicao), nao por este instalador."
echo "Sem voz instalada, o jogo continua jogavel pelos sons posicionais."
