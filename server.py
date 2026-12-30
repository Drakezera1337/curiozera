"""
Curiozera - servidor local (PC).

Todo dia gera o video de curiosidade de games do Checkpoint Fatos, avisa o celular (Web Push)
para aprovar e, aprovado, publica como Reels no Instagram (@checkpointfatos) no horario marcado.

  pauta/fila.json  -> curiosidades na ordem (o Claude escreve a pauta do mes)
  video/gerar.py   -> monta o video (HyperFrames + trilha sintetizada)
  GitHub Pages     -> app do celular + video publico (o Instagram baixa o video de um link)
  Gist secreto     -> curiozera.json (PC -> celular), decisoes.json e push.json (celular -> PC)

Rode:  python server.py   (pywebpush em .vendor/, chave privada em push_vapid.pem, segredos em dados.json)
"""
import base64
import json
import os
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("CURIOZERA_PORT", "8813"))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DADOS = os.path.join(BASE_DIR, "dados.json")
FILA = os.path.join(BASE_DIR, "pauta", "fila.json")
PUSH_PEM = os.path.join(BASE_DIR, "push_vapid.pem")
PUSH_CONTATO = "mailto:276884055+Drakezera1337@users.noreply.github.com"
SITE_PUBLICO = "https://drakezera1337.github.io/curiozera/"
REPO = "Drakezera1337/curiozera"
GIST_API = "https://api.github.com/gists"
GIST_DESCRICAO = "Curiozera - curiosidade do dia"
IG_API = "https://graph.instagram.com/v23.0"
FB_API = "https://graph.facebook.com/v23.0"
IG_CONTA_ID = "17841461133131451"  # @checkpointfatos (login unificado nao lista a conta pelo /me)   # tokens EAA (login unificado / login do Facebook)

HORA_VESPERA = "21:00"      # a noite gera o video do dia seguinte
HORA_GERAR = "08:00"        # reserva: se nao gerou na vespera, gera o do dia a partir deste horario
HORA_LEMBRETE = "11:30"     # ainda sem resposta: lembra no celular
HORA_POSTAR = "12:00"       # aprovado: publica a partir deste horario
HORA_LIMITE = "22:00"       # depois disso nao gera nem publica o do dia
DIAS_GUARDAR_VIDEO = 3      # apaga do GitHub os videos postados ha mais dias que isso

sys.path.insert(0, os.path.join(BASE_DIR, "video"))
_lock = threading.RLock()
_gist = threading.Lock()
_acordar = threading.Event()
_webpush = None


# ---------------------------------------------------------------- dados locais (fora do git)
def ler_dados():
    try:
        with open(DADOS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def gravar_dados(d):
    tmp = DADOS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DADOS)


def mudar(fn):
    with _lock:
        d = ler_dados()
        r = fn(d)
        gravar_dados(d)
        return r


def hoje():
    return datetime.now().strftime("%Y-%m-%d")


def agora_hm():
    return datetime.now().strftime("%H:%M")


def ler_fila():
    with open(FILA, encoding="utf-8") as f:
        return json.load(f)["itens"]


def proximo_item(d, evitar=()):
    usados = set(d.get("usados", [])) | set(evitar)
    for it in ler_fila():
        if it["id"] not in usados:
            return it
    return None


def restantes(d):
    usados = set(d.get("usados", []))
    return sum(1 for it in ler_fila() if it["id"] not in usados)


def sem_marca(t):
    return (t or "").replace("*", "")


def legenda(item):
    linhas = [f"🎮 {sem_marca(item['gancho'])}", ""]
    for c in item["cenas"][1:-1]:
        if c.get("texto"):
            d = f"{c['destaque']}: " if c.get("destaque") else ""
            linhas.append(f"▪️ {d}{sem_marca(c['texto'])}")
    linhas += ["", f"💬 {sem_marca(item['pergunta'])}", "",
               "Siga o @checkpointfatos: um fato de game por dia!", ""]
    if item.get("fonte"):
        linhas.append(f"Fonte: {item['fonte']}")
    linhas.append("Fotos: Wikimedia Commons (autores e licenças no vídeo)")
    linhas.append("")
    linhas.append(f"#checkpointfatos #curiosidadesgames #games #gamer #videogame {item.get('tags', '')}".strip())
    return "\n".join(linhas)


def titulo_youtube(item):
    """Título do Shorts (até 100 caracteres)."""
    t = sem_marca(item["gancho"]).rstrip(".!")
    return (t[:88] + " #shorts") if len(t) <= 88 else (t[:85] + "… #shorts")


# ---------------------------------------------------------------- GitHub (Gist + repositorio publico)
def github(url, token, method="GET", corpo=None):
    req = urllib.request.Request(
        url, method=method, data=json.dumps(corpo).encode() if corpo is not None else None,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json", "User-Agent": "Curiozera"})
    with urllib.request.urlopen(req, timeout=120) as res:
        txt = res.read()
        return json.loads(txt) if txt else {}


def token_gh():
    return ler_dados().get("github_token")


def gist_request(method="GET", corpo=None):
    d = ler_dados()
    return github(f"{GIST_API}/{d['gist_id']}", d["github_token"], method, corpo)


def conectar_github(token):
    """Confere o token, acha/cria o Gist secreto e confere o repositorio do site."""
    lista = github(f"{GIST_API}?per_page=100", token)
    existente = next((g for g in lista if g.get("description") == GIST_DESCRICAO), None)
    if existente:
        gid = existente["id"]
    else:
        gid = github(GIST_API, token, "POST", {
            "description": GIST_DESCRICAO, "public": False,
            "files": {"curiozera.json": {"content": "{}"}, "push.json": {"content": "[]"},
                      "decisoes.json": {"content": "{}"}}})["id"]
    try:
        github(f"https://api.github.com/repos/{REPO}", token)
        repo_ok = True
    except urllib.error.HTTPError:
        repo_ok = False

    def f(d):
        d["github_token"] = token
        d["gist_id"] = gid
    mudar(f)
    _acordar.set()
    return gid, repo_ok


def json_do_arquivo(arquivos, nome, padrao):
    arq = arquivos.get(nome)
    if not arq:
        return padrao
    conteudo = arq.get("content") or ""
    if arq.get("truncated") and arq.get("raw_url"):
        with urllib.request.urlopen(arq["raw_url"], timeout=30) as r:
            conteudo = r.read().decode("utf-8")
    try:
        return json.loads(conteudo) if conteudo else padrao
    except ValueError:
        return padrao


def subir_video(caminho, nome):
    """Sobe videos/<nome>.mp4 no repositorio do site (GitHub Pages) e devolve o link publico."""
    token = token_gh()
    with open(caminho, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    url = f"https://api.github.com/repos/{REPO}/contents/videos/{nome}.mp4"
    corpo = {"message": f"video {nome}", "content": b64}
    try:
        atual = github(url, token)
        corpo["sha"] = atual["sha"]
    except urllib.error.HTTPError:
        pass
    github(url, token, "PUT", corpo)
    return f"{SITE_PUBLICO}videos/{nome}.mp4"


def apagar_video(nome):
    token = token_gh()
    url = f"https://api.github.com/repos/{REPO}/contents/videos/{nome}.mp4"
    try:
        atual = github(url, token)
        github(url, token, "DELETE", {"message": f"apaga video {nome}", "sha": atual["sha"]})
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise


def link_no_ar(url, espera_max=600, tamanho=None):
    """O GitHub Pages demora um pouco para publicar: espera o link responder (com o arquivo novo, se já havia um)."""
    fim = time.time() + espera_max
    while time.time() < fim:
        try:
            req = urllib.request.Request(url + f"?t={int(time.time())}", method="HEAD",
                                         headers={"User-Agent": "Curiozera"})
            with urllib.request.urlopen(req, timeout=30) as r:
                if r.status == 200 and (tamanho is None or r.headers.get("Content-Length") == str(tamanho)):
                    return True
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(15)
    return False


# ---------------------------------------------------------------- Web Push
def carregar_webpush():
    global _webpush
    if _webpush is None:
        vendor = os.path.join(BASE_DIR, ".vendor")
        if vendor not in sys.path:
            sys.path.insert(0, vendor)
        try:
            from pywebpush import WebPushException, webpush
            _webpush = (webpush, WebPushException)
        except ImportError as exc:
            print(f"[push] desligado: pywebpush nao encontrado em .vendor ({exc})")
            _webpush = False
    return _webpush or None


def enviar_push(payload, inscricoes=None):
    lib = carregar_webpush()
    d = ler_dados()
    if inscricoes is None:
        inscricoes = list(d.get("push_celulares", [])) + list(d.get("push_pc", []))
    if not lib or not inscricoes or not os.path.exists(PUSH_PEM):
        return 0
    webpush, WebPushException = lib
    mortos, ok = [], 0
    for insc in inscricoes:
        try:
            webpush(subscription_info={"endpoint": insc["endpoint"], "keys": insc["keys"]},
                    data=json.dumps(payload, ensure_ascii=False), vapid_private_key=PUSH_PEM,
                    vapid_claims={"sub": PUSH_CONTATO}, ttl=6 * 3600, timeout=15,
                    headers={"Urgency": "high"})
            ok += 1
        except WebPushException as exc:
            if getattr(exc.response, "status_code", None) in (404, 410):
                mortos.append(insc["endpoint"])
            print(f"[push] {insc.get('aparelho', '?')}: {exc}")
        except (KeyError, TypeError) as exc:
            print(f"[push] inscricao invalida: {exc}")
    if mortos:
        def f(dd):
            dd["push_pc"] = [i for i in dd.get("push_pc", []) if i["endpoint"] not in mortos]
            dd["push_celulares"] = [i for i in dd.get("push_celulares", []) if i["endpoint"] not in mortos]
            return dd["push_celulares"]
        vivos = mudar(f)
        if ler_dados().get("gist_id"):
            try:
                gist_request("PATCH", {"files": {"push.json": {"content": json.dumps(vivos, indent=1)}}})
            except Exception as exc:  # noqa: BLE001
                print(f"[push] nao consegui limpar push.json: {exc}")
    return ok


def avisar(titulo, corpo, tag="curiozera", acoes=False, data=None):
    payload = {"title": titulo, "body": corpo, "tag": tag, "acoes": acoes, "data": data or hoje()}
    n = enviar_push(payload)
    print(f"[push] '{titulo}' -> {n} aparelho(s)")
    return n


# ---------------------------------------------------------------- Instagram (API com login do Instagram)
def ig(caminho, params=None, method="GET"):
    d = ler_dados()
    params = dict(params or {})
    params["access_token"] = d.get("ig_token", "")
    base = FB_API if params["access_token"].startswith("EAA") else IG_API
    if method == "GET":
        req = urllib.request.Request(f"{base}/{caminho}?{urllib.parse.urlencode(params)}")
    else:
        req = urllib.request.Request(f"{base}/{caminho}", method=method,
                                     data=urllib.parse.urlencode(params).encode())
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as exc:
        corpo = exc.read().decode("utf-8", "replace")
        try:
            msg = json.loads(corpo)["error"]["message"]
        except (ValueError, KeyError):
            msg = corpo[:300]
        raise RuntimeError(f"Instagram: {msg}") from None


def conectar_instagram(token):
    token = token.strip()

    def f(d):
        d["ig_token"] = token
    mudar(f)
    if token.startswith("EAA"):
        eu = None
        try:  # login unificado: o proprio token ja e da conta do Instagram
            r = ig("me", {"fields": "id,username"})
            if r.get("username"):
                eu = {"user_id": r["id"], "username": r["username"]}
        except RuntimeError as exc:
            print(f"[ig] me (EAA): {exc}")
        if not eu:  # login unificado: acessa a conta direto pelo ID
            try:
                r = ig(IG_CONTA_ID, {"fields": "id,username"})
                eu = {"user_id": r["id"], "username": r.get("username")}
            except RuntimeError as exc:
                print(f"[ig] conta por ID: {exc}")
        if not eu:  # login do Facebook: conta do Instagram ligada a uma pagina
            contas = [p["instagram_business_account"] for p in
                      ig("me/accounts", {"fields": "instagram_business_account{id,username}"}).get("data", [])
                      if p.get("instagram_business_account")]
            if not contas:
                raise RuntimeError("Esse token não dá acesso a nenhuma conta do Instagram.")
            c = next((c for c in contas if c.get("username") == "checkpointfatos"), contas[0])
            eu = {"user_id": c["id"], "username": c.get("username")}
    else:
        eu = ig("me", {"fields": "user_id,username"})

    def g(d):
        d["ig_user_id"] = eu["user_id"]
        d["ig_usuario"] = eu.get("username")
        d["ig_renovado"] = time.time()
    mudar(g)
    print(f"[ig] conectado: @{eu.get('username')} ({'EAA' if token.startswith('EAA') else 'IGAA'})")
    return eu.get("username")


def renovar_token_ig():
    d = ler_dados()
    if not d.get("ig_token") or d["ig_token"].startswith("EAA") or time.time() - d.get("ig_renovado", 0) < 6 * 86400:
        return
    try:
        req = urllib.request.Request("https://graph.instagram.com/refresh_access_token?" + urllib.parse.urlencode(
            {"grant_type": "ig_refresh_token", "access_token": d["ig_token"]}))
        with urllib.request.urlopen(req, timeout=60) as r:
            novo = json.loads(r.read())["access_token"]

        def f(dd):
            dd["ig_token"] = novo
            dd["ig_renovado"] = time.time()
        mudar(f)
        print("[ig] token renovado")
    except Exception as exc:  # noqa: BLE001
        print(f"[ig] nao renovou o token: {exc}")


def publicar_reels(video_url, texto):
    uid = ler_dados()["ig_user_id"]
    cont = ig(f"{uid}/media", {"media_type": "REELS", "video_url": video_url, "caption": texto,
                               "share_to_feed": "true"}, "POST")["id"]
    for _ in range(60):  # ate 10 min processando
        time.sleep(10)
        st = ig(cont, {"fields": "status_code,status"})
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram recusou o video: {st.get('status')}")
    else:
        raise RuntimeError("Instagram demorou demais para processar o video")
    mid = ig(f"{uid}/media_publish", {"creation_id": cont}, "POST")["id"]
    try:
        link = ig(mid, {"fields": "permalink"}).get("permalink")
    except Exception:  # noqa: BLE001
        link = None
    return mid, link


# ---------------------------------------------------------------- o dia
def dia(d, data=None):
    return d.setdefault("dias", {}).setdefault(data or hoje(), {})


def registrar(data, **campos):
    def f(d):
        dia(d, data).update(campos)
    mudar(f)
    publicar_gist()


def gerar_do_dia(data, evitar=()):
    from gerar import gerar_item
    d = ler_dados()
    # outros dias ja gerados e ainda nao postados: nao repete o tema e conta o numero
    pend = {k: i for k, i in d.get("dias", {}).items()
            if k != data and k >= hoje() and i.get("id")
            and i.get("status") in ("gerando", "subindo", "aguardando", "aprovado", "postando", "trocando")}
    item = proximo_item(d, set(evitar) | {i["id"] for i in pend.values()})
    if not item:
        registrar(data, status="sem_pauta")
        avisar("Curiozera: pauta acabou", "Peça ao Claude a pauta do próximo mês.", tag="pauta")
        return
    numero = d.get("numero", 1) + sum(1 for k in pend if k < data)
    antes = d.get("dias", {}).get(data, {})
    reaproveitar = (antes.get("id") == item["id"] and antes.get("numero") == numero
                    and antes.get("mp4") and os.path.isfile(antes["mp4"]))
    registrar(data, status="gerando", id=item["id"], gancho=sem_marca(item["gancho"]), numero=numero,
              legenda=legenda(item), titulo_yt=titulo_youtube(item), erro=None, textos={}, redes={})
    print(f"[dia {data}] gerando '{item['id']}' (#{numero})")
    try:
        if reaproveitar:  # o render ja deu certo antes; so o envio falhou
            mp4 = antes["mp4"]
            print(f"[dia {data}] reaproveitando {mp4}")
        else:
            mp4 = gerar_item(item, numero, data, semente=int(data.replace("-", "")))
        registrar(data, status="subindo", mp4=mp4)
        url = subir_video(mp4, data)
        if not link_no_ar(url, tamanho=os.path.getsize(mp4)):
            raise RuntimeError("o GitHub Pages nao publicou o video em 10 min")
        registrar(data, status="aguardando", video=url, gerado_em=time.time())
        avisar("🎮 Curiosidade de " + ("hoje" if data == hoje() else "amanhã") + " pronta", f"#{numero} · {sem_marca(item['gancho'])}\nToque para ver e aprovar.",
               tag=f"dia-{data}", acoes=True, data=data)
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        registrar(data, status="erro", erro=str(exc)[:500], erro_em=time.time(),
                  tentativas=dia(ler_dados(), data).get("tentativas", 0) + 1)
        avisar("⚠️ Curiozera: erro ao gerar", str(exc)[:150], tag="erro")


def postar_do_dia(data):
    d = ler_dados()
    info = dia(d, data)
    registrar(data, status="postando")
    try:
        mid, link = publicar_reels(info["video"], info["legenda"])

        def f(dd):
            di = dia(dd, data)
            di.update(status="postado", media_id=mid, link=link, postado_em=time.time())
            dd.setdefault("usados", []).append(di["id"])
            dd["numero"] = dd.get("numero", 1) + 1
        mudar(f)
        publicar_gist()
        avisar("✅ Postado no Instagram", info.get("gancho", ""), tag=f"dia-{data}")
        if restantes(ler_dados()) <= 5:
            avisar("Curiozera: pauta acabando", f"Só {restantes(ler_dados())} curiosidades na fila. Peça a próxima pauta ao Claude.",
                   tag="pauta")
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        registrar(data, status="erro_post", erro=str(exc)[:500])
        avisar("⚠️ Curiozera: não postou", str(exc)[:150], tag="erro")


# ---------------------------------------------------------------- YouTube e TikTok (robo.py, no Firefox do checkpointfatos)
REDES = {"youtube": "YouTube", "tiktok": "TikTok"}
_robo = threading.Lock()      # um envio de cada vez


def rodar_robo(acao, rede, job=None):
    """Roda o robo.py num processo separado e devolve o resultado dele."""
    import subprocess
    pasta = os.path.join(BASE_DIR, ".robo")
    os.makedirs(pasta, exist_ok=True)
    cmd = [os.path.join(os.path.dirname(sys.executable), "python.exe"), "-X", "utf8", os.path.join(BASE_DIR, "robo.py"), acao, rede]
    if job:
        arq = os.path.join(pasta, f"job-{rede}.json")
        with open(arq, "w", encoding="utf-8") as f:
            json.dump(job, f, ensure_ascii=False)
        cmd.append(arq)
    with _robo:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        res = json.loads(r.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        print(f"[robo] saida inesperada: {r.stdout[-300:]} {r.stderr[-800:]}")
        # sem resposta nao da para saber se publicou: na duvida, nao repete
        res = {"ok": False, "tipo": "conferir" if job and not job.get("ensaio") else "erro", "erro": "O robô parou no meio."}
    print(f"[robo] {acao} {rede}: {res}")
    return res


def registrar_rede(data, rede, **campos):
    def f(d):
        dia(d, data).setdefault("redes", {}).setdefault(rede, {}).update(campos)
    mudar(f)
    publicar_gist()


def textos_da_rede(info, rede):
    """Título e descrição: os editados no app ou, se não houver, os automáticos."""
    t = (info.get("textos") or {}).get(rede) or {}
    legenda_rede = info.get("legenda") or ""
    if rede == "tiktok":  # lá a conta tem ponto no nome
        legenda_rede = legenda_rede.replace("@checkpointfatos", "@checkpoint.fatos")
    return {"titulo": t.get("titulo") or info.get("titulo_yt") or info.get("gancho") or "",
            "descricao": t.get("descricao") or legenda_rede,
            "privacidade": t.get("privacidade") or "publico"}


def reservar_rede(data, rede):
    """Marca 'postando' de forma atômica: dois cliques (ou clique + horário) nunca postam em dobro."""
    def f(d):
        r = dia(d, data).setdefault("redes", {}).setdefault(rede, {})
        if r.get("status") in ("postando", "postado"):
            return False
        r.update(status="postando", erro=None, tentado_em=time.time())
        return True
    return mudar(f)


def postar_rede(data, rede):
    """Já reservado por reservar_rede()."""
    info = dia(ler_dados(), data)
    publicar_gist()
    video = os.path.join(BASE_DIR, "video", "saida", f"{data}.mp4")
    if not os.path.exists(video):
        res = {"ok": False, "tipo": "erro", "erro": "O arquivo do vídeo não está mais no PC."}
    else:
        res = rodar_robo("postar", rede, {"video": video, **textos_da_rede(info, rede)})
    if res.get("ok"):
        registrar_rede(data, rede, status="postado", link=res.get("link") or None, erro=None, postado_em=time.time())
        avisar(f"✅ Postado no {REDES[rede]}", info.get("gancho", ""), tag=f"{rede}-{data}")
        return
    tipo = res.get("tipo")
    estado = {"aberto": "esperando", "conferir": "conferir"}.get(tipo, "erro")
    ja_avisou = (info.get("redes", {}).get(rede) or {}).get("avisado") == tipo
    registrar_rede(data, rede, status=estado, erro=res.get("erro"), avisado=tipo)
    if not ja_avisou:
        avisar(f"⚠️ {REDES[rede]}: " + ("confira o post" if tipo == "conferir" else "ainda não postou"),
               res.get("erro", "")[:150], tag=f"{rede}-{data}")


def redes_pendentes(d, data, hm):
    """Redes ligadas em que o vídeo aprovado de hoje ainda precisa sair (na hora, ou esperando o Firefox fechar)."""
    info = d.get("dias", {}).get(data, {})
    if not (HORA_POSTAR <= hm < HORA_LIMITE) or info.get("status") not in ("aprovado", "postando", "postado", "erro_post"):
        return []
    saida = []
    for rede in REDES:
        ligada = d.get("robo", {}).get(rede)          # momento em que você ligou a rede
        r = info.get("redes", {}).get(rede) or {}
        # só o que foi aprovado DEPOIS de ligar: nunca reposta o que você já subiu na mão
        if not ligada or (info.get("aprovado_em") or 0) < ligada:
            continue
        if not r.get("status") or (r["status"] == "esperando" and time.time() - r.get("tentado_em", 0) > 300):
            saida.append(rede)
    return saida


def aplicar_decisao(data, acao):
    """aprovar | pular | trocar | tentar (refaz depois de erro)."""
    d = ler_dados()
    info = dia(d, data)
    st = info.get("status")
    if acao == "aprovar" and st in ("aguardando", "erro_post"):
        registrar(data, status="aprovado", aprovado_em=time.time())
    elif acao == "pular" and st in ("aguardando", "aprovado", "erro", "erro_post"):
        registrar(data, status="pulado")
    elif acao == "trocar" and st in ("aguardando", "aprovado", "erro", "pulado"):
        trocados = info.get("trocados", []) + ([info["id"]] if info.get("id") else [])
        registrar(data, status="trocando", trocados=trocados)
        threading.Thread(target=gerar_do_dia, args=(data, trocados), daemon=True).start()
    elif acao == "tentar" and st in ("erro", "sem_pauta"):
        registrar(data, status="trocando")
        threading.Thread(target=gerar_do_dia, args=(data, info.get("trocados", [])), daemon=True).start()
    else:
        return False
    _acordar.set()
    return True


def limpar_videos_velhos():
    d = ler_dados()
    limite = (datetime.now() - timedelta(days=DIAS_GUARDAR_VIDEO)).strftime("%Y-%m-%d")
    for data, info in list(d.get("dias", {}).items()):
        if data < limite and info.get("video") and not info.get("video_apagado"):
            try:
                apagar_video(data)
                registrar(data, video_apagado=True)
                local = os.path.join(BASE_DIR, "video", "saida", f"{data}.mp4")
                if os.path.exists(local):
                    os.remove(local)
            except Exception as exc:  # noqa: BLE001
                print(f"[limpeza] {data}: {exc}")


# ---------------------------------------------------------------- Gist (celular)
def proximos(d, qtd=10):
    """Os proximos itens da fila, com a data prevista e o roteiro (falas)."""
    dias = d.get("dias", {})
    pend = {i.get("id") for i in dias.values() if i.get("status") not in ("erro", "pulado", "sem_pauta")}
    usados = set(d.get("usados", [])) | pend
    itens = [it for it in ler_fila() if it["id"] not in usados][:qtd]
    data = datetime.now()
    numero = d.get("numero", 1) + sum(1 for k, i in dias.items() if k >= hoje() and i.get("id") in pend
                                     and i.get("id") not in d.get("usados", []))
    out = []
    for n, it in enumerate(itens):
        while data.strftime("%Y-%m-%d") in dias:
            data += timedelta(days=1)
        out.append({"data": data.strftime("%Y-%m-%d"), "numero": numero + n, "gancho": sem_marca(it["gancho"]),
                    "falas": [c["fala"] for c in it.get("cenas", [])], "fonte": it.get("fonte")})
        data += timedelta(days=1)
    return out


def estado_publico():
    d = ler_dados()
    dias = d.get("dias", {})
    ordem = sorted(dias.keys(), reverse=True)[:14]
    return {
        "hoje": hoje(),
        "dias": [{"data": k, **{c: dias[k].get(c) for c in ("status", "id", "gancho", "numero", "legenda",
                                                            "titulo_yt", "video", "link", "erro", "video_apagado", "redes")}} for k in ordem],
        "robo": [r for r in REDES if d.get("robo", {}).get(r)],
        "restantes": restantes(d),
        "proximos": proximos(d),
        "horarios": {"gerar": HORA_GERAR, "vespera": HORA_VESPERA, "postar": HORA_POSTAR},
        "instagram": d.get("ig_usuario"),
        "ts": int(time.time() * 1000),
    }


def publicar_gist():
    if not ler_dados().get("gist_id"):
        return
    with _gist:  # dois envios juntos (Instagram + redes) davam "409 Conflict" no GitHub
        for espera in (2, 5, 0):
            try:
                gist_request("PATCH", {"files": {"curiozera.json": {"content": json.dumps(estado_publico(), ensure_ascii=False)}}})
                return
            except Exception as exc:  # noqa: BLE001
                if not espera or getattr(exc, "code", 0) not in (409, 500, 502, 503):
                    print(f"[gist] nao publicou: {exc}")
                    return
                time.sleep(espera)


def ler_gist():
    """push.json (aparelhos) e decisoes.json (aprovar/pular/trocar feitos no celular)."""
    if not ler_dados().get("gist_id"):
        return
    try:
        arquivos = gist_request()["files"]
    except Exception as exc:  # noqa: BLE001
        print(f"[gist] nao leu: {exc}")
        return
    push = json_do_arquivo(arquivos, "push.json", [])
    if isinstance(push, list):
        antigos = {i["endpoint"]: i for i in ler_dados().get("push_celulares", [])}

        def f(d):
            d["push_celulares"] = [i for i in push if i.get("endpoint") and i.get("keys")]
        mudar(f)
        for i in push:  # aparelho novo ou que pediu teste
            ant = antigos.get(i.get("endpoint"))
            if i.get("testeEm") and (not ant or ant.get("testeEm") != i.get("testeEm")):
                enviar_push({"title": "🔔 Curiozera", "body": "Notificações funcionando!", "tag": "teste"}, [i])
    dec = json_do_arquivo(arquivos, "decisoes.json", {})
    feitas = ler_dados().get("decisoes_feitas", {})
    for data, v in (dec or {}).items():
        chave = f"{v.get('acao')}:{v.get('ts')}"
        if feitas.get(data) == chave:
            continue
        print(f"[celular] {data}: {v.get('acao')}")
        aplicar_decisao(data, v.get("acao"))

        def g(d):
            d.setdefault("decisoes_feitas", {})[data] = chave
        mudar(g)


# ---------------------------------------------------------------- laco principal
def tentar_de_novo(d, data):
    """Dia com erro ao gerar: tenta de novo sozinho (ate 3 vezes, com 10 min entre elas)."""
    i = d.get("dias", {}).get(data, {})
    return (i.get("status") == "erro" and i.get("tentativas", 1) < 3
            and time.time() - i.get("erro_em", 0) > 600)


def laco():
    ultimo_gist = 0
    while True:
        try:
            if time.time() - ultimo_gist > 25:
                ultimo_gist = time.time()
                ler_gist()
            data, hm = hoje(), agora_hm()
            d = ler_dados()
            info = d.get("dias", {}).get(data, {})
            st = info.get("status")
            pronto = d.get("github_token") and d.get("ig_token") and d.get("ativo", True)
            amanha = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
            st_amanha = d.get("dias", {}).get(amanha, {}).get("status")
            if pronto and not st and HORA_GERAR <= hm < HORA_LIMITE:
                registrar(data, status="gerando")
                threading.Thread(target=gerar_do_dia, args=(data,), daemon=True).start()
            elif pronto and not st_amanha and hm >= HORA_VESPERA and st not in ("gerando", "subindo", "trocando"):
                registrar(amanha, status="gerando")
                threading.Thread(target=gerar_do_dia, args=(amanha,), daemon=True).start()
            elif pronto and (falha := next((k for k in (data, amanha) if tentar_de_novo(d, k)), None)):
                registrar(falha, status="gerando")
                threading.Thread(target=gerar_do_dia, args=(falha,), daemon=True).start()
            elif st == "aguardando" and hm >= HORA_LEMBRETE and not info.get("lembrado"):
                registrar(data, lembrado=True)
                avisar("⏰ Falta aprovar a curiosidade de hoje", info.get("gancho", ""), tag=f"dia-{data}",
                       acoes=True, data=data)
            elif st == "aprovado" and HORA_POSTAR <= hm < HORA_LIMITE:
                postar_do_dia(data)
            if d.get("ativo", True) and not _robo.locked():
                for rede in redes_pendentes(ler_dados(), data, hm):
                    if reservar_rede(data, rede):
                        threading.Thread(target=postar_rede, args=(data, rede), daemon=True).start()
            if hm == "03:00":
                renovar_token_ig()
                limpar_videos_velhos()
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        _acordar.wait(20)
        _acordar.clear()


# ---------------------------------------------------------------- app no PC (localhost)
class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=BASE_DIR, **k)

    # --- Segurança dos arquivos (auditoria de 20/12/2026) ---
    # A decisão é tomada no caminho JÁ decodificado: antes o filtro olhava a URL crua e
    # "dados.%6Ason" ou "push_vapid.%70em" passavam. Barra também truques do Windows
    # ("arq.json." e "arq.json::$DATA"), qualquer nome que comece com ponto e a listagem de pastas.
    BLOQUEAR_SUFIXOS = (".json", ".pem", ".db", ".tmp", ".py", ".pyw", ".bat", ".ps1", ".md", ".txt",
                        ".log", ".1", ".lock", ".spec")
    BLOQUEAR_PASTAS = ("pauta/novo/", "video/trabalho/", "marca/")
    LIBERAR = ("manifest.webmanifest",)

    def translate_path(self, path):
        real = super().translate_path(path)
        # confere o nome pedido e o nome real no disco (nome curto 8.3, atalhos/links)
        for alvo in (real, os.path.realpath(real)):
            rel = os.path.relpath(alvo, os.path.realpath(BASE_DIR) if alvo != real else BASE_DIR).replace("\\", "/")
            if rel == ".":
                continue
            partes = rel.lower().split("/")
            nome = partes[-1]
            if (partes[0] == ".." or any(p.startswith(".") or ":" in p or p != p.rstrip(". ") for p in partes)
                    or rel.lower().startswith(self.BLOQUEAR_PASTAS) or ".bak" in nome
                    or (nome.endswith(self.BLOQUEAR_SUFIXOS) and nome not in self.LIBERAR)):
                return os.path.join(BASE_DIR, "__bloqueado__", "nao-existe")
        return real

    def list_directory(self, path):  # nunca lista o conteúdo das pastas
        self.send_error(404)
        return None

    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        corpo = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _corpo(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return {}

    def do_GET(self):
        caminho = urllib.parse.urlparse(self.path).path
        if caminho == "/api/estado":
            d = ler_dados()
            est = estado_publico()
            for x in est["dias"]:  # no PC o video toca do arquivo local
                if os.path.exists(os.path.join(BASE_DIR, "video", "saida", f"{x['data']}.mp4")):
                    x["video_local"] = f"/video/saida/{x['data']}.mp4"
                x["textos"] = {r: textos_da_rede(d["dias"][x["data"]], r) for r in REDES}
            est["config"] = {"github": bool(d.get("github_token")), "gist": d.get("gist_id"),
                             "instagram": d.get("ig_usuario"), "ativo": d.get("ativo", True),
                             "robo": {r: bool(d.get("robo", {}).get(r)) for r in REDES},
                             "push": os.path.exists(PUSH_PEM) and bool(carregar_webpush()),
                             "aparelhos": [i.get("aparelho", "?") for i in d.get("push_celulares", [])]}
            return self._json(est)
        if caminho == "/api/celular":
            d = ler_dados()
            if not d.get("gist_id"):
                return self._json({"erro": "Conecte o GitHub primeiro"})
            cfg = json.dumps({"token": d["github_token"], "gistId": d["gist_id"]})
            b64 = base64.urlsafe_b64encode(cfg.encode()).decode().rstrip("=")
            return self._json({"url": f"{SITE_PUBLICO}#config={b64}"})
        if caminho.startswith("/video/saida/") or caminho in ("/", "/index.html") or "." in caminho.rsplit("/", 1)[-1]:
            if caminho.endswith((".json", ".pem", ".log", ".py", ".bat")):
                return self.send_error(404)
            return super().do_GET()
        return self.send_error(404)

    def _rede(self, acao, b):
        """ligar | conferir | textos | ensaio | postar | marcar  (YouTube e TikTok)"""
        rede, data = b.get("rede"), b.get("data")
        if rede not in REDES:
            return {"ok": False, "erro": "rede desconhecida"}
        if acao == "ligar":
            def f(d):
                d.setdefault("robo", {})[rede] = time.time() if b.get("ligar") else None
            mudar(f)
            publicar_gist()
            return {"ok": True}
        if acao == "conferir":
            return rodar_robo("conferir", rede)
        info = ler_dados().get("dias", {}).get(data)
        if not info:
            return {"ok": False, "erro": "dia não encontrado"}
        if acao == "marcar":  # você conferiu na rede: postou ou não postou
            registrar_rede(data, rede, status="postado" if b.get("postado") else "erro",
                           erro=None if b.get("postado") else "Marcado por você como não postado.")
            return {"ok": True}
        if b.get("textos"):
            t = {k: str(b["textos"].get(k) or "").strip() for k in ("titulo", "descricao", "privacidade")}
            if t["privacidade"] not in ("publico", "nao_listado", "privado"):
                t["privacidade"] = "publico"

            def g(d):
                dia(d, data).setdefault("textos", {})[rede] = t
            mudar(g)
            info = ler_dados()["dias"][data]
        if acao == "textos":
            return {"ok": True}
        if info.get("status") in ("gerando", "subindo", "trocando", "erro"):
            return {"ok": False, "erro": "O vídeo desse dia ainda não está pronto."}
        if acao == "ensaio":
            video = os.path.join(BASE_DIR, "video", "saida", f"{data}.mp4")
            return rodar_robo("postar", rede, {"video": video, **textos_da_rede(info, rede), "ensaio": True})
        if acao == "postar":
            if not reservar_rede(data, rede):
                return {"ok": False, "erro": f"Esse vídeo já foi (ou está indo) para o {REDES[rede]}."}
            threading.Thread(target=postar_rede, args=(data, rede), daemon=True).start()
            return {"ok": True}
        return {"ok": False, "erro": "ação desconhecida"}

    def do_POST(self):
        caminho = urllib.parse.urlparse(self.path).path
        origem = self.headers.get("Origin")  # um site qualquer aberto no navegador não pode mandar postar
        if origem and origem not in (f"http://localhost:{PORT}", f"http://127.0.0.1:{PORT}"):
            return self.send_error(403)
        b = self._corpo()
        try:
            if caminho == "/api/acao":
                return self._json({"ok": aplicar_decisao(b.get("data") or hoje(), b.get("acao"))})
            if caminho == "/api/github":
                gid, repo_ok = conectar_github(b.get("token", "").strip())
                publicar_gist()
                return self._json({"ok": True, "gist": gid, "repo": repo_ok})
            if caminho == "/api/instagram":
                return self._json({"ok": True, "usuario": conectar_instagram(b.get("token", ""))})
            if caminho == "/api/ativo":
                def f(d):
                    d["ativo"] = bool(b.get("ativo"))
                mudar(f)
                return self._json({"ok": True})
            if caminho.startswith("/api/rede/"):
                return self._json(self._rede(caminho.rsplit("/", 1)[-1], b))
            if caminho == "/api/gerar-agora":
                data = hoje()
                if ler_dados().get("dias", {}).get(data, {}).get("status"):
                    return self._json({"ok": False, "erro": "O vídeo de hoje já existe (use Trocar)."})
                registrar(data, status="gerando")
                threading.Thread(target=gerar_do_dia, args=(data,), daemon=True).start()
                return self._json({"ok": True})
            if caminho == "/api/push-pc":
                def f(d):
                    lista = [i for i in d.get("push_pc", []) if i["endpoint"] not in [b.get("endpoint")] + b.get("remover", [])]
                    lista.append({"endpoint": b["endpoint"], "keys": b["keys"], "aparelho": "PC"})
                    d["push_pc"] = lista
                mudar(f)
                return self._json({"ok": True})
            if caminho == "/api/push-teste":
                n = enviar_push({"title": "🔔 Curiozera", "body": "Notificações funcionando!", "tag": "teste"})
                return self._json({"ok": n > 0, "enviados": n})
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            return self._json({"ok": False, "erro": str(exc)[:300]})
        return self.send_error(404)


class Servidor(ThreadingHTTPServer):
    allow_reuse_address = sys.platform != "win32"
    daemon_threads = True

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


def log_sem_janela():
    if sys.stdout is not None:
        return
    caminho = os.path.join(BASE_DIR, "server.log")
    if os.path.exists(caminho) and os.path.getsize(caminho) > 2_000_000:
        os.replace(caminho, caminho + ".1")
    arquivo = open(caminho, "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = arquivo
    print(f"\n--- iniciado em {time.strftime('%d/%m/%Y %H:%M:%S')} ---")


def main():
    log_sem_janela()
    try:
        server = Servidor(("127.0.0.1", PORT), Handler)
    except OSError:
        print(f"O Curiozera já está rodando (porta {PORT} ocupada).")
        return
    # dia que ficou no meio (PC desligou gerando/postando): retoma
    def f(d):
        for info in d.get("dias", {}).values():
            if info.get("status") in ("gerando", "subindo", "trocando"):
                info["status"] = "erro"
                info["erro"] = "o PC desligou no meio da geração"
            if info.get("status") == "postando":
                info["status"] = "aprovado"
            for r in (info.get("redes") or {}).values():  # pode ter publicado antes de desligar: não repete
                if r.get("status") == "postando":
                    r.update(status="conferir", erro="O PC desligou no meio do envio. Confira se o vídeo saiu.")
    mudar(f)
    threading.Thread(target=laco, daemon=True).start()
    d = ler_dados()
    print("=" * 60)
    print(" CURIOZERA rodando!")
    print(f"   No PC:      http://localhost:{PORT}/")
    print(f"   Celular:    {SITE_PUBLICO}  ({'Gist conectado' if d.get('gist_id') else 'conecte o GitHub em Ajustes'})")
    print(f"   Instagram:  {d.get('ig_usuario') or 'não conectado'}")
    print(f"   Push:       {'pronto' if os.path.exists(PUSH_PEM) and carregar_webpush() else 'FALTA push_vapid.pem ou .vendor'}")
    print(f"   Horários:   gera {HORA_VESPERA} (véspera) ou {HORA_GERAR}, lembra {HORA_LEMBRETE}, posta {HORA_POSTAR}")
    print("=" * 60)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
