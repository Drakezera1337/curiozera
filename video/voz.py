"""Narração com voz neural (edge-tts, voz pt-BR Antonio). Um arquivo por cena."""
import asyncio, json, subprocess

VOZ = "pt-BR-AntonioNeural"
VELOCIDADE = "+14%"
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


async def _falar(texto, saida):
    import edge_tts
    await edge_tts.Communicate(texto, VOZ, rate=VELOCIDADE).save(saida)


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
