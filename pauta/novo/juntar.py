import json, os, glob, sys
B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
velha = [i["id"] for i in json.load(open(os.path.join(B, "fila.json"), encoding="utf-8"))["itens"]]
novos = {}
for f in sorted(glob.glob(os.path.join(B, "novo", "*.json"))):
    for it in json.load(open(f, encoding="utf-8"))["itens"]:
        novos[it["id"]] = it
faltam = [i for i in velha if i not in novos]
probs = []
for iid, it in novos.items():
    pasta = os.path.join(B, "imagens", iid)
    cred = {}
    if os.path.exists(os.path.join(pasta, "creditos.json")):
        cred = json.load(open(os.path.join(pasta, "creditos.json"), encoding="utf-8"))
    palavras = sum(len(c["fala"].split()) for c in it["cenas"])
    for c in it["cenas"]:
        im = c.get("imagem")
        if im and not os.path.exists(os.path.join(pasta, im)):
            probs.append(f"{iid}: falta imagem {im}")
        elif im and im not in cred and not im.startswith(("loja", "ragnarok", "uncharted")):
            probs.append(f"{iid}: sem crédito {im}")
    print(f"{iid:22s} {palavras:4d} palavras ~{palavras/2.45+6*0.5+2.6:.0f}s")
print("faltam itens:", faltam)
print("\n".join(probs) or "imagens OK")
if "--gravar" in sys.argv and not faltam and not probs:
    json.dump({"itens": [novos[i] for i in velha]}, open(os.path.join(B, "fila.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("fila.json gravada")
