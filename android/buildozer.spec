[app]

# Eternal Cart Android - frente separada, sem reescrever o desktop.
# Este spec mora em android/; a fonte do app e a raiz do repositorio,
# para o APK levar kart_acessivel/, assets/ e android/ juntos.
title = Eternal Cart
package.name = eternalcart
package.domain = org.eternalcart

source.dir = ..
source.include_exts = py,png,jpg,kv,atlas,json,txt,md,wav,ogg,mp3
source.exclude_dirs = tests,tools,prints-etapa4,prints-v12,prints-v13,prints-v14,prints-v15,prints-v16,prints-v17,prints-v18,prints-v19,prints-v20,prints-v21,prints-v22,prints-v23,prints-v24,prints-v25,prints-v26,.git,.github
# Ponto de entrada Android (nao o main.py desktop da raiz).
# O p4a executa main.py da raiz da fonte; a ligacao final deste
# arquivo como entrada do APK e confirmada no primeiro build.
android.entrypoint = android.main

version = 0.1.0

# Python 3.14 e o caminho do APK; 3.15 e teste separado.
# pygame vem da receita local em p4a-recipes/ (2.6.1 + Cython>=3.1).
requirements = python3==3.14.2,hostpython3==3.14.2,pygame,sdl2,sdl2_image,sdl2_mixer,sdl2_ttf
p4a.local_recipes = ./p4a-recipes
p4a.bootstrap = sdl2

# Paisagem, como definido para os gestos e a direcao por inclinacao.
orientation = landscape
fullscreen = 1

# Prism no Android exige Android 8 / API 26 ou superior.
android.minapi = 26
android.api = 34
android.ndk = 28c
android.archs = arm64-v8a
android.permissions = VIBRATE

# A biblioteca do Prism (arquivo Android com manifesto mesclado)
# entra nesta lista quando o artefato for vendorizado; ate la a
# camada de fala usa o fallback e o app continua abrindo.
# android.add_aars = libs/prism.aar

[buildozer]
log_level = 2
warn_on_root = 1
# Build em disco local, nunca em compartilhamento de rede:
# symlinks e venv quebram em CIFS e o build fica lento.
# build_dir = ~/.cache/buildozer-eternal-cart
