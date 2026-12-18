"""
Robô de postagem diária no Instagram — Cg Essência Store

Como funciona:
  1. Lê a lista de posts em posts.csv (arquivo da imagem, categoria, legenda).
  2. Escolhe a próxima estampa ainda não postada, alternando as categorias
     (ex.: católica, geek, católica, geek, outra...).
  3. Se a legenda estiver vazia, a IA do Claude olha a estampa e escreve
     uma legenda própria para ela (se não houver chave da IA, usa modelos prontos).
  4. Publica no Instagram pela API oficial (login unificado).
  5. Anota o que foi postado em postados.json, para nunca repetir.

Variáveis de ambiente necessárias (configuradas como "Secrets" no GitHub):
  IG_USER_ID       -> ID da conta profissional do Instagram
  IG_ACCESS_TOKEN  -> token de acesso de longa duração
  IMAGE_BASE_URL   -> endereço público da pasta de fotos
                      (preenchido automaticamente pelo GitHub Actions)
  ANTHROPIC_API_KEY -> (opcional) chave da API do Claude, para legendas com IA

Teste sem postar nada:
  python robo_instagram.py --teste
"""

import base64
import csv
import subprocess
import json
import os
import random
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

PASTA = Path(__file__).resolve().parent
ARQ_POSTS = PASTA / "posts.csv"
ARQ_POSTADOS = PASTA / "postados.json"
PASTA_FOTOS = PASTA / "fotos"
PASTA_PRONTAS = PASTA / "prontas"  # fotos já ajustadas para o Instagram

API = "https://graph.facebook.com/v24.0"

# Ordem em que as categorias se revezam. "catolica" e "geek" aparecem mais vezes
# porque são o foco da loja.
RODIZIO = ["catolica", "geek", "catolica", "geek", "outra"]

# Legendas automáticas (usadas quando a coluna "legenda" do CSV estiver vazia)
LEGENDAS_PADRAO = {
    "catolica": [
        "✝️ Vista a sua fé com estilo! Estampa {nome} disponível agora na Cg Essência Store.",
        "🙏 Fé que se veste. Conheça a nossa camisa {nome}!",
        "✨ Para quem leva Deus no coração e no estilo: camisa {nome}.",
    ],
    "geek": [
        "🎮 Atenção, nerds de plantão! A camisa {nome} chegou na Cg Essência Store.",
        "🚀 Estilo geek para o dia a dia: estampa {nome}.",
        "👾 Mostre seu lado geek com a camisa {nome}!",
    ],
    "outra": [
        "👕 Novidade na Cg Essência Store: estampa {nome}!",
        "🔥 Estilo e conforto: conheça a camisa {nome}.",
    ],
}

HASHTAGS = {
    "catolica": "#modacatolica #camisacatolica #fe #catolico #jesus #deus #cgessenciastore",
    "geek": "#geek #nerd #camisageek #modageek #culturapop #cgessenciastore",
    "outra": "#camisaestampada #moda #estilo #cgessenciastore",
}

CHAMADA = "\n\n📲 Peça pelo direct ou pelo link na bio!"


# ----------------------------------------------------------------------------
# Leitura e escolha do próximo post
# ----------------------------------------------------------------------------

def carregar_posts():
    with open(ARQ_POSTS, encoding="utf-8-sig", newline="") as f:
        linhas = list(csv.DictReader(f))
    posts = []
    for l in linhas:
        arquivo = (l.get("arquivo") or "").strip()
        if not arquivo:
            continue
        cat = (l.get("categoria") or "outra").strip().lower()
        cat = cat.replace("ó", "o").replace("católica", "catolica")
        if cat not in LEGENDAS_PADRAO:
            cat = "outra"
        posts.append({
            "arquivo": arquivo,
            "categoria": cat,
            "nome": (l.get("nome") or Path(arquivo).stem.replace("-", " ").replace("_", " ")).strip(),
            "legenda": (l.get("legenda") or "").strip(),
        })
    return posts


def carregar_postados():
    if ARQ_POSTADOS.exists():
        return json.loads(ARQ_POSTADOS.read_text(encoding="utf-8"))
    return []


def salvar_postados(postados):
    ARQ_POSTADOS.write_text(json.dumps(postados, ensure_ascii=False, indent=2), encoding="utf-8")


def _normalizar(nome):
    import unicodedata
    base = unicodedata.normalize("NFKD", Path(nome).stem).encode("ascii", "ignore").decode()
    return "".join(c for c in base.lower() if c.isalnum())


def achar_foto(arquivo):
    """Acha a foto mesmo com diferença de maiúscula, acento, espaço, _ ou - e extensão."""
    exato = PASTA_FOTOS / arquivo
    if exato.exists():
        return exato
    alvo = _normalizar(arquivo)
    if PASTA_FOTOS.exists():
        for f in PASTA_FOTOS.iterdir():
            if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") and _normalizar(f.name) == alvo:
                return f
    return None


def escolher_proximo(posts, postados):
    ja_foi = {p["arquivo"] for p in postados}
    pendentes = []
    for p in posts:
        if p["arquivo"] in ja_foi:
            continue
        if achar_foto(p["arquivo"]) is None:
            print(f"⚠️  Pulando {p['arquivo']}: foto não encontrada na pasta fotos/")
            continue
        pendentes.append(p)
    if not pendentes:
        return None

    # Descobre qual categoria é a vez, com base em quantos posts já foram feitos
    inicio = len(postados) % len(RODIZIO)
    ordem = RODIZIO[inicio:] + RODIZIO[:inicio]
    for cat in ordem:
        da_vez = [p for p in pendentes if p["categoria"] == cat]
        if da_vez:
            return da_vez[0]
    return pendentes[0]


MODELO_IA = "claude-haiku-5-5"

INSTRUCOES_IA = """Você é o social media da Cg Essência Store, uma loja brasileira de camisas
estampadas (foco em estampas católicas e geek). Olhe a imagem do mockup e escreva
UMA legenda de Instagram em português do Brasil para esta camisa.

Dados da camisa:
- Nome da estampa: {nome}
- Categoria: {categoria}

Regras:
- Comece com uma frase de impacto que fale da estampa que aparece na imagem
  (cores, desenho, frase escrita nela, estilo).
- Tom: {tom}
- 2 a 4 frases curtas, com alguns emojis (sem exagero).
- Termine com: "📲 Peça pelo direct ou pelo link na bio!"
- Depois, numa linha separada, 6 a 10 hashtags relevantes em português,
  sempre incluindo #cgessenciastore.
- Não invente preço, tamanhos, promoções ou prazos.
- Não cite marcas, personagens ou franquias pelo nome.
- Responda só com a legenda, sem aspas e sem explicações."""

TOM = {
    "catolica": "acolhedor e cheio de fé, respeitoso com a religião",
    "geek": "divertido e descontraído, falando com o público nerd/gamer",
    "outra": "leve e moderno, destacando estilo e conforto",
}


def legenda_com_ia(post, caminho_foto):
    chave = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not chave:
        return None
    dados_img = caminho_foto.read_bytes()
    if dados_img[:8] == b"\x89PNG\r\n\x1a\n":
        tipo_img = "image/png"
    elif dados_img[:3] == b"\xff\xd8\xff":
        tipo_img = "image/jpeg"
    elif dados_img[:4] == b"RIFF" and dados_img[8:12] == b"WEBP":
        tipo_img = "image/webp"
    else:
        tipo_img = "image/jpeg"
    if len(dados_img) > 3_500_000:
        print("Imagem grande demais para a IA (máx. ~3,5 MB). Usando legenda pronta.")
        return None
    corpo = {
        "model": MODELO_IA,
        "max_tokens": 600,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image", "source": {
                    "type": "base64", "media_type": tipo_img,
                    "data": base64.b64encode(dados_img).decode()}},
                {"type": "text", "text": INSTRUCOES_IA.format(
                    nome=post["nome"], categoria=post["categoria"],
                    tom=TOM[post["categoria"]])},
            ],
        }],
    }
    cabecalhos = {
        "authorization": f"Bearer {chave}",
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    workspace = os.environ.get("ANTHROPIC_WORKSPACE_ID", "").strip()
    if workspace:
        cabecalhos["anthropic-workspace-id"] = workspace
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps(corpo).encode(),
        headers=cabecalhos,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            resp = json.loads(r.read().decode())
        texto = "".join(b.get("text", "") for b in resp.get("content", [])).strip()
        if len(texto) > 2100:  # limite do Instagram é 2.200 caracteres
            texto = texto[:2100]
        return texto or None
    except urllib.error.HTTPError as e:  # se a IA falhar, o post sai mesmo assim
        detalhe = e.read().decode(errors="replace")
        print(f"Não consegui gerar a legenda com IA (erro {e.code}).")
        print(f"Motivo informado pela IA: {detalhe}")
        print("Usando legenda pronta.")
        return None
    except Exception as e:
        print(f"Não consegui gerar a legenda com IA ({e}). Usando legenda pronta.")
        return None


def montar_legenda(post, caminho_foto=None):
    if post["legenda"]:
        texto = post["legenda"]
    elif caminho_foto and (texto_ia := legenda_com_ia(post, caminho_foto)):
        return texto_ia
    else:
        modelo = random.choice(LEGENDAS_PADRAO[post["categoria"]])
        texto = modelo.format(nome=post["nome"])
    if "#" not in texto:
        texto += CHAMADA + "\n\n" + HASHTAGS[post["categoria"]]
    return texto


# ----------------------------------------------------------------------------
# Ajuste automático da imagem para as regras da API do Instagram
#   - formato JPEG
#   - proporção entre 4:5 (retrato) e 1.91:1 (paisagem)
#   - largura máxima 1440 px
# ----------------------------------------------------------------------------

def _carregar_pillow():
    try:
        from PIL import Image, ImageOps
    except ImportError:
        print("Instalando o Pillow (biblioteca de imagens)...")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pillow"], check=True)
        from PIL import Image, ImageOps
    return Image, ImageOps


def preparar_imagem(caminho_foto):
    Image, ImageOps = _carregar_pillow()
    img = Image.open(caminho_foto)
    img = ImageOps.exif_transpose(img).convert("RGB")
    w, h = img.size
    proporcao = w / h

    if proporcao < 0.8:          # alta demais (ex.: 3:4, 9:16) -> corta em cima e embaixo
        novo_h = round(w / 0.8)
        topo = (h - novo_h) // 2
        img = img.crop((0, topo, w, topo + novo_h))
    elif proporcao > 1.91:       # larga demais -> corta nas laterais
        novo_w = round(h * 1.91)
        esq = (w - novo_w) // 2
        img = img.crop((esq, 0, esq + novo_w, h))

    if img.width > 1080:
        img = img.resize((1080, round(img.height * 1080 / img.width)), Image.LANCZOS)

    PASTA_PRONTAS.mkdir(exist_ok=True)
    destino = PASTA_PRONTAS / (Path(caminho_foto).stem + ".jpg")
    img.save(destino, "JPEG", quality=90)
    print(f"Imagem ajustada: {w}x{h} -> {img.width}x{img.height}")
    return destino


def enviar_para_github(arquivo):
    """Salva a foto ajustada no repositório para ela ter um endereço público."""
    rel = str(arquivo.relative_to(PASTA))
    cmds = [
        ["git", "config", "user.name", "robo-instagram"],
        ["git", "config", "user.email", "robo@users.noreply.github.com"],
        ["git", "add", rel],
        ["git", "commit", "-m", f"Imagem pronta: {arquivo.name}"],
        ["git", "push"],
    ]
    for c in cmds:
        r = subprocess.run(c, cwd=PASTA, capture_output=True, text=True)
        if r.returncode != 0 and c[1] != "commit":  # commit sem mudanças não é erro
            raise SystemExit(f"Erro ao salvar a imagem no GitHub: {r.stderr}")
    time.sleep(10)  # dá um tempinho para o GitHub disponibilizar o arquivo


# ----------------------------------------------------------------------------
# API do Instagram
# ----------------------------------------------------------------------------

def chamar_api(metodo, caminho, params):
    dados = urllib.parse.urlencode(params).encode()
    url = f"{API}/{caminho}"
    if metodo == "GET":
        req = urllib.request.Request(url + "?" + dados.decode())
    else:
        req = urllib.request.Request(url, data=dados, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        corpo = e.read().decode(errors="replace")
        raise SystemExit(f"Erro da API do Instagram ({e.code}): {corpo}")


def publicar(image_url, legenda, user_id, token):
    # 1) Cria o "container" da mídia
    r = chamar_api("POST", f"{user_id}/media", {
        "image_url": image_url,
        "caption": legenda,
        "access_token": token,
    })
    container = r["id"]

    # 2) Espera o Instagram processar a imagem
    for _ in range(20):
        st = chamar_api("GET", container, {"fields": "status_code", "access_token": token})
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") == "ERROR":
            raise SystemExit("O Instagram não conseguiu processar a imagem (use JPG de até 8 MB).")
        time.sleep(5)

    # 3) Publica
    r = chamar_api("POST", f"{user_id}/media_publish", {
        "creation_id": container,
        "access_token": token,
    })
    return r["id"]


# ----------------------------------------------------------------------------

def main():
    modo_teste = "--teste" in sys.argv

    posts = carregar_posts()
    postados = carregar_postados()
    post = escolher_proximo(posts, postados)

    if post is None:
        print("⚠️  Nenhuma estampa disponível para postar (todas já foram, ou as fotos")
        print("    não foram encontradas). Adicione novas fotos e linhas no posts.csv!")
        if PASTA_FOTOS.exists():
            print("Fotos que existem na pasta fotos/: " + ", ".join(sorted(f.name for f in PASTA_FOTOS.iterdir())))
        return

    caminho_foto = achar_foto(post["arquivo"])
    foto_pronta = preparar_imagem(caminho_foto)
    legenda = montar_legenda(post, foto_pronta)
    print(f"Próximo post: {post['arquivo']} ({post['categoria']})")
    print("Legenda:\n" + legenda + "\n")

    if modo_teste:
        print("[modo teste] Nada foi postado.")
        return

    user_id = os.environ["IG_USER_ID"]
    token = os.environ["IG_ACCESS_TOKEN"]
    base = os.environ["IMAGE_BASE_URL"].rstrip("/")
    if base.endswith("/fotos"):
        base = base[: -len("/fotos")]
    enviar_para_github(foto_pronta)
    image_url = f"{base}/prontas/{urllib.parse.quote(foto_pronta.name)}"

    media_id = publicar(image_url, legenda, user_id, token)
    postados.append({
        "arquivo": post["arquivo"],
        "categoria": post["categoria"],
        "media_id": media_id,
        "legenda": legenda,
        "data": datetime.now().strftime("%Y-%m-%d %H:%M"),
    })
    salvar_postados(postados)
    restantes = len(posts) - len(postados)
    print(f"✅ Postado! ID {media_id}. Faltam {restantes} estampas na fila.")


if __name__ == "__main__":
    main()
