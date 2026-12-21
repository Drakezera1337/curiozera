"""Narração com voz neural (edge-tts, voz pt-BR Antonio). Um arquivo por cena."""
import asyncio, json, subprocess

VOZ = "pt-BR-AntonioNeural"
VELOCIDADE = "+14%"
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


async def _falar(texto, saida):
    """Grava o mp3 e guarda o tempo de cada palavra em <saida>.palavras.json (para as legendas)."""
    import edge_tts
    com = edge_tts.Communicate(texto, VOZ, rate=VELOCIDADE, boundary="WordBoundary")
    palavras = []
    with open(saida, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                palavras.append({"p": ch["text"], "t": ch["offset"] / 1e7, "d": ch["duration"] / 1e7})
    with open(saida + ".palavras.json", "w", encoding="utf-8") as f:
        json.dump(palavras, f, ensure_ascii=False)


def falar(texto, saida_mp3, tentativas=3):
    for i in range(tentativas):
        try:
            asyncio.run(_falar(texto, saida_mp3))
            return duracao(saida_mp3)
        except Exception:  # noqa: BLE001  (serviço da Microsoft falhou: tenta de novo)
            if i == tentativas - 1:
                raise


def duracao(arquivo):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", arquivo],
                       capture_output=True, text=True, creationflags=SEM_JANELA)
    return float(json.loads(r.stdout)["format"]["duration"])
