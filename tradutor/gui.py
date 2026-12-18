"""Interface gráfica moderna (CustomTkinter)."""

from __future__ import annotations

import datetime as dt
import json
import os
import queue
import re
import subprocess
import threading
import tkinter as tk
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont

from . import APP_NAME, __version__, config, motor, updates
from .paths import DATA_DIR, LOG_FILE
from .srt import duracao, ler_arquivo, parse_srt, saida_padrao

try:  # arrastar e soltar arquivos (opcional)
    from tkinterdnd2 import DND_FILES, TkinterDnD
except Exception:  # noqa: BLE001
    TkinterDnD = None
    DND_FILES = None

# ------------------------------------------------------------------ paleta (claro, escuro)

ACCENT = "#7C3AED"
ACCENT_HOVER = "#6D28D9"
ACCENT_SOFT = ("#F1EBFE", "#221A33")
BG = ("#F3F3F6", "#0E0E11")
SIDEBAR = ("#FFFFFF", "#15151A")
CARD = ("#FFFFFF", "#1A1A20")
FIELD = ("#F1F1F4", "#24242C")
BORDER = ("#E5E5EB", "#2A2A33")
TEXT = ("#17171C", "#F2F2F5")
MUTED = ("#6E6E7A", "#9B9BA8")
SECONDARY = ("#ECECF0", "#26262E")
SECONDARY_HOVER = ("#E0E0E6", "#30303A")
NAV_ACTIVE = ("#F1EBFE", "#221A33")
ACCENT_TEXT = (ACCENT, "#A78BFA")
OK_DOT, WARN_DOT, ERR_DOT = "#22C55E", "#F59E0B", "#EF4444"

BADGES = {  # fundo, texto
    "ok": (("#DCFCE7", "#11291B"), ("#15803D", "#4ADE80")),
    "warn": (("#FEF3C7", "#2E2410"), ("#B45309", "#FBBF24")),
    "erro": (("#FEE2E2", "#2E1414"), ("#B91C1C", "#F87171")),
    "wait": (("#EEEEF2", "#25252D"), ("#52525B", "#A1A1AA")),
    "busy": (ACCENT_SOFT, ACCENT_TEXT),
}

APPEARANCE = {"Escuro": "dark", "Claro": "light", "Sistema": "system"}
SAIDA_MODOS = {"Ao lado da original": "mesma", "Em uma pasta": "pasta"}
LOTES = ["10", "20", "30"]

# glifos da fonte Segoe MDL2 Assets (Windows 10/11)
G_TRANSLATE, G_SETTINGS, G_HISTORY = "\ue8c1", "\ue713", "\ue81c"
G_ADD, G_PLAY, G_FOLDER, G_SYNC = "\ue710", "\ue768", "\ued25", "\ue895"
G_CC, G_EYE, G_CLOSE, G_RETRY = "\ue7f0", "\ue7b3", "\ue711", "\ue72c"
G_WARN, G_CHIP, G_DOWNLOAD, G_CHECK = "\ue7ba", "\ue950", "\ue896", "\ue73e"


def font(size: int = 13, weight: str = "normal") -> ctk.CTkFont:
    return ctk.CTkFont(family="Segoe UI", size=size, weight=weight)


def _glyph_image(glyph: str, px: int, color: str) -> Image.Image | None:
    try:
        f = ImageFont.truetype("segmdl2.ttf", px)
    except OSError:
        return None
    img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    box = d.textbbox((0, 0), glyph, font=f)
    w, h = box[2] - box[0], box[3] - box[1]
    d.text(((px - w) / 2 - box[0], (px - h) / 2 - box[1]), glyph, font=f, fill=color)
    return img


def icon(glyph: str, size: int = 16, light: str = "#3F3F46", dark: str = "#D4D4D8") -> ctk.CTkImage | None:
    li, di = _glyph_image(glyph, size * 3, light), _glyph_image(glyph, size * 3, dark)
    if li is None or di is None:
        return None
    return ctk.CTkImage(light_image=li, dark_image=di, size=(size, size))


def app_icon(size: int = 256) -> Image.Image:
    """Ícone do programa: quadrado roxo arredondado com um balão de fala e duas linhas de legenda."""
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=int(s * .22), fill=ACCENT)
    white = "#FFFFFF"
    d.rounded_rectangle((s * .17, s * .2, s * .83, s * .68), radius=int(s * .12), fill=white)
    d.polygon([(s * .3, s * .64), (s * .3, s * .82), (s * .47, s * .66)], fill=white)
    bar = max(2, int(s * .065))
    d.rounded_rectangle((s * .3, s * .34, s * .7, s * .34 + bar), radius=bar // 2, fill=ACCENT)
    d.rounded_rectangle((s * .3, s * .48, s * .58, s * .48 + bar), radius=bar // 2, fill=ACCENT)
    return img


def ensure_icon_file() -> Path:
    """Gera dados/icone.ico (janela e barra de tarefas) se ainda não existir."""
    ico = DATA_DIR / "icone.ico"
    if not ico.exists():
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        app_icon(256).save(ico, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (256, 256)])
    return ico


def write_theme() -> Path:
    """Cria um tema do CustomTkinter com a cor de destaque do programa."""
    base = Path(ctk.__file__).parent / "assets" / "themes" / "blue.json"
    theme = json.loads(base.read_text(encoding="utf-8"))
    pair = [ACCENT, ACCENT]
    hover = [ACCENT_HOVER, ACCENT_HOVER]
    theme["CTk"]["fg_color"] = list(BG)
    theme["CTkToplevel"]["fg_color"] = list(BG)
    theme["CTkFrame"]["fg_color"] = list(CARD)
    theme["CTkFrame"]["top_fg_color"] = list(CARD)
    theme["CTkFrame"]["border_color"] = list(BORDER)
    theme["CTkButton"].update(fg_color=pair, hover_color=hover)
    theme["CTkCheckBox"].update(fg_color=pair, hover_color=hover, border_color=["#A1A1AA", "#5A5A66"])
    theme["CTkSwitch"].update(progress_color=pair, fg_color=["#D4D4DC", "#3A3A45"],
                              button_color=["#4B4B55", "#F4F4F5"],
                              button_hover_color=["#3A3A42", "#FFFFFF"])
    theme["CTkProgressBar"].update(progress_color=pair, fg_color=list(SECONDARY))
    theme["CTkSegmentedButton"].update(selected_color=pair, selected_hover_color=hover,
                                       fg_color=list(FIELD), unselected_color=list(FIELD),
                                       unselected_hover_color=list(SECONDARY_HOVER),
                                       text_color=list(TEXT))
    theme["CTkOptionMenu"].update(fg_color=list(FIELD), button_color=list(FIELD),
                                  button_hover_color=list(SECONDARY_HOVER), text_color=list(TEXT))
    theme["CTkEntry"].update(fg_color=list(FIELD), border_color=list(BORDER), text_color=list(TEXT))
    theme["CTkTextbox"].update(fg_color=list(CARD), text_color=list(TEXT))
    theme["CTkScrollbar"].update(button_color=["#D4D4DC", "#33333D"],
                                 button_hover_color=["#BDBDC7", "#45454F"])
    theme["CTkLabel"]["text_color"] = list(TEXT)
    for os_name in ("Windows", "macOS", "Linux"):
        theme["CTkFont"][os_name]["family"] = "Segoe UI"
    path = DATA_DIR / "tema.json"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(theme), encoding="utf-8")
    return path


def nome_modelo(modelo: str) -> str:
    return motor.MODELOS_SUGERIDOS.get(modelo, (modelo,))[0]


def modelo_do_nome(nome: str) -> str:
    """Inverso de nome_modelo (o menu mostra o nome amigável)."""
    return next((m for m, v in motor.MODELOS_SUGERIDOS.items() if v[0] == nome), nome)


def sem_tags(texto: str) -> str:
    return re.sub(r"<[^>]+>|\{\\[^}]*\}", "", texto)


def tempo_restante(seg: float | None) -> str:
    if seg is None:
        return ""
    if seg < 60:
        return "menos de 1 min"
    return f"~{seg / 60:.0f} min"


# ================================================================== componentes

class Badge(ctk.CTkLabel):
    def __init__(self, master, text: str = "", kind: str = "wait") -> None:
        super().__init__(master, text="", corner_radius=12, height=26, font=font(11, "bold"))
        self.set(text, kind)

    def set(self, text: str, kind: str) -> None:
        bg, fg = BADGES[kind]
        self.configure(text=f"  {text}  ", fg_color=bg, text_color=fg)


class Card(ctk.CTkFrame):
    def __init__(self, master, **kw) -> None:
        kw.setdefault("fg_color", CARD)
        kw.setdefault("corner_radius", 14)
        kw.setdefault("border_width", 1)
        kw.setdefault("border_color", BORDER)
        super().__init__(master, **kw)


class SettingRow(ctk.CTkFrame):
    """Linha de configuração: título + descrição à esquerda, controle à direita."""

    def __init__(self, master, title: str, desc: str = "") -> None:
        super().__init__(master, fg_color="transparent")
        self.columnconfigure(0, weight=1)
        self.title = ctk.CTkLabel(self, text=title, font=font(13, "bold"), anchor="w")
        self.title.grid(row=0, column=0, sticky="w")
        self.desc = ctk.CTkLabel(self, text=desc, font=font(12), text_color=MUTED, anchor="w",
                                 justify="left", wraplength=520)
        self.desc.grid(row=1, column=0, sticky="w")
        # width/height 0: sem controle à direita, o quadro vazio não ocupa espaço
        self.right = ctk.CTkFrame(self, fg_color="transparent", width=0, height=0)
        self.right.grid(row=0, column=1, rowspan=2, sticky="e", padx=(16, 0))


def section(parent, title: str, subtitle: str = "") -> ctk.CTkFrame:
    card = Card(parent)
    card.pack(fill="x", pady=(0, 14), padx=(0, 6))
    ctk.CTkLabel(card, text=title, font=font(15, "bold"), anchor="w").pack(
        fill="x", padx=20, pady=(16, 0))
    if subtitle:
        ctk.CTkLabel(card, text=subtitle, font=font(12), text_color=MUTED, anchor="w").pack(
            fill="x", padx=20)
    body = ctk.CTkFrame(card, fg_color="transparent")
    body.pack(fill="x", padx=20, pady=(10, 16))
    return body


def divider(parent) -> None:
    ctk.CTkFrame(parent, height=1, fg_color=BORDER).pack(fill="x", pady=10)


def secondary_button(master, text: str, command, glyph: str | None = None, width: int = 0,
                     height: int = 34) -> ctk.CTkButton:
    return ctk.CTkButton(master, text=text, image=icon(glyph, 15) if glyph else None,
                         width=width or (36 if not text else 100), height=height,
                         corner_radius=10, font=font(12), fg_color=SECONDARY,
                         hover_color=SECONDARY_HOVER, text_color=TEXT, command=command)


class Tooltip:
    """Dica que aparece ao parar o mouse sobre um botão só com ícone."""

    def __init__(self, widget, text: str) -> None:
        self.widget, self.text, self.tip, self.job = widget, text, None, None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<Button-1>", self._hide, add="+")

    def _schedule(self, _e=None) -> None:
        self.job = self.widget.after(450, self._show)

    def _show(self) -> None:
        if self.tip:
            return
        dark = ctk.get_appearance_mode() == "Dark"
        self.tip = tk.Toplevel(self.widget)
        self.tip.overrideredirect(True)
        self.tip.attributes("-topmost", True)
        tk.Label(self.tip, text=self.text, font=("Segoe UI", 9), padx=8, pady=4,
                 bg="#2A2A33" if dark else "#17171C", fg="#F2F2F5").pack()
        x = self.widget.winfo_rootx()
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tip.geometry(f"+{x}+{y}")

    def _hide(self, _e=None) -> None:
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.tip:
            self.tip.destroy()
            self.tip = None


# ================================================================== janela

class Raiz(ctk.CTk, *((TkinterDnD.DnDWrapper,) if TkinterDnD else ())):
    """Janela principal; aceita arquivos arrastados quando o tkinterdnd2 está disponível."""

    def __init__(self) -> None:
        super().__init__()
        self.dnd_ok = False
        if TkinterDnD is not None:
            try:
                self.TkdndVersion = TkinterDnD._require(self)
                self.dnd_ok = True
            except Exception:  # noqa: BLE001
                pass


@dataclass
class Item:
    """Uma legenda na lista."""
    caminho: Path
    falas: int
    duracao: str
    estado: str = "pendente"   # pendente, traduzindo, pronto, erro, cancelado
    saida: Path | None = None
    detalhe: str = ""
    frac: float = 0.0
    recomecar: bool = False    # "Traduzir de novo": ignora o progresso salvo

    @property
    def chave(self) -> str:
        return os.path.normcase(str(self.caminho.resolve()))


class App:
    def __init__(self, root: Raiz) -> None:
        self.root = root
        self.cfg = config.carregar()
        self.queue: queue.Queue = queue.Queue()
        self.itens: dict[str, Item] = {}
        self.cards: dict[str, dict] = {}
        self.worker: threading.Thread | None = None
        self.cancelar = threading.Event()
        self.puller: threading.Thread | None = None
        self.cancelar_pull = threading.Event()
        self.motor_estado = {"instalado": motor.encontrar_ollama() is not None, "ativo": False,
                             "modelos": [], "verificado": False, "ligando": False}
        self.ultimo_pronto: Path | None = None
        self.prontos_rodada: list[Item] = []
        self._loading = True

        root.title(APP_NAME)
        root.geometry("1180x760")
        root.minsize(980, 640)
        try:
            root.iconbitmap(str(ensure_icon_file()))
        except (OSError, tk.TclError):
            pass
        root.grid_columnconfigure(1, weight=1)
        root.grid_rowconfigure(0, weight=1)

        self._build_sidebar()
        self.main = ctk.CTkFrame(root, fg_color="transparent", corner_radius=0)
        self.main.grid(row=0, column=1, sticky="nsew", padx=28, pady=(24, 20))
        self.main.grid_columnconfigure(0, weight=1)
        self.main.grid_rowconfigure(0, weight=1)
        self.pages = {
            "traduzir": self._build_translate_page(),
            "config": self._build_settings_page(),
            "atividade": self._build_activity_page(),
        }
        self._build_activity_bar()
        self._load_into_widgets()
        self._loading = False
        self.show_page("traduzir")
        self._refresh_list()
        self._refresh_engine()

        self._dnd_registrados: set[str] = set()
        self._dnd(root)

        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.after(100, self._poll_queue)
        threading.Thread(target=self._engine_loop, daemon=True).start()
        threading.Thread(target=self._check_app_update, daemon=True).start()
        self.log(f"{APP_NAME} {__version__}")

    # ------------------------------------------------------------------ barra lateral

    def _build_sidebar(self) -> None:
        sb = ctk.CTkFrame(self.root, width=250, corner_radius=0, fg_color=SIDEBAR, border_width=0)
        sb.grid(row=0, column=0, sticky="nsw")
        sb.grid_propagate(False)
        sb.grid_columnconfigure(0, weight=1)
        sb.grid_rowconfigure(5, weight=1)

        brand = ctk.CTkFrame(sb, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=22, pady=(26, 30))
        logo = ctk.CTkImage(app_icon(128), size=(40, 40))
        ctk.CTkLabel(brand, image=logo, text="").pack(side="left")
        names = ctk.CTkFrame(brand, fg_color="transparent")
        names.pack(side="left", padx=12)
        ctk.CTkLabel(names, text="Tradutor", font=font(18, "bold"), anchor="w").pack(anchor="w")
        ctk.CTkLabel(names, text="de Legendas", font=font(12), text_color=MUTED,
                     anchor="w").pack(anchor="w")

        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        for i, (key, label, glyph) in enumerate((
                ("traduzir", "Traduzir", G_TRANSLATE),
                ("config", "Configurações", G_SETTINGS),
                ("atividade", "Atividade", G_HISTORY)), start=1):
            b = ctk.CTkButton(sb, text=f"  {label}", image=icon(glyph, 17), anchor="w", height=42,
                              corner_radius=10, font=font(14), fg_color="transparent",
                              hover_color=SECONDARY, text_color=TEXT,
                              command=lambda k=key: self.show_page(k))
            b.grid(row=i, column=0, sticky="ew", padx=14, pady=2)
            self.nav_buttons[key] = b

        # cartão do motor de tradução (clique leva às configurações)
        eng = Card(sb, fg_color=BG, border_width=0)
        eng.grid(row=6, column=0, sticky="ew", padx=14, pady=(0, 10))
        top = ctk.CTkFrame(eng, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(12, 2))
        self.eng_dot = ctk.CTkLabel(top, text="●", font=font(14), text_color=WARN_DOT, width=14)
        self.eng_dot.pack(side="left")
        self.v_eng_title = tk.StringVar(value="Motor de tradução")
        ctk.CTkLabel(top, textvariable=self.v_eng_title, font=font(13, "bold")).pack(side="left", padx=6)
        self.v_eng_side = tk.StringVar(value="Verificando...")
        ctk.CTkLabel(eng, textvariable=self.v_eng_side, font=font(12), text_color=MUTED,
                     anchor="w", justify="left", wraplength=200).pack(fill="x", padx=14, pady=(0, 12))
        for w in (eng, top, *top.winfo_children(), *eng.winfo_children()):
            w.bind("<Button-1>", lambda _e: self.show_page("config"), add="+")

        self.v_appearance = tk.StringVar()
        ctk.CTkSegmentedButton(sb, values=list(APPEARANCE), variable=self.v_appearance,
                               font=font(12), height=30, command=self._on_appearance).grid(
            row=7, column=0, sticky="ew", padx=14, pady=(0, 20))

    def show_page(self, key: str) -> None:
        for k, page in self.pages.items():
            if k == key:
                page.grid(row=0, column=0, sticky="nsew")
            else:
                page.grid_forget()
        for k, b in self.nav_buttons.items():
            active = k == key
            b.configure(fg_color=NAV_ACTIVE if active else "transparent",
                        text_color=ACCENT_TEXT if active else TEXT,
                        font=font(14, "bold" if active else "normal"))

    # ------------------------------------------------------------------ página: traduzir

    def _build_translate_page(self) -> ctk.CTkFrame:
        page = ctk.CTkFrame(self.main, fg_color="transparent")

        head = ctk.CTkFrame(page, fg_color="transparent")
        head.pack(fill="x")
        titles = ctk.CTkFrame(head, fg_color="transparent")
        titles.pack(side="left")
        ctk.CTkLabel(titles, text="Traduzir legendas", font=font(26, "bold"), anchor="w").pack(fill="x")
        ctk.CTkLabel(titles, text="Inglês → Português do Brasil · grátis, no seu computador",
                     font=font(13), text_color=MUTED, anchor="w").pack(fill="x")
        self.b_translate = ctk.CTkButton(head, text="Traduzir", image=icon(G_PLAY, 15, "#FFFFFF", "#FFFFFF"),
                                         width=130, height=38, corner_radius=10,
                                         font=font(13, "bold"), command=self.on_translate)
        self.b_translate.pack(side="right")
        self.b_add = secondary_button(head, "Adicionar legendas", self.on_add, G_ADD, width=170,
                                      height=38)
        self.b_add.pack(side="right", padx=8)

        # faixa do motor: mostra problema (com o botão que resolve) ou o que está em uso
        self.engine_strip = Card(page)
        self.engine_strip.pack(fill="x", pady=(16, 0))
        self.engine_strip.grid_columnconfigure(1, weight=1)
        self.strip_icon = ctk.CTkLabel(self.engine_strip, text="", image=icon(G_CHIP, 18), width=36)
        self.strip_icon.grid(row=0, column=0, rowspan=2, padx=(16, 4), pady=12)
        self.v_strip_title = tk.StringVar()
        ctk.CTkLabel(self.engine_strip, textvariable=self.v_strip_title, font=font(13, "bold"),
                     anchor="w").grid(row=0, column=1, sticky="w", pady=(12, 0))
        self.v_strip_text = tk.StringVar()
        ctk.CTkLabel(self.engine_strip, textvariable=self.v_strip_text, font=font(12),
                     text_color=MUTED, anchor="w").grid(row=1, column=1, sticky="w", pady=(0, 12))
        self.b_strip = ctk.CTkButton(self.engine_strip, text="", width=150, height=34,
                                     corner_radius=10, font=font(12, "bold"))
        self.b_strip.grid(row=0, column=2, rowspan=2, padx=16)

        info = ctk.CTkFrame(page, fg_color="transparent")
        info.pack(fill="x", pady=(14, 8))
        self.v_counts = tk.StringVar()
        ctk.CTkLabel(info, textvariable=self.v_counts, font=font(12), text_color=MUTED).pack(
            side="left", padx=4)
        self.b_clear = ctk.CTkButton(info, text="Limpar lista", width=90, height=26,
                                     corner_radius=8, font=font(12), fg_color="transparent",
                                     hover_color=SECONDARY, text_color=MUTED,
                                     command=self.on_clear)
        self.b_clear.pack(side="right")

        self.list_frame = ctk.CTkScrollableFrame(page, fg_color="transparent", corner_radius=0)
        self.list_frame.pack(fill="both", expand=True)
        self.list_frame.grid_columnconfigure(0, weight=1)

        # área para soltar arquivos (aparece com a lista vazia)
        self.drop_zone = Card(page, border_width=2, corner_radius=18)
        inner = ctk.CTkFrame(self.drop_zone, fg_color="transparent")
        inner.place(relx=.5, rely=.5, anchor="center")
        ctk.CTkLabel(inner, text="", image=icon(G_CC, 46, "#7C3AED", "#A78BFA")).pack(pady=(0, 14))
        dnd = "Arraste legendas .srt para cá" if self.root.dnd_ok else "Escolha as legendas .srt"
        ctk.CTkLabel(inner, text=dnd, font=font(18, "bold")).pack()
        ctk.CTkLabel(inner, text="Pode ser um arquivo, vários, ou uma pasta inteira.\n"
                                 "A tradução fica salva ao lado, como Filme.pt-BR.srt",
                     font=font(13), text_color=MUTED, justify="center").pack(pady=(4, 16))
        ctk.CTkButton(inner, text="Escolher arquivos", image=icon(G_ADD, 15, "#FFFFFF", "#FFFFFF"),
                      width=170, height=38, corner_radius=10, font=font(13, "bold"),
                      command=self.on_add).pack()
        for w in (self.drop_zone, inner):
            w.bind("<Button-1>", lambda _e: self.on_add(), add="+")
        return page

    def _dnd(self, widget) -> None:
        """Aceita arquivos soltos sobre este widget e todos os de dentro dele.

        No Windows cada widget é uma janela própria, e o arrastar só é aceito sobre
        janelas registradas; por isso registra a árvore toda (e cada cartão novo)."""
        if not self.root.dnd_ok:
            return
        pilha = [widget]
        while pilha:
            w = pilha.pop()
            pilha.extend(w.winfo_children())
            if str(w) in self._dnd_registrados or isinstance(w, tk.Toplevel) and w is not self.root:
                continue
            try:
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self._on_drop)
                w.dnd_bind("<<DropEnter>>", lambda e: self._drop_highlight(True))
                w.dnd_bind("<<DropLeave>>", lambda e: self._drop_highlight(False))
                self._dnd_registrados.add(str(w))
            except tk.TclError:
                pass

    def _existe(self, nome: str) -> bool:
        try:
            return bool(self.root.winfo_exists() and self.root.nametowidget(nome).winfo_exists())
        except (KeyError, tk.TclError):
            return False

    def _drop_highlight(self, on: bool) -> str:
        color = ACCENT if on else BORDER
        self.drop_zone.configure(border_color=color)
        return "copy"

    def _refresh_list(self) -> None:
        itens = list(self.itens.values())
        if not itens:
            self.list_frame.pack_forget()
            self.drop_zone.pack(fill="both", expand=True, pady=(0, 2))
        else:
            self.drop_zone.pack_forget()
            self.list_frame.pack(fill="both", expand=True)
        pend = sum(i.estado in ("pendente", "erro", "cancelado") for i in itens)
        prontas = sum(i.estado == "pronto" for i in itens)
        self._idle_text(pend)
        partes = [f"{len(itens)} legenda{'s' if len(itens) != 1 else ''}"]
        if pend:
            partes.append(f"{pend} para traduzir")
        if prontas:
            partes.append(f"{prontas} pronta{'s' if prontas != 1 else ''}")
        self.v_counts.set("  •  ".join(partes) if itens else "")
        if itens:
            self.b_clear.pack(side="right")
            self.b_clear.configure(state="disabled" if self.busy else "normal")
        else:
            self.b_clear.pack_forget()
        self._refresh_translate_button()

    def _refresh_translate_button(self) -> None:
        pend = any(i.estado in ("pendente", "erro", "cancelado") for i in self.itens.values())
        ok = pend and not self.busy and not self.pulling
        self.b_translate.configure(state="normal" if ok else "disabled",
                                   fg_color=ACCENT if ok else SECONDARY,
                                   text_color="#FFFFFF" if ok else MUTED,
                                   image=icon(G_PLAY, 15, "#FFFFFF", "#FFFFFF") if ok
                                   else icon(G_PLAY, 15, "#9B9BA8", "#6E6E7A"))

    def _card(self, item: Item) -> None:
        row = len(self.cards)
        card = Card(self.list_frame)
        card.grid(row=row, column=0, sticky="ew", pady=(0, 10), padx=(0, 6))
        card.grid_columnconfigure(1, weight=1)

        tile = ctk.CTkLabel(card, text="", image=icon(G_CC, 22, "#7C3AED", "#A78BFA"), width=52,
                            height=52, corner_radius=12, fg_color=ACCENT_SOFT)
        tile.grid(row=0, column=0, rowspan=3, padx=(16, 14), pady=16)
        ctk.CTkLabel(card, text=item.caminho.name, font=font(14, "bold"), anchor="w").grid(
            row=0, column=1, sticky="sw", pady=(14, 0))
        meta = ctk.CTkLabel(card, text="", font=font(12), text_color=MUTED, anchor="w")
        meta.grid(row=1, column=1, sticky="nw")
        pbar = ctk.CTkProgressBar(card, height=6, corner_radius=3)
        pbar.set(0)
        pbar.grid(row=2, column=1, sticky="ew", pady=(4, 14))

        right = ctk.CTkFrame(card, fg_color="transparent")
        right.grid(row=0, column=2, rowspan=3, padx=16)
        badge = Badge(right)
        badge.pack(side="left", padx=(0, 10))
        buttons = {}
        for key, glyph, tip, cmd in (
                ("preview", G_EYE, "Comparar original e tradução", lambda: self.preview(item)),
                ("reveal", G_FOLDER, "Mostrar a tradução na pasta", lambda: self.reveal(item.saida)),
                ("retry", G_RETRY, "Traduzir de novo", lambda: self.retranslate(item)),
                ("remove", G_CLOSE, "Tirar da lista", lambda: self.remove(item))):
            b = secondary_button(right, "", cmd, glyph, width=36)
            Tooltip(b, tip)
            buttons[key] = b
        self.cards[item.chave] = {"frame": card, "meta": meta, "pbar": pbar, "badge": badge,
                                  "buttons": buttons}
        self._update_card(item)
        self._dnd(card)

    def _update_card(self, item: Item) -> None:
        c = self.cards.get(item.chave)
        if not c:
            return
        pasta = str(item.caminho.parent)
        if len(pasta) > 48:
            pasta = "…" + pasta[-47:]
        base = f"{item.falas:,} falas".replace(",", ".")
        if item.duracao:
            base += f"  ·  {item.duracao}"
        estado = item.estado
        if estado == "traduzindo":
            c["badge"].set(f"Traduzindo {item.frac:.0%}", "busy")
            c["meta"].configure(text=item.detalhe or base)
            c["pbar"].grid()
            c["pbar"].set(item.frac)
        else:
            c["pbar"].grid_remove()
            if estado == "pronto":
                c["badge"].set("Pronta", "ok")
                c["meta"].configure(text=f"{base}  ·  → {item.saida.name if item.saida else ''}")
            elif estado == "erro":
                c["badge"].set("Erro", "erro")
                c["meta"].configure(text=item.detalhe[:110] or base)
            elif estado == "cancelado":
                c["badge"].set("Pausada", "warn")
                c["meta"].configure(text=f"{base}  ·  continua de onde parou")
            else:
                c["badge"].set("Na fila", "wait")
                c["meta"].configure(text=f"{base}  ·  {pasta}")
        visiveis = {
            "preview": estado == "pronto",
            "reveal": estado == "pronto",
            "retry": estado == "pronto",
            "remove": estado != "traduzindo",
        }
        for key, b in c["buttons"].items():
            if visiveis[key]:
                b.pack(side="left", padx=(0, 6))
            else:
                b.pack_forget()

    def _rebuild_cards(self) -> None:
        for c in self.cards.values():
            c["frame"].destroy()
        self.cards.clear()
        self._dnd_registrados = {w for w in self._dnd_registrados if self._existe(w)}
        for item in self.itens.values():
            self._card(item)
        self._refresh_list()

    # ------------------------------------------------------------------ adicionar arquivos

    def on_add(self) -> None:
        arquivos = filedialog.askopenfilenames(
            title="Escolha as legendas em inglês",
            initialdir=self.cfg.get("ultima_pasta") or str(Path.home()),
            filetypes=[("Legendas SRT", "*.srt"), ("Todos os arquivos", "*.*")])
        if arquivos:
            self.add_paths([Path(a) for a in arquivos])

    def _on_drop(self, event) -> str:
        self._drop_highlight(False)
        self.add_paths([Path(p) for p in self.root.tk.splitlist(event.data)])
        return "copy"

    def add_paths(self, paths: list[Path]) -> None:
        arquivos: list[Path] = []
        for p in paths:
            if p.is_dir():
                arquivos += sorted(p.rglob("*.srt"))
            elif p.suffix.lower() == ".srt":
                arquivos.append(p)
        # não adiciona traduções já feitas por este programa
        arquivos = [a for a in arquivos if not a.name.lower().endswith(".pt-br.srt")]
        if not arquivos:
            messagebox.showinfo(APP_NAME, "Nenhuma legenda .srt em inglês encontrada.")
            return
        novos = 0
        for a in arquivos:
            try:
                falas = parse_srt(ler_arquivo(a))
            except OSError as exc:
                self.log(f"Não foi possível ler {a.name}: {exc}")
                continue
            if not falas:
                self.log(f"{a.name}: não parece ser uma legenda .srt válida.")
                continue
            item = Item(a, len(falas), duracao(falas))
            if item.chave in self.itens:
                continue
            saida = self.output_for(a)
            if saida.exists():
                item.estado, item.saida = "pronto", saida
            self.itens[item.chave] = item
            self._card(item)
            novos += 1
        self.cfg["ultima_pasta"] = str(arquivos[-1].parent)
        self.save_settings()
        if novos:
            self.log(f"{novos} legenda(s) adicionada(s).")
        self.show_page("traduzir")
        self._refresh_list()

    def output_for(self, entrada: Path) -> Path:
        padrao = saida_padrao(entrada)
        if self.cfg.get("saida_modo") == "pasta" and self.cfg.get("saida_pasta"):
            return Path(self.cfg["saida_pasta"]) / padrao.name
        return padrao

    def remove(self, item: Item) -> None:
        self.itens.pop(item.chave, None)
        self._rebuild_cards()

    def on_clear(self) -> None:
        if self.busy:
            return
        self.itens.clear()
        self._rebuild_cards()

    def retranslate(self, item: Item) -> None:
        if self.busy:
            return
        item.estado, item.detalhe, item.frac = "pendente", "", 0.0
        item.recomecar = True
        self._update_card(item)
        self._refresh_list()
        self.on_translate()

    # ------------------------------------------------------------------ prévia

    def preview(self, item: Item) -> None:
        if not item.saida or not item.saida.exists():
            return
        try:
            orig = parse_srt(ler_arquivo(item.caminho))
            trad = parse_srt(ler_arquivo(item.saida))
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"Não foi possível abrir: {exc}")
            return
        win = ctk.CTkToplevel(self.root)
        win.title(f"Prévia · {item.saida.name}")
        win.geometry("900x640")
        win.after(200, lambda: win.iconbitmap(str(ensure_icon_file())))
        win.transient(self.root)
        head = ctk.CTkFrame(win, fg_color="transparent")
        head.pack(fill="x", padx=24, pady=(20, 10))
        ctk.CTkLabel(head, text="Original e tradução", font=font(20, "bold")).pack(side="left")
        secondary_button(head, "Abrir a tradução", lambda: os.startfile(item.saida),  # type: ignore[attr-defined]
                         width=150).pack(side="right")
        card = Card(win)
        card.pack(fill="both", expand=True, padx=24, pady=(0, 24))
        box = ctk.CTkTextbox(card, font=font(13), fg_color="transparent", wrap="word",
                             spacing1=2, spacing3=2)
        box.pack(fill="both", expand=True, padx=8, pady=8)
        dark = ctk.get_appearance_mode() == "Dark"
        tb = box._textbox
        tb.tag_configure("tempo", foreground="#9B9BA8" if dark else "#6E6E7A",
                         font=("Segoe UI", 10))
        tb.tag_configure("en", foreground="#9B9BA8" if dark else "#6E6E7A")
        tb.tag_configure("pt", foreground="#F2F2F5" if dark else "#17171C",
                         font=("Segoe UI Semibold", 13))
        for o, t in zip(orig, trad):
            inicio = o.tempo.split("-->")[0].strip().split(",")[0]
            box.insert("end", f"#{o.id}  ·  {inicio}\n", "tempo")
            box.insert("end", sem_tags(o.texto) + "\n", "en")
            box.insert("end", sem_tags(t.texto) + "\n\n", "pt")
        box.configure(state="disabled")

    # ------------------------------------------------------------------ página: configurações

    def _build_settings_page(self) -> ctk.CTkFrame:
        page = ctk.CTkFrame(self.main, fg_color="transparent")
        ctk.CTkLabel(page, text="Configurações", font=font(26, "bold"), anchor="w").pack(fill="x")
        ctk.CTkLabel(page, text="As mudanças são salvas automaticamente", font=font(13),
                     text_color=MUTED, anchor="w").pack(fill="x", pady=(0, 16))
        scroll = ctk.CTkScrollableFrame(page, fg_color="transparent", corner_radius=0)
        scroll.pack(fill="both", expand=True)

        # --- modelo
        body = section(scroll, "Modelo de tradução",
                       "Roda no seu computador com o Ollama: grátis, sem limite e sem internet")
        self.row_ollama = SettingRow(body, "Ollama", "Verificando...")
        self.row_ollama.pack(fill="x")
        self.ollama_badge = Badge(self.row_ollama.right)
        self.ollama_badge.pack(side="right")
        self.b_ollama = ctk.CTkButton(self.row_ollama.right, text="", width=130, height=32,
                                      corner_radius=10, font=font(12, "bold"))
        divider(body)
        row = SettingRow(body, "Modelo", "O TranslateGemma é um modelo do Google feito só para tradução")
        row.pack(fill="x")
        self.v_model = tk.StringVar()
        self.model_menu = ctk.CTkOptionMenu(row.right, variable=self.v_model, width=230, height=32,
                                            font=font(12), dropdown_font=font(12),
                                            values=[v[0] for v in motor.MODELOS_SUGERIDOS.values()],
                                            command=lambda _v: self._on_model_change())
        self.model_menu.pack()
        divider(body)
        self.row_model = SettingRow(body, "", "")
        self.row_model.pack(fill="x")
        self.model_badge = Badge(self.row_model.right)
        self.model_badge.pack(side="right")
        self.b_pull = ctk.CTkButton(self.row_model.right, text="Baixar modelo",
                                    image=icon(G_DOWNLOAD, 15, "#FFFFFF", "#FFFFFF"), width=150,
                                    height=32, corner_radius=10, font=font(12, "bold"),
                                    command=self.on_pull)
        self.pull_box = ctk.CTkFrame(body, fg_color="transparent")
        self.pull_bar = ctk.CTkProgressBar(self.pull_box, height=8, corner_radius=4)
        self.pull_bar.pack(side="left", fill="x", expand=True)
        self.v_pull = tk.StringVar()
        ctk.CTkLabel(self.pull_box, textvariable=self.v_pull, font=font(12), text_color=MUTED,
                     width=150).pack(side="left", padx=12)
        secondary_button(self.pull_box, "Cancelar", self.cancelar_pull.set, width=90,
                         height=30).pack(side="left")

        # --- saída
        body = section(scroll, "Onde salvar", "A tradução é salva como Nome.pt-BR.srt")
        row = SettingRow(body, "Pasta da tradução", "")
        row.pack(fill="x")
        self.row_out = row
        self.v_out_mode = tk.StringVar()
        ctk.CTkSegmentedButton(row.right, values=list(SAIDA_MODOS), variable=self.v_out_mode,
                               font=font(12), height=30,
                               command=lambda _v: self._on_out_mode()).pack()
        self.out_box = ctk.CTkFrame(body, fg_color="transparent")
        self.out_box.columnconfigure(0, weight=1)
        self.v_out = tk.StringVar()
        ctk.CTkEntry(self.out_box, textvariable=self.v_out, height=36, font=font(13)).grid(
            row=0, column=0, sticky="ew", padx=(0, 8))
        secondary_button(self.out_box, "Alterar", self.pick_folder, width=90, height=36).grid(
            row=0, column=1, padx=(0, 8))
        secondary_button(self.out_box, "Abrir", self.open_out_folder, G_FOLDER, width=90,
                         height=36).grid(row=0, column=2)
        self.v_out.trace_add("write", lambda *_: self.save_settings())
        divider(body)
        row = SettingRow(body, "UTF-8 com BOM",
                         "Ligue se a TV ou o player mostrar os acentos errados")
        row.pack(fill="x")
        self.v_bom = tk.BooleanVar()
        ctk.CTkSwitch(row.right, text="", width=44, variable=self.v_bom,
                      command=self.save_settings).pack()

        # --- tradução
        body = section(scroll, "Tradução")
        row = SettingRow(body, "Falas por vez",
                         "Mais falas dão mais contexto ao modelo. Se ele se confundir, "
                         "o trecho é refeito sozinho.")
        row.pack(fill="x")
        self.v_lote = tk.StringVar()
        ctk.CTkSegmentedButton(row.right, values=LOTES, variable=self.v_lote, font=font(12),
                               height=30, width=150,
                               command=lambda _v: self.save_settings()).pack()

        # --- sobre
        body = section(scroll, "Sobre")
        row = SettingRow(body, f"{APP_NAME} {__version__}",
                         "Tradução com o TranslateGemma (Google), rodando no Ollama")
        row.pack(fill="x")
        secondary_button(row.right, "Ver no GitHub", lambda: webbrowser.open(updates.APP_URL),
                         width=130).pack(side="left")
        self.b_update = ctk.CTkButton(row.right, text="", width=170, height=34, corner_radius=10,
                                      font=font(12, "bold"),
                                      command=lambda: webbrowser.open(updates.APP_RELEASES))
        return page

    def _on_out_mode(self) -> None:
        modo = SAIDA_MODOS.get(self.v_out_mode.get(), "mesma")
        if modo == "pasta":
            self.out_box.pack(fill="x", pady=(10, 0), after=self.row_out)
            self.row_out.desc.configure(text="Todas as traduções vão para a pasta abaixo")
            if not self.v_out.get() and not self._loading:
                self.pick_folder()
        else:
            self.out_box.pack_forget()
            self.row_out.desc.configure(text="A tradução fica na mesma pasta da legenda original")
        self.save_settings()

    def pick_folder(self) -> None:
        d = filedialog.askdirectory(initialdir=self.v_out.get() or self.cfg.get("ultima_pasta")
                                    or str(Path.home()))
        if d:
            self.v_out.set(os.path.normpath(d))
        elif not self.v_out.get():
            self.v_out_mode.set("Ao lado da original")
            self._on_out_mode()

    def open_out_folder(self) -> None:
        p = Path(self.v_out.get())
        if self.v_out.get():
            p.mkdir(parents=True, exist_ok=True)
            os.startfile(p)  # type: ignore[attr-defined]

    def _on_model_change(self) -> None:
        self.save_settings()
        self._refresh_engine()
        # as traduções prontas com outro modelo continuam valendo; o progresso salvo é por modelo

    # ------------------------------------------------------------------ página: atividade

    def _build_activity_page(self) -> ctk.CTkFrame:
        page = ctk.CTkFrame(self.main, fg_color="transparent")
        top = ctk.CTkFrame(page, fg_color="transparent")
        top.pack(fill="x")
        ctk.CTkLabel(top, text="Atividade", font=font(26, "bold"), anchor="w").pack(side="left")
        secondary_button(top, "Abrir arquivo de log", self._open_log, width=150,
                         height=32).pack(side="right")
        secondary_button(top, "Limpar", self._clear_log, width=80, height=32).pack(side="right", padx=8)
        ctk.CTkLabel(page, text="Histórico do que o programa fez", font=font(13),
                     text_color=MUTED, anchor="w").pack(fill="x", pady=(0, 16))
        card = Card(page)
        card.pack(fill="both", expand=True)
        self.log_box = ctk.CTkTextbox(card, font=ctk.CTkFont(family="Consolas", size=12),
                                      fg_color="transparent", wrap="word", state="disabled")
        self.log_box.pack(fill="both", expand=True, padx=10, pady=10)
        return page

    def _open_log(self) -> None:
        if LOG_FILE.exists():
            os.startfile(LOG_FILE)  # type: ignore[attr-defined]

    def _clear_log(self) -> None:
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    # ------------------------------------------------------------------ barra de progresso

    def _build_activity_bar(self) -> None:
        bar = Card(self.main)
        bar.grid(row=1, column=0, sticky="ew", pady=(14, 0))
        bar.grid_columnconfigure(1, weight=1)
        self.act_icon = ctk.CTkLabel(bar, text="", image=icon(G_SYNC, 18), width=36)
        self.act_icon.grid(row=0, column=0, rowspan=2, padx=(16, 4), pady=12)
        self.v_task = tk.StringVar(value="Tudo pronto")
        ctk.CTkLabel(bar, textvariable=self.v_task, font=font(13, "bold"), anchor="w").grid(
            row=0, column=1, sticky="w", pady=(12, 0))
        self.v_task_detail = tk.StringVar(value="Adicione legendas para começar")
        ctk.CTkLabel(bar, textvariable=self.v_task_detail, font=font(12), text_color=MUTED,
                     anchor="w").grid(row=1, column=1, sticky="w", pady=(0, 12))
        self.pbar = ctk.CTkProgressBar(bar, height=8, corner_radius=4, width=220)
        self.pbar.set(0)
        self.pbar.grid(row=0, column=2, rowspan=2, padx=12)
        self.v_pct = tk.StringVar()
        ctk.CTkLabel(bar, textvariable=self.v_pct, font=font(12, "bold"), width=44).grid(
            row=0, column=3, rowspan=2)
        self.b_cancel = secondary_button(bar, "Pausar", self.on_cancel, width=96)
        self.b_cancel.grid(row=0, column=4, rowspan=2, padx=(8, 16))
        self.b_reveal = secondary_button(bar, "Mostrar arquivo",
                                         lambda: self.reveal(self.ultimo_pronto), G_FOLDER,
                                         width=140)
        self.b_reveal.grid(row=0, column=5, rowspan=2, padx=(0, 16))
        self._set_idle_bar()

    def _set_idle_bar(self) -> None:
        self.pbar.stop()
        self.pbar.configure(mode="determinate")
        self.pbar.set(0)
        self.pbar.grid_remove()
        self.b_cancel.grid_remove()
        self.v_pct.set("")
        if self.ultimo_pronto is not None and self.ultimo_pronto.exists():
            self.b_reveal.grid()
        else:
            self.b_reveal.grid_remove()

    FILA = "na fila"

    def _idle_text(self, pend: int) -> None:
        """Texto da barra de baixo quando nada está rodando: mostra a fila, sem apagar
        o resultado da última tradução (pronta, pausada ou com erro)."""
        if self.busy:
            return
        atual = self.v_task.get()
        generico = atual == "Tudo pronto" or atual.endswith(self.FILA)
        if pend and generico:
            self.v_task.set(f"{pend} legenda{'s' if pend != 1 else ''} {self.FILA}")
            self.v_task_detail.set("Clique em Traduzir para começar")
        elif not pend and atual.endswith(self.FILA):
            self.v_task.set("Tudo pronto")
            self.v_task_detail.set("Adicione legendas para começar")

    def _set_busy_bar(self) -> None:
        self.pbar.grid()
        self.b_cancel.grid()
        self.b_reveal.grid_remove()

    def _bar_progress(self, frac: float | None) -> None:
        if frac is None:
            if self.pbar.cget("mode") != "indeterminate":
                self.pbar.configure(mode="indeterminate")
                self.pbar.start()
            self.v_pct.set("")
        else:
            if self.pbar.cget("mode") != "determinate":
                self.pbar.stop()
                self.pbar.configure(mode="determinate")
            self.pbar.set(frac)
            self.v_pct.set(f"{frac:.0%}")

    # ------------------------------------------------------------------ carregar / salvar

    def _load_into_widgets(self) -> None:
        c = self.cfg
        self.v_model.set(nome_modelo(c.get("modelo") or motor.MODELO_PADRAO))
        self.v_out.set(c.get("saida_pasta", ""))
        self.v_out_mode.set(next((k for k, v in SAIDA_MODOS.items() if v == c.get("saida_modo")),
                                 "Ao lado da original"))
        self._on_out_mode()
        self.v_bom.set(bool(c.get("bom")))
        self.v_lote.set(str(c.get("lote", 20)) if str(c.get("lote")) in LOTES else "20")
        self.v_appearance.set(next((k for k, v in APPEARANCE.items() if v == c.get("aparencia")),
                                   "Escuro"))

    def save_settings(self) -> None:
        if self._loading:
            return
        modo = SAIDA_MODOS.get(self.v_out_mode.get(), "mesma")
        self.cfg.update(
            modelo=self.modelo,
            saida_modo=modo,
            saida_pasta=self.v_out.get().strip(),
            bom=bool(self.v_bom.get()),
            lote=int(self.v_lote.get() or 20),
            aparencia=APPEARANCE.get(self.v_appearance.get(), "dark"),
        )
        config.salvar(self.cfg)

    def _on_appearance(self, value: str) -> None:
        ctk.set_appearance_mode(APPEARANCE[value])
        self.save_settings()

    # ------------------------------------------------------------------ motor (Ollama)

    def _engine_loop(self) -> None:
        """Em segundo plano: confere o Ollama a cada poucos segundos e liga-o se preciso."""
        tentou_ligar = False
        while True:
            exe = motor.encontrar_ollama()
            ativo = motor.servidor_ativo()
            if exe and not ativo and not tentou_ligar:
                tentou_ligar = True
                self.queue.put(("motor", {"instalado": True, "ativo": False, "modelos": [],
                                          "verificado": True, "ligando": True}))
                self.log("Ligando o Ollama...")
                ativo = motor.iniciar_ollama()
                self.log("Ollama ligado." if ativo else "Não foi possível ligar o Ollama.")
            modelos: list[str] = []
            if ativo:
                try:
                    modelos = motor.modelos_instalados()
                except (OSError, ValueError):
                    pass
            self.queue.put(("motor", {"instalado": bool(exe) or ativo, "ativo": ativo,
                                      "modelos": modelos, "verificado": True, "ligando": False}))
            threading.Event().wait(4)

    def start_ollama(self) -> None:
        self.motor_estado["ligando"] = True
        self._refresh_engine()

        def run():
            ok = motor.iniciar_ollama()
            self.log("Ollama ligado." if ok else "Não foi possível ligar o Ollama.")
        threading.Thread(target=run, daemon=True).start()

    def _refresh_engine(self) -> None:
        e = self.motor_estado
        modelo = self.modelo
        nome = nome_modelo(modelo)
        tem = motor.tem_modelo(modelo, e["modelos"])
        sug = motor.MODELOS_SUGERIDOS.get(modelo)

        # menu de modelos: sugeridos + os que já estão no Ollama
        valores = list(motor.MODELOS_SUGERIDOS)
        valores += [m for m in e["modelos"] if not motor.tem_modelo(m, valores)
                    and "embed" not in m]
        self.model_menu.configure(values=[nome_modelo(m) for m in valores])

        # configurações: Ollama
        self.b_ollama.pack_forget()
        if not e["verificado"]:
            self.row_ollama.desc.configure(text="Verificando...")
            self.ollama_badge.set("...", "wait")
        elif e["ativo"]:
            self.row_ollama.desc.configure(text="Instalado e rodando no seu computador")
            self.ollama_badge.set("Rodando", "ok")
        elif e["ligando"]:
            self.row_ollama.desc.configure(text="Ligando...")
            self.ollama_badge.set("Ligando", "busy")
        elif e["instalado"]:
            self.row_ollama.desc.configure(text="Instalado, mas desligado")
            self.ollama_badge.set("Desligado", "warn")
            self.b_ollama.configure(text="Ligar", command=self.start_ollama)
            self.b_ollama.pack(side="right", padx=(0, 10))
        else:
            self.row_ollama.desc.configure(text="Programa gratuito que roda o modelo de tradução "
                                                "(instala só para você, sem pedir administrador)")
            if self.pulling:
                self.ollama_badge.set("Instalando", "busy")
            else:
                self.ollama_badge.set("Não instalado", "erro")
                self.b_ollama.configure(text="Instalar o Ollama", command=self.on_install_ollama)
                self.b_ollama.pack(side="right", padx=(0, 10))

        # configurações: modelo
        self.row_model.title.configure(text=f"{nome}" + (f" · {sug[2]}" if sug else ""))
        self.row_model.desc.configure(text=sug[1] if sug else "Modelo instalado no Ollama")
        self.b_pull.pack_forget()
        if self.pulling:
            self.model_badge.set("Baixando", "busy")
        elif tem:
            self.model_badge.set("Baixado", "ok")
        elif e["ativo"]:
            self.model_badge.set("Não baixado", "warn")
            self.b_pull.pack(side="right", padx=(0, 10))
        else:
            self.model_badge.set("—", "wait")

        # barra lateral e faixa da página de tradução
        self.v_eng_title.set(nome)
        pronto = e["ativo"] and tem
        if pronto:
            dot, side = OK_DOT, "Pronto · grátis e offline"
            titulo, texto = f"{nome} pronto", "Roda no seu computador: grátis, sem limite e sem internet"
            botao = None
        elif not e["verificado"] or e["ligando"]:
            dot, side = WARN_DOT, "Ligando o Ollama..."
            titulo, texto, botao = "Preparando o motor de tradução", "Ligando o Ollama...", None
        elif not e["instalado"] and self.pulling:
            dot, side = WARN_DOT, "Instalando o Ollama..."
            titulo, texto = "Instalando o Ollama", "Acompanhe em Configurações"
            botao = ("Ver progresso", lambda: self.show_page("config"))
        elif not e["instalado"]:
            dot, side = ERR_DOT, "Ollama não instalado"
            titulo = "Falta instalar o Ollama"
            texto = "É gratuito e roda o modelo de tradução no seu computador"
            botao = ("Instalar o Ollama", self.on_install_ollama)
        elif not e["ativo"]:
            dot, side = WARN_DOT, "Ollama desligado"
            titulo, texto = "O Ollama está desligado", "Ligue para poder traduzir"
            botao = ("Ligar o Ollama", self.start_ollama)
        elif self.pulling:
            dot, side = WARN_DOT, "Baixando o modelo..."
            titulo, texto = f"Baixando o {nome}", "Acompanhe em Configurações"
            botao = ("Ver progresso", lambda: self.show_page("config"))
        else:
            dot, side = WARN_DOT, "Modelo não baixado"
            titulo = f"Falta baixar o {nome}"
            texto = f"Download único de {sug[2] if sug else 'alguns GB'}; depois funciona sem internet"
            botao = ("Baixar modelo", self.on_pull)
        self.eng_dot.configure(text_color=dot)
        self.v_eng_side.set(side)
        self.v_strip_title.set(titulo)
        self.v_strip_text.set(texto)
        warn = botao is not None
        self.strip_icon.configure(image=icon(G_WARN, 18, "#B45309", "#FBBF24") if warn
                                  else icon(G_CHIP, 18, "#7C3AED", "#A78BFA"))
        if botao:
            self.b_strip.configure(text=botao[0], command=botao[1])
            self.b_strip.grid()
        else:
            self.b_strip.grid_remove()
        self._refresh_translate_button()

    @property
    def modelo(self) -> str:
        return modelo_do_nome(self.v_model.get()) or motor.MODELO_PADRAO

    @property
    def engine_ready(self) -> bool:
        e = self.motor_estado
        return e["ativo"] and motor.tem_modelo(self.modelo, e["modelos"])

    @property
    def pulling(self) -> bool:
        return self.puller is not None and self.puller.is_alive()

    def on_pull(self) -> None:
        if self.pulling:
            return
        modelo = self.modelo
        self.cancelar_pull.clear()
        self.pull_bar.configure(mode="indeterminate")
        self.pull_bar.start()
        self.v_pull.set("Preparando...")
        self.pull_box.pack(fill="x", pady=(12, 0), after=self.row_model)
        self.log(f"Baixando o modelo {modelo}...")

        def run():
            erro = None
            try:
                motor.baixar_modelo(modelo, lambda f, t: self.queue.put(("pull", (f, t))),
                                    self.cancelar_pull)
            except motor.Cancelado:
                erro = "cancelado"
            except Exception as exc:  # noqa: BLE001
                erro = str(exc)
            self.queue.put(("pull_fim", (modelo, erro)))

        self.puller = threading.Thread(target=run, daemon=True)
        self.puller.start()
        self.show_page("config")
        self._refresh_engine()

    def on_install_ollama(self) -> None:
        """Instala o Ollama e, em seguida, baixa o modelo escolhido."""
        if self.pulling:
            return
        self.cancelar_pull.clear()
        self.pull_bar.configure(mode="indeterminate")
        self.pull_bar.start()
        self.v_pull.set("Preparando...")
        self.pull_box.pack(fill="x", pady=(12, 0), after=self.row_ollama)
        self.log("Instalando o Ollama...")

        def run():
            erro = None
            try:
                motor.instalar_ollama(lambda f, t: self.queue.put(("pull", (f, t))),
                                      self.cancelar_pull)
            except motor.Cancelado:
                erro = "cancelado"
            except Exception as exc:  # noqa: BLE001
                erro = str(exc)
            self.queue.put(("ollama_fim", erro))

        self.puller = threading.Thread(target=run, daemon=True)
        self.puller.start()
        self.show_page("config")
        self._refresh_engine()

    def _on_install_done(self, erro: str | None) -> None:
        self.pull_bar.stop()
        self.pull_box.pack_forget()
        if erro == "cancelado":
            self.log("Instalação do Ollama cancelada.")
        elif erro:
            self.log(f"Erro ao instalar o Ollama: {erro}")
            messagebox.showerror(APP_NAME, f"Não foi possível instalar o Ollama:\n{erro}\n\n"
                                           f"Você pode instalar pelo site: {motor.OLLAMA_SITE}")
        else:
            self.log("Ollama instalado.")
            self.motor_estado.update(instalado=True, ativo=motor.servidor_ativo(),
                                     verificado=True, ligando=False)
            self.motor_estado["modelos"] = motor.modelos_instalados() if self.motor_estado["ativo"] else []
            if self.motor_estado["ativo"] and not self.engine_ready:
                self.puller = None
                self.on_pull()      # emenda o download do modelo
                return
        self._refresh_engine()

    def _on_pull_progress(self, frac: float | None, texto: str) -> None:
        if frac is None:
            if self.pull_bar.cget("mode") != "indeterminate":
                self.pull_bar.configure(mode="indeterminate")
                self.pull_bar.start()
        else:
            if self.pull_bar.cget("mode") != "determinate":
                self.pull_bar.stop()
                self.pull_bar.configure(mode="determinate")
            self.pull_bar.set(frac)
        self.v_pull.set(texto)

    def _on_pull_done(self, modelo: str, erro: str | None) -> None:
        self.pull_bar.stop()
        self.pull_box.pack_forget()
        if erro == "cancelado":
            self.log("Download do modelo cancelado.")
        elif erro:
            self.log(f"Erro ao baixar o modelo: {erro}")
            messagebox.showerror(APP_NAME, f"Não foi possível baixar o modelo:\n{erro}")
        else:
            self.log(f"Modelo {modelo} baixado.")
            if modelo not in self.motor_estado["modelos"]:
                self.motor_estado["modelos"].append(modelo)
        self._refresh_engine()

    # ------------------------------------------------------------------ tradução

    @property
    def busy(self) -> bool:
        return self.worker is not None and self.worker.is_alive()

    def traduzir_quando_pronto(self, espera: float = 60) -> None:
        """Começa a traduzir assim que o motor estiver pronto (usado pelo botão direito do
        Explorer: "Traduzir para português"). Se já estiver traduzindo, as legendas novas
        entram na fila da rodada atual."""
        e = self.motor_estado
        if self.busy:
            return
        if (not e["verificado"] or e["ligando"]) and espera > 0:
            self.root.after(500, lambda: self.traduzir_quando_pronto(espera - 0.5))
            return
        self.on_translate()

    def on_translate(self) -> None:
        if self.busy:
            return
        if not self.engine_ready:
            self.show_page("traduzir")
            messagebox.showinfo(APP_NAME, self.v_strip_title.get() + ".\n\n" + self.v_strip_text.get())
            return
        if self.cfg.get("saida_modo") == "pasta" and not self.cfg.get("saida_pasta"):
            messagebox.showerror(APP_NAME, "Escolha a pasta da tradução em Configurações.")
            return
        self.save_settings()
        self.cancelar.clear()
        self.prontos_rodada = []
        opcoes = dict(modelo=self.cfg["modelo"], lote=int(self.cfg["lote"]), bom=bool(self.cfg["bom"]))
        for b in (self.b_translate, self.b_clear):
            b.configure(state="disabled")
        self.v_task.set("Traduzindo")
        self.v_task_detail.set("Carregando o modelo na placa de vídeo...")
        self._set_busy_bar()
        self._bar_progress(None)

        vistos: set[str] = set()   # cada legenda é tentada uma vez por rodada

        def proximo() -> Item | None:
            item = next((i for i in list(self.itens.values()) if i.chave not in vistos
                         and i.estado in ("pendente", "erro", "cancelado")), None)
            if item is not None:
                vistos.add(item.chave)
            return item

        def run():
            fatal = None
            while not self.cancelar.is_set():
                item = proximo()
                if item is None:
                    break
                self.queue.put(("item", (item, "traduzindo", "Carregando o modelo...", 0.0)))
                saida = self.output_for(item.caminho)
                recomecar, item.recomecar = item.recomecar, False
                self.log(f"Traduzindo {item.caminho.name} ({item.falas} falas)...")

                def prog(p: motor.Progresso, item=item):
                    self.queue.put(("progresso", (item, p)))

                try:
                    r = motor.traduzir_arquivo(item.caminho, saida, recomecar=recomecar,
                                               progresso=prog, cancelar=self.cancelar, **opcoes)
                except motor.Cancelado:
                    self.queue.put(("item", (item, "cancelado", "", item.frac)))
                    self.log(f"{item.caminho.name}: pausada. Continua de onde parou.")
                    break
                except motor.ErroOllama as exc:
                    self.queue.put(("item", (item, "erro", str(exc), 0.0)))
                    self.log(str(exc))
                    fatal = exc
                    break
                except Exception as exc:  # noqa: BLE001
                    self.queue.put(("item", (item, "erro", f"Erro: {exc}", 0.0)))
                    self.log(f"Erro em {item.caminho.name}: {exc}")
                    continue
                item.saida = r.saida
                self.queue.put(("item", (item, "pronto", "", 1.0)))
                self.log(f"Pronta: {r.saida} ({r.segundos / 60:.1f} min, "
                         f"{r.chamadas} chamadas, {r.refeitas} lotes refeitos)")
            self.queue.put(("fim", fatal))

        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()
        self._refresh_list()

    def on_cancel(self) -> None:
        if self.busy:
            self.cancelar.set()
            self.v_task_detail.set("Pausando ao fim do trecho atual...")
            self.b_cancel.configure(state="disabled")

    def _on_item(self, item: Item, estado: str, detalhe: str, frac: float) -> None:
        item.estado, item.detalhe, item.frac = estado, detalhe, frac
        if estado == "pronto":
            self.ultimo_pronto = item.saida
            self.prontos_rodada.append(item)
        if estado == "traduzindo":
            self.v_task.set(f"Traduzindo {item.caminho.name}")
        self._update_card(item)
        self._refresh_list()

    def _on_progress(self, item: Item, p: motor.Progresso) -> None:
        frac = p.feitas / p.total if p.total else 0
        resta = tempo_restante(p.restante_s)
        item.frac = frac
        item.detalhe = f"Fala {p.feitas:,} de {p.total:,}".replace(",", ".") + (
            f"  ·  {resta} restantes" if resta else "")
        self._update_card(item)
        self._bar_progress(frac)
        exemplo = " / ".join(sem_tags(p.exemplo).split("\n"))
        if len(exemplo) > 34:
            exemplo = exemplo[:33].rstrip() + "…"
        self.v_task_detail.set(item.detalhe + (f"  ·  “{exemplo}”" if exemplo else ""))

    def _on_worker_done(self, fatal) -> None:
        self.b_cancel.configure(state="normal")
        self._set_idle_bar()
        n = len(self.prontos_rodada)
        if fatal:
            self.v_task.set("Não foi possível traduzir")
            self.v_task_detail.set(str(fatal)[:120])
        elif self.cancelar.is_set():
            self.v_task.set("Tradução pausada")
            self.v_task_detail.set("Clique em Traduzir para continuar de onde parou")
        elif n:
            self.v_task.set(f"{self.prontos_rodada[-1].saida.name} está pronta!" if n == 1
                            else f"{n} legendas prontas!")
            self.v_task_detail.set(str(self.ultimo_pronto.parent) if self.ultimo_pronto else "")
            self._flash()
        else:
            self.v_task.set("Tudo pronto")
            self.v_task_detail.set(f"Última tradução às {dt.datetime.now():%H:%M}")
        self._refresh_list()

    def _flash(self) -> None:
        """Pisca o ícone na barra de tarefas se a janela não estiver em primeiro plano."""
        try:
            if self.root.focus_displayof() is None:
                import ctypes
                hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())  # type: ignore[attr-defined]
                ctypes.windll.user32.FlashWindow(hwnd, True)  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            pass

    def reveal(self, path: Path | None) -> None:
        """Abre o Explorador de Arquivos com a legenda já selecionada."""
        if path is None or not path.exists():
            return
        try:
            subprocess.Popen(["explorer", "/select,", str(path)])
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"Não foi possível abrir a pasta: {exc}")

    # ------------------------------------------------------------------ log / fila

    def log(self, msg: str) -> None:
        self.queue.put(("log", msg))

    def _check_app_update(self) -> None:
        v = updates.versao_nova()
        if v:
            self.queue.put(("versao", v))

    def _poll_queue(self) -> None:
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                if kind == "log":
                    self._append_log(payload)
                elif kind == "item":
                    self._on_item(*payload)
                elif kind == "progresso":
                    self._on_progress(*payload)
                elif kind == "fim":
                    self._on_worker_done(payload)
                elif kind == "motor":
                    if payload != self.motor_estado:
                        self.motor_estado = payload
                        self._refresh_engine()
                elif kind == "pull":
                    self._on_pull_progress(*payload)
                elif kind == "pull_fim":
                    self._on_pull_done(*payload)
                elif kind == "ollama_fim":
                    self._on_install_done(payload)
                elif kind == "abrir":
                    arquivos, traduzir = payload
                    self._trazer_para_frente()
                    if arquivos:
                        self.show_page("traduzir")
                        self.add_paths([Path(a) for a in arquivos])
                    if traduzir:
                        self.traduzir_quando_pronto()
                elif kind == "versao":
                    self.b_update.configure(text=f"Baixar a versão {payload}")
                    self.b_update.pack(side="left", padx=(8, 0))
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    def _trazer_para_frente(self) -> None:
        if self.root.state() == "iconic":
            self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(200, lambda: self.root.attributes("-topmost", False))
        self.root.focus_force()

    def _append_log(self, msg: str) -> None:
        line = f"{dt.datetime.now():%d/%m %H:%M:%S}  {msg}"
        self.log_box.configure(state="normal")
        self.log_box.insert("end", line + "\n")
        lines = int(self.log_box.index("end-1c").split(".")[0])
        if lines > 2000:
            self.log_box.delete("1.0", f"{lines - 2000}.0")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(f"[{dt.datetime.now():%d/%m %H:%M:%S}] {msg}\n")
        except OSError:
            pass

    def on_close(self) -> None:
        if self.busy and not messagebox.askyesno(
                APP_NAME, "Há uma tradução em andamento. Sair mesmo assim?\n\n"
                          "O progresso fica salvo e continua da próxima vez."):
            return
        if self.pulling and not messagebox.askyesno(
                APP_NAME, "Ainda há um download em andamento. Sair mesmo assim?"):
            return
        self.cancelar.set()
        self.cancelar_pull.set()
        self.root.destroy()


def _ouvir_outras_copias(lock, app: "App") -> None:
    """Recebe as legendas de quem tentar abrir uma segunda cópia (ex.: "Abrir com")."""
    def run():
        while True:
            try:
                conn, _ = lock.accept()
            except OSError:
                return
            with conn:
                conn.settimeout(5)
                dados = b""
                try:
                    while chunk := conn.recv(65536):
                        dados += chunk
                    msg = json.loads(dados.decode("utf-8") or "{}")
                except (OSError, ValueError):
                    continue
            if not isinstance(msg, dict):
                continue
            arquivos = [str(a) for a in msg.get("arquivos", []) if isinstance(a, str)]
            app.queue.put(("abrir", (arquivos, bool(msg.get("traduzir")))))
    threading.Thread(target=run, daemon=True).start()


def run(arquivos: list[str] | None = None, lock=None, traduzir: bool = False) -> None:
    cfg = config.carregar()
    ctk.set_appearance_mode(cfg.get("aparencia", "dark"))
    ctk.set_default_color_theme(str(write_theme()))
    root = Raiz()
    app = App(root)
    if arquivos:  # "Abrir com" ou arquivos arrastados sobre o ícone do programa
        root.after(300, lambda: app.add_paths([Path(a) for a in arquivos]))
        if traduzir:
            root.after(600, app.traduzir_quando_pronto)
    if lock is not None:
        _ouvir_outras_copias(lock, app)
    root.mainloop()
