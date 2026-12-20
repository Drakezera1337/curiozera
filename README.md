# Curiozera 🎮

Um vídeo de **curiosidade de games** por dia no Instagram da Gamezera (@gamezeraofc), feito pelo PC.
Você só aprova no celular.

**App:** https://drakezera1337.github.io/curiozera/ · no PC: http://localhost:8813

```
08:00  server.py pega a próxima curiosidade de pauta/fila.json
       └─ video/gerar.py monta o vídeo (HyperFrames + trilha sintetizada, ~23 s, 1080x1920)
       └─ sobe em videos/AAAA-MM-DD.mp4 deste repositório (GitHub Pages: o Instagram baixa de um link público)
       └─ notificação no celular (Web Push): ✅ Aprovar · 👀 Ver vídeo
11:30  ainda sem resposta: lembra
12:00  aprovado: publica como Reels (API do Instagram com login do Instagram)
03:00  renova o token do Instagram (vale 60 dias) e apaga do GitHub os vídeos com mais de 3 dias
```

No app: **Aprovar**, **Trocar** (gera outra curiosidade para hoje) ou **Pular hoje** (não posta nada).
Nada vai para o Instagram sem a sua aprovação. O PC precisa estar ligado.

## Pauta

`pauta/fila.json` tem as curiosidades na ordem. Cada uma: `gancho` (frase de abertura), 3 `fatos`
(`destaque` grande + `texto`), `pergunta` (para comentarem), `fonte` e `tags`. `*palavra*` vira destaque amarelo.
Quando faltarem 5, o celular avisa: peça ao Claude a pauta do mês seguinte (fatos conferidos).

Testar um vídeo sem postar: `cd video` → `python gerar.py ..\pauta\fila.json <id>` (sai em `video\saida\`).

## Ligar

- O servidor inicia com o Windows, sem janela (atalho `Curiozera (servidor)` em `shell:startup`,
  `pythonw server.py`; mensagens em `server.log`). Com janela: `iniciar.bat`. Parar: `parar.bat`.
- Ajustes no PC:
  1. **GitHub**: token classic com `gist` e `public_repo`
     ([criar](https://github.com/settings/tokens/new?scopes=gist,public_repo&description=Curiozera), validade "No expiration").
  2. **Instagram**: developers.facebook.com → seu app → *Configuração da API com login do Instagram* →
     **Gerar token** da @gamezeraofc → colar.
  3. **Celular**: Mostrar QR code → no celular, abrir o site → Ajustes → Ler QR → Ativar notificações.

## Arquivos

| Arquivo | Função |
|---|---|
| `server.py` | Agenda, gera, sobe, avisa, publica |
| `video/modelo.html`, `video/gerar.py`, `video/musica.py` | Modelo do vídeo, montagem e trilha |
| `index.html`, `app.js`, `styles.css`, `sync.js` | App (PC e celular) |
| `sw.js`, `manifest.webmanifest`, `config.js` | App instalável + notificações (chave VAPID pública) |
| `dados.json`, `push_vapid.pem` | Tokens e chave privada: só no PC, fora do git |

Publicar mudança no app: `python versao.py`, depois `git add -A`, `git commit`, `git push`.
