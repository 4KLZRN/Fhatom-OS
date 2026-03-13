# ⬡ FHATOM OS

> Assistente de IA pessoal estilo Jarvis para desktop Windows, construído com Python e Gemini 2.5 Flash.

![Python](https://img.shields.io/badge/Python-3.10+-00ffcc?style=flat-square&logo=python&logoColor=white)
![Gemini](https://img.shields.io/badge/Google_Gemini-2.5_Flash-ff5555?style=flat-square&logo=google&logoColor=white)
![Windows](https://img.shields.io/badge/Windows-10%2F11-0078d4?style=flat-square&logo=windows&logoColor=white)
![Status](https://img.shields.io/badge/status-v14-00ffcc?style=flat-square)

---

## O que é

O Fhatom é um assistente de IA de voz para desktop que controla o computador por comandos naturais. Ele ouve, pensa com o Gemini e age — abrindo programas, rodando comandos, pesquisando na internet, analisando a tela, lembrando de informações e muito mais.

Começou como um script simples de voz e evoluiu ao longo de 14 versões para um agente autônomo completo.

---

## Demonstração

```
Você fala:   "Fhatom, pesquisa o que é ChromaDB e resume pra mim"
Fhatom age:  busca no DuckDuckGo → lê as páginas → resume → fala o resultado

Você fala:   "Fhatom, organiza minha pasta Downloads"
Fhatom age:  planeja os passos → roda CMDs → move arquivos → confirma

Você fala:   "Fhatom, abre o VS Code e o terminal"
Fhatom age:  [ABRIR_APP:code] [ABRIR_APP:wt] → ambos abrem
```

---

## Funcionalidades

### Controle por voz
- Wake word configurável — diz "Fhatom" para ativar
- **Modo conversa**: após o primeiro contato, responde sem precisar repetir o nome por 25 segundos
- Wake word **100% offline** com `openwakeword` (opcional)
- Reconhecimento via Google Speech API com fallback automático

### Inteligência
- Motor: **Gemini 2.5 Flash** com sessão de chat persistente
- **Streaming de resposta**: começa a falar assim que a primeira frase chega (~1s de latência)
- **Modo agente**: executa tarefas complexas em múltiplos passos, recebe o resultado de cada ação e decide o próximo passo sozinho
- Memória de contexto limitada automaticamente para nunca estourar o context window

### Memória
- **Memória vetorial com ChromaDB**: busca semântica — encontra memórias relacionadas mesmo sem as palavras exatas
- Fallback para arquivo `.txt` se ChromaDB não estiver instalado
- Tag `[LEMBRAR:]` para salvar fatos permanentemente
- Tag `[BUSCAR_MEMORIA:]` para consulta semântica

### Controle do PC
| Tag | Ação |
|-----|------|
| `[CMD:comando]` | Roda comando no CMD e retorna o output |
| `[DIGITAR:texto]` | Digita via clipboard — suporta ç, ã, é |
| `[TECLA:ctrl+s]` | Pressiona atalhos de teclado |
| `[CLICAR:x,y]` | Clica em coordenadas da tela |
| `[SCROLL:up,5]` | Rola a página |
| `[ABRIR_APP:nome]` | Abre programas pelo nome |
| `[MATAR:processo]` | Encerra processo à força |
| `[PRINT]` | Captura screenshot |

### Pesquisa web real
- Busca via **DuckDuckGo** (sem API key, estável)
- Lê o conteúdo real das páginas com BeautifulSoup
- Resumo feito pelo Gemini com base no conteúdo lido
- Leituras paralelas com `ThreadPoolExecutor`

### Visão
- `[ANALISAR_TELA]` — envia screenshot para o Gemini descrever
- **Visão contínua** (ativável pelo botão na UI) — monitora a tela e avisa sobre erros, alertas ou mudanças relevantes. Só processa quando detecta mudança real (>8% de diferença entre frames)
- `[YOLO]` — detecção de objetos pela webcam com YOLOv8 ONNX

### Outros
- `[TIMER:300:msg]` — timer com aviso de voz
- `[NOTIFICACAO:titulo|msg]` — notificação nativa do Windows
- `[CLIPBOARD]` — lê a área de transferência
- `[SITE:url]` — abre sites
- `[DESLIGAR]` — encerra o sistema

---

## Interface

- HUD futurista com **customtkinter**
- Terminal com log colorido por tipo de evento
- Animação de ondas de voz em tempo real
- Monitor de CPU e RAM ao vivo
- Indicadores de status: CONV, VISÃO, STREAM, AGENTE, WAKE, VETORIAL
- Botão para ligar/desligar visão contínua

---

## Arquitetura

```
fhatom_v14.py
│
├── Motor de voz (edge_tts + pygame)
│   └── Pipeline de streaming: 3 threads em paralelo
│       ├── Thread A: recebe chunks do Gemini → quebra em frases
│       ├── Thread B: gera MP3 de cada frase
│       └── Thread C: toca os MP3 em sequência
│
├── Cérebro (Gemini 2.5 Flash)
│   ├── Sessão de chat com contexto acumulado
│   ├── Sistema de tags de controle no texto
│   └── Modo agente: loop executa → recebe resultado → decide próximo passo
│
├── Memória (ChromaDB + TXT backup)
│   ├── Busca semântica por similaridade
│   └── Injeção automática de contexto relevante
│
├── Controle do PC (pyautogui + subprocess)
│   └── Lista negra de comandos bloqueados
│
├── Pesquisa web (DuckDuckGo + BeautifulSoup)
│   └── Leituras paralelas via ThreadPoolExecutor
│
└── Visão (Gemini Vision + YOLOv8 ONNX)
    └── Detecção de mudança de tela antes de processar
```

---

## Instalação

### Requisitos
- Python 3.10+
- Windows 10 ou 11
- Microfone

### Dependências base
```bash
pip install google-genai edge-tts pygame customtkinter Pillow psutil pyautogui speechrecognition pyperclip
```

### Dependências opcionais (cada uma adiciona uma funcionalidade)
```bash
# Pesquisa web real
pip install duckduckgo-search requests beautifulsoup4

# Memória vetorial
pip install chromadb

# Wake word offline
pip install openwakeword pyaudio numpy

# Visão por câmera
pip install ultralytics opencv-python

# Notificações Windows
pip install plyer
```

> Todos os módulos opcionais têm fallback automático. O sistema roda mesmo sem nenhum instalado.

### Configuração
Abra o arquivo `fhatom_v14.py` e coloque sua chave da API do Gemini:

```python
API_KEY = "sua_chave_aqui"
```

Para gerar o modelo YOLO ONNX (mais rápido que o .pt):
```bash
yolo export model=yolov8n.pt format=onnx
```

### Executar
```bash
python fhatom_v14.py
```

---

## Como usar

**Ativar**: fale "Fhatom" + comando. Após o primeiro contato, converse normalmente por 25 segundos sem precisar repetir o nome.

**Exemplos de comandos:**
```
"Fhatom, que horas são?"
"Fhatom, abre o Spotify"
"Fhatom, pesquisa as novidades do Python 3.13"
"Fhatom, o que tem na tela?"
"Fhatom, cria uma pasta chamada projetos no desktop"
"Fhatom, lembra que eu uso Windows 11 e programo em Python"
"Fhatom, coloca um timer de 25 minutos para pomodoro"
"Fhatom, fecha o Chrome"
"Fhatom, encerrar"
```

---

## Evolução do projeto

| Versão | Principais mudanças |
|--------|-------------------|
| v3 | Script básico de voz + pyttsx3 |
| v6 | edge_tts neural, sistema de tags, interface tkinter |
| v9 | Memória em arquivo, regex para tags, customtkinter, monitor de hardware |
| v10 | API key segura, asyncio corrigido, modo agente em loop, [CMD] com output |
| v11 | [CLICAR], [TIMER], [NOTIFICACAO], YOLO, planning explícito |
| v12 | **Streaming de voz** — latência de 5s para ~1s |
| v13 | Modo conversa sem wake word, visão contínua inteligente, pesquisa web real |
| v14 | DuckDuckGo, ThreadPoolExecutor, YOLO ONNX, wake word offline, ChromaDB |

---

## Segurança

O sistema bloqueia automaticamente comandos CMD considerados destrutivos:

```python
BLOQUEADOS = ["format", "del /f", "rmdir /s", "shutdown", "rd /s", ...]
```

**Atenção**: o Fhatom tem acesso completo ao seu computador por design. Use com responsabilidade e nunca execute em ambientes de produção ou máquinas compartilhadas.

---

## Estrutura de arquivos

```
fhatom/
├── fhatom_v14.py          # código principal
├── memoria_fhatom.txt     # backup de memórias em texto
├── fhatom_memoria/        # banco vetorial ChromaDB (criado automaticamente)
├── yolov8n.pt             # modelo YOLO (baixado automaticamente)
└── yolov8n.onnx           # modelo YOLO otimizado (opcional)
```

---

## Créditos

Desenvolvido por **Akira**.

Construído com:
- [Google Gemini](https://ai.google.dev/) — cérebro da IA
- [edge-tts](https://github.com/rany2/edge-tts) — voz neural Microsoft
- [openwakeword](https://github.com/dscripka/openWakeWord) — wake word offline
- [ChromaDB](https://www.trychroma.com/) — memória vetorial
- [YOLOv8](https://github.com/ultralytics/ultralytics) — visão computacional
- [DuckDuckGo Search](https://github.com/deedy5/duckduckgo_search) — pesquisa web

---

## Licença

MIT — use, modifique e distribua à vontade.
