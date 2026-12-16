# 🤖 Robô de Postagem Diária — Cg Essência Store

Todo dia às 18h ele publica uma estampa nova no Instagram, revezando
**católica → geek → católica → geek → outra**, sem nunca repetir.
Roda de graça no GitHub (não precisa deixar computador ligado).

---

## Passo 1 — Deixar o Instagram pronto (uma vez só)

1. No app do Instagram: **Configurações → Tipo de conta → Mudar para conta profissional**
   (escolha "Empresa" ou "Criador de conteúdo").
2. Acesse **developers.facebook.com**, entre com seu Facebook e clique em **Criar app**.
   - Tipo de caso de uso: **"Gerenciar mensagens e conteúdo no Instagram"**.
3. Dentro do app, vá em **Instagram → Configuração da API com login do Instagram**.
4. Em **"Gerar tokens de acesso"**, clique em **Adicionar conta** e conecte a Cg Essência Store.
5. Clique em **Gerar token**. Copie e guarde:
   - o **token** (texto longo começando com `IG...`)
   - o **ID da conta do Instagram** (número que aparece ao lado da conta)
6. Confirme que a permissão **instagram_business_content_publish** está ativa.

> ⚠️ O token vale ~60 dias. Coloque um lembrete no celular para gerar outro
> a cada 50 dias e atualizar no GitHub (Passo 3). Se esquecer, o robô só para
> de postar — nada quebra.

## Passo 2 — Criar o repositório no GitHub

1. Crie uma conta em **github.com** (grátis).
2. Clique em **New repository** → nome `robo-instagram` → marque **Public** → **Create**.
   (Precisa ser público para o Instagram conseguir baixar as fotos.)
3. Clique em **uploading an existing file** e envie todos os arquivos desta pasta,
   **incluindo a pasta `.github`**.
4. Crie a pasta `fotos` e coloque nela os mockups das camisas **em JPG**.

## Passo 3 — Guardar as senhas com segurança

No repositório: **Settings → Secrets and variables → Actions → New repository secret**

| Nome              | Valor                         |
|-------------------|-------------------------------|
| `IG_USER_ID`      | o ID da conta (Passo 1)       |
| `IG_ACCESS_TOKEN` | o token (Passo 1)             |

## Passo 4 — Cadastrar as estampas

Edite o `posts.csv` (dá pra abrir no Excel/Google Planilhas e salvar como CSV):

| arquivo                  | categoria | nome                    | legenda (opcional) |
|--------------------------|-----------|-------------------------|--------------------|
| nossa-senhora.jpg        | catolica  | Nossa Senhora Aparecida |                    |
| dragao-pixel.jpg         | geek      | Dragão Pixel            |                    |

- **categoria**: `catolica`, `geek` ou `outra`
- **legenda vazia** → o robô escreve uma sozinho, com hashtags e chamada pro direct.
- **legenda preenchida** → ele usa a sua.
- O nome do arquivo tem que ser **igual** ao da foto na pasta `fotos`
  (sem acento e sem espaço é mais seguro).

## Passo 5 — Testar

Vá em **Actions → Postar no Instagram → Run workflow**. Em ~1 minuto o post aparece.
A partir daí ele posta sozinho todo dia às 18h.

---

### Dúvidas comuns

- **Mudar o horário:** em `.github/workflows/postar.yml`, altere `"0 21 * * *"`
  (horário em UTC; Brasília = UTC − 3. Ex.: 12h → `"0 15 * * *"`).
- **Mudar a ordem das categorias:** edite a linha `RODIZIO` no `robo_instagram.py`.
- **Acabaram as estampas:** o robô avisa e não posta. É só adicionar mais fotos e linhas no CSV.
- **Ver o que já foi postado:** arquivo `postados.json`.
- **Erro no post:** em Actions, clique na execução vermelha para ver a mensagem.
  O GitHub também manda um e-mail avisando.
