[app]

# Eternal Cart Android - frente separada, sem reescrever o desktop.
# Rode o buildozer a partir desta pasta (android/), depois de montar
# a arvore do APK:  python3 stage_app.py && buildozer android debug
# A fonte NAO e a raiz do repositorio: e staging/app, montada por
# stage_app.py por lista de permissao, cujo main.py e a entrada
# Android. Assim o APK nunca executa o main.py desktop e nunca leva
# testes, receitas, documentos, prints ou run_server.py.
title = Eternal Cart
package.name = eternalcart
package.domain = org.eternalcart

source.dir = staging/app
source.include_exts = py,png,jpg,jpeg,ogg,wav,mp3,json,txt,ttf,otf,glb,obj
# Defesa em profundidade: mesmo se algo cair na arvore montada.
source.exclude_dirs = tests,p4a-recipes,__pycache__
source.exclude_patterns = run_server.py,*.md

# Sem android.entrypoint: essa chave espera a classe Java da Activity
# (padrao org.kivy.android.PythonActivity do bootstrap SDL2), nao um
# modulo Python. A entrada Python e o main.py da raiz da fonte acima.

version = 0.1.0

# Versoes fixadas (correcao 8 da avaliacao da PR #2):
# - CPython 3.14.2 e o caminho do APK; 3.15 e teste separado.
# - pygame vem da receita local (2.6.1 + Cython>=3.1,<4).
# - prismatoid 0.18.4: wheel Android cp314 android_26_arm64_v8a.
#   ATENCAO (teste 29/12/2026): o p4a ja colocou a wheel x86_64 no
#   bundle e o aparelho recusou (EM_X86_64). O empacotamento manual
#   troca o pacote prism pela wheel arm64 e verifica ELF machine
#   183 de todo .so; sem isso, nao afirmar fala Prism.
# - plyer 2.1.0: acelerometro (pyjnius por baixo no Android).
requirements = python3==3.14.2,hostpython3==3.14.2,pygame,sdl2,sdl2_image,sdl2_mixer,sdl2_ttf,prismatoid==0.18.4,plyer==2.1.0,pyjnius
p4a.local_recipes = ./p4a-recipes
p4a.bootstrap = sdl2
# p4a fixado na release relatada funcionando com a receita local.
p4a.branch = v2026.05.09

# Paisagem, como definido para os gestos e a direcao por inclinacao.
orientation = landscape
fullscreen = 1

# Decisao de arquitetura/API: arm64-v8a apenas (aparelhos atuais),
# API minima 26 (Prism exige Android 8+), alvo 34.
android.minapi = 26
android.api = 34
android.ndk = 28c
android.archs = arm64-v8a
# Logs em Documentos/Eternal Cart via MediaStore (API 29+, sem
# permissao); WRITE_EXTERNAL_STORAGE so para API 26-28, caminho direto.
android.permissions = VIBRATE,WRITE_EXTERNAL_STORAGE

# SDK Android oficial do Prism (release ethindp/prism v0.18.4,
# prism-android.zip -> release/prism-release.aar): classes Java,
# libprism.so arm64-v8a e manifesto com PrismInitProvider +
# queries TTS_SERVICE, mesclado no APK. Sem o AAR o backend
# Android do Prism nao inicializa. O AAR tambem traz x86_64, que
# fica fora deste APK arm64.
android.add_aars = libs/prism-release.aar
# Ponte Java do TTS (org.eternalcart.TtsBridge): listener em Java,
# sem proxy PythonJavaClass/classloader na thread de voz.
android.add_src = java

[buildozer]
log_level = 2
warn_on_root = 1
# Build em disco local, nunca em compartilhamento de rede:
# symlinks e venv quebram em CIFS e o build fica lento.
# build_dir = ~/.cache/buildozer-eternal-cart
