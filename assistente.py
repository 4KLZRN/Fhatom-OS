import speech_recognition as sr
import datetime
import pyautogui
import threading
import os
import time
import pygame
import asyncio
import edge_tts
import re
import webbrowser
import urllib.parse
import psutil
import random
import subprocess
import pyperclip
import queue
import hashlib
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageChops
import tkinter as tk
import customtkinter as ctk
from google import genai
from google.genai import types

# ── Pesquisa: DuckDuckGo (grátis, sem API key, estável) ──────────────────────
try:
    from duckduckgo_search import DDGS
    DDG_DISPONIVEL = True
except ImportError:
    DDG_DISPONIVEL = False

# ── Requests + BS4 para leitura de páginas ────────────────────────────────────
try:
    import requests
    from bs4 import BeautifulSoup
    BS4_DISPONIVEL = True
except ImportError:
    BS4_DISPONIVEL = False

# ── Memória vetorial: ChromaDB ────────────────────────────────────────────────
try:
    import chromadb
    from chromadb.utils import embedding_functions
    CHROMA_DISPONIVEL = True
except ImportError:
    CHROMA_DISPONIVEL = False

# ── Wake word offline: openwakeword ───────────────────────────────────────────
try:
    from openwakeword.model import Model as WakeWordModel
    import numpy as np
    import pyaudio
    OWW_DISPONIVEL = True
except ImportError:
    OWW_DISPONIVEL = False

# ── YOLO com ONNX (mais leve, ~40% mais rápido na CPU) ────────────────────────
try:
    from ultralytics import YOLO
    YOLO_DISPONIVEL = True
except ImportError:
    YOLO_DISPONIVEL = False

# ── Notificações ──────────────────────────────────────────────────────────────
try:
    from plyer import notification as plyer_notify
    NOTIFY_DISPONIVEL = True
except ImportError:
    NOTIFY_DISPONIVEL = False

# ==============================================================================
#  FHATOM OS v14
#  + DuckDuckGo (scraping estável, sem chave)
#  + ThreadPoolExecutor (controle de threads)
#  + YOLO ONNX (mais leve)
#  + Wake word offline com openwakeword
#  + Memória vetorial com ChromaDB
# ==============================================================================

API_KEY = "API GEMINI AQUI"

# ── Pool de threads centralizado (máx 5 workers — não trava PC fraco) ─────────
executor = ThreadPoolExecutor(max_workers=5)

# ══════════════════════════════════════════════════════════════════════════════
#  MEMÓRIA VETORIAL (ChromaDB)
#  Se não instalado, cai no .txt como fallback
# ══════════════════════════════════════════════════════════════════════════════
ARQUIVO_MEMORIA_TXT = "memoria_fhatom.txt"

if CHROMA_DISPONIVEL:
    _chroma_client = chromadb.PersistentClient(path="./fhatom_memoria")
    _embed_fn = embedding_functions.DefaultEmbeddingFunction()
    _colecao  = _chroma_client.get_or_create_collection(
        name="memoria_akira",
        embedding_function=_embed_fn
    )

def salvar_memoria(texto: str):
    """Salva tanto no ChromaDB quanto no .txt de backup."""
    # TXT backup
    with open(ARQUIVO_MEMORIA_TXT, "a", encoding="utf-8") as f:
        f.write(f"- {texto}\n")

    if CHROMA_DISPONIVEL:
        _id = f"mem_{int(time.time()*1000)}"
        _colecao.add(
            documents=[texto],
            ids=[_id],
            metadatas=[{"data": datetime.datetime.now().isoformat()}]
        )

def buscar_memoria(consulta: str, n: int = 5) -> str:
    """
    Busca semântica: encontra memórias relacionadas à consulta,
    mesmo que as palavras exatas sejam diferentes.
    """
    if CHROMA_DISPONIVEL:
        try:
            resultado = _colecao.query(query_texts=[consulta], n_results=n)
            docs = resultado.get("documents", [[]])[0]
            if docs:
                return "\n".join(f"- {d}" for d in docs)
        except Exception:
            pass

    # Fallback para .txt
    if not os.path.exists(ARQUIVO_MEMORIA_TXT):
        return "Nenhuma memória salva."
    with open(ARQUIVO_MEMORIA_TXT, "r", encoding="utf-8") as f:
        linhas = f.readlines()
    return "".join(linhas[-60:])

def carregar_memoria_inicial() -> str:
    """Para o prompt do sistema — carrega as 60 mais recentes."""
    if not os.path.exists(ARQUIVO_MEMORIA_TXT):
        return "Nenhuma informação salva ainda."
    with open(ARQUIVO_MEMORIA_TXT, "r", encoding="utf-8") as f:
        linhas = f.readlines()
    return "".join(linhas[-60:])

# ── GEMINI ────────────────────────────────────────────────────────────────────
client  = genai.Client(api_key=API_KEY)
memoria = carregar_memoria_inicial()
data_h  = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")

instrucoes = f"""Você é o Fhatom, assistente pessoal do Akira.
Fale como uma pessoa real — direto, natural, sem rodeios.
Data/hora: {data_h}
NUNCA use emojis, asteriscos, hashtags ou formatação especial.
Respostas curtas e conversacionais.

MEMÓRIA RECENTE DO AKIRA:
{memoria}

TAGS DE CONTROLE (use no corpo da resposta, pode combinar várias):
[CMD:comando]              — roda no CMD, recebe output de volta
[DIGITAR:texto]            — digita com suporte a acentos
[TECLA:ctrl+s]             — atalhos de teclado
[CLICAR:x,y]               — clica na posição
[SCROLL:up/down,n]         — rola a página
[ABRIR_APP:nome]           — abre programa
[TIMER:segundos:msg]       — cria timer com aviso de voz
[NOTIFICACAO:titulo|msg]   — notificação Windows
[CLIPBOARD]                — lê área de transferência
[ANALISAR_TELA]            — analisa o que está na tela
[PESQUISAR_WEB:termo]      — busca real na internet (DuckDuckGo + lê páginas)
[BUSCAR_MEMORIA:consulta]  — busca semântica na memória do Akira
[YOLO]                     — visão pela câmera
[MATAR:processo]           — fecha processo
[LEMBRAR:fato]             — salva na memória permanente
[SITE:url]                 — abre site
[PRINT]                    — screenshot
[DESLIGAR]                 — encerra

PROIBIDO em CMD: format, del /f, rmdir /s, shutdown, rd /s
"""

chat = client.chats.create(
    model="gemini-2.5-flash",
    config=types.GenerateContentConfig(system_instruction=instrucoes)
)

pygame.mixer.init()
is_speaking = False

# ── Modo conversa ─────────────────────────────────────────────────────────────
TIMEOUT_CONVERSA  = 25
modo_conversa     = threading.Event()
ultimo_contato    = 0.0

# ── Visão contínua ────────────────────────────────────────────────────────────
visao_continua_ativa = threading.Event()
hash_tela_anterior   = ""
LIMIAR_MUDANCA       = 0.08
INTERVALO_VISAO      = 4.0

# ── Segurança CMD ─────────────────────────────────────────────────────────────
BLOQUEADOS = ["format", "del /f", "del /s", "rmdir /s", "rd /s",
              "rd /q", "shutdown", "rm -rf", "mkfs"]

def cmd_seguro(cmd: str) -> bool:
    return not any(b in cmd.lower() for b in BLOQUEADOS)

# ══════════════════════════════════════════════════════════════════════════════
#  INTERFACE
# ══════════════════════════════════════════════════════════════════════════════
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

janela = ctk.CTk()
janela.geometry("680x640")
janela.title("Fhatom OS v14")
janela.resizable(False, False)

frame_top = ctk.CTkFrame(janela, fg_color="#080808", corner_radius=10)
frame_top.pack(pady=8, padx=12, fill="x")

titulo = ctk.CTkLabel(
    frame_top, text="⬡  FHATOM OS  v14  ⬡",
    font=("Consolas", 20, "bold"), text_color="#00ffcc"
)
titulo.pack(pady=(8, 2))

stats_label = ctk.CTkLabel(
    frame_top, text="CPU: --  |  RAM: --",
    font=("Consolas", 11), text_color="#ff5555"
)
stats_label.pack(pady=1)

status_label = ctk.CTkLabel(
    frame_top, text="STATUS: INICIANDO...",
    font=("Consolas", 13, "bold"), text_color="#aaaaaa"
)
status_label.pack(pady=(2, 4))

frame_ind = ctk.CTkFrame(frame_top, fg_color="transparent")
frame_ind.pack(pady=(0, 8))

def make_ind(nome):
    l = ctk.CTkLabel(frame_ind, text=f"● {nome}: OFF",
                     font=("Consolas", 10, "bold"), text_color="#444444")
    l.pack(side="left", padx=7)
    return l

conv_label   = make_ind("CONV")
visao_label  = make_ind("VISÃO")
stream_label = make_ind("STREAM")
agente_label = make_ind("AGENTE")
ww_label     = make_ind("WAKE")
mem_label    = make_ind("VETORIAL")

terminal = ctk.CTkTextbox(
    janela, width=650, height=320,
    font=("Consolas", 12), fg_color="#050505",
    text_color="#00ffcc", corner_radius=8
)
terminal.pack(pady=5, padx=12)
terminal.insert("end", "╔═══════════════════════════════════════════════════════╗\n")
terminal.insert("end", "║  FHATOM v14 — DDG • CHROMADB • ONNX • WAKE OFFLINE   ║\n")
terminal.insert("end", "╚═══════════════════════════════════════════════════════╝\n\n")
terminal.configure(state="disabled")

frame_bot = ctk.CTkFrame(janela, fg_color="transparent")
frame_bot.pack(pady=5, fill="x", padx=20)

ctk.CTkLabel(frame_bot, text="WAVE", font=("Consolas", 9),
             text_color="#444444").pack(side="left", padx=(0, 6))

canvas_voz = tk.Canvas(frame_bot, width=240, height=36,
                       bg="#050505", highlightthickness=0)
canvas_voz.pack(side="left")

barras = []
for i in range(12):
    x = 3 + i * 20
    b = canvas_voz.create_rectangle(x, 18, x + 13, 18, fill="#00ffcc")
    barras.append(b)

def toggle_visao():
    if visao_continua_ativa.is_set():
        visao_continua_ativa.clear()
        set_ind(visao_label, "VISÃO", False)
        btn_visao.configure(text="VISÃO: OFF", fg_color="#1a1a1a")
    else:
        visao_continua_ativa.set()
        set_ind(visao_label, "VISÃO", True, "#ff00ff")
        btn_visao.configure(text="VISÃO: ON", fg_color="#440044")

btn_visao = ctk.CTkButton(
    frame_bot, text="VISÃO: OFF", width=110, height=28,
    font=("Consolas", 10, "bold"), fg_color="#1a1a1a",
    hover_color="#222222", command=toggle_visao
)
btn_visao.pack(side="right", padx=5)

# ── UI helpers ────────────────────────────────────────────────────────────────
def set_status(txt, cor="#00ffcc"):
    janela.after(0, lambda: status_label.configure(
        text=f"STATUS: {txt}", text_color=cor))

def set_ind(lbl, nome, on, cor_on="#00ff99"):
    cor = cor_on if on else "#444444"
    txt = f"● {nome}: ON" if on else f"● {nome}: OFF"
    janela.after(0, lambda: lbl.configure(text=txt, text_color=cor))

def log(ator, txt):
    cores = {"AKIRA": "#ffffff", "FHATOM": "#00ffcc", "SISTEMA": "#ff9900",
             "ERRO": "#ff4444", "CMD": "#aaaaff", "WEB": "#ffaa55",
             "VISÃO": "#ff55ff", "TIMER": "#55ffff", "MEM": "#aaffaa"}
    def _up():
        terminal.configure(state="normal")
        terminal.insert("end", f"[{ator}]\n> {str(txt)[:350]}\n\n")
        terminal.see("end")
        terminal.configure(state="disabled")
    janela.after(0, _up)

def animar_ondas():
    if is_speaking:
        for i, b in enumerate(barras):
            h = random.randint(6, 30)
            x = 3 + i * 20
            canvas_voz.coords(b, x, 36 - h, x + 13, 36)
    else:
        for i, b in enumerate(barras):
            x = 3 + i * 20
            canvas_voz.coords(b, x, 34, x + 13, 36)
    janela.after(65, animar_ondas)

def monitorar_hw():
    cpu = psutil.cpu_percent()
    ram = psutil.virtual_memory().percent
    stats_label.configure(text=f"CPU: {cpu}%  |  RAM: {ram}%")
    if CHROMA_DISPONIVEL:
        try:
            n = _colecao.count()
            janela.after(0, lambda: mem_label.configure(
                text=f"● VETORIAL: {n}",
                text_color="#00ff99" if n > 0 else "#444444"
            ))
        except Exception:
            pass
    janela.after(2000, monitorar_hw)

# ══════════════════════════════════════════════════════════════════════════════
#  VOZ COM STREAMING
# ══════════════════════════════════════════════════════════════════════════════
def gerar_audio_sync(texto: str, arquivo: str):
    async def _g():
        c = edge_tts.Communicate(texto, "pt-BR-FranciscaNeural", rate="+8%")
        await c.save(arquivo)
    loop = asyncio.new_event_loop()
    loop.run_until_complete(_g())
    loop.close()

def tocar_audio(arquivo: str):
    global is_speaking
    try:
        pygame.mixer.music.load(arquivo)
        pygame.mixer.music.play()
        is_speaking = True
        while pygame.mixer.music.get_busy():
            pygame.time.Clock().tick(10)
        pygame.mixer.music.unload()
    except Exception as e:
        print(f"Erro audio: {e}")
    finally:
        is_speaking = False
        try:
            if os.path.exists(arquivo):
                os.remove(arquivo)
        except Exception:
            pass

def falar(texto: str):
    texto = texto.strip()
    if not texto:
        return
    log("FHATOM", texto)
    set_status("FALANDO", "#ffcc00")
    arq = f"fh_{int(time.time()*1000)}.mp3"
    try:
        gerar_audio_sync(texto, arq)
        tocar_audio(arq)
    except Exception as e:
        log("ERRO", f"TTS: {e}")
    set_status("OUVINDO", "#00ffcc")

def falar_streaming(gerador_texto):
    global is_speaking
    set_status("FALANDO", "#ffcc00")
    set_ind(stream_label, "STREAM", True, "#00ffcc")

    SEP = re.compile(r'(?<=[.!?;:])\s+')
    fila_frases  = queue.Queue()
    fila_players = queue.Queue()
    texto_completo = []

    def acumular():
        buf = ""
        for chunk in gerador_texto:
            if not chunk:
                continue
            buf += chunk
            texto_completo.append(chunk)
            partes = SEP.split(buf)
            for p in partes[:-1]:
                limpo = re.sub(r'\[.*?\]', '', p).strip()
                if limpo:
                    fila_frases.put(limpo)
            buf = partes[-1]
        resto = re.sub(r'\[.*?\]', '', buf).strip()
        if resto:
            fila_frases.put(resto)
        fila_frases.put(None)

    def gerar_tts():
        idx = 0
        while True:
            frase = fila_frases.get()
            if frase is None:
                fila_players.put(None)
                break
            arq = f"fh_s{idx}_{int(time.time()*1000)}.mp3"
            try:
                gerar_audio_sync(frase, arq)
                fila_players.put(arq)
            except Exception as e:
                print(f"TTS stream: {e}")
            idx += 1

    # Usa o pool centralizado para acumular e gerar TTS
    executor.submit(acumular)
    executor.submit(gerar_tts)

    while True:
        arq = fila_players.get()
        if arq is None:
            break
        tocar_audio(arq)

    full = "".join(texto_completo)
    log("FHATOM", full[:400] + ("..." if len(full) > 400 else ""))
    set_ind(stream_label, "STREAM", False)
    set_status("OUVINDO", "#00ffcc")
    return full

# ══════════════════════════════════════════════════════════════════════════════
#  PESQUISA WEB — DuckDuckGo + BeautifulSoup
#  DuckDuckGo: grátis, sem API key, HTML estável
# ══════════════════════════════════════════════════════════════════════════════
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}

def buscar_ddg(termo: str, n: int = 4) -> list[dict]:
    """Busca no DuckDuckGo. Retorna lista de {title, url, body}."""
    if not DDG_DISPONIVEL:
        return []
    try:
        with DDGS() as ddgs:
            return list(ddgs.text(termo, max_results=n, region="br-pt"))
    except Exception as e:
        log("ERRO", f"DDG: {e}")
        return []

def ler_pagina(url: str, max_chars: int = 2500) -> str:
    """Extrai texto principal de uma URL."""
    if not BS4_DISPONIVEL:
        return "(beautifulsoup4 não instalado)"
    try:
        r    = requests.get(url, headers=HEADERS, timeout=12)
        soup = BeautifulSoup(r.text, "html.parser")
        for tag in soup(["script", "style", "nav", "header",
                         "footer", "aside", "form"]):
            tag.decompose()
        paragrafos = soup.find_all("p")
        texto = " ".join(p.get_text(separator=" ").strip()
                         for p in paragrafos if len(p.get_text()) > 50)
        return (texto or soup.get_text())[:max_chars]
    except Exception as e:
        return f"Erro ao ler: {e}"

def pesquisar_e_resumir(termo: str) -> str:
    log("WEB", f"Buscando: {termo}")
    set_status("PESQUISANDO", "#ffaa55")

    resultados = buscar_ddg(termo)
    if not resultados:
        return "Não encontrei resultados para essa busca."

    # Lê as páginas em paralelo usando o pool centralizado
    conteudos = []
    lock = threading.Lock()

    def ler_e_guardar(res):
        texto = ler_pagina(res.get("href", res.get("url", "")))
        with lock:
            conteudos.append(
                f"FONTE: {res.get('title', '')}\n\n{texto}"
            )

    futures = [executor.submit(ler_e_guardar, r) for r in resultados[:3]]
    for f in futures:
        try:
            f.result(timeout=20)
        except Exception:
            pass

    contexto = "\n\n---\n\n".join(conteudos)
    prompt = (
        f"Usuário perguntou: {termo}\n\n"
        f"Conteúdo das páginas encontradas:\n\n{contexto}\n\n"
        f"Resuma as informações relevantes de forma direta e curta. "
        f"Use tags de controle se precisar agir após a pesquisa."
    )

    try:
        resp = chat.send_message(prompt)
        return resp.text
    except Exception as e:
        return f"Erro ao processar: {e}"

# ══════════════════════════════════════════════════════════════════════════════
#  WAKE WORD OFFLINE — openwakeword
#  Detecta "hey fhatom" ou "fhatom" sem enviar nada pra internet
# ══════════════════════════════════════════════════════════════════════════════
wake_word_detectada = threading.Event()

def loop_wake_word():
    """
    Fica ouvindo continuamente com pyaudio.
    Quando detecta a wake word, sinaliza para o cérebro principal.
    Consome ~0% de CPU na espera.
    """
    if not OWW_DISPONIVEL:
        log("SISTEMA", "openwakeword não instalado — usando wake word por texto.")
        return

    set_ind(ww_label, "WAKE", True, "#00ffcc")
    log("SISTEMA", "Wake word offline ativa — diga 'hey fhatom'")

    CHUNK      = 1280
    RATE       = 16000
    CHANNELS   = 1
    FORMAT     = pyaudio.paInt16

    try:
        # Baixa modelo automaticamente na primeira execução
        oww_model = WakeWordModel(
            wakeword_models=["hey_jarvis"],  # modelo mais próximo disponível
            inference_framework="onnx"
        )
    except Exception:
        try:
            oww_model = WakeWordModel(inference_framework="onnx")
        except Exception as e:
            log("ERRO", f"Wake word: {e}")
            return

    pa  = pyaudio.PyAudio()
    mic = pa.open(
        format=FORMAT, channels=CHANNELS,
        rate=RATE, input=True,
        frames_per_buffer=CHUNK
    )

    log("SISTEMA", "Wake word: aguardando...")

    while True:
        try:
            audio_data = np.frombuffer(
                mic.read(CHUNK, exception_on_overflow=False),
                dtype=np.int16
            )
            preds = oww_model.predict(audio_data)

            # Verifica se algum modelo passou do limiar
            for modelo, score in preds.items():
                if score > 0.5:
                    log("SISTEMA", f"Wake word: '{modelo}' detectada ({score:.2f})")
                    wake_word_detectada.set()
                    time.sleep(1.5)  # debounce
                    break
        except Exception:
            pass

# ══════════════════════════════════════════════════════════════════════════════
#  VISÃO CONTÍNUA INTELIGENTE
# ══════════════════════════════════════════════════════════════════════════════
def hash_imagem(img: Image.Image) -> str:
    pequena = img.resize((64, 36)).convert("L")
    return hashlib.md5(pequena.tobytes()).hexdigest()

def diferenca_imagens(img1: Image.Image, img2: Image.Image) -> float:
    try:
        a = img1.resize((128, 72)).convert("L")
        b = img2.resize((128, 72)).convert("L")
        diff = ImageChops.difference(a, b)
        total = sum(diff.getdata())
        return total / (255 * 128 * 72)
    except Exception:
        return 0.0

def loop_visao_continua():
    global hash_tela_anterior
    img_anterior = None

    while True:
        if not visao_continua_ativa.is_set() or is_speaking:
            time.sleep(1)
            continue
        try:
            img_atual = pyautogui.screenshot()
            h_atual   = hash_imagem(img_atual)

            if h_atual == hash_tela_anterior:
                time.sleep(INTERVALO_VISAO)
                continue

            if img_anterior is not None:
                diff = diferenca_imagens(img_anterior, img_atual)
                if diff < LIMIAR_MUDANCA:
                    hash_tela_anterior = h_atual
                    img_anterior = img_atual
                    time.sleep(INTERVALO_VISAO)
                    continue

            hash_tela_anterior = h_atual
            img_anterior = img_atual
            log("VISÃO", "Mudança detectada")

            img_atual.save("_fh_visao.png")
            pil = Image.open("_fh_visao.png")
            resp = chat.send_message([
                ("Monitore a tela. Se houver erro, alerta ou mudança importante, "
                 "avise em uma frase curta. Se for navegação normal, responda só: IGNORAR"),
                pil
            ])
            texto = resp.text.strip()
            if texto and "IGNORAR" not in texto.upper():
                log("VISÃO", texto)
                falar(texto)
            try:
                os.remove("_fh_visao.png")
            except Exception:
                pass

        except Exception as e:
            print(f"Visão: {e}")
        time.sleep(INTERVALO_VISAO)

# ══════════════════════════════════════════════════════════════════════════════
#  EXECUTORES
# ══════════════════════════════════════════════════════════════════════════════
def executar_cmd(cmd: str) -> str:
    if not cmd_seguro(cmd):
        return "BLOQUEADO."
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True,
                           text=True, encoding="cp850", timeout=20)
        return (r.stdout or r.stderr or "(sem output)").strip()[:1000]
    except subprocess.TimeoutExpired:
        return "Timeout."
    except Exception as e:
        return f"Erro: {e}"

def digitar_texto(texto: str):
    try:
        orig = pyperclip.paste()
        pyperclip.copy(texto)
        time.sleep(0.15)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.2)
        pyperclip.copy(orig)
    except Exception as e:
        log("ERRO", f"Digitar: {e}")

def criar_timer(segs: int, msg: str):
    def _t():
        time.sleep(segs)
        falar(msg)
        if NOTIFY_DISPONIVEL:
            plyer_notify.notify(title="Fhatom Timer", message=msg, timeout=5)
    executor.submit(_t)
    log("TIMER", f"{segs}s — {msg}")

def analisar_tela_completa() -> str:
    set_status("ANALISANDO", "#ff00ff")
    try:
        img = pyautogui.screenshot()
        img.save("_fh_tmp.png")
        pil = Image.open("_fh_tmp.png")
        r = chat.send_message(["Descreva brevemente o que está na tela.", pil])
        return r.text
    except Exception as e:
        return f"Erro: {e}"
    finally:
        try:
            os.remove("_fh_tmp.png")
        except Exception:
            pass

def rodar_yolo():
    if not YOLO_DISPONIVEL:
        falar("YOLO não instalado.")
        return
    import cv2
    try:
        # Usa ONNX se disponível (mais rápido), senão usa o .pt normal
        modelo_path = "yolov8n.onnx" if os.path.exists("yolov8n.onnx") else "yolov8n.pt"
        model = YOLO(modelo_path)
        cap   = cv2.VideoCapture(0)
        objs  = set()
        fim   = time.time() + 5
        while time.time() < fim:
            ret, frame = cap.read()
            if not ret:
                break
            for r in model(frame, verbose=False):
                for cls in r.boxes.cls:
                    objs.add(model.names[int(cls)])
        cap.release()
        resultado = ", ".join(objs) if objs else "nada detectado"
        log("YOLO", resultado)
        falar(f"Detectei: {resultado}")
    except Exception as e:
        log("ERRO", f"YOLO: {e}")

# ══════════════════════════════════════════════════════════════════════════════
#  PROCESSADOR DE TAGS
# ══════════════════════════════════════════════════════════════════════════════
def processar_tags(texto_ia: str):
    limpo = texto_ia
    feedbacks = []

    # CMD — múltiplos
    for m in re.finditer(r'\[CMD:(.*?)\]', texto_ia):
        cmd = m.group(1).strip()
        log("SISTEMA", f"CMD: {cmd}")
        out = executar_cmd(cmd)
        log("CMD", out)
        feedbacks.append(("CMD", out))
        limpo = limpo.replace(m.group(0), "")

    # PESQUISAR_WEB
    m = re.search(r'\[PESQUISAR_WEB:(.*?)\]', texto_ia)
    if m:
        termo = m.group(1).strip()
        limpo = limpo.replace(m.group(0), "")
        def _pesq():
            res = pesquisar_e_resumir(termo)
            l, _ = processar_tags(res)
            if l:
                falar(l)
        executor.submit(_pesq)

    # BUSCAR_MEMORIA — busca semântica no ChromaDB
    m = re.search(r'\[BUSCAR_MEMORIA:(.*?)\]', texto_ia)
    if m:
        consulta = m.group(1).strip()
        resultado = buscar_memoria(consulta)
        log("MEM", f"Busca: '{consulta}' → {resultado[:150]}")
        feedbacks.append(("MEMORIA", resultado))
        limpo = limpo.replace(m.group(0), "")

    if "[CLIPBOARD]" in texto_ia:
        c = pyperclip.paste() or "(vazio)"
        feedbacks.append(("CLIPBOARD", c[:1500]))
        limpo = limpo.replace("[CLIPBOARD]", "")

    m = re.search(r'\[DIGITAR:(.*?)\]', texto_ia)
    if m:
        executor.submit(digitar_texto, m.group(1))
        limpo = limpo.replace(m.group(0), "")

    for m in re.finditer(r'\[TECLA:(.*?)\]', texto_ia):
        try:
            pyautogui.hotkey(*m.group(1).strip().split('+'))
        except Exception:
            pass
        limpo = limpo.replace(m.group(0), "")

    for m in re.finditer(r'\[CLICAR:(\d+),(\d+)\]', texto_ia):
        pyautogui.click(int(m.group(1)), int(m.group(2)))
        limpo = limpo.replace(m.group(0), "")

    m = re.search(r'\[SCROLL:(up|down),(\d+)\]', texto_ia)
    if m:
        qtd = int(m.group(2)) * (1 if m.group(1) == "up" else -1)
        pyautogui.scroll(qtd)
        limpo = limpo.replace(m.group(0), "")

    m = re.search(r'\[ABRIR_APP:(.*?)\]', texto_ia)
    if m:
        executor.submit(
            lambda: subprocess.Popen(m.group(1).strip(), shell=True))
        limpo = limpo.replace(m.group(0), "")

    m = re.search(r'\[TIMER:(\d+):(.*?)\]', texto_ia)
    if m:
        criar_timer(int(m.group(1)), m.group(2).strip())
        limpo = limpo.replace(m.group(0), "")

    m = re.search(r'\[NOTIFICACAO:(.*?)\|(.*?)\]', texto_ia)
    if m and NOTIFY_DISPONIVEL:
        plyer_notify.notify(title=m.group(1).strip(),
                            message=m.group(2).strip(), timeout=5)
        limpo = limpo.replace(m.group(0), "")

    m = re.search(r'\[MATAR:(.*?)\]', texto_ia)
    if m:
        nome = m.group(1).strip().lower()
        for p in psutil.process_iter(['name']):
            if p.info['name'] and nome in p.info['name'].lower():
                try:
                    p.kill()
                except Exception:
                    pass
        limpo = limpo.replace(m.group(0), "")

    m = re.search(r'\[LEMBRAR:(.*?)\]', texto_ia)
    if m:
        salvar_memoria(m.group(1).strip())
        log("MEM", f"Salvo: {m.group(1).strip()}")
        limpo = limpo.replace(m.group(0), "")

    m = re.search(r'\[SITE:(.*?)\]', texto_ia)
    if m:
        url = m.group(1).strip()
        if not url.startswith("http"):
            url = f"https://{url}"
        webbrowser.open(url)
        limpo = limpo.replace(m.group(0), "")

    if "[YOLO]" in texto_ia:
        executor.submit(rodar_yolo)
        limpo = limpo.replace("[YOLO]", "")

    if "[PRINT]" in texto_ia:
        pyautogui.screenshot(f"print_{int(time.time())}.png")
        limpo = limpo.replace("[PRINT]", "")

    if "[DESLIGAR]" in texto_ia:
        despedida = limpo.replace("[DESLIGAR]", "").strip()
        falar(despedida or "Encerrando. Até logo, Akira.")
        os._exit(0)

    return limpo.strip(), feedbacks

# ══════════════════════════════════════════════════════════════════════════════
#  MODO AGENTE
# ══════════════════════════════════════════════════════════════════════════════
def modo_agente(tarefa: str, max_iter=6):
    set_ind(agente_label, "AGENTE", True, "#ff9900")
    log("SISTEMA", f"Agente: {tarefa}")
    msg = tarefa
    for i in range(max_iter):
        set_status(f"AGENTE {i+1}", "#ff9900")
        try:
            resp = chat.send_message(msg)
            texto_ia = resp.text
            if "[ANALISAR_TELA]" in texto_ia:
                pre = texto_ia.replace("[ANALISAR_TELA]", "").strip()
                if pre:
                    falar(pre)
                desc = analisar_tela_completa()
                falar(desc)
                msg = f"Tela: {desc}\nContinue."
                continue
            limpo, feedbacks = processar_tags(texto_ia)
            if limpo:
                falar(limpo)
            if not feedbacks:
                break
            msg = ("\n\n".join(f"[{t}]:\n{c}" for t, c in feedbacks) +
                   "\nContinue ou confirme que concluiu.")
        except Exception as e:
            log("ERRO", f"Agente: {e}")
            break
    set_ind(agente_label, "AGENTE", False)
    set_status("OUVINDO", "#00ffcc")

# ══════════════════════════════════════════════════════════════════════════════
#  CÉREBRO PRINCIPAL
# ══════════════════════════════════════════════════════════════════════════════
def iniciar_assistente():
    global ultimo_contato
    falar("Fhatom quatorze online. Wake word, memória vetorial e pesquisa real ativados.")

    gatilhos = ["fhatom", "phantom", "fantom", "fathom", "fátima", "fatom"]
    gatilhos_agente = [
        "faz ", "faça", "execute", "cria ", "crie", "configure",
        "organiza", "organize", "instala", "instale",
        "prepara", "prepare", "monta", "monte", "automatiza"
    ]
    palavras_pesquisa = [
        "pesquisa", "busca", "procura", "o que é", "como funciona",
        "quem é", "quando foi", "notícias", "me fala sobre",
        "o que aconteceu", "qual é"
    ]

    rec = sr.Recognizer()
    rec.pause_threshold       = 0.7
    rec.phrase_threshold      = 0.3
    rec.non_speaking_duration = 0.4

    with sr.Microphone() as mic:
        rec.adjust_for_ambient_noise(mic, duration=1)

        while True:
            set_status("OUVINDO", "#00ffcc")
            try:
                # Se openwakeword está ativo, aguarda sinal antes de ouvir
                if OWW_DISPONIVEL and not modo_conversa.is_set():
                    # Espera wake word ou timeout curto (não trava)
                    wake_detectada_agora = wake_word_detectada.wait(timeout=0.1)
                    if wake_detectada_agora:
                        wake_word_detectada.clear()
                        modo_conversa.set()
                        ultimo_contato = time.time()
                        set_ind(conv_label, "CONV", True, "#00ffcc")
                        falar("Diga.")
                    # Só ouve se estiver em modo conversa
                    if not modo_conversa.is_set():
                        continue

                audio     = rec.listen(mic, timeout=4, phrase_time_limit=18)
                frase     = rec.recognize_google(audio, language="pt-BR").lower()
                agora     = time.time()

                em_conversa = (
                    modo_conversa.is_set() and
                    (agora - ultimo_contato) < TIMEOUT_CONVERSA
                )

                chamado   = False
                cmd_limpo = ""

                for g in gatilhos:
                    if frase.startswith(g):
                        chamado   = True
                        cmd_limpo = frase.replace(g, "", 1).strip()
                        break

                if not chamado and em_conversa:
                    chamado   = True
                    cmd_limpo = frase

                if not chamado:
                    continue

                modo_conversa.set()
                ultimo_contato = agora
                set_ind(conv_label, "CONV", True, "#00ffcc")

                if not cmd_limpo:
                    falar("Diga.")
                    continue

                log("AKIRA", cmd_limpo)
                set_status("PENSANDO", "#ff5555")

                # Busca memória relevante e injeta no contexto
                mem_relevante = buscar_memoria(cmd_limpo, n=3)
                if mem_relevante and mem_relevante != "Nenhuma memória salva.":
                    cmd_com_contexto = (
                        f"{cmd_limpo}\n\n"
                        f"[Memórias relevantes do Akira sobre isso:\n{mem_relevante}]"
                    )
                else:
                    cmd_com_contexto = cmd_limpo

                # Agente
                if any(g in cmd_limpo for g in gatilhos_agente):
                    executor.submit(modo_agente, cmd_com_contexto)
                    continue

                # Análise de tela direta
                if any(p in cmd_limpo for p in
                       ["o que tem na tela", "vê a tela",
                        "analisa a tela", "o que está na tela"]):
                    falar("Analisando.")
                    falar(analisar_tela_completa())
                    continue

                # Pesquisa web
                if any(p in cmd_limpo for p in palavras_pesquisa):
                    executor.submit(
                        lambda: falar(pesquisar_e_resumir(cmd_limpo)))
                    continue

                # Resposta com streaming
                try:
                    stream = chat.send_message_stream(cmd_com_contexto)

                    def gerador():
                        for chunk in stream:
                            try:
                                yield chunk.text
                            except Exception:
                                pass

                    resposta = falar_streaming(gerador())
                    _, feedbacks = processar_tags(resposta)

                    if feedbacks:
                        partes = "\n\n".join(f"[{t}]:\n{c}" for t, c in feedbacks)
                        r2 = chat.send_message(partes + "\nComente brevemente.")
                        falar(r2.text)

                except AttributeError:
                    resp = chat.send_message(cmd_com_contexto)
                    limpo, feedbacks = processar_tags(resp.text)
                    if limpo:
                        falar(limpo)

            except sr.WaitTimeoutError:
                if modo_conversa.is_set():
                    if (time.time() - ultimo_contato) >= TIMEOUT_CONVERSA:
                        modo_conversa.clear()
                        set_ind(conv_label, "CONV", False)
                continue
            except sr.UnknownValueError:
                continue
            except Exception as e:
                print(f"Erro: {e}")
                log("ERRO", str(e))

# ══════════════════════════════════════════════════════════════════════════════
#  START
# ══════════════════════════════════════════════════════════════════════════════
# Log de módulos disponíveis
modulos = []
if DDG_DISPONIVEL:    modulos.append("DuckDuckGo")
if CHROMA_DISPONIVEL: modulos.append("ChromaDB")
if OWW_DISPONIVEL:    modulos.append("WakeWord")
if YOLO_DISPONIVEL:   modulos.append("YOLO")
if BS4_DISPONIVEL:    modulos.append("BS4")
print(f"Módulos ativos: {', '.join(modulos) if modulos else 'base'}")

janela.after(100, animar_ondas)
janela.after(500, monitorar_hw)

threading.Thread(target=iniciar_assistente, daemon=True).start()
threading.Thread(target=loop_visao_continua, daemon=True).start()

if OWW_DISPONIVEL:
    threading.Thread(target=loop_wake_word, daemon=True).start()

janela.mainloop()