"""Tradutor de Legendas: traduz legendas .srt do inglês para o português do Brasil.

Uso:
  tradutor.pyw                     abre a interface
  tradutor.pyw filme.srt [...]     abre a interface já com essas legendas na lista
                                   (é o que acontece com "Abrir com" ou ao arrastar
                                   arquivos sobre o ícone do programa)
  tradutor.pyw --traduzir filme.srt   idem, e já começa a traduzir (botão direito do
                                   Explorer: "Traduzir para português")
  tradutor.pyw --criar-atalho      cria o atalho do programa na área de trabalho e sai

Se o programa já estiver aberto, as legendas vão para a janela aberta.

No executável (Tradutor de Legendas.exe) as opções são as mesmas.
Pela linha de comando, sem interface: python tradutor_srt.py filme.srt
"""

import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# impede duas cópias abertas ao mesmo tempo (as duas usariam a placa de vídeo)
LOCK_PORT = 47661
# o instalador usa este nome para saber se o programa está aberto antes de atualizá-lo
MUTEX_NAME = "TradutorDeLegendas"
_mutex = None


def _single_instance():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", LOCK_PORT))
        s.listen(32)  # várias legendas abertas de uma vez pelo Explorer
    except OSError:
        s.close()
        return None
    if sys.platform == "win32":
        import ctypes
        global _mutex
        _mutex = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)  # type: ignore[attr-defined]
    return s


def _enviar_para_aberto(arquivos: list[str], traduzir: bool) -> bool:
    import json
    try:
        with socket.create_connection(("127.0.0.1", LOCK_PORT), timeout=3) as c:
            c.sendall(json.dumps({"arquivos": arquivos, "traduzir": traduzir}).encode("utf-8"))
        return True
    except OSError:
        return False


def _criar_atalho() -> int:
    from tradutor import atalho, gui

    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        caminho = atalho.criar_atalho(gui.ensure_icon_file())
    except OSError as exc:
        print(f"Não foi possível criar o atalho: {exc}")
        return 1
    print(f"Atalho criado: {caminho}")
    return 0


def main() -> int:
    if "--criar-atalho" in sys.argv[1:]:  # não precisa da trava: funciona com o programa aberto
        return _criar_atalho()
    arquivos = [str(Path(a).resolve()) for a in sys.argv[1:] if not a.startswith("--")]
    traduzir = "--traduzir" in sys.argv[1:]
    lock = _single_instance()
    if lock is None:
        # já está aberto: entrega as legendas para a janela aberta e a traz para frente
        if _enviar_para_aberto(arquivos, traduzir):
            return 0
        import tkinter as tk
        from tkinter import messagebox
        r = tk.Tk()
        r.withdraw()
        messagebox.showinfo("Tradutor de Legendas", "O programa já está aberto.")
        return 1
    from tradutor import gui
    gui.run(arquivos, lock, traduzir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
