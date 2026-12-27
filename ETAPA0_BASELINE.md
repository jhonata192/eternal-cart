# Eternal Cart — Etapa 0: linha de base (harness)

- Base congelada: HEAD `fd692f1` (prints v26 para gráfico/design)
- Alvo: beta gratuito forte (não comercial por ora); 6 pistas / 6 itens; drift-boost e vácuo entram, acessíveis por áudio; corridas de 2-3 min (hoje ~4 min 40 s); normal disputado e vencível pelo jogador treinado.
- Máquina de referência: 4 núcleos x86_64 de entrada (ex.: Ryzen 3 / Core i3 recente), 8 GB, 1024x720 (quadro lógico do jogo); alvo 60 FPS sustentados; frame p95 <= 16,7 ms, p99 <= 25 ms em qualidade média; automático sem cair para o mínimo em cena normal.
- Máquina desta medição: Linux-7.0.0-58-generic-x86_64-with-glibc2.39, Python 3.12.3, 4 CPUs, loadavg [1.07, 1.96, 2.88].

## Simulação (7 oponentes, 3 voltas, dt=0.1, sementes [0, 1, 2, 3])

| Dificuldade/perfil | Corridas | Vitória | Pódio | Último | Tempo mediano | Itens (med.) | Fora da pista (med.) | Freio (med.) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| facil/novato | 12 | 0% | 0% | 25% | 316.1 s | 3.0 | 0.75 s | 35.4 s |
| facil/treinado | 12 | 100% | 100% | 0% | 278.2 s | 4.0 | 0.0 s | 3.0 s |
| facil/especialista | 12 | 100% | 100% | 0% | 277.7 s | 3.0 | 0.0 s | 3.3 s |
| normal/novato | 12 | 0% | 0% | 100% | 316.1 s | 3.0 | 1.0 s | 34.5 s |
| normal/treinado | 12 | 58% | 92% | 0% | 278.3 s | 4.0 | 0.0 s | 3.0 s |
| normal/especialista | 12 | 92% | 92% | 8% | 277.7 s | 3.0 | 0.0 s | 3.3 s |
| dificil/novato | 12 | 0% | 0% | 100% | 314.6 s | 2.5 | 1.4 s | 33.0 s |
| dificil/treinado | 12 | 8% | 67% | 17% | 278.1 s | 3.0 | 0.0 s | 3.2 s |
| dificil/especialista | 12 | 50% | 75% | 17% | 277.9 s | 3.0 | 0.0 s | 3.5 s |

Determinismo (mesma semente 2x): idêntico

## Performance

Abertura até menu: 0.34 s; menu até corrida: 0.69 s; RSS {'before_game': 43.6, 'menu': 52.9, 'race': 58.8, 'after_frames': 207.2}. dummy SDL, sem flip/vsync; total = soma dos componentes cronometrados no mesmo quadro. Valores absolutos de frame são teto sob a carga registrada acima (CPU compartilhada com retestes paralelos): servem para comparar antes/depois na mesma máquina e carga, e o sinal estrutural é o automático resolvendo para o mínimo a 0,3125x com render muito acima do orçamento de 16,7 ms.

| Qualidade | Resolvida | Escala | Frame médio | p50 | p95 | p99 | FPS | Render p95 | Sim p95 | HUD p95 | Áudio p95 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| auto | minimo | 0.3125 | 120.64 ms | 108.45 | 199.73 | 237.34 | 8.3 | 179.96 | 0.66 | 10.91 | 70.24 |
| medium | medium | 1.0 | 156.89 ms | 171.84 | 278.47 | 337.36 | 6.4 | 259.37 | 0.78 | 65.68 | 13.07 |
| high | high | 1.599609375 | 95.96 ms | 94.27 | 168.24 | 191.6 | 10.4 | 159.67 | 0.57 | 2.2 | 1.45 |

## Áudio por cena

Método: ffmpeg ebur128 (BS.1770), asset + ganho de cena; efeito curto com 2 s de silêncio no fim para a janela de medição encher (gate exclui o silêncio).

| Cena | Arquivo | Ganho | Duração | LUFS int. | LUFS curto/moment. máx | Pico | Bandas (dB rel.) |
|---|---|---:|---:|---:|---:|---:|---|
| abertura | music_intro.ogg | 0.57 | 10.69 s | -18.9 | -18.4 | -7.2 dBTP | grave_<250Hz -0.6, medio_250-2kHz -11.9, presenca_2-6kHz -14.9, agudo_>6kHz -14.2 |
| menu | music_intro.ogg | 0.4 | 10.69 s | -22.0 | -21.4 | -10.3 dBTP | grave_<250Hz -0.6, medio_250-2kHz -11.9, presenca_2-6kHz -14.9, agudo_>6kHz -14.2 |
| countdown | countdown.ogg | 1.12 | 0.42 s | -16.2 | -13.7 | -7.0 dBTP | grave_<250Hz -0.4, medio_250-2kHz -11.1, presenca_2-6kHz -23.7, agudo_>6kHz -27.2 |
| corrida_musica | music_race_1.ogg | 0.21 | 73.08 s | -30.1 | -28.5 | -16.0 dBTP | grave_<250Hz -2.7, medio_250-2kHz -6.5, presenca_2-6kHz -9.7, agudo_>6kHz -8.7 |
| corrida_motor | engine_real_loop.ogg | 1.0 | 3.65 s | -11.8 | -11.5 | -8.9 dBTP | grave_<250Hz -1.1, medio_250-2kHz -7.1, presenca_2-6kHz -16.2, agudo_>6kHz -23.2 |
| item_obtido | item_box.ogg | 1.0 | 0.4 s | -13.8 | -11.6 | -7.3 dBTP | grave_<250Hz -43.0, medio_250-2kHz -13.4, presenca_2-6kHz -1.3, agudo_>6kHz -6.8 |
| item_usado | item_used.ogg | 1.0 | 0.32 s | -17.8 | -15.7 | -8.7 dBTP | grave_<250Hz -28.1, medio_250-2kHz -0.0, presenca_2-6kHz -23.3, agudo_>6kHz -41.1 |
| re | reverse_beep.ogg | 1.0 | 0.62 s | -15.3 | -13.6 | -8.7 dBTP | grave_<250Hz -0.3, medio_250-2kHz -11.3, presenca_2-6kHz -25.9, agudo_>6kHz -33.0 |
| curva | curve.ogg | 1.0 | 0.2 s | -18.2 | -15.5 | -8.2 dBTP | grave_<250Hz -28.8, medio_250-2kHz -0.1, presenca_2-6kHz -16.1, agudo_>6kHz -31.0 |
| escudo | shield.ogg | 1.0 | 0.7 s | -15.4 | -11.8 | -8.0 dBTP | grave_<250Hz -2.7, medio_250-2kHz -3.7, presenca_2-6kHz -14.4, agudo_>6kHz -36.8 |
| oleo | oil.ogg | 1.0 | 0.8 s | -15.3 | -14.4 | -8.4 dBTP | grave_<250Hz -8.8, medio_250-2kHz -0.8, presenca_2-6kHz -17.1, agudo_>6kHz -16.6 |
| fim | finish.ogg | 1.0 | 1.75 s | -13.4 | -15.4 | -8.1 dBTP | grave_<250Hz -29.0, medio_250-2kHz -0.3, presenca_2-6kHz -13.0, agudo_>6kHz -17.0 |

