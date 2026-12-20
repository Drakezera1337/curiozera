"""Trilha chiptune sintetizada + efeitos, sem direitos autorais.
Uso: gerar_trilha(caminho_wav, duracao, cenas=[(inicio,dur),...], destaques=[t,...], semente=int)
"""
import numpy as np, wave

SR = 48000

def _env(n, a=0.005, r=0.08):
    t = np.arange(n) / SR
    e = np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / max(r, 1e-4))
    return e

def _quadrada(f, n, duty=0.5):
    t = np.arange(n) / SR
    return np.where((t * f) % 1 < duty, 1.0, -1.0)

def _tri(f, n):
    t = np.arange(n) / SR
    return 2 * np.abs(2 * ((t * f) % 1) - 1) - 1

def _nota(m):
    return 440 * 2 ** ((m - 69) / 12)

PROGRESSOES = [
    [(57, "m"), (53, ""), (48, ""), (55, "")],   # Am F C G
    [(48, ""), (55, ""), (57, "m"), (53, "")],   # C G Am F
    [(50, "m"), (55, ""), (48, ""), (57, "m")],  # Dm G C Am
    [(52, "m"), (48, ""), (55, ""), (50, "")],   # Em C G D
]

def _add(buf, sig, i):
    if i >= len(buf):
        return
    sig = sig[: len(buf) - i]
    buf[i : i + len(sig)] += sig

def gerar_trilha(saida, duracao, cenas=(), destaques=(), semente=0):
    rng = np.random.default_rng(semente)
    bpm = int(rng.choice([104, 110, 116, 120]))
    prog = PROGRESSOES[semente % len(PROGRESSOES)]
    transp = int(rng.integers(-2, 3))
    beat = 60 / bpm
    n = int(duracao * SR)
    mus = np.zeros(n)
    bat = np.zeros(n)
    sfx = np.zeros(n)
    nb = int(duracao / beat) + 1
    padrao_arp = rng.permutation([0, 1, 2, 1, 2, 0, 2, 1])
    for b in range(nb):
        i = int(b * beat * SR)
        compasso = b // 4
        raiz, tipo = prog[compasso % len(prog)]
        raiz += transp
        acorde = [raiz, raiz + (3 if tipo == "m" else 4), raiz + 7]
        # bateria
        kn = int(0.25 * SR)
        if b % 4 in (0, 2) or (b % 8 == 7):
            t = np.arange(kn) / SR
            f = 50 + 90 * np.exp(-t * 40)
            _add(bat, 0.9 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 14), i)
        if b % 4 in (1, 3):
            sn = int(0.18 * SR)
            _add(bat, 0.35 * rng.standard_normal(sn) * _env(sn, 0.001, 0.05), i)
        for h in (0, 0.5):
            hn = int(0.05 * SR)
            ru = rng.standard_normal(hn)
            ru = np.diff(np.concatenate([[0], ru]))  # brilho
            _add(bat, 0.10 * ru * _env(hn, 0.001, 0.012), i + int(h * beat * SR))
        # baixo (colcheias)
        for h in (0, 0.5):
            bn = int(beat * 0.45 * SR)
            _add(mus, 0.22 * _tri(_nota(raiz - 12), bn) * _env(bn, 0.004, 0.18), i + int(h * beat * SR))
        # arpejo quadrado (semicolcheias)
        for s in range(4):
            idx = padrao_arp[(b * 4 + s) % 8]
            m = acorde[idx % 3] + 12
            an = int(beat / 4 * 0.9 * SR)
            _add(mus, 0.07 * _quadrada(_nota(m), an, 0.25) * _env(an, 0.002, 0.07), i + int(s * beat / 4 * SR))
        # pad
        if b % 4 == 0:
            pn = int(beat * 4 * SR)
            pad = sum(_tri(_nota(x), pn) for x in acorde) / 3
            e = np.minimum(1, np.arange(pn) / (0.3 * SR)) * np.minimum(1, (pn - np.arange(pn)) / (0.3 * SR))
            _add(mus, 0.06 * pad * e, i)
    # efeitos: whoosh na troca de cena, "plim" nos destaques
    for (t0, _d) in cenas[1:]:
        wn = int(0.45 * SR)
        ru = rng.standard_normal(wn)
        k = np.exp(-np.linspace(3, 0.3, wn))
        sw = np.convolve(ru, np.ones(12) / 12, mode="same") * k * np.hanning(wn)
        _add(sfx, 0.45 * sw / (np.abs(sw).max() + 1e-9), max(0, int((t0 - 0.3) * SR)))
    for t0 in destaques:
        pn = int(0.35 * SR)
        tt = np.arange(pn) / SR
        plim = (np.sin(2 * np.pi * 1318 * tt) + 0.5 * np.sin(2 * np.pi * 1976 * tt)) * np.exp(-tt * 9)
        _add(sfx, 0.22 * plim, int((t0 + 0.25) * SR))
    mix = 0.8 * mus + 0.7 * bat
    # fade
    f = int(0.4 * SR)
    mix[:f] *= np.linspace(0, 1, f)
    mix[-int(1.2 * SR):] *= np.linspace(1, 0, int(1.2 * SR))
    mix = mix / (np.abs(mix).max() + 1e-9) * 0.55 + sfx
    mix = np.tanh(mix * 1.1) * 0.9
    est = np.stack([mix, mix], 1)
    pcm = (np.clip(est, -1, 1) * 32767).astype(np.int16)
    with wave.open(saida, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return bpm
