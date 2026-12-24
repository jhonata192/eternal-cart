# Eternal Cart — Pesquisa de padrões: programação ágil/barata, audiogames acessíveis, referências e bibliotecas

Pesquisa pedida por Jonathan em 24/12/2026. Objetivo: repassar aos agentes desenvolvedores padrões que reduzam custo (tokens/computação/manutenção) e melhorem a acessibilidade para pessoas cegas. Fontes reais ao longo do texto.

## Resumo executivo — o que adotar primeiro

1. **Núcleo puro e determinístico** (física/corrida/IA/regras) separado de gráficos, áudio, fala e rede; timestep fixo, seed explícita, replay de inputs como teste de ouro.
2. **Contexto curto para agentes**: `AGENTS.md` de 80–150 linhas com comandos e fronteiras; busca antes de leitura; logs truncados; um responsável por arquivo/tarefa; contratos congelados antes de paralelizar.
3. **Verificação barata**: Ruff, testes rápidos do núcleo (pirâmide), CI Linux rápido + Windows enxuto, build só em release.
4. **Acessibilidade em três camadas**: controle contínuo por som não falado (guia de direção, borda, velocidade), eventos por sons curtos distintos, fala só para informação discreta (menus, posição, volta, item). Nenhuma informação essencial só no visual/cor/um único som.
5. **Fala respeitando o leitor do jogador**: prototipar **Prism (`prismatoid`)** Windows+Linux, com fallbacks Tolk/NVDA Controller (Windows) e Speech Dispatcher (Linux); fila própria com prioridades, expiração e coalescência.
6. **Áudio espacial de verdade**: começar com pygame-ce mixer (pan/distância) e testar A/B **OpenAL Soft** (HRTF, Doppler, pitch do motor) via wrapper fino; fontes mono, limite de vozes, ducking.
7. **Comunidade**: Eternal Legend (comunidade brasileira de pessoas cegas, não é um jogo) para avaliação/divulgação; Audio Games Brasil e AudioGames.net para catálogo/playtest.

---

## 1. Programação mais ágil e com custo menor para agentes

A maior economia não é prompt curto: é estrutura. Sistemas multiagentes podem usar ~15× os tokens de um chat (dados da Anthropic repercutidos em [layer3labs](https://www.layer3labs.io/guides/ai-agent-swarms)); multiagente compensa em pesquisa ampla e subtarefas independentes, não em código acoplado. Como Jonathan determinou julgadores e meta-julgadores, a economia prática é reservar a cascata completa para marcos/áreas críticas e, no dia a dia, juiz receber só diff + critério de aceite + evidência de testes, sem reler o repositório.

### P0

- **Separar simulação de apresentação/plataforma**: `core/` sem importar pygame/rede/fala; entrada vira `InputSnapshot(steer, throttle, brake, item)` por tick; timestep fixo com acumulador ([Fix Your Timestep](https://gafferongames.com/post/fix_your_timestep/)); bots, cliente e servidor reutilizam o mesmo núcleo; aleatoriedade com seed; replay determinístico.
- **`AGENTS.md` curto e verificável** ([agents.md](https://agents.md/), [Addy Osmani](https://addyosmani.com/agents/15-agents-md/)): mapa de módulos, comandos exatos (instalar, um teste, suíte rápida, lint, smoke headless), convenções não óbvias, definição de pronto, limites (não trocar engine/dependência sem justificativa). Nada de árvore completa nem tutorial.
- **Contexto just-in-time**: menor conjunto de tokens de alto sinal; grep antes de ler; trechos, não arquivos inteiros; nunca ler assets binários/lockfiles/logs completos; testes com `-q` e traceback curto; subagente devolve resumo de 1–2 mil tokens com links; prefixo estável para prompt caching; modelo barato para busca/triagem, forte para arquitetura/netcode/acessibilidade.
- **Uma tarefa = contrato pequeno = um responsável**: orquestrador corta e define aceite; desenvolvedor é dono dos arquivos; juiz recebe diff+critério+evidência; paralelizar só com interfaces congeladas (`dataclass(frozen=True, slots=True)`, `Protocol`, testes de contrato); nunca dois agentes no mesmo arquivo. Lotes pequenos e merges frequentes ([DORA](https://dora.dev/capabilities/trunk-based-development/)). Se falhar 2× pelo mesmo motivo, parar o loop e reduzir escopo/escalar.
- **Testes em pirâmide** ([Google SWE Book](https://abseil.io/resources/swe-book/html/ch11.html)): ~70–80% núcleo/protocolo, 15–20% integração (cliente-servidor local, fila de fala, adaptador de áudio com fake), 5–10% smoke headless. Comportamento público, `parametrize`, fakes simples, regressão para cada bug, cobertura como diagnóstico do núcleo (não 100%).
- **Ferramentas únicas e rápidas**: `pyproject.toml`, layout `src/`, `uv` ([PyPI](https://pypi.org/project/uv/)), **Ruff** para lint+formatação ([FAQ](https://docs.astral.sh/ruff/faq/)), type hints nas APIs/contratos, um verificador de tipos rigoroso no núcleo e gradual nos adaptadores.
- **Uma engine só**: spike curto pygame-ce (pan manual) × pyglet/OpenAL (posição real) medindo qualidade percebida por jogador cego, latência e empacotamento; escolher uma base e parar de trocar. Leitor de tela atrás de interface `SpeechOutput`, testável por fake.
- **CI barato**: Linux rápido (Ruff+tipos do núcleo+testes rápidos), Windows enxuto (plataforma+smoke), uma versão principal de Python (mín/máx semanal ou pré-release), `concurrency` cancelando execuções substituídas, `timeout-minutes`, ignorar CI pesado em docs, cache de dependências, artefatos só em falha/release, PyInstaller só em tag/manual. Pygame em CI com drivers dummy SDL.

### P1/P2

- **Orçamento de dependências**: toda dependência nova responde se resolve problema real, tem wheel Windows/Linux, é mantida/licenciada, fica atrás de adaptador e quanto aumenta build. Biblioteca padrão para matemática simples, JSON/TOML, `asyncio`; sem NumPy só para vetores; sem Pydantic no loop quente; servidor simples primeiro, UDP customizado só após medir.
- **Reutilização sem abstração prematura**: máquina de estados simples, fila de eventos (áudio/fala/HUD/rede), pistas/karts orientados a dados (JSON/TOML validado), manifesto de assets com cache, pré-cálculo de geometria/checkpoints. Duplicar a 2ª vez é mais barato que abstrair errado.
- **Documentação curta e viva**: README, AGENTS.md, 1 página de arquitetura, ADRs só para decisões caras (engine/áudio, protocolo, formato de pista, empacotamento), docstrings do porquê, exemplos como testes.
- **Medir custo**: por tarefa, tokens aproximados, voltas do agente, arquivos/linhas do diff, tempo de CI, falhas e retrabalho. Sem medição, economia é opinião.
- P2 só com evidência: profiler antes de otimizar, testes de propriedade, snapshot gráfico ocasional, UDP/predição avançada, editor de pistas/ECS.

### Não vale a pena

Cascata de juízes em toda mudança (reservar para marcos); agentes paralelos sem contrato/mesmo arquivo; `AGENTS.md` gigante/gerado; RAG/vetores para repo pequeno; muitos MCPs sempre carregados; Clean Architecture cerimonial/microserviços/ECS no início; cobertura 100% e E2E pixel a pixel; matriz de CI enorme e instalador a cada commit; lint/tipos maximalistas no dia um; dependência pesada para problema pequeno; otimizar sem perfil; trocar de engine repetidamente; documentação que repete código.

---

## 2. Padrões de audiogames acessíveis (deficiência visual)

Regra central: nenhuma informação essencial só no visual, só na cor ou só em um som — expressar conteúdo crítico por outro canal (áudio espacial, sons distintos, fala, vibração) ([XAG 103](https://learn.microsoft.com/en-us/xbox/accessibility/xbox-accessibility-guidelines/103)). Nível avançado das Game Accessibility Guidelines: leitor de tela inclusive em menus/instaladores, sons distintos, simulação binaural, GPS falado, mapa sonoro ([lista](https://gameaccessibilityguidelines.com/full-list/), [avançado](https://gameaccessibilityguidelines.com/advanced/)).

### Áudio 3D/posicional/HRTF

- Fones como referência (avisar), sem ser requisito; Forza otimiza Blind Driving Assists para fones ([suporte](https://support.forza.net/hc/en-us/articles/20964254277267-Forza-Motorsport-Accessibility-Support)).
- Fontes **mono** posicionais; motor aplica posição/distância/HRTF ([OpenAL Soft HRTF](https://sources.debian.org/src/openal-soft/1%3A1.19.1-2/docs/hrtf.txt)).
- Não depender só de HRTF genérico (confusão frente/trás): modo HRTF e modo estéreo simples, inversão de guia/canais, calibração esquerda/centro/direita/frente/trás, intensidade do pan, mono.
- Redundância frente/trás por timbre/filtro/pitch/ritmo; distância por volume+filtro+reverb leve+intervalo de pulso; reverb moderado (excesso degrada localização — [Legend of Iris](https://sps.ewi.tudelft.nl/pubs/Audio%20Game_2015.pdf)).
- Limitar vozes simultâneas com prioridade (guia/alertas > oponentes próximos > itens > ambiente); **ducking** de música/ambiente sob fala/alerta ([XAG 105](https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-105-audio-accessibility)).

### Sonificação de corrida (modelo Forza + AudioSpeed + Blind Racer)

| Informação | Som | Fala |
|---|---|---|
| Linha ideal/direção | Guia contínuo deslocado para o lado de virar; centro = alinhado; inversível | Não |
| Borda | Cue panoramizado, pitch/repetição sobem ao aproximar; superfície ao sair | Só saída grave/sentido errado |
| Curva | Aviso por **tempo até a curva**; pan = direção; pitch/padrão = severidade; tons início/ápice/fim | “Curva esquerda, fechada” no modo coach |
| Frear | Cue com velocidade/pitch = intensidade | Não |
| Velocidade | Pitch do motor, vento, pneus | Consulta: “87 km/h” |
| Derrapagem | Chiado panoramizado, vibração | Não |
| Oponentes | Motor posicional próximo, timbre por piloto | Ultrapassagem/consulta |
| Posição/volta | Som de ganho/perda, checkpoint | “Terceiro”, “Volta 2 de 3” (verbosidade) |
| Itens | Beacon posicional, pulso acelera ao aproximar; som por categoria | Nome ao pegar |
| Perigo/projétil | Aproximação posicional + alerta panoramizado | Só crítico |
| Colisão/sentido errado/largada/fim | Impacto panoramizado; alerta inconfundível; contagem 3-2-1 distinta; fanfarra | “Sentido errado” 1ª vez; resultado navegável |

Referências: Forza Blind Driving Assists, cada assist liga/desliga com volume/pitch e prévia ([Engadget](https://www.engadget.com/forza-motorsport-will-feature-audio-cues-to-help-players-with-visual-impairments-drive-180043633.html)); AudioSpeed — robô anuncia curvas/perigos, sensores laterais, velocidade de voz separada menu/corrida ([Steam](https://store.steampowered.com/app/3669730/Audiospeed/)); Blind Racer — ping na direção real da curva, pitch = fechamento, coach opcional ([doxie.media](https://doxie.media/blind-racer)).

Regras: identidade própria por cue; pitch com significado consistente; antecipação adaptativa à velocidade; teclas de consulta (posição, volta, velocidade, distância frente/trás, item, próxima curva); verbosidade configurável (mínima/padrão/coach).

### Navegação por som/beacons

Beacon intermitente (não tom contínuo) para itens/objetivos; guia de linha é o canal principal; tecla scan/sonar sob demanda; descrição da pista antes da corrida + volta de reconhecimento lenta com coach; menus lineares por teclado/controle com anúncio de contexto ([XAG 112](https://learn.microsoft.com/en-us/xbox/accessibility/xbox-accessibility-guidelines/112); beacons: [Walker & Lindsay](https://pubmed.ncbi.nlm.nih.gov/16884048/)).

### Menus falados, NVDA/Orca, fila de fala

- Primeira abertura já narrada, antes de menu/cinematic ([XAG 112](https://learn.microsoft.com/en-us/xbox/accessibility/xbox-accessibility-guidelines/112)): a pergunta de acessibilidade já falada (leitor ativo ou voz interna), escolha salva, editável depois nas configurações.
- Narrar nome+tipo+estado+valor (“Volume dos cues, controle deslizante, 70%”); todo texto relevante narrável (menus, ajuda, lobby, chat, resultados, erros, instalador) ([XAG 106](https://learn.microsoft.com/en-us/xbox/accessibility/xbox-accessibility-guidelines/106)); teclado/controle completos, repetir última fala, soletrar códigos de sala.
- Windows: camada de leitor de tela (`accessible_output2`/Tolk/Prism), testar 32/64 bits, interrupção e braille; voz interna e NVDA nunca falando juntos — modos exclusivos.
- Linux: não chamar `espeak-ng` direto (ignora configuração do usuário); usar **speech-dispatcher** com cliente SSIP persistente ([visão geral](https://chromium.googlesource.com/external/github.com/brailcom/speechd/+/924961a915dd40a72dba4472a7ad0eaad679a4a9/README.overview.md)); testar fila junto ao Orca e oferecer voz interna.
- **Fila própria com prioridades e expiração**: crítica (sentido errado, desconexão) interrompe; corrida (posição/volta/item/coach) substitui equivalente e expira rápido; consulta tem prioridade alta; menu interrompe anterior ao navegar rápido; social/chat é descartável. Coalescência (só a última posição), TTL (anúncio vencido = silêncio), tecla calar/repetir, velocidade de voz separada menu/corrida, nunca falar velocidade/posição em loop.

### Tutorial e configurações

- **Glossário de cues** com prévia isolada + explicação (padrão The Last of Us Part II/Forza: [PlayStation](https://www.playstation.com/en-ca/games/the-last-of-us-part-ii/accessibility)).
- Treinamento guiado que espera a ação: reta → guia → bordas → curva leve/fechada com coach → sem fala → item por beacon → ultrapassar lento → volta completa; repetível, pulável, sem punição ([AbleGamers APX](https://ablegamers.org/our-programs/accessibility-unlocked/apx/challenge-patterns/)).
- Presets (cego-coach, cego-experiente, baixa visão, vidente) + ajuste fino; volumes independentes (geral, música, motor, oponentes, cues, beacons, ambiente, fala, chat); por cue: liga/desliga, volume, pitch, prévia; antecedência de curva, intensidade/inversão do guia, pan, HRTF; mono e troca de canais; assistências de pilotagem separadas de acessibilidade (não é “modo fácil”); remapeamento completo; baixa visão: texto grande, alto contraste, nada só por cor. Padrões APX úteis: Second Channel, Clear Channels, Distinguish This From That, Personal Interface ([APX](https://ablegamers.org/our-programs/accessibility-unlocked/apx/access-patterns/)).

### Online

Lobby/sala/código/prontidão narrados; chat falado com prioridade baixa e histórico revisável; largada/cues locais sem depender de round-trip (relógio sincronizado, predição); desconexão sem inundar a fila; resultados navegáveis item a item; paridade competitiva: áudio transmite o equivalente ao visual, sem revelar o que vidente não sabe nem atrasar o que ele vê.

### Prioridades de acessibilidade

- **P0**: primeira abertura falada e salva; menus 100% teclado com NVDA/Orca ou voz interna sem duplicação; guia de direção + borda + curva antecipada; motor com pitch; oponentes posicionais; sons distintos (item, colisão, volta, posição, sentido errado, largada); fila de fala; volumes separados+ducking; tutorial+glossário; pausa/consultas/calar fala.
- **P1**: HRTF com fallback/calibração; coach e verbosidade; scan/sonar e descrição da pista; presets e ajuste por cue; lobby/chat/resultados narrados; baixa visão.
- **P2**: timbre por kart, superfícies/clima, vibração direcional redundante, replay narrado, perfis HRTF.

Evitar: menu de mouse/instalador inacessível/primeira tela silenciosa; falar tudo em loop; fala para direção contínua; beeps parecidos; música mascarando cues; reverb cinematográfico; HRTF sem fallback; duplicar NVDA+voz interna; tutorial só texto; testar só com vidente de olhos fechados — recrutar jogadores cegos de NVDA e Orca desde o protótipo.

---

## 3. Referências nacionais e internacionais

### Brasil

- **Eternal Legend** — correção: não é um jogo; é **comunidade brasileira de pessoas cegas** criada em 2018 que divulga jogos acessíveis, produz guias/tutoriais de mods e ajuda desenvolvedores a acessibilizar jogos (Android/Windows, cegueira total). Site recomenda Tolk e Unity Accessibility Plugin. Fontes: [site oficial](https://eternal-legend.com.br/), [TecMundo/Voxel](https://www.tecmundo.com.br/voxel/247473-conheca-mundo-mods-focados-acessibilidade.htm), [GameBlast](https://www.gameblast.com.br/2025/02/Jogosacessiveis%20.html). App Android com catálogo de 150+ jogos acessíveis em português ([AppBrain](https://www.appbrain.com/app/eternal-legend-app-oficial/com.eternal.legend); última atualização localizada em 2023). Uso: pedir avaliação com protótipo jogável, playtest com cegos brasileiros, divulgação.
- **Asfalto** — aventura noir brasileira totalmente em áudio, áudio 3D, feita com participação de pessoas com deficiência visual, apoio ProAC/SP, Windows/Steam como “coming soon” nas fontes (não tratar como lançado): [Steam](https://store.steampowered.com/app/2228500?l=brazilian).
- **Audio Games Brasil** — catálogo nacional de audiogames/jogos acessíveis para divulgação: [audiogames.com.br](https://www.audiogames.com.br/index.html).
- **BREU / Team Zeroth** — franquia brasileira de audiogames de terror (Felipe Barros, Tharcisio Vaz), referência de sound design/narrativa sonora em português: [itch.io](https://teamzeroth.itch.io/breu).
- **AbleGamers Brasil / APX** — afiliada desde 2021; 22 padrões separando acesso de desafio: [o que é APX](https://ablegamers.org.br/o-que-e-apx/).
- Indie/acadêmicos: Blind Games, Em busca de uma saída, Dra. Sound ([itch.io audiogames](https://itch.io/games/downloadable/tag-audio-game)).

### Internacional — corrida acessível

- **AudioGames.net** — banco de dados, fórum e PlayCenter; pesquisar mecânicas, pedir playtest, cadastrar: [playcenter](https://audiogames.net/playcenter/).
- **Top Speed 1/2/3** (Playing in the Dark) — clássico Windows: narrador anuncia curvas com severidade (“easy right”, “hard left”), balanço estéreo indica posição, voz própria, volante/force feedback: [BlindHelp](https://blindhelp.net/software/top-speed-top-speed-2-and-top-speed-3-audio-racing-game). Remake moderno GPL-3.0 com HRTF/multiplayer em desenvolvimento: [GitHub](https://github.com/diamondStar35/top_speed).
- **Blindfold Racer** (iOS) — cerca sonora contínua (música deriva), VoiceOver, traçado da pista em linha braille: [AudioGames.net](http://fog.audiogames.net/db.php?action=view&id=Blindfold%20racer).
- **Blind Racer: Audio Slot Cars** — HRTF, ping na direção da curva com pitch=severidade, coach, volumes independentes, online: [doxie.media](https://doxie.media/blind-racer).
- **Audiospeed** — sensores laterais, robô-navegador, treinamento guiado, multiplayer misto cego/vidente, voz separada menu/corrida; português não consta nos idiomas — oportunidade para o Eternal Cart: [Steam](https://store.steampowered.com/app/3669730/Audiospeed/).
- Outros: Rail Racer (lição: sem ativação online obrigatória), BariBariRacing (itens/armas com som posicional; gráfico sem vantagem sobre áudio), Drive, Sonic Zoom (faixas são legíveis, mas limitam direção livre), Audio Rally Racing, Sequence Storm (camada de sinais substituível).

Síntese: aviso de curva antecipado com severidade + sensores contínuos de borda + motor indicando velocidade + oponentes localizáveis + tutorial guiado + menus falados + prévia da pista + paridade cego/vidente.

---

## 4. Bibliotecas (licença, manutenção, Windows/Linux)

### Áudio posicional

| Biblioteca | Licença/manutenção | Avaliação |
|---|---|---|
| **pygame-ce mixer** ([PyPI](https://pypi.org/project/pygame-ce/), [docs](https://pyga.me/docs/ref/mixer.html)) | LGPL-2.1+, ativa, Win/Linux | MVP e fallback: canais, pan L/R, `set_source_location(angle, distance)`. Sem HRTF verdadeiro, frente/trás ambíguo, pitch dinâmico limitado. |
| **OpenAL Soft** ([site](https://openal-soft.org/)) | LGPL-2.0+, ativa, Win/Linux | Melhor áudio espacial: fontes 3D, distância, Doppler, HRTF, EFX. API C; fontes mono; distribuir DLL/.so + licenças. |
| PyOpenAL ([PyPI](https://pypi.org/project/pyopenal/)) | Unlicense, inativa | Não depender: wrapper próprio pequeno em `ctypes` sobre OpenAL Soft é mais seguro. |
| miniaudio ([PyPI](https://pypi.org/project/miniaudio/1.72/)) | MIT, ativa, Python 3.11+ | Decodificação/reprodução leve; não é motor espacial pronto. Alternativa futura. |
| sounddevice/PortAudio | MIT | DSP próprio total; exige construir mixer/vozes. Só se quiser mixagem customizada. |

### TTS / leitores de tela

| Biblioteca | Licença/manutenção | Avaliação |
|---|---|---|
| **Prism / `prismatoid`** ([GitHub](https://github.com/ethindp/prism), [PyPI](https://pypi.org/project/prismatoid/0.9.0/)) | MPL-2.0, ativa | **Primeira a prototipar**: API única; Windows NVDA/JAWS/Narrator/SAPI; Linux Orca (49+) e Speech Dispatcher. Projeto jovem; testar de verdade e manter fallbacks atrás de abstração. |
| accessible_output2 ([PyPI](https://pypi.org/project/accessible-output2/0.15/)) | MIT, fraca (0.15 de 2019) | API simples conhecida; foco Windows. Fallback/referência, não base única. |
| Tolk ([GitHub](https://github.com/dkager/tolk)) | LGPL-3.0, upstream parado | Windows apenas; maduro e conhecido da comunidade BR. Fallback Windows. |
| NVDA Controller Client | LGPL-2.1, ativo com NVDA | Oficial e previsível, só NVDA/Windows via `ctypes`. Emergência. |
| Speech Dispatcher/speechd ([GitHub](https://github.com/brailcom/speechd)) | GPL servidor, API Python LGPL | Caminho natural Linux; depende de serviço/vozes da distro. Fallback Linux. |
| pyttsx3 | MPL-2.0, manutenção baixa | SAPI/eSpeak offline; não é leitor de tela. Só emergência. |

Ordem de preferência: leitor do jogador → motor de fala do sistema → voz interna/TTS próprio.

### Engine, rede, empacotamento

- **pygame-ce** (LGPL-2.1+, ativa): engine principal — gráficos 2D/pseudo-3D, entrada, joystick, mixer, comunidade grande (agentes conhecem = menos tokens). Não é engine completa: física/UI acessível/áudio espacial são do projeto.
- pyglet (BSD, OpenGL, áudio posicional OpenAL — [docs](https://pythonhosted.org/pyglet/programming_guide/positional_audio.html)): alternativa sem ganho claro aqui. Arcade (MIT, OpenGL 3.3+): foco sprite/plataforma, não priorizar.
- **websockets** (BSD-3, ativa — [GitHub](https://github.com/python-websockets/websockets)): lobby/chat/mensagens confiáveis; TCP pode sofrer head-of-line blocking em snapshots — separar canal confiável (lobby/largada/resultados) de canal rápido UDP (stdlib) com sequência/timestamp e **servidor autoritativo**. FastAPI só se houver REST de contas/ranking.
- **PyInstaller one-folder** ([site](https://pyinstaller.net/)): primeira escolha; não é cross-compiler (build Win no Windows, Linux no Linux); incluir DLLs de fala/áudio e licenças; evitar one-file até estabilizar. Briefcase/BeeWare depois, para instaladores nativos.

---

## 5. Recomendações priorizadas para os desenvolvedores do Eternal Cart

1. **Arquitetura**: módulos independentes (simulação, render, entrada, áudio espacial, fala, rede, configurações) com contratos; trocar backend sem reescrever o jogo. Núcleo determinístico + replay.
2. **Processo barato**: `AGENTS.md` curto, tarefa=contrato=um dono, juiz só com diff+critério+evidência, cascata completa em marcos, CI enxuto, medir custo/retrabalho.
3. **Áudio A/B com jogadores cegos**: pygame-ce mixer × OpenAL Soft/HRTF — tempo de volta, batidas, reconhecimento de curva, localização de oponentes, fadiga, preferência.
4. **Fala**: prototipar Prism Win/Linux; fallbacks Tolk/NVDA Controller e Speech Dispatcher; fila com prioridade/expiração/coalescência; primeira tela já falada.
5. **Sonificação P0** da seção 2 (guia, borda, curva antecipada, motor, oponentes, sons distintos, consultas, tutorial+glossário).
6. **Comunidade/playtest**: Eternal Legend, Audio Games Brasil, AudioGames.net, AbleGamers Brasil/APX; jogadores cegos de NVDA e Orca desde já.
7. **Online**: servidor autoritativo, WebSocket confiável + UDP para snapshots, offline sempre funcional, sem ativação obrigatória.
8. **Distribuição**: PyInstaller one-folder Win/Linux, licenças incluídas, build limpa testada com NVDA ligado/desligado, JAWS se possível, Orca/Speech Dispatcher.

**Não vale a pena**: reinventar HRTF/TTS/criptografia; depender de PyOpenAL/accessible_output2 como base única; duas engines; ECS/microserviços; cobertura 100%; instalador a cada commit; falar tudo; gráfico com informação sem equivalente sonoro.

## Fontes principais

Game Accessibility Guidelines, Xbox Accessibility Guidelines (103/105/106/112), AbleGamers APX, Forza Motorsport Blind Driving Assists, AudioSpeed, Blind Racer, Top Speed, Blindfold Racer, AudioGames.net, Eternal Legend, Audio Games Brasil, BREU, OpenAL Soft, Prism, Tolk, accessible_output2, Speech Dispatcher, pygame-ce, websockets, PyInstaller, agents.md, DORA, Google SWE Book — links ao longo do texto.
