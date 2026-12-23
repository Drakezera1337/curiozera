"""Troca os roteiros longos (~55 s) pelos curtos (~28 s). Só reaproveita fatos já checados na versão longa.
Cada cena: (fala, "foto1 foto2" ou "GRAFICO", destaque, texto). A ordem aqui é a ordem da fila."""
import json, os, sys
PROPRIAS = {"loja1.jpg","loja2.jpg","loja3.jpg","uncharted.jpg","ragnarok.jpg","ragnarok_disco.jpg"}  # fotos tiradas na loja do dono
FIM = " Comenta aqui e segue pra mais!"
R = [
("xbox-rrod", "Estas luzes custaram *1 bilhão* à Microsoft", [
 ("Essas luzes custaram mais de um bilhão de dólares pra Microsoft.", "anel branco", "", ""),
 ("Quando elas acendiam, o seu Xbox 360 tinha morrido.", "anel2 console", "", "o famoso *anel vermelho*"),
 ("O console esquentava demais, e a solda da placa trincava.", "branco console", "", "o calor *trincava a solda*"),
 ("Em 2007, a Microsoft separou mais de um bilhão só pra consertos, e deu três anos de garantia.", "anel controle branco", "US$ 1,15 bi", "só para *consertos*"),
 ("O seu deu as três luzes?", "controle anel", "", "")]),
("botoes-playstation", "Os botões do PlayStation *têm significado*", [
 ("Você aperta esses botões há anos. Mas sabe o que eles significam?", "simbolos ps1", "", ""),
 ("Quem criou foi Teiyu Goto, designer do primeiro PlayStation.", "console ps1", "", "criados por *Teiyu Goto*"),
 ("O triângulo é o ponto de vista. O quadrado é uma folha de papel, pros menus.", "dualshock simbolos", "", "triângulo: *visão* · quadrado: *papel*"),
 ("E a bolinha e o X? Sim e não! Por isso, no Japão, a bolinha confirmava e o X cancelava.", "simbolos geracoes dualshock", "", "bolinha é *sim*, X é *não*"),
 ("Você sabia dessa?", "ps4 simbolos", "", "")]),
("gta-v", "Este jogo fez *1 bilhão* mais rápido que o cinema", [
 ("Nenhum filme tinha faturado um bilhão de dólares tão rápido quanto esse jogo.", "loja1 loja3", "", ""),
 ("GTA V saiu em 2013 e precisou de apenas três dias.", "loja2 loja1", "3 dias", "para fazer *US$ 1 bilhão*"),
 ("Ele custou cerca de duzentos e sessenta e cinco milhões, contando o marketing.", "north loja3", "US$ 265 mi", "de custo, com o *marketing*"),
 ("E já passou de duzentos milhões de cópias. Só o Minecraft vendeu mais!", "GRAFICO loja1 loja3", "", "o *2º* mais vendido da história"),
 ("Você já zerou o GTA V?", "loja2 loja1", "", "")]),
("sonic", "O Sonic nasceu com *uma missão*", [
 ("A Sega criou o Sonic com uma missão. E não era só correr.", "sonic genesis", "", ""),
 ("Era derrotar o Mario! O mascote antigo, Alex Kidd, não dava conta.", "rivais genesis", "", "ele substituiu o *Alex Kidd*"),
 ("A cor azul veio do logo da Sega. E o jogo passou a vir com o Mega Drive nos Estados Unidos.", "sonic2 megadrive sonic", "1991", "azul como o *logo da Sega*"),
 ("E quem venceu a guerra? O Super Nintendo: quase cinquenta milhões contra trinta.", "GRAFICO megadrive rivais", "", "deu *trabalho* pro Mario"),
 ("Você é time Sonic ou time Mario?", "rivais sonic", "", "")]),
("konami-code", "O código que *esqueceram* dentro do jogo", [
 ("Cima, cima, baixo, baixo, esquerda, direita, esquerda, direita, B, A.", "codigo controle", "", ""),
 ("Esse código existe porque um programador achou o jogo difícil demais pra testar.", "controles nes", "", "o jogo era *difícil demais*"),
 ("Kazuhisa Hashimoto criou o atalho pra versão de Gradius do Nintendinho.", "controle museu", "", "criado para *testar Gradius*"),
 ("E esqueceu de tirar antes do lançamento! Depois, em Contra, ele dava trinta vidas.", "nes controles controle", "30 vidas", "no *Contra* do Nintendinho"),
 ("Você já usou esse código?", "codigo controle", "", "")]),
("crash", "O Crash *quase foi outro bicho*", [
 ("Esse bicho aqui quase virou o Crash Bandicoot.", "wombat crash2", "", ""),
 ("É um wombat! O nome provisório do personagem era Willie, o Wombat.", "wombat crash", "", "*Willie, o Wombat*"),
 ("Depois escolheram o bandicoot, um marsupial australiano quase desconhecido.", "crash2 crash", "", "um marsupial *australiano*"),
 ("E o nome Crash veio do que ele mais faz: quebrar caixas!", "crash estudio", "1996", "nasceu o *Crash*"),
 ("O mesmo estúdio depois fez Uncharted e The Last of Us.", "uncharted estudio", "", "do estúdio de *Uncharted*"),
 ("Qual fase te deixava louco?", "crash2 crash", "", "")]),
("minecraft", "O monstro que *nasceu de um erro*", [
 ("O bicho mais famoso do Minecraft nasceu de um erro.", "creeper paisagem", "", ""),
 ("A primeira versão saiu em 2009, feita por uma pessoa só: o programador Notch.", "notch classico", "2009", "feito por *uma pessoa só*"),
 ("Ele tentou criar um porco, mas trocou a altura pela largura.", "classico paisagem", "", "*altura* trocada pela *largura*"),
 ("Saiu esse bicho verde e comprido: o Creeper! E o jogo virou o mais vendido da história.", "creeper lego paisagem", "+300 milhões", "o jogo *mais vendido* da história"),
 ("Você ainda joga Minecraft?", "lego creeper", "", "")]),
("mortal-kombat", "O jogo que foi parar no *Congresso*", [
 ("Esse jogo era tão violento que foi parar no Congresso dos Estados Unidos.", "raiden grupo", "", ""),
 ("Mortal Kombat saiu em 1992, com atores digitalizados e os famosos fatalities.", "kitana trio", "1992", "os famosos *fatalities*"),
 ("Os pais ficaram chocados. E, em 1994, nasceu a classificação de idade dos games por lá.", "grupo2 raiden kitana", "1994", "nasceu a *ESRB*"),
 ("No Super Nintendo, até o sangue virou suor cinza!", "trio grupo", "", "o sangue virou *suor cinza*"),
 ("Qual é o melhor fatality?", "raiden grupo2", "", "")]),
("gameboy-guerra", "Este Game Boy *passou por uma guerra*", [
 ("Esse Game Boy passou por um bombardeio. Será que ele ainda liga?", "bombardeado vitrine", "", ""),
 ("Ele era de um soldado americano na Guerra do Golfo, em 1991.", "vitrine original", "1991", "na *Guerra do Golfo*"),
 ("O alojamento foi atingido, e o aparelho ficou queimado e derretido.", "bombardeado vitrine", "", "*queimado* e derretido"),
 ("E ele ligou! Rodou até Tetris, e foi parar na loja da Nintendo em Nova York.", "bombardeado familia vitrine", "", "ligou e *rodou Tetris*"),
 ("Você teve um Game Boy?", "color familia", "", "")]),
("resident-evil", "Resident Evil *tem outro nome*", [
 ("No Japão, Resident Evil não se chama Resident Evil.", "rpd chris", "", ""),
 ("O primeiro saiu em 1996, inspirado num terror antigo da Capcom: Sweet Home.", "mikami jill", "1996", "inspirado em *Sweet Home*"),
 ("Nos Estados Unidos, o nome original já tinha dono. Então a Capcom fez um concurso entre os funcionários.", "capcom rpd mikami", "", "um *concurso* escolheu o nome"),
 ("Venceu Resident Evil. Mas, no Japão, ele é Biohazard!", "dimitrescu jill", "", "no Japão é *Biohazard*"),
 ("Qual te deu mais medo?", "chris dimitrescu", "", "")]),
("street-fighter-combo", "O erro que mudou os *jogos de luta*", [
 ("Um erro mudou pra sempre os jogos de luta.", "fliper grupo", "", ""),
 ("Nos testes de Street Fighter II, dava pra cancelar um golpe no meio e emendar outro.", "ryu_chun ken_ryu", "1991", "cancelar um golpe *no meio*"),
 ("O produtor achou aquilo difícil demais de fazer, e deixou no jogo.", "snes fliper", "", "o *bug* ficou no jogo"),
 ("Assim nasceram os combos! E viraram regra em quase todo jogo de luta.", "ken_ryu grupo", "", "nasceram os *combos*"),
 ("Qual era o seu lutador?", "ryu_chun grupo", "", "")]),
("pokemon", "A franquia que *mais faturou* no mundo", [
 ("A franquia que mais faturou no mundo não é Star Wars, nem Mickey.", "cartas gbc", "", ""),
 ("Ela começou em 1996, num cartucho de Game Boy.", "cartuchos gbc", "1996", "num cartucho de *Game Boy*"),
 ("O criador colecionava insetos quando criança e quis passar essa sensação.", "ash cosplay", "", "inspirada numa *coleção de insetos*"),
 ("É Pokémon! Mais de cem bilhões de dólares, somando jogos, cartas e brinquedos.", "pikachus center cartas", "US$ 100 bi", "é *Pokémon*!"),
 ("Qual foi o seu primeiro Pokémon?", "cosplay pikachus", "", "")]),
("et-atari", "O que a Atari *enterrou no deserto*?", [
 ("Em 1983, a Atari enterrou um fracasso no meio do deserto.", "escavacao operario", "", ""),
 ("Eram caminhões de jogos encalhados, como o do E.T., feito em cerca de cinco semanas.", "cartucho aterro", "5 semanas", "para fazer o jogo do *E.T.*"),
 ("Por décadas, muita gente achou que era lenda.", "operario aterro", "", "parecia só uma *lenda*"),
 ("Até que, em 2014, escavaram o lugar e acharam os cartuchos!", "achado escavacao", "2014", "*acharam* os cartuchos"),
 ("Você conhecia essa história?", "exposicao achado", "", "")]),
("mario-64", "Quem *filmava* o Mario 64?", [
 ("Em Mario 64, a câmera era um personagem. Você sabe qual?", "n64 controle", "", ""),
 ("O jogo saiu em 1996 e foi um dos primeiros de plataforma em 3D de verdade.", "cartucho museu", "1996", "plataforma em *3D de verdade*"),
 ("No analógico, o Mario andava ou corria conforme a força do seu dedo.", "controle cores", "", "o *analógico* dava a velocidade"),
 ("E quem filmava tudo era o Lakitu, aquele da nuvem!", "museu n64", "", "a câmera era o *Lakitu*"),
 ("Você pegou as cento e vinte estrelas?", "cores n64", "", "")]),
("easter-egg", "O *protesto escondido* num jogo da Atari", [
 ("Um programador escondeu um protesto dentro de um jogo da Atari.", "atari_tv caixa", "", ""),
 ("A Atari não colocava o nome dos criadores nos jogos.", "atari cartuchos", "", "criadores *sem crédito*"),
 ("Então Warren Robinett fez uma sala secreta em Adventure, com o próprio nome.", "robinett atari_tv", "", "uma *sala secreta* com o nome dele"),
 ("Um diretor gostou e chamou aquilo de ovo de Páscoa. Nasceu o easter egg!", "cartuchos caixa", "", "nasceu o *easter egg*"),
 ("Qual segredo de game te marcou?", "robinett atari", "", "")]),
("god-of-war-2018", "O que God of War *não tem*?", [
 ("God of War de 2018 não tem uma coisa que quase todo jogo tem.", "goty barlog", "", ""),
 ("A ideia foi do diretor Cory Barlog, e parte da equipe achou que não ia dar certo.", "barlog barlog2", "", "ideia de *Cory Barlog*"),
 ("São os cortes de câmera! A aventura inteira parece uma única filmagem.", "barlog2 goty2", "", "*nenhum corte* de câmera"),
 ("Deu tão certo que foi o Jogo do Ano, e o Ragnarok repetiu a ideia.", "goty ragnarok", "Jogo do Ano", "no *The Game Awards 2018*"),
 ("Qual God of War é o seu favorito?", "ragnarok_disco ragnarok", "", "")]),
("ps4", "O botão que *nasceu no PS4*", [
 ("Lembra quando o controle ganhou um botão só pra compartilhar?", "controle console", "", ""),
 ("Foi no PS4, em 2013: o botão Share.", "controle vitrine", "2013", "nasceu o botão *Share*"),
 ("Dava pra gravar vídeo, tirar print e até transmitir ao vivo.", "console controle", "", "gravar, printar e *transmitir*"),
 ("E o PS4 passou de cento e dezessete milhões. Entre os PlayStation, só perde pro PS2!", "GRAFICO familia vitrine", "", "o *2º* PlayStation mais vendido"),
 ("Você ainda joga no PS4?", "pro vitrine", "", "")]),
("tetris", "O criador do Tetris *não ganhava nada*", [
 ("O criador de um dos jogos mais famosos do mundo passou anos sem ganhar nada.", "gigante pajitnov", "", ""),
 ("Alexey Pajitnov fez o Tetris em 1984, em Moscou, num computador sem gráficos.", "elektronika pajitnov", "1984", "criado em *Moscou*"),
 ("Só que o jogo pertencia ao governo soviético.", "cartucho elektronika", "", "era do *governo soviético*"),
 ("Vendeu trinta e cinco milhões no Game Boy, e ele só começou a receber em 1996!", "gameboy pajitnov cartucho", "35 milhões", "de cópias no *Game Boy*"),
 ("Qual é o seu recorde no Tetris?", "gigante gameboy", "", "")]),
("pacman", "O Pac-Man nasceu *de uma comida*", [
 ("O Pac-Man nasceu de uma comida. Você sabe qual?", "fliper labirinto", "", ""),
 ("O criador, Toru Iwatani, queria atrair mais gente pros fliperamas, cheios de jogos de tiro.", "iwatani mesa", "1980", "um fliperama *sem tiro*"),
 ("Ele contou que viu uma pizza sem uma fatia e enxergou uma boca aberta!", "gigante fliper", "", "uma pizza *sem uma fatia*"),
 ("E o jogo não tem final: na fase duzentos e cinquenta e seis, um bug estraga a tela.", "labirinto gigante mesa", "Fase 256", "um *bug* estraga a tela"),
 ("Qual fantasma te pegava mais?", "mesa fliper", "", "")]),
("rdr2", "Por que este jogo levou *8 anos*?", [
 ("Por que esse jogo levou cerca de oito anos pra ficar pronto?", "loja1 north", "", ""),
 ("Red Dead Redemption 2 teve mais de mil atores, gravados com captura de movimento.", "elenco loja3", "", "*mais de mil atores*"),
 ("O cavalo reage ao frio, a lama gruda na roupa e até a barba do Arthur cresce.", "loja2 loja1", "", "até a *barba* cresce"),
 ("O resultado: mais de setenta milhões de cópias!", "loja3 north", "+70 milhões", "de cópias *vendidas*"),
 ("Você já zerou Red Dead 2?", "loja1 loja2", "", "")]),
("zelda", "O cartucho que *guardava um segredo*", [
 ("Esse cartucho dourado tinha uma bateria dentro. Sabe pra quê?", "dourado nes", "", ""),
 ("É The Legend of Zelda, que chegou ao NES americano em 1987.", "nes cosplay", "1987", "chegou ao *NES* nos EUA"),
 ("A bateria guardava o seu progresso. Foi um dos primeiros jogos de console a salvar!", "dourado museu nes", "", "um dos primeiros a *salvar*"),
 ("E a ideia veio da infância do Miyamoto, explorando matas e cavernas no Japão.", "museu botw", "", "inspirado na *infância* do criador"),
 ("Qual é o melhor Zelda?", "botw cosplay", "", "")]),
("doom", "O jogo que roda *até em geladeira*", [
 ("Esse jogo já rodou em calculadora, em caixa eletrônico e até em geladeira.", "calc quakecon", "", ""),
 ("É Doom, de 1993, criado por John Carmack e John Romero.", "carmack romero", "1993", "de *Carmack* e *Romero*"),
 ("Em 1997, o código foi liberado de graça, e os fãs levaram o jogo pra todo lado.", "carmack2 romero2", "1997", "código *liberado de graça*"),
 ("Virou desafio: saiu um aparelho novo, alguém pergunta: roda Doom?", "calc quakecon", "", "*roda Doom?*"),
 ("Onde você rodaria Doom?", "romero calc", "", "")]),
("final-fantasy", "Por que é Final *se tem 16 jogos*?", [
 ("Se o nome é Final Fantasy, por que já tem dezesseis jogos principais?", "cosplay cloud", "", ""),
 ("Em 1987, o criador Hironobu Sakaguchi disse que largaria os games se o jogo fracassasse.", "sakaguchi premio", "1987", "ele ia *largar os games*"),
 ("Era a fantasia final dele. E a Square também precisava muito de um sucesso.", "ff6 sakaguchi", "", "a *fantasia final* dele"),
 ("Deu certo! A série já passou de cento e setenta milhões de cópias.", "premio cloud", "+170 milhões", "de cópias da *série*"),
 ("Qual você mais jogou?", "cosplay ff6", "", "")]),
("switch", "O recorde *mais rápido* da Nintendo", [
 ("A Nintendo nunca tinha vendido um console tão rápido quanto esse.", "switch2 joycon2", "", ""),
 ("Em 2025, o Switch 2 vendeu três milhões e meio em apenas quatro dias.", "joycon2 switch2", "4 dias", "para vender *3,5 milhões*"),
 ("O primeiro, de 2017, já misturava TV e portátil num aparelho só.", "dock switch1", "2017", "TV e *portátil* num só"),
 ("No novo, o controle encaixa com ímã e até vira mouse!", "joycon2 portatil", "", "o Joy-Con vira *mouse*"),
 ("Você já tem o Switch 2?", "switch2 portatil", "", "")]),
("fortnite-show", "O show lotado *sem ninguém sair de casa*", [
 ("Doze milhões de pessoas no mesmo show. E ninguém saiu de casa.", "palco danca", "", ""),
 ("Em abril de 2020, Travis Scott fez um show dentro do Fortnite.", "travis palco", "2020", "*Travis Scott* no Fortnite"),
 ("Uma versão gigante dele andava pelo mapa, no meio dos jogadores.", "travis onibus", "", "um Travis *gigante* no mapa"),
 ("Somando todas as sessões, foram quase vinte e oito milhões de pessoas!", "danca cosplay", "28 milhões", "somando *todas as sessões*"),
 ("Você estava lá?", "palco onibus", "", "")]),
("halo-2", "O jogo que *bateu o cinema* em 1 dia", [
 ("Em um único dia, esse jogo faturou mais que estreias de cinema.", "chief fila", "", ""),
 ("Halo 2 saiu em 2004, com fila de madrugada em milhares de lojas.", "fila xbox", "2004", "filas de *madrugada*"),
 ("Foram cento e vinte e cinco milhões de dólares em vinte e quatro horas.", "xbox chief2", "US$ 125 mi", "em *24 horas*"),
 ("E foi o jogo mais jogado da Xbox Live por quase dois anos!", "dupla chief", "", "levou o *online* pro console"),
 ("Você jogou Halo no Xbox?", "chief2 dupla", "", "")]),
("ps5", "O segredo do *gatilho* do PS5", [
 ("O gatilho desse controle muda de peso enquanto você joga.", "gatilhos dualsense", "", ""),
 ("No PS5, ele fica duro ou leve conforme a ação. Puxar um arco dá resistência de verdade.", "dualsense gatilhos", "", "gatilhos *adaptáveis*"),
 ("E a vibração imita até chuva e areia!", "jogando dualsense", "", "imita *chuva e areia*"),
 ("Lançado em 2020, o PS5 ficou meses esgotado e já passou de oitenta milhões.", "ps5 familia", "+80 milhões", "de *PS5* vendidos"),
 ("Normal, Slim ou Pro?", "dualsense ps5", "", "")]),
]
AQUI = os.path.dirname(os.path.abspath(__file__)); FILA = os.path.join(AQUI, "..", "fila.json")
F = json.load(open(FILA, encoding="utf-8")); velho = {i["id"]: i for i in F["itens"]}; novos = []; erros = []
for id_, gancho, cenas in R:
    v = velho[id_]; pasta = os.path.join(AQUI, "..", "imagens", id_)
    cred = json.load(open(os.path.join(pasta, "creditos.json"), encoding="utf-8")); cs = []
    for k, (fala, fotos, dest, texto) in enumerate(cenas):
        c = {"fala": fala + (FIM if k == len(cenas) - 1 else "")}
        if fotos.startswith("GRAFICO"):
            fotos = fotos[7:]
            c["grafico"] = next(x["grafico"] for x in v["cenas"] if x.get("grafico"))
        if fotos.strip():
            c["imagens"] = [f + ".jpg" for f in fotos.split()]
            for f in c["imagens"]:
                if not os.path.exists(os.path.join(pasta, f)): erros.append(f"{id_}: falta {f}")
                if f not in cred and f not in PROPRIAS: erros.append(f"{id_}: sem crédito {f}")
        if dest: c["destaque"] = dest
        if texto: c["texto"] = texto
        cs.append(c)
    novos.append({**v, "gancho": gancho, "cenas": cs})
    n = sum(len(c["fala"].split()) for c in cs); print(f"{id_:22}{n:4} palavras  gancho {len(gancho.replace('*',''))} letras")
resto = [i for i in F["itens"] if i["id"] not in {r[0] for r in R}]
print("mantidos no formato antigo:", [i["id"] for i in resto]); print("ERROS:", erros)
if "--gravar" in sys.argv and not erros:
    json.dump({**F, "itens": resto + novos}, open(FILA, "w", encoding="utf-8"), ensure_ascii=False, indent=1); print("gravado", len(resto + novos))
