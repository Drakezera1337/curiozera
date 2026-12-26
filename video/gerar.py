"""Gera o vídeo narrado de uma curiosidade.

Item da pauta (pauta/fila.json):
  {"id", "gancho", "pergunta", "fonte", "tags",
   "cenas": [ {"fala": "texto narrado", "imagens": ["a.jpg", "b.jpg"], "destaque": "...", "texto": "..."},
              {"fala": "...", "grafico": {"titulo": "...", "sub": "...", "unidade": "mi",
                                          "barras": [["PS2", 160], ["Xbox", 24]]}, "texto": "..."} ]}
  A 1ª cena é a abertura (mostra o gancho); a última é a pergunta + chamada final.
  Fotos em pauta/imagens/<id>/ com os créditos em creditos.json.  *palavra* = destaque amarelo.

Uso de teste: python gerar.py <fila.json> <id> [numero]   -> saida/teste-<id>.mp4
"""
import json, os, re, shutil, subprocess, sys, html
from PIL import Image, ImageFilter, ImageEnhance
from musica import gerar_trilha
from voz import falar

AQUI = os.path.dirname(os.path.abspath(__file__))
MODELO = os.path.join(AQUI, "modelo")
TRAB = os.path.join(AQUI, "trabalho")
SAIDA = os.path.join(AQUI, "saida")
IMAGENS = os.path.join(AQUI, "..", "pauta", "imagens")
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FOLGA = 0.12          # silêncio depois de cada fala (ritmo rápido)
FINAL = 0.9           # respiro no fim, para dar tempo de comentar
CARD = (1080, 1920)     # a foto cobre a tela inteira
PLANO = 2.4           # segundos por imagem
# (zoom inicial, zoom final, origem do zoom)
# altura do assunto na foto (0 = topo, 1 = pé), para as que não têm o assunto no meio
FOCO = {f: 0.74 for f in ("loja1.jpg", "loja2.jpg", "loja3.jpg", "uncharted.jpg", "ragnarok.jpg", "ragnarok_disco.jpg")}
ENQUADRES = [(1.0, 1.09, "50% 40%"), (1.42, 1.3, "50% 36%"), (1.22, 1.34, "42% 42%"), (1.5, 1.4, "58% 38%")]


def marca(txt, tag="hl"):
    t = html.escape(txt or "")
    if tag == "b":
        return re.sub(r"\*(.+?)\*", r"<b>\1</b>", t)
    return re.sub(r"\*(.+?)\*", r'<span class="hl">\1</span>', t)


def preparar_card(origem, destino):
    """Foto grande, de ponta a ponta. Corta um pouco dos lados; o que faltar é a própria foto desfocada."""
    im = Image.open(origem).convert("RGB")
    W, H = int(CARD[0] * 1.35), int(CARD[1] * 1.35)
    encher, caber = max(W / im.width, H / im.height), min(W / im.width, H / im.height)
    # foto de produto em fundo liso (ex.: branco): inteira, completada com a própria cor do fundo
    px = im.resize((64, 64))
    borda = [px.getpixel((x, y)) for x in range(64) for y in (0, 63)] + [px.getpixel((x, y)) for y in range(64) for x in (0, 63)]
    media = tuple(sorted(c[k] for c in borda)[len(borda) // 2] for k in range(3))
    iguais = sum(max(abs(c[k] - media[k]) for k in range(3)) < 18 for c in borda) / len(borda)
    if iguais > 0.8:
        fundo, esc = Image.new("RGB", (W, H), media), min(caber * 0.92, H * 0.48 / im.height)
    else:
        esc = min(encher, max(W / im.width, min(H * 0.52 / im.height, caber * 1.35)))   # preenche a largura
        fundo = im.resize((int(im.width * encher) + 1, int(im.height * encher) + 1), Image.LANCZOS)
        x, y = (fundo.width - W) // 2, (fundo.height - H) // 2
        fundo = fundo.crop((x, y, x + W, y + H)).filter(ImageFilter.GaussianBlur(45))
        fundo = ImageEnhance.Brightness(fundo).enhance(0.6)
    f = im.resize((int(im.width * esc) + 1, int(im.height * esc) + 1), Image.LANCZOS)
    # o assunto da foto vai para o meio da área livre (entre o cabeçalho e os textos); bordas esfumadas
    foco = FOCO.get(os.path.basename(origem), 0.5)
    y = int(H * 0.385 - f.height * foco)
    if f.height > H * 0.77:
        y = min(0, y)
    masc = Image.new("L", f.size, 255)
    if f.height < H:
        borda_y = int(H * 0.035)
        masc = Image.new("L", f.size, 0)
        masc.paste(255, (0, borda_y, f.width, f.height - borda_y))
        masc = masc.filter(ImageFilter.GaussianBlur(borda_y * 0.45))
    fundo.paste(f, ((W - f.width) // 2, y), masc)
    fundo.save(destino, quality=90)


def fotos_da_cena(c):
    return c.get("imagens") or ([c["imagem"]] if c.get("imagem") else [])


def planos(c, usos):
    """Troca de imagem a cada ~2,5 s. Foto que volta aparece em outro enquadramento (mais perto)."""
    fotos = fotos_da_cena(c)
    n = max(len(fotos), round(c["_d"] / PLANO)) if fotos else 0
    saida = []
    for k in range(n):
        f = fotos[k % len(fotos)]
        usos[f] = usos.get(f, 0) + 1
        saida.append((f, ENQUADRES[(usos[f] - 1) % len(ENQUADRES)], c["_t"] + c["_d"] * k / n, c["_d"] / n))
    return saida


def html_cena(i, n, c, item, creditos, usos):
    cid = f"c{i}"
    partes = [f'<div id="{cid}" class="cena clip" data-start="{c["_t"]:.2f}" data-duration="{c["_d"]:.2f}" data-track-index="2">']
    if fotos_da_cena(c):
        partes.append('<div class="card">')
        for f, (z0, z1, origem), t, d in planos(c, usos):
            cred = creditos.get(f, "")
            partes.append(f'<div class="foto" data-t="{t:.2f}" data-d="{d:.2f}" data-z0="{z0}" data-z1="{z1}" data-o="{origem}">'
                          f'<img src="assets/img/{html.escape(f)}" alt="">'
                          + (f'<div class="credito">{html.escape(cred)}</div>' if cred else "") + "</div>")
        partes.append(f'<div class="sombra{" forte" if c.get("grafico") else ""}"></div></div>')
    if c.get("grafico"):   # o gráfico fica por cima das fotos, escurecidas
        g = c["grafico"]
        mx = max(v for _, v in g["barras"])
        linhas = []
        for k, (rot, v) in enumerate(g["barras"]):
            pct = v / mx * 70
            linhas.append(f'<div class="gl{" top" if v == mx else ""}" data-v="{v}" data-p="{pct:.1f}" data-u="{html.escape(g.get("unidade", ""))}">'
                          f'<div class="rot">{html.escape(rot)}</div><div class="trilho"><div class="bar" style="width:{pct:.1f}%"></div>'
                          f'<div class="val">0</div></div></div>')
        partes.append(f'<div class="graf"><h3>{marca(g["titulo"])}</h3><div class="sub">{html.escape(g.get("sub", ""))}</div>'
                      f'<div class="linhas">{"".join(linhas)}</div></div>')
    if i == 0:   # abertura: a frase principal, enorme, no meio da tela nos 2 primeiros segundos
        partes.append(f'<div class="abre"><div class="abre-t" data-fit="860">{marca(item["gancho"])}</div></div>')
    partes.append('<div class="baixo">')
    if i == 0:
        partes.append(f'<div class="titulo" data-fit="250">{marca(item["gancho"])}</div>')
    elif i == n - 1:
        partes.append(f'<div class="titulo" data-fit="170">{marca(item["pergunta"])}</div>')
        partes.append('<div class="comenta">Comenta aí 👇 e siga o Checkpoint Fatos</div>')
    else:
        if c.get("destaque"):
            partes.append(f'<div class="linha-num"><div class="destaque" data-fit="120">{html.escape(c["destaque"])}</div></div>')
        if c.get("texto"):
            partes.append(f'<div class="texto" data-fit="{140 if c.get("destaque") else 250}">{marca(c["texto"], "b")}</div>')
    partes.append("</div>")
    partes.append("</div>")
    return "\n".join(partes)


def grupos_legenda(fala, palavras, max_chars=24):
    """Junta as palavras faladas em blocos curtos (1-2 linhas), quebrando na pontuação.
    Usa a grafia do roteiro (acentos, maiúsculas) e o tempo vindo da voz."""
    escritas = re.sub(r"\*", "", fala).split()
    if len(escritas) == len(palavras):  # mesma contagem: troca pela grafia do roteiro (com pontuação)
        palavras = [dict(w, p=e) for w, e in zip(palavras, escritas)]
    grupos, atual = [], []
    for w in palavras:
        if atual and len(" ".join(x["p"] for x in atual + [w])) > max_chars:
            grupos.append(atual)
            atual = []
        atual.append(w)
        if re.search(r"[.!?;:,]$", w["p"]) and len(" ".join(x["p"] for x in atual)) >= 10:
            grupos.append(atual)
            atual = []
    if atual:
        grupos.append(atual)
    return grupos


def html_legendas(cenas):
    """Legenda palavra por palavra (Archivo/Manrope), embaixo do texto da cena."""
    blocos = []
    k = 0
    for i, c in enumerate(cenas):
        arq = c["_voz"] + ".palavras.json"
        if not os.path.exists(arq):
            continue
        palavras = json.load(open(arq, encoding="utf-8"))
        base = c["_t"] + 0.15
        fim_cena = c["_t"] + c["_d"]
        grupos = grupos_legenda(c["fala"], palavras)
        for g, ws in enumerate(grupos):
            ini = base + ws[0]["t"] - 0.05
            prox = base + grupos[g + 1][0]["t"] - 0.05 if g + 1 < len(grupos) else min(fim_cena - 0.3, base + ws[-1]["t"] + ws[-1]["d"] + 0.5)
            dur = max(0.2, prox - ini)
            spans = "".join(f'<span data-t="{base + w["t"]:.3f}">{html.escape(w["p"])}</span> ' for w in ws)
            blocos.append(f'<div id="lg{k}" class="leg clip" data-start="{ini:.2f}" data-duration="{dur:.2f}" data-track-index="6">'
                          f'<div class="leg-in">{spans.strip()}</div></div>')
            k += 1
    return "\n".join(blocos)


def montar(item, numero, pasta):
    os.makedirs(os.path.join(pasta, "assets", "img"), exist_ok=True)
    for nome in ("assets", "hyperframes.json", "meta.json", "package.json"):
        orig, dest = os.path.join(MODELO, nome), os.path.join(pasta, nome)
        if os.path.isdir(orig):
            shutil.copytree(orig, dest, dirs_exist_ok=True)
        elif os.path.exists(orig):
            shutil.copy2(orig, dest)
    pimg = os.path.join(IMAGENS, item["id"])
    cred_arq = os.path.join(pimg, "creditos.json")
    creditos = json.load(open(cred_arq, encoding="utf-8")) if os.path.exists(cred_arq) else {}
    cenas = item["cenas"]
    # narração: um arquivo por cena; a cena dura a fala + folga
    t = 0.0
    for i, c in enumerate(cenas):
        mp3 = os.path.join(pasta, f"voz{i}.mp3")
        d = falar(c["fala"], mp3)
        c["_voz"], c["_vd"], c["_t"] = mp3, d, t
        c["_d"] = round(d + FOLGA + (FINAL if i == len(cenas) - 1 else 0), 2)
        t += c["_d"]
        for f in fotos_da_cena(c):
            destino = os.path.join(pasta, "assets", "img", f)
            if not os.path.exists(destino):
                preparar_card(os.path.join(pimg, f), destino)
    dur = round(t, 2)
    n = len(cenas)
    nb = n
    usos = {}
    s = open(os.path.join(AQUI, "modelo.html"), encoding="utf-8").read()
    rep = {
        "{{DUR}}": f"{dur}", "{{NUMERO}}": str(numero), "{{NBARRAS}}": str(nb),
        "{{BARRAS}}": "".join(f'<div class="barra"><i id="b{k+1}"></i></div>' for k in range(nb)),
        "{{CENAS_HTML}}": "\n".join(html_cena(i, n, c, item, creditos, usos) for i, c in enumerate(cenas)),
        "{{LEGENDAS}}": html_legendas(cenas),
        "{{CENAS}}": json.dumps([{"id": f"c{i}", "t": c["_t"], "d": c["_d"]}
                                 for i, c in enumerate(cenas)]),
    }
    for a, b in rep.items():
        s = s.replace(a, b)
    open(os.path.join(pasta, "index.html"), "w", encoding="utf-8").write(s)
    return dur, cenas


def renderizar(pasta, saida_mp4, dur, cenas, semente):
    mudo = os.path.join(pasta, "mudo.mp4")
    r = subprocess.run("npx --yes hyperframes@0.9.56 render . -o mudo.mp4 --quality high", cwd=pasta, shell=True,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=SEM_JANELA, timeout=1200)
    if r.returncode != 0 or not os.path.exists(mudo):
        raise RuntimeError("render falhou:\n" + (r.stdout or "")[-2000:] + (r.stderr or "")[-2000:])
    trilha = os.path.join(pasta, "trilha.wav")
    destaques = [c["_t"] for c in cenas[1:-1] if c.get("destaque")]
    gerar_trilha(trilha, dur, [(c["_t"], c["_d"]) for c in cenas], destaques, semente)
    # voz: cada fala no início da sua cena (+0,15 s); trilha baixa por baixo da voz
    entradas, filtros = ["-i", mudo, "-i", trilha], []
    for i, c in enumerate(cenas):
        entradas += ["-i", c["_voz"]]
        ms = int((c["_t"] + 0.15) * 1000)
        filtros.append(f"[{i+2}:a]aresample=48000,adelay={ms}|{ms},apad[v{i}]")
    vozes = "".join(f"[v{i}]" for i in range(len(cenas)))
    filtros.append(f"{vozes}amix=inputs={len(cenas)}:normalize=0,atrim=0:{dur},"
                   f"highpass=f=70,acompressor=threshold=-18dB:ratio=3:attack=5:release=120,volume=1.6[voz]")
    filtros.append(f"[1:a]volume=0.20[mus]")
    filtros.append(f"[voz][mus]amix=inputs=2:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]")
    os.makedirs(os.path.dirname(saida_mp4), exist_ok=True)
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *entradas, "-filter_complex", ";".join(filtros),
                        "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
                        "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                        "-t", f"{dur}", "-movflags", "+faststart", saida_mp4],
                       capture_output=True, text=True, creationflags=SEM_JANELA, timeout=600)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg falhou: " + r.stderr[-1500:])
    return saida_mp4


def gerar_item(item, numero, nome, semente=0):
    """Gera saida/<nome>.mp4 para um item da pauta. Devolve o caminho do mp4."""
    item = json.loads(json.dumps(item))  # cópia (as cenas ganham campos internos)
    pasta = os.path.join(TRAB, nome)
    if os.path.isdir(pasta):
        shutil.rmtree(pasta, ignore_errors=True)
    dur, cenas = montar(item, numero, pasta)
    saida_mp4 = os.path.join(SAIDA, f"{nome}.mp4")
    renderizar(pasta, saida_mp4, dur, cenas, semente)
    shutil.rmtree(pasta, ignore_errors=True)
    return saida_mp4


if __name__ == "__main__":
    fila = json.load(open(sys.argv[1], encoding="utf-8"))["itens"]
    item = next(x for x in fila if x["id"] == sys.argv[2])
    print(gerar_item(item, int(sys.argv[3]) if len(sys.argv) > 3 else 0, "teste-" + item["id"], 1))
