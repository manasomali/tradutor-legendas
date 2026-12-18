# Tradutor de Legendas

Programa para Windows que traduz legendas `.srt` do **inglês para o português do Brasil**,
**de graça**, com um modelo de inteligência artificial rodando no seu próprio computador. Não
precisa de conta nem de chave, não tem limite de uso e, depois de instalado, funciona sem internet.

O modelo é o **TranslateGemma 12B**, do Google, feito especialmente para tradução. Ele roda pelo
[Ollama](https://ollama.com), que o próprio programa instala para você.

![Tela de tradução](docs/screenshots/traduzir.png)

## Funcionalidades

- **Arraste e solte**: arquivos `.srt` ou uma pasta inteira (com subpastas). Também dá para usar o
  botão direito numa legenda, no Explorador de Arquivos: **Traduzir para português**.
- **Fila**: traduz uma legenda depois da outra, com o progresso e o tempo restante de cada uma.
- **Pausar e continuar**: o progresso fica salvo. Se fechar no meio, a tradução continua de onde
  parou.
- **Prévia**: mostra o original e a tradução lado a lado, fala por fala.
- **Mantém a legenda intacta**: tempos, numeração, itálico (`<i>`), posição (`{\an8}`), `♪` e
  diálogos (`- Oi.` / `- Tudo bem?`). As quebras de linha são refeitas para caber na tela.
- **Legendas para surdos**: `[DOOR SLAMS]` → `[PORTA BATE]`, `(sighs)` → `(suspira)`.
- **Contexto**: traduz 20 falas por vez, para o modelo entender a conversa. Confere a numeração de
  cada lote e, se o modelo se confundir, divide o lote e refaz, para nenhuma fala sair do lugar.
- Salva como `Filme.pt-BR.srt` ao lado da original (ou numa pasta à sua escolha), em UTF-8, com a
  opção de BOM para TVs e players antigos.
- Tema escuro e claro.

| Original e tradução | Tema claro |
|---|---|
| ![Prévia](docs/screenshots/previa.png) | ![Tema claro](docs/screenshots/tema-claro.png) |

## Do que precisa

- Windows 10 ou 11, 64 bits.
- Uma **placa de vídeo com 10 GB ou mais** (NVIDIA, AMD ou Intel Arc) para o modelo recomendado.
  Com menos memória, escolha o **TranslateGemma 4B** em Configurações: é mais leve e um pouco
  menos preciso. Sem placa de vídeo também funciona, mas fica bem lento.
- Uns **15 GB livres** no disco, para o Ollama e o modelo.

## Instalação

### Opção 1: instalador (recomendado)

1. Na página de [Releases](https://github.com/manasomali/tradutor-legendas/releases/latest),
   baixe o arquivo **`Tradutor-de-Legendas-<versão>-instalador.exe`**.
2. Abra o arquivo. Como o instalador não é assinado digitalmente, o Windows pode mostrar
   "O Windows protegeu o computador": clique em **Mais informações → Executar assim mesmo**.
3. Avance até o fim.
4. Na primeira vez, o programa mostra o que falta. Clique em **Instalar o Ollama** e depois em
   **Baixar modelo** (~8 GB, uma vez só). O Ollama é instalado só para o seu usuário, sem pedir
   senha de administrador, e o instalador dele é conferido pela assinatura digital da Ollama.

![Primeira vez: falta baixar o modelo](docs/screenshots/primeira-vez.png)

Não precisa instalar o Python. O programa é instalado só para o seu usuário e aparece no menu
Iniciar.

- **Atualizar:** quando sair uma versão nova, o programa avisa em Configurações → **Sobre**. Baixe
  o novo instalador e rode por cima; as configurações são mantidas.
- **Desinstalar:** Configurações do Windows → Aplicativos → Tradutor de Legendas. O Ollama e o
  modelo ficam; para removê-los, desinstale o Ollama também.
- **Sem instalar:** baixe o `...-portatil.zip`, extraia e abra o `Tradutor de Legendas.exe`.

### Opção 2: pelo código-fonte

Precisa do [Python 3.10+](https://www.python.org/downloads/) (marque "Add python.exe to PATH").

```powershell
git clone https://github.com/manasomali/tradutor-legendas.git
```

```powershell
cd tradutor-legendas
```

Depois, dê dois cliques em **`instalar.bat`**: ele cria o ambiente, instala as dependências e
pergunta se quer um **atalho na área de trabalho**. Abra o programa pelo atalho ou pelo
**`iniciar.bat`**. Para criar o atalho depois:

```powershell
.venv\Scripts\python.exe tradutor.pyw --criar-atalho
```

## Como usar

1. Arraste as legendas para a janela (ou clique em **Adicionar legendas**).
2. Clique em **Traduzir**.
3. Quando terminar, a tradução está ao lado da original, como `Filme.pt-BR.srt`. O botão de pasta
   em cada legenda abre o local do arquivo, e o botão de olho mostra a prévia.

A maioria dos players (VLC, MPC-HC, Plex, Jellyfin, Kodi) acha a legenda sozinha se ela tiver o
mesmo nome do vídeo. Por exemplo, `Filme.mkv` com `Filme.pt-BR.srt`.

![Configurações](docs/screenshots/configuracoes.png)

### Desempenho

Numa GTX 1080 Ti, cada lote de 20 falas leva uns 10 segundos. Um filme de ~1.500 falas leva
uns **10 a 15 minutos**. A primeira legenda demora um pouco mais, porque o modelo está sendo
carregado na placa de vídeo.

### Limitações

O modelo é bom, mas não é perfeito. Ele vê 20 falas por vez, então às vezes erra o gênero (por
exemplo "machucada" falando com um homem) ou uma gíria difícil. Para algo importante, vale uma
revisão rápida no [Subtitle Edit](https://www.nikse.dk/subtitleedit) (gratuito).

## Referência

### Linha de comando

O programa aceita legendas como argumento:

```powershell
& "$env:LOCALAPPDATA\Programs\Tradutor de Legendas\Tradutor de Legendas.exe" --traduzir "C:\Filmes\Filme.en.srt"
```

Sem `--traduzir`, só coloca as legendas na lista. Se o programa já estiver aberto, elas vão para a
janela aberta.

Pelo código-fonte há também uma versão **sem interface**:

```powershell
.venv\Scripts\python.exe tradutor_srt.py "Filme.2024.en.srt"
```

| Opção | O que faz |
|---|---|
| `-o saida.srt` | escolhe o arquivo de saída |
| `--modelo translategemma:4b` | usa outro modelo do Ollama (precisa de `ollama pull` antes) |
| `--lote 20` | falas por chamada; mais falas dão mais contexto |
| `--bom` | grava UTF-8 com BOM |
| `--recomecar` | ignora o progresso salvo e traduz tudo de novo |
| `--simular` | só lê o arquivo e mostra as estatísticas |

### Onde ficam os dados

| | Instalado | Código-fonte |
|---|---|---|
| Configurações, log e progresso | `%LOCALAPPDATA%\Tradutor de Legendas` | pasta `dados\` do projeto |
| Modelos de tradução | `%USERPROFILE%\.ollama\models` (do Ollama) | igual |

### Problemas comuns

- **"O Ollama está desligado"**: clique em **Ligar o Ollama**. Ele costuma iniciar junto com o
  Windows e fica no ícone perto do relógio.
- **Muito lento**: confira se a placa de vídeo tem memória suficiente para o modelo. Se não tiver,
  use o TranslateGemma 4B.
- **Acentos errados na TV**: ligue **UTF-8 com BOM** em Configurações e traduza de novo.

### Versão paga (opcional)

`tradutor_srt_claude.py` faz a mesma coisa pela linha de comando com o Claude Opus 5.5
(Anthropic). Ele lê o filme inteiro antes de traduzir, então acerta melhor o gênero e o
tratamento, mas cobra pelo uso da API. Precisa de `pip install anthropic` e de uma credencial da
Anthropic.

## Como funciona

1. Lê o `.srt` (UTF-8, UTF-16 ou Windows-1252) e separa as falas.
2. Junta as linhas de cada fala, tira as marcações (`<i>`, `{\an8}`) e numera as falas, 20 por
   lote.
3. Envia cada lote ao TranslateGemma pelo Ollama (`http://127.0.0.1:11434`), no formato de
   instruções oficial do modelo.
4. Confere se a resposta tem exatamente as falas `[1]` a `[20]`, na ordem. Se não tiver, divide o
   lote ao meio e tenta de novo.
5. Devolve as marcações, refaz as quebras de linha (até 42 caracteres por linha) e grava o
   `.pt-BR.srt` com os tempos originais. O progresso é salvo a cada lote.

## Publicar uma nova versão

Para quem mantém o projeto:

1. Atualize `__version__` em `tradutor/__init__.py` (por exemplo, `1.1.0`) e faça o commit.
2. Crie e envie a tag com o mesmo número:

   ```powershell
   git tag v1.1.0
   ```

   ```powershell
   git push origin v1.1.0
   ```

3. O workflow **Release** do GitHub Actions gera o instalador e a versão portátil e publica o
   release. Quem já usa o programa vê o aviso em Configurações → Sobre.

Para gerar os arquivos no próprio computador (o instalador precisa do
[Inno Setup 6](https://jrsoftware.org/isinfo.php); sem ele, sai só a versão portátil):

```powershell
powershell -ExecutionPolicy Bypass -File instalador\build.ps1
```

## Créditos

- [TranslateGemma](https://ollama.com/library/translategemma), do Google (licença Gemma).
- [Ollama](https://ollama.com) (licença MIT).
- [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) e
  [tkinterdnd2](https://github.com/Eliav2/tkinterdnd2).
