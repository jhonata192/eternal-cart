# Relatório de paridade Android com PC

© 2026 Juan Mathews Rebello Santos - O Hacker Cego. Todos os direitos reservados.

## Escopo e base

A branch de trabalho é `android/paridade-pc`. A base confirmada contém o
merge `da8e232` (PR #5, accessibility audit fixes) e o commit `e32ba90`
(áudio acessível e packaging Prism no PC). A frente Android mais recente
disponível no remoto é `9e781af`, já ancestral de `main` neste clone.

Foram inspecionados os módulos Python da pasta Android, `buildozer.spec`,
`android/README.md`, as implementações PC relacionadas a áudio/configuração,
e os testes Android. A paridade foi aplicada aos contratos que fazem sentido
no Android: hierarquia de voz e orientação, volume separado, Prism/TTS,
fallbacks e artefatos de release. O mixer PCM de estúdio do desktop não foi
copiado, pois depende de canais e operações de áudio diferentes do caminho
pygame Android.

## Causas raiz e correções

### Artefatos Prism ausentes e seleção de ABI errada

Causa raiz: `buildozer.spec` apontava para `libs/prism-release.aar`, mas o
arquivo e a wheel Prism não existiam no checkout. O requisito apenas fixava a
versão, permitindo ao p4a escolher a wheel x86_64; o histórico Android registra
que o aparelho recusou esse ELF com `EM_X86_64` em aparelho arm64.

Correção: `android/prepare_prism.py` baixa os artefatos oficiais Prism 0.18.4,
confere os SHA-256 publicados, extrai o AAR de release e valida as bibliotecas
ELF como AArch64 (machine 183). O spec aponta diretamente para a wheel CPython
3.14 Android arm64. Os binários são gerados localmente e não entram no Git.

Prova automatizada executada: `python3 android/prepare_prism.py --check` passou
contra o AAR e a wheel baixados nesta sessão; a suíte Android também executa
esse verificador.

### Prism não era liberado em nenhuma sessão

Causa raiz: o passo adiado `_deferred_prism` só escrevia no log que o Prism não
seria habilitado. Assim, mesmo com os artefatos declarados, a rota principal de
voz do PC nunca era tentada.

Correção: liberar Prism depois do primeiro flip e do menu falado, fora do
tratamento de gesto. Falhas Python/runtime ficam registradas e preservam TTS
Java como fallback. Backends Prism sem capacidade de fala, `no-speech` ou
indisponíveis em runtime são rejeitados. Volume e ritmo do jogo são enviados a
backend de fala quando suportados; leitores de tela mantêm os controles do
próprio leitor. Chamadas ao backend permanecem na thread de voz.

Prova automatizada executada: regressão de ordem de liberação no teste de
segurança de gesto, testes de timeout/fallback de Prism, backend sem fala e
aplicação de volume/ritmo (180 ppm mapeado para Prism 0,5).

### TTS podia competir com motor, corrida e efeitos

Causa raiz: o Android não conectava a fala ao ducking do mixer. Só o beep de
curva baixava música e motor por poucos frames. Além disso, Prism/TTS Android
podem retornar depois de enfileirar uma frase, antes de a fala terminar.

Correção: ducking de fala com rampa temporizada, aplicado a música, motor,
oponentes e efeitos. A thread de fala comunica início/fim por callback
thread-safe; a thread principal do SDL é a única que altera pygame. O estado
fica ativo por duração estimada da fala enfileirada e `interrupt`, `stop` e
`shutdown` acordam a espera.

Prova automatizada executada: novo teste verifica atenuação, progressão da
rampa e restauração dos níveis; outro verifica o callback de fala e sua
duração estimada. Permanecem os testes existentes de beep direcional e duck da
cama.

### Orientação e motores compartilhavam um único controle

Causa raiz: o Android tinha volumes de voz, efeitos, música e corrida, mas
beeps/alertas eram multiplicados por `race_volume` junto com os motores. A
versão PC separa `guidance_volume` e o usa para proteger instruções essenciais
ao jogador cego.

Correção: nova configuração persistente `guidance_volume`, item falável e
ajustável no menu, e cálculo de nível que a aplica aos sinais de orientação sem
alterar motores. Os tetos e ganhos existentes limitam o nível final.

Prova automatizada executada: cobertura de isolamento dos cinco controles,
ajuste/persistência acessível no menu e testes de volume de beep, motor e
música.

## Verificações executadas nesta sessão

- `python3 -m compileall -q android/eternal_android android/main.py android/stage_app.py android/prepare_prism.py` — passou.
- `python3 android/main.py --check` — passou; a execução local avisou que `jnius` não está instalado, esperado fora do ambiente Android.
- `python3 android/stage_app.py --check` — passou; validou 181 arquivos permitidos na árvore do APK.
- `python3 android/prepare_prism.py` e `python3 android/prepare_prism.py --check` — passaram após download nesta sessão; AAR, wheel, hashes e ELF arm64 foram conferidos.
- `.github/workflows/android.yml` — workflow novo para repetir compile, preparação/verificação Prism, stage allowlist, entrypoint e testes em Python 3.13.
- `python3 -m unittest discover -s android/tests -v` — 180 testes passaram em 12,666 s.

## Limites que seguem sem prova real

Não foi possível compilar APK: `buildozer`, `p4a`, Android SDK e Android NDK
não estão instalados/configurados neste ambiente. O caminho `prismatoid @ URL`
do spec foi validado pela configuração e pelos artefatos, mas só uma execução
real de Buildozer/p4a pode provar que a versão instalada aceita a URL PEP 508 e
mescla corretamente o AAR.

Sem aparelho físico não se provam: inicialização do APK/logcat, Prism e TTS
pt-BR audíveis, leitor TalkBack ligado/suspenso, chegada dos gestos ao SDL,
panorama espacial percebido, aceleração/inclinação e sinal dos eixos nas duas
orientações paisagem. A lógica de gestos, áudio e curvas foi testada com fakes
e código puro, o que não substitui essas medições no aparelho.
