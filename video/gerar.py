"""Gera o vídeo de uma curiosidade.
Uso: python gerar.py <pauta.json> <AAAA-MM-DD> [saida.mp4]
"""
import json, os, re, shutil, subprocess, sys, html
from musica import gerar_trilha

AQUI = os.path.dirname(os.path.abspath(__file__))
MODELO = os.path.join(AQUI, "modelo")
TRAB = os.path.join(AQUI, "trabalho")
SAIDA = os.path.join(AQUI, "saida")

D1, DF, D5, D6 = 3.4, 4.2, 3.2, 3.8
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)

def marca(txt, tag):
    t = html.escape(txt)
    return re.sub(r"\*(.+?)\*", lambda m: f"<{tag}>{m.group(1)}</{tag}>" if tag == "b" else f'<span class="hl">{m.group(1)}</span>', t)

def montar(item, numero, pasta):
    fatos = item["fatos"][:3]
    cenas = [["s1", 0, D1]]
    t = D1
    blocos = []
    for k, f in enumerate(fatos):
        sid = f"s{k+2}"
        cenas.append([sid, round(t, 2), DF])
        blocos.append(f'''
  <div id="{sid}" class="cena clip" data-start="{t:.2f}" data-duration="{DF}" data-track-index="2">
    <div class="fantasma">{k+1}</div>
    <div id="{sid}-in" style="display:flex;flex-direction:column;position:relative">
      <div class="num">{k+1:02d} / {len(fatos):02d}</div>
      <div class="destaque" data-t="{t:.2f}" data-fit="330">{html.escape(f["destaque"])}</div>
      <div class="texto" data-fit="420">{marca(f["texto"], "b")}</div>
    </div>
  </div>''')
        t += DF
    t5 = t; cenas.append(["s5", round(t5, 2), D5]); t += D5
    t6 = t; cenas.append(["cta", round(t6, 2), D6]); t += D6
    dur = round(t, 2)
    s = open(os.path.join(AQUI, "modelo.html"), encoding="utf-8").read()
    rep = {
        "{{DUR}}": f"{dur}", "{{D1}}": f"{D1}", "{{T2}}": f"{D1}", "{{T5}}": f"{t5:.2f}", "{{D5}}": f"{D5}",
        "{{T6}}": f"{t6:.2f}", "{{D6}}": f"{D6}", "{{DFONTE}}": f"{t5 - D1:.2f}",
        "{{NUMERO}}": f"{numero}", "{{GANCHO}}": marca(item["gancho"], "hl"),
        "{{PERGUNTA}}": marca(item["pergunta"], "hl"), "{{FONTE}}": html.escape(item.get("fonte", "")),
        "{{FATOS}}": "".join(blocos), "{{CENAS}}": json.dumps(cenas),
    }
    for a, b in rep.items():
        s = s.replace(a, b)
    os.makedirs(pasta, exist_ok=True)
    for nome in ("assets", "hyperframes.json", "meta.json", "package.json"):
        orig = os.path.join(MODELO, nome); dest = os.path.join(pasta, nome)
        if os.path.isdir(orig):
            shutil.copytree(orig, dest, dirs_exist_ok=True)
        elif os.path.exists(orig):
            shutil.copy2(orig, dest)
    open(os.path.join(pasta, "index.html"), "w", encoding="utf-8").write(s)
    return dur, cenas

def renderizar(pasta, saida_mp4, dur, cenas, semente):
    mudo = os.path.join(pasta, "mudo.mp4")
    cmd = "npx --yes hyperframes@0.9.56 render . -o mudo.mp4 --quality high"
    r = subprocess.run(cmd, cwd=pasta, shell=True, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=SEM_JANELA, timeout=900)
    if r.returncode != 0 or not os.path.exists(mudo):
        raise RuntimeError("render falhou:\n" + (r.stdout or "")[-2000:] + (r.stderr or "")[-2000:])
    wav = os.path.join(pasta, "trilha.wav")
    destaques = [c[1] for c in cenas[1:4]]
    gerar_trilha(wav, dur, [(c[1], c[2]) for c in cenas], destaques, semente)
    os.makedirs(os.path.dirname(saida_mp4), exist_ok=True)
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mudo, "-i", wav, "-map", "0:v", "-map", "1:a",
                        "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-r", "30",
                        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", "-movflags", "+faststart", saida_mp4],
                       capture_output=True, text=True, creationflags=SEM_JANELA, timeout=300)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg falhou: " + r.stderr[-1500:])
    return saida_mp4

def gerar_item(item, numero, nome, semente=0):
    """Gera saida/<nome>.mp4 para um item da pauta. Devolve o caminho do mp4."""
    pasta = os.path.join(TRAB, nome)
    if os.path.isdir(pasta):
        shutil.rmtree(pasta, ignore_errors=True)
    dur, cenas = montar(item, numero, pasta)
    saida_mp4 = os.path.join(SAIDA, f"{nome}.mp4")
    renderizar(pasta, saida_mp4, dur, cenas, semente)
    shutil.rmtree(pasta, ignore_errors=True)
    return saida_mp4

if __name__ == "__main__":
    # python gerar.py <fila.json> <id> [numero]  -> gera um item só (teste)
    fila = json.load(open(sys.argv[1], encoding="utf-8"))["itens"]
    item = next(x for x in fila if x["id"] == sys.argv[2])
    print(gerar_item(item, int(sys.argv[3]) if len(sys.argv) > 3 else 0, "teste-" + item["id"], 1))
