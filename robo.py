"""Robô do Curiozera: posta no YouTube e no TikTok pelo site, no Firefox do dono, perfil "checkpointfatos".

  python robo.py conferir youtube|tiktok          -> diz qual conta está logada
  python robo.py postar   youtube|tiktok job.json -> job: {video, titulo, descricao, privacidade, ensaio}

Imprime UMA linha JSON no fim: {ok, conta, link, erro, tipo}
  tipo: "aberto" (o perfil está aberto na tela: espera fechar), "login" (falta entrar), "conta" (conta errada),
        "verificacao" (o site pediu verificação humana), "erro" (nada foi publicado),
        "conferir" (clicou em publicar e não teve confirmação: NUNCA repetir sozinho)

O Firefox só aceita ser controlado se já abrir assim (-marionette), por isso o robô abre o perfil sozinho,
minimizado, e fecha no fim. Nunca fecha um Firefox que não foi ele que abriu.
Se o site pedir captcha ou verificação, o robô para e avisa: quem resolve é a pessoa.
"""
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
PASTA = os.path.join(BASE, ".robo")
FIREFOX = r"C:\Program Files\Mozilla Firefox\firefox.exe"
RAIZ_FF = os.path.join(os.environ.get("APPDATA", ""), "Mozilla", "Firefox")
NOME_PERFIL = "checkpointfatos"
PORTA = 2828           # porta padrão do Marionette, só em 127.0.0.1 e só enquanto o robô roda
CONTA = "checkpoint"   # o nome da conta logada precisa conter isto

URL = {"yt_studio": "https://studio.youtube.com/", "yt_envio": "https://www.youtube.com/upload",
       "tt_inicio": "https://www.tiktok.com/tiktokstudio", "tt_lista": "https://www.tiktok.com/tiktokstudio/content",
       "tt_envio": "https://www.tiktok.com/tiktokstudio/upload?from=webapp"}
ELEM = "element-6066-11e4-a52e-4f735466cecf"


class Falha(Exception):
    def __init__(self, tipo, msg):
        super().__init__(msg)
        self.tipo = tipo


class ErroSite(Exception):
    pass


def achar_perfil():
    """Pasta do perfil pelo nome mostrado no Firefox (lê só a tabela de nomes)."""
    for arq in os.listdir(os.path.join(RAIZ_FF, "Profile Groups")):
        if arq.endswith(".sqlite"):
            uri = "file:" + os.path.join(RAIZ_FF, "Profile Groups", arq).replace("\\", "/") + "?mode=ro"
            c = sqlite3.connect(uri, uri=True)
            try:
                r = c.execute("select path from Profiles where lower(name)=?", (NOME_PERFIL,)).fetchone()
            finally:
                c.close()
            if r:
                return os.path.join(RAIZ_FF, r[0])
    raise Falha("erro", f"Não achei o perfil '{NOME_PERFIL}' do Firefox.")


def perfil_em_uso(perfil):
    try:
        with open(os.path.join(perfil, "parent.lock"), "r+b"):
            return False
    except FileNotFoundError:
        return False
    except OSError:
        return True


class Elemento:
    def __init__(self, ff, ref):
        self.ff, self.ref = ff, ref

    def _js(self, corpo, *args):
        return self.ff.js(corpo, self.ref, *args)

    def visivel(self):
        return bool(self._js("const r=arguments[0].getBoundingClientRect(); return r.width>0&&r.height>0"
                             "&&getComputedStyle(arguments[0]).visibility!=='hidden'"))

    def texto(self):
        return (self._js("return arguments[0].innerText||''") or "").strip()

    def attr(self, nome):
        return self._js("return arguments[0].getAttribute(arguments[1])", nome)

    def liberado(self):
        return bool(self._js("const e=arguments[0]; return !e.disabled&&!e.hasAttribute('disabled')"
                             "&&e.getAttribute('aria-disabled')!=='true'&&e.getAttribute('data-disabled')!=='true'"))

    def clicar(self):
        self.ff.cmd("WebDriver:ElementClick", {"id": self.ref[ELEM]})

    def arquivo(self, caminho):
        self.ff.cmd("WebDriver:ElementSendKeys", {"id": self.ref[ELEM], "text": os.path.abspath(caminho)}, espera=300)

    def escrever(self, texto):
        """Troca todo o texto de uma caixa editável (emoji e quebra de linha incluídos)."""
        self._js("""const e=arguments[0]; e.focus();
            const s=getSelection(), r=document.createRange(); r.selectNodeContents(e); s.removeAllRanges(); s.addRange(r);
            document.execCommand('delete'); document.execCommand('insertText', false, arguments[1]);""", texto)


    def teclas(self, texto):
        self.ff.cmd("WebDriver:ElementSendKeys", {"id": self.ref[ELEM], "text": texto})

    def digitar(self, texto):
        """Para editores que guardam o texto por dentro (Draft.js, do TikTok): apaga e digita com teclas de verdade.
        Mexer só no que aparece na tela engana: o site publica o que tinha guardado (o nome do arquivo)."""
        self.clicar()
        time.sleep(0.3)
        self.teclas("\ue009a\ue000")  # Ctrl+A
        self.teclas("\ue003")         # Backspace
        time.sleep(0.3)
        for k, linha in enumerate(texto.split("\n")):
            if k:
                self.teclas("\ue008\ue007\ue000")  # Shift+Enter: Enter sozinho aceitaria a sugestão de #/@
            # o espaço depois de uma linha de hashtags fecha a lista de sugestões
            self.teclas(linha + (" " if linha.startswith("#") else ""))
            time.sleep(0.2)

    def texto_guardado(self):
        """O texto que o Draft.js vai mandar de verdade (None se não der para ler)."""
        return self._js("""let e=arguments[0]; e=e.wrappedJSObject||e;
            for(let n=e;n;n=n.parentElement){ const k=Object.keys(n).find(k=>k.startsWith('__reactFiber')||k.startsWith('__reactInternalInstance'));
              if(!k) continue;
              for(let f=n[k],i=0;f&&i<40;f=f.return,i++){ const p=f.memoizedProps;
                if(p&&p.editorState&&p.editorState.getCurrentContent) return String(p.editorState.getCurrentContent().getPlainText()); }
              return null; }
            return null;""")


class Firefox:
    """Cliente mínimo do Marionette (o controle remoto que já vem no Firefox)."""

    def __init__(self, perfil, porta=PORTA):
        if perfil_em_uso(perfil):
            raise Falha("aberto", "O Firefox do checkpointfatos está aberto. Feche essa janela para o robô poder postar.")
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", porta)) == 0:
                raise Falha("erro", f"A porta {porta} já está em uso por outro programa.")
        self.n, self.buf, self.sock, self.aba = 0, b"", None, None
        self.proc = subprocess.Popen([FIREFOX, "-marionette", "-no-remote", "--profile", perfil],
                                     startupinfo=self._minimizado())
        try:
            fim = time.time() + 60
            while True:
                try:
                    self.sock = socket.create_connection(("127.0.0.1", porta), timeout=5)
                    self.sock.settimeout(60)
                    self._ler()
                    break
                except OSError:
                    if self.sock:
                        self.sock.close()
                        self.sock = None
                    if time.time() > fim:
                        raise Falha("erro", "O Firefox não abriu para o robô.")
                    time.sleep(0.5)
            self.cmd("WebDriver:NewSession", {"pageLoadStrategy": "eager", "timeouts": {"pageLoad": 60000, "script": 30000}})
            self.cmd("WebDriver:MinimizeWindow")
            # trabalha numa aba própria (na janela já minimizada) e deixa as abas da pessoa como estavam
            self.aba = self.cmd("WebDriver:NewWindow", {"type": "tab", "focus": False})["handle"]
            self.cmd("WebDriver:SwitchToWindow", {"handle": self.aba, "focus": True})
        except BaseException:
            self.fechar()
            raise

    @staticmethod
    def _minimizado():
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 7  # SW_SHOWMINNOACTIVE
        return si

    def _ler(self):
        while b":" not in self.buf:
            self._mais()
        tam, resto = self.buf.split(b":", 1)
        self.buf = resto
        while len(self.buf) < int(tam):
            self._mais()
        msg, self.buf = self.buf[:int(tam)], self.buf[int(tam):]
        return json.loads(msg)

    def _mais(self):
        d = self.sock.recv(65536)
        if not d:
            raise ConnectionError("o Firefox foi fechado no meio")
        self.buf += d

    def cmd(self, nome, params=None, espera=90):
        self.n += 1
        self.sock.settimeout(espera)
        corpo = json.dumps([0, self.n, nome, params or {}]).encode()
        self.sock.sendall(str(len(corpo)).encode() + b":" + corpo)
        try:
            while True:
                _, i, erro, r = self._ler()
                if i == self.n:
                    break
        except TimeoutError:
            raise ErroSite(f"o Firefox não respondeu a {nome}") from None
        if erro:
            raise ErroSite(f"{erro.get('error')}: {erro.get('message', '')}"[:300])
        return r

    def js(self, script, *args):
        return self.cmd("WebDriver:ExecuteScript", {"script": script, "args": list(args)})["value"]

    def ir(self, url):
        self.cmd("WebDriver:Navigate", {"url": url})

    @property
    def url(self):
        return self.cmd("WebDriver:GetCurrentURL")["value"]

    def todos(self, css):
        return [Elemento(self, r) for r in self.cmd("WebDriver:FindElements", {"using": "css selector", "value": css})]

    def achar(self, css, visivel=True):
        """Primeiro elemento (visível) ou None; página trocando no meio conta como 'ainda não'."""
        try:
            for e in self.todos(css):
                if not visivel or e.visivel():
                    return e
        except ErroSite:
            pass
        return None

    def precisa(self, css, segundos=30, visivel=True, nome=None):
        e = esperar(lambda: self.achar(css, visivel), segundos)
        if not e:
            raise ErroSite(f"não apareceu {nome or css}")
        return e

    def foto(self, destino):
        import base64
        r = self.cmd("WebDriver:TakeScreenshot", {"full": False}, espera=15)
        with open(destino, "wb") as f:
            f.write(base64.b64decode(r["value"]))

    def fechar(self):
        """Fecha só o Firefox que o robô abriu."""
        try:
            if self.aba:
                self.cmd("WebDriver:CloseWindow", espera=10)
        except Exception:  # noqa: BLE001
            pass
        try:
            self.cmd("Marionette:Quit", {"flags": ["eAttemptQuit"]}, espera=20)
        except Exception:  # noqa: BLE001
            pass
        try:
            self.proc.wait(25)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
        if self.sock:
            self.sock.close()


def esperar(cond, segundos, passo=1.0):
    fim = time.time() + segundos
    while time.time() < fim:
        r = cond()
        if r:
            return r
        time.sleep(passo)
    return None


def checar_verificacao(ff):
    if re.search(r"/challenge/|/sorry/", ff.url) or ff.achar('iframe[src*="captcha"], [class*="captcha" i], [id*="captcha" i]'):
        raise Falha("verificacao", "O site pediu uma verificação. Abra o Firefox do checkpointfatos e resolva por lá.")


def exigir_conta(conta):
    if CONTA not in re.sub(r"[^a-z0-9]", "", (conta or "").lower()):
        raise Falha("conta", f"A conta aberta é '{conta or 'desconhecida'}', não a do Checkpoint Fatos. Nada foi postado.")


def junto(t):
    return re.sub(r"\s+", "", t or "")


# ---------------------------------------------------------------- YouTube
def yt_conta(ff):
    ff.ir(URL["yt_studio"])

    def pronto():
        if "accounts.google.com" in ff.url:
            return ("login", "")
        n = ff.achar("#entity-name")
        t = n.texto() if n else ""
        return ("ok", t) if t else None
    r = esperar(pronto, 45)
    if r and r[0] == "ok":
        return r[1]
    checar_verificacao(ff)
    if r:
        raise Falha("login", "O YouTube não está logado no Firefox do checkpointfatos.")
    raise Falha("erro", "O YouTube Studio não abriu direito.")


def yt_postar(ff, job, estado):
    conta = yt_conta(ff)
    exigir_conta(conta)
    ff.ir(URL["yt_envio"])
    ff.precisa('input[type="file"]', 60, visivel=False, nome="o campo de vídeo do YouTube").arquivo(job["video"])
    caixa_t = ff.precisa("#title-textarea #textbox", 120, nome="o campo de título")
    time.sleep(3)  # o Studio preenche o título com o nome do arquivo; espera para não ser sobrescrito
    titulo = job["titulo"][:100].strip()
    descricao = re.sub(r"[<>]", "", job["descricao"])[:4900].strip()
    caixa_t.escrever(titulo)
    caixa_d = ff.precisa("#description-textarea #textbox", nome="o campo de descrição")
    caixa_d.escrever(descricao)
    time.sleep(1)
    if junto(caixa_t.texto()) != junto(titulo) or junto(caixa_d.texto()) != junto(descricao):
        raise Falha("erro", "O título ou a descrição não entraram como esperado. Nada foi publicado.")
    ff.precisa('tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]', nome="a opção 'não é para crianças'").clicar()
    priv = {"publico": "PUBLIC", "nao_listado": "UNLISTED", "privado": "PRIVATE"}[job.get("privacidade") or "publico"]
    css_priv = f'tp-yt-paper-radio-button[name="{priv}"]'
    for _ in range(6):
        if ff.achar(css_priv):
            break
        ff.precisa("#next-button", nome="o botão Próximo").clicar()
        time.sleep(1.5)
    ff.precisa(css_priv, nome="a visibilidade").clicar()

    def subiu():  # espera o arquivo subir inteiro antes de publicar e fechar
        checar_verificacao(ff)
        p = ff.achar("ytcp-video-upload-progress .progress-label")
        t = p.texto() if p else ""
        return t and not re.search(r"enviando|carregando|uploading", t, re.I)
    if not esperar(subiu, 900, 3):
        raise Falha("erro", "O envio do arquivo para o YouTube não terminou. Nada foi publicado.")
    a = ff.achar('.video-url-fadeable a[href], ytcp-video-info a[href]', visivel=False)
    link = (a.attr("href") if a else "") or ""
    botao = ff.precisa("#done-button", nome="o botão Publicar")
    if not esperar(botao.liberado, 60):
        raise Falha("erro", "O botão Publicar do YouTube não liberou. Nada foi publicado.")
    if job.get("ensaio"):
        return {"conta": conta, "link": link}
    estado["clicou"] = True
    botao.clicar()

    def confirmou():  # "Vídeo publicado" ou "Processando vídeo ... antes de ficar público"
        return (ff.js("return /processando v[ií]deo|v[ií]deo publicado|video processing|video published/i"
                      ".test(document.body.innerText)") or not ff.achar("#done-button"))
    if not esperar(confirmou, 90):
        raise Falha("conferir", "Cliquei em Publicar, mas o YouTube não confirmou. Confira no canal.")
    time.sleep(4)
    return {"conta": conta, "link": link}


# ---------------------------------------------------------------- TikTok
def tt_conta(ff):
    ff.ir(URL["tt_inicio"])

    def pronto():
        if "/login" in ff.url:
            return "?login"
        for a in ff.todos('a[href*="/@"]'):   # no Studio, o link do perfil é "/@conta", sem /video/
            m = re.fullmatch(r"(?:https://www\.tiktok\.com)?/@([\w.]+)/?", a.attr("href") or "")
            if m:
                return m.group(1)
        return None
    r = esperar(pronto, 45)
    if r and r != "?login":
        return r
    checar_verificacao(ff)
    if r:
        raise Falha("login", "O TikTok não está logado no Firefox do checkpointfatos.")
    raise Falha("erro", "O TikTok Studio não abriu direito ou não mostrou a conta.")


def sem_enfeite(t):
    """Texto sem espaços repetidos nem emoji/símbolo no começo (para comparar legendas)."""
    return re.sub(r"^[^\w]+", "", junto(t))


def sem_codigo(t):
    """Com o vídeo "Sob revisão", o Studio mostra o emoji como código (\\ud83c\\udfae): volta para o emoji."""
    t = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), t or "")
    return t.encode("utf-16", "surrogatepass").decode("utf-16", "replace")


# Vídeo sem legenda não tem link na lista: o id sai dos dados que a própria página guarda em cada linha.
JS_SEM_LEGENDA = r"""
return JSON.stringify([...document.querySelectorAll('[data-tt="components_PostInfoCell_TUXText"]')].map(r => {
  let f = r[Object.keys(r).find(x => x.startsWith('__reactFiber'))];
  for (let n = 0; f && n < 25; n++, f = f.return) {
    const i = f.memoizedProps && f.memoizedProps.item;
    if (i && /^\d{15,22}$/.test(String(i.item_id))) return r.closest('a') ? null : String(i.item_id);
  }
  return null;
}).filter(Boolean))"""


def tt_itens(ff):
    """[(link, legenda)] da lista de publicações do Studio, do mais novo para o mais velho."""
    itens = {}
    try:
        for a in ff.todos('a[href*="/video/"]'):
            h, t = a.attr("href") or "", junto(sem_codigo(a.texto()))
            h = h if h.startswith("http") else "https://www.tiktok.com" + h
            if len(t) > len(itens.get(h, "")) or h not in itens:
                itens[h] = t
        perfil = next((h.split("/video/")[0] for h in itens), "https://www.tiktok.com/@checkpoint.fatos")
        com_link = {h.split("/video/")[1].split("?")[0] for h in itens}
        for vid in json.loads(ff.js(JS_SEM_LEGENDA) or "[]"):
            if vid not in com_link:
                itens[f"{perfil}/video/{vid}"] = ""
    except ErroSite:   # a página trocou no meio da leitura
        return []
    return list(itens.items())


def tt_video(ff, descricao):
    """Link do vídeo desta legenda na lista (ou None). Basta o começo: serve também para o que saiu só com o título."""
    alvo = sem_enfeite(descricao)[:25]
    return next((h for h, t in tt_itens(ff) if alvo and sem_enfeite(t)[:25] == alvo), None)


def tt_legenda_certa(t, descricao):
    """A lista pode cortar o fim da legenda; o começo tem de ser igual e passar do título."""
    t, d = junto(t).rstrip(".… "), junto(descricao)
    return len(t) >= min(len(d), 80) and d.startswith(t[:len(d)])


def tt_digitar(ff, descricao):
    """Digita a legenda e confere o texto que o site guardou. True se ficou igual."""
    css_ed = '[contenteditable="true"]'
    for _ in range(3):  # a lista de sugestões de #/@ às vezes acrescenta algo: confere e digita de novo
        ff.precisa(css_ed, 40, nome="a legenda do TikTok").digitar(descricao)

        def igual():
            e = ff.precisa(css_ed, nome="a legenda do TikTok")
            return junto(e.texto_guardado() or "") == junto(e.texto()) == junto(descricao)
        if esperar(igual, 8):
            return True
    return False


def tt_corrigir(ff, link, descricao):
    """Edita a legenda de um vídeo já publicado e confirma na lista."""
    vid = re.search(r"/video/(\d+)", link).group(1)
    ff.ir(f"https://www.tiktok.com/tiktokstudio/upload/post/{vid}?from=creator_center")
    ff.precisa('[contenteditable="true"]', 40, nome="a legenda do TikTok")
    time.sleep(5)
    if not tt_digitar(ff, descricao):
        return False
    salvar = [b for b in ff.todos("button") if re.fullmatch(r"salvar|save", b.texto(), re.I) and b.visivel()]
    if len(salvar) != 1 or not esperar(salvar[0].liberado, 30):
        return False
    antes = ff.url
    salvar[0].clicar()
    if not esperar(lambda: ff.url != antes, 25):
        return False
    time.sleep(3)
    return tt_conferir(ff, link, descricao)


def tt_conferir(ff, link, descricao):
    ff.ir(URL["tt_lista"])
    return bool(esperar(lambda: tt_legenda_certa(dict(tt_itens(ff)).get(link, ""), descricao), 30, 2))


def tt_arquivo(video, titulo):
    """Cópia do vídeo com o título no nome: é o nome do arquivo que o TikTok usa se ignorar a legenda."""
    nome = re.sub(r"\s+", " ", re.sub(r'[<>:"/\\|?*\x00-\x1f]|#shorts', "", titulo or ""))[:120].strip(" .")
    if not nome:
        return video
    pasta = os.path.join(PASTA, "envio")
    shutil.rmtree(pasta, ignore_errors=True)   # sobras do envio anterior (só cópias)
    os.makedirs(pasta, exist_ok=True)
    return shutil.copy2(video, os.path.join(pasta, nome + ".mp4"))


def tt_postar(ff, job, estado):
    conta = tt_conta(ff)
    exigir_conta(conta)
    descricao = job["descricao"][:2100].strip()
    ff.ir(URL["tt_lista"])
    ja = esperar(lambda: tt_video(ff, descricao), 15, 2)
    if ja and not job.get("ensaio"):  # uma tentativa anterior já tinha publicado: não posta em dobro
        if tt_conferir(ff, ja, descricao) or tt_corrigir(ff, ja, descricao):
            return {"conta": conta, "link": ja}
        estado["clicou"] = True
        raise Falha("conferir", "O vídeo está no TikTok, mas a legenda saiu errada. Edite a legenda por lá.")
    antigos = {h for h, _ in tt_itens(ff)}
    ff.ir(URL["tt_envio"])
    ff.precisa('input[type="file"]', 60, visivel=False, nome="o campo de vídeo do TikTok").arquivo(
        tt_arquivo(job["video"], job.get("titulo")))
    css_ed = '[contenteditable="true"]'
    ff.precisa(css_ed, 120, nome="a legenda do TikTok")
    time.sleep(4)
    if not tt_digitar(ff, descricao):
        raise Falha("erro", "A legenda do TikTok não entrou como esperado. Nada foi publicado.")
    botao = ff.precisa('[data-e2e="post_video_button"]', 60, nome="o botão Publicar do TikTok")

    def liberado():
        checar_verificacao(ff)
        return botao.liberado()
    if not esperar(liberado, 900, 3):
        raise Falha("erro", "O envio do arquivo para o TikTok não terminou. Nada foi publicado.")
    time.sleep(3)
    e = ff.precisa(css_ed, nome="a legenda do TikTok")
    if junto(e.texto_guardado() or "") != junto(descricao) and not tt_digitar(ff, descricao):
        raise Falha("erro", "O TikTok trocou a legenda durante o envio. Nada foi publicado.")
    if job.get("ensaio"):
        return {"conta": conta, "link": ""}
    antes = ff.url
    estado["clicou"] = True
    botao.clicar()

    def publicou():
        if ff.url != antes and "/upload" not in ff.url:
            return True
        # "Continuar publicando?": as verificações opcionais ainda não acabaram; segue como no clique manual
        for e in ff.todos('button'):
            if re.fullmatch(r"publicar agora|post now", e.texto(), re.I) and e.visivel():
                e.clicar()
                break
        return False

    def publicou_seguro():
        try:
            return publicou()
        except ErroSite:   # a página trocou no meio da leitura
            return False
    if not esperar(publicou_seguro, 120, 2):
        checar_verificacao(ff)
        raise Falha("conferir", "Cliquei em Publicar, mas o TikTok não confirmou. Confira no perfil.")
    # confere o que foi ao ar de verdade: o TikTok já publicou com o nome do arquivo no lugar da legenda
    ff.ir(URL["tt_lista"])

    def novo():
        itens = tt_itens(ff)
        return next((h for h, _ in itens if h not in antigos), None) if antigos else tt_video(ff, descricao)
    link = esperar(novo, 60, 3)
    if not link:
        raise Falha("conferir", "O TikTok publicou, mas o vídeo não apareceu na lista. Confira no perfil.")
    corrigida = False
    if not tt_conferir(ff, link, descricao):
        corrigida = tt_corrigir(ff, link, descricao)
        if not corrigida:
            raise Falha("conferir", "O vídeo está no TikTok, mas a legenda saiu errada. Edite a legenda por lá.")
    return {"conta": conta, "link": link, "corrigida": corrigida}


def executar(acao, rede, job=None, perfil=None):
    job, estado, ff = job or {}, {"clicou": False}, None
    os.makedirs(PASTA, exist_ok=True)
    try:
        ff = Firefox(perfil or achar_perfil())
        if acao == "conferir":
            conta = {"youtube": yt_conta, "tiktok": tt_conta}[rede](ff)
            exigir_conta(conta)
            r = {"ok": True, "conta": conta}
        else:
            r = {"ok": True, **{"youtube": yt_postar, "tiktok": tt_postar}[rede](ff, job, estado)}
    except Exception as exc:  # noqa: BLE001
        tipo = exc.tipo if isinstance(exc, Falha) else "erro"
        msg = str(exc) if isinstance(exc, Falha) else f"O site mudou ou demorou: {str(exc).splitlines()[0][:200] if str(exc) else type(exc).__name__}"
        # depois do clique em Publicar, qualquer dúvida vira "conferir": repetir sozinho poderia postar em dobro
        r = {"ok": False, "tipo": "conferir" if estado["clicou"] else tipo, "erro": msg}
        if ff:
            try:
                ff.foto(os.path.join(PASTA, f"erro-{rede}.png"))  # só no PC, para consertar o robô
            except Exception:  # noqa: BLE001
                pass
    finally:
        if ff:
            ff.fechar()
    return r


if __name__ == "__main__":
    trabalho = json.load(open(sys.argv[3], encoding="utf-8")) if sys.argv[1] == "postar" else None
    print(json.dumps(executar(sys.argv[1], sys.argv[2], trabalho), ensure_ascii=True))
