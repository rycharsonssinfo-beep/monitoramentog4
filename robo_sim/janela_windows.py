"""O que depende do Windows: janela, ícone ao lado do relógio, início automático e proteção da chave.

Fora do Windows (nos testes) nada disso existe e as funções não fazem nada. Uma falha no ícone não para o robô.
"""

import logging
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

WINDOWS = sys.platform == "win32"
PASTA = Path(__file__).resolve().parent
NOME = "RoboSIM"
log = logging.getLogger("robo")

if WINDOWS:
    import ctypes
    import winreg
    from ctypes import wintypes as w


# ------------------------------------------------------------------ chave

def _dpapi(funcao, dados):
    class Bloco(ctypes.Structure):
        _fields_ = [("tamanho", w.DWORD), ("dados", ctypes.POINTER(ctypes.c_char))]

    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32")
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    copia = ctypes.create_string_buffer(dados, len(dados))
    entrada, saida = Bloco(len(dados), ctypes.cast(copia, ctypes.POINTER(ctypes.c_char))), Bloco()
    chamada = getattr(crypt, funcao)
    chamada.argtypes = [ctypes.POINTER(Bloco), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                        w.DWORD, ctypes.POINTER(Bloco)]
    if not chamada(ctypes.byref(entrada), None, None, None, None, 1, ctypes.byref(saida)):  # 1: sem perguntar nada
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(saida.dados, saida.tamanho)
    finally:
        kernel.LocalFree(ctypes.cast(saida.dados, ctypes.c_void_p))


def guardar_segredo(dados):
    return _dpapi("CryptProtectData", dados) if WINDOWS else dados


def abrir_segredo(dados):
    return _dpapi("CryptUnprotectData", dados) if WINDOWS else dados


# ------------------------------------------------------------------ janela

def abrir_janela(endereco):
    """Abre a tela em uma janela própria do Edge ou do Chrome, sem barra de endereço."""
    if not WINDOWS:
        return False
    pastas = [os.environ.get(v) for v in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData")]
    navegadores = [Path(p) / caminho for caminho in (r"Microsoft\Edge\Application\msedge.exe",
                                                    r"Google\Chrome\Application\chrome.exe") for p in pastas if p]
    achado = next((str(n) for n in navegadores if n.exists()), None) or shutil.which("msedge") or shutil.which("chrome")
    try:
        if achado:
            perfil = Path(os.environ.get("LocalAppData", PASTA)) / NOME / "janela"
            subprocess.Popen([achado, f"--app={endereco}", f"--user-data-dir={perfil}", "--window-size=1100,940",
                              "--no-first-run", "--no-default-browser-check"], close_fds=True)
        else:
            os.startfile(endereco)
        return True
    except OSError as erro:
        log.warning("Não consegui abrir a janela: %s", erro)
        return False


# ------------------------------------------------------- abrir com o Windows

CHAVE_INICIO = r"Software\Microsoft\Windows\CurrentVersion\Run"


def comando_de_inicio():
    executavel = Path(sys.executable)
    sem_console = executavel.with_name("pythonw.exe")
    return f'"{sem_console if sem_console.exists() else executavel}" "{PASTA / "robo.py"}" --sem-janela'


def inicia_com_windows():
    if not WINDOWS:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_INICIO) as chave:
            return winreg.QueryValueEx(chave, NOME)[0] == comando_de_inicio()
    except OSError:
        return False


def iniciar_com_windows(ligar):
    if not WINDOWS:
        return
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CHAVE_INICIO) as chave:
        if ligar:
            winreg.SetValueEx(chave, NOME, 0, winreg.REG_SZ, comando_de_inicio())
        else:
            try:
                winreg.DeleteValue(chave, NOME)
            except FileNotFoundError:
                pass


# ---------------------------------------------------- ícone ao lado do relógio

class Icone:
    """Ícone na área de notificação. menu() devolve [(texto, função)]; o primeiro item é a ação do clique."""

    def __init__(self, menu):
        self.menu, self.janela, self.dados = menu, None, None
        self.trava = threading.Lock()

    def iniciar(self):
        if WINDOWS:
            threading.Thread(target=self._rodar, name="icone", daemon=True).start()

    def _rodar(self):
        try:
            self._criar()
        except Exception:
            self.janela = None
            log.exception("Ícone ao lado do relógio indisponível; o robô continua")

    def _criar(self):
        user, shell = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("shell32", use_last_error=True)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.user, self.shell = user, shell
        LRESULT = ctypes.c_ssize_t
        PROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

        class Classe(ctypes.Structure):
            _fields_ = [("style", w.UINT), ("proc", PROC), ("a", ctypes.c_int), ("b", ctypes.c_int),
                        ("instancia", w.HINSTANCE), ("icone", w.HANDLE), ("cursor", w.HANDLE), ("fundo", w.HANDLE),
                        ("menu", w.LPCWSTR), ("nome", w.LPCWSTR)]

        class Dados(ctypes.Structure):  # NOTIFYICONDATAW
            _fields_ = [("cbSize", w.DWORD), ("hWnd", w.HWND), ("uID", w.UINT), ("uFlags", w.UINT),
                        ("uCallbackMessage", w.UINT), ("hIcon", w.HANDLE), ("szTip", w.WCHAR * 128),
                        ("dwState", w.DWORD), ("dwStateMask", w.DWORD), ("szInfo", w.WCHAR * 256),
                        ("uVersion", w.UINT), ("szInfoTitle", w.WCHAR * 64), ("dwInfoFlags", w.DWORD),
                        ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", w.HANDLE)]

        for funcao, resultado, argumentos in (
            (kernel.GetModuleHandleW, w.HMODULE, [w.LPCWSTR]),
            (user.DefWindowProcW, LRESULT, [w.HWND, w.UINT, w.WPARAM, w.LPARAM]),
            (user.RegisterClassW, w.ATOM, [ctypes.POINTER(Classe)]),
            (user.CreateWindowExW, w.HWND, [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int,
                                            ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]),
            (user.LoadImageW, w.HANDLE, [w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT]),
            (user.CreatePopupMenu, w.HMENU, []),
            (user.AppendMenuW, w.BOOL, [w.HMENU, w.UINT, ctypes.c_size_t, w.LPCWSTR]),
            (user.TrackPopupMenu, ctypes.c_int, [w.HMENU, w.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND,
                                                 w.LPVOID]),
            (user.DestroyMenu, w.BOOL, [w.HMENU]),
            (user.SetForegroundWindow, w.BOOL, [w.HWND]),
            (user.GetCursorPos, w.BOOL, [ctypes.POINTER(w.POINT)]),
            (user.PostMessageW, w.BOOL, [w.HWND, w.UINT, w.WPARAM, w.LPARAM]),
            (user.RegisterWindowMessageW, w.UINT, [w.LPCWSTR]),
            (user.GetMessageW, ctypes.c_int, [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT]),
            (user.DispatchMessageW, LRESULT, [ctypes.POINTER(w.MSG)]),
            (shell.Shell_NotifyIconW, w.BOOL, [w.DWORD, ctypes.POINTER(Dados)]),
        ):
            funcao.restype, funcao.argtypes = resultado, argumentos

        aviso, barra_nova = 0x8001, user.RegisterWindowMessageW("TaskbarCreated")

        def mensagem(janela, codigo, wparam, lparam):
            try:
                if codigo == aviso and lparam & 0xFFFF in (0x0202, 0x0405):  # clique, ou clique no balão
                    self._chamar(self.menu()[0][1])
                elif codigo == aviso and lparam & 0xFFFF == 0x0205:  # botão direito
                    self._mostrar_menu(janela)
                elif codigo == barra_nova:  # o Explorer reiniciou
                    shell.Shell_NotifyIconW(0, ctypes.byref(self.dados))
            except Exception:
                log.exception("Erro no ícone")
            return user.DefWindowProcW(janela, codigo, wparam, lparam)

        self._proc = PROC(mensagem)  # sem esta referência o Python descarta a função em uso pelo Windows
        instancia = kernel.GetModuleHandleW(None)
        classe = Classe(proc=self._proc, instancia=instancia, nome=NOME)
        if not user.RegisterClassW(ctypes.byref(classe)):
            raise ctypes.WinError(ctypes.get_last_error())
        # Janela comum e nunca mostrada: as "só de mensagem" não recebem TaskbarCreated.
        janela = user.CreateWindowExW(0, NOME, NOME, 0, 0, 0, 0, 0, None, None, instancia, None)
        if not janela:
            raise ctypes.WinError(ctypes.get_last_error())
        imagem = user.LoadImageW(None, str(PASTA / "robo.ico"), 1, 0, 0, 0x50)  # do arquivo, no tamanho padrão
        dados = Dados(cbSize=ctypes.sizeof(Dados), hWnd=janela, uID=1, uFlags=7, uCallbackMessage=aviso, hIcon=imagem,
                      szTip="Robô do SIM")
        self.dados = dados
        if not shell.Shell_NotifyIconW(0, ctypes.byref(dados)):
            log.warning("O Windows não aceitou o ícone agora; ele volta quando a barra de tarefas for recriada")
        self.janela = janela
        recado = w.MSG()
        while user.GetMessageW(ctypes.byref(recado), None, 0, 0) > 0:
            user.DispatchMessageW(ctypes.byref(recado))

    def _chamar(self, funcao):
        threading.Thread(target=funcao, daemon=True).start()

    def _mostrar_menu(self, janela):
        itens, lista = self.menu(), self.user.CreatePopupMenu()
        for numero, (texto, _) in enumerate(itens, 1):
            self.user.AppendMenuW(lista, 0, numero, texto)
        ponto = w.POINT()
        self.user.GetCursorPos(ctypes.byref(ponto))
        self.user.SetForegroundWindow(janela)  # sem isto o menu não fecha ao clicar fora
        escolha = self.user.TrackPopupMenu(lista, 0x0100 | 0x0002, ponto.x, ponto.y, 0, janela, None)
        self.user.PostMessageW(janela, 0, 0, 0)
        self.user.DestroyMenu(lista)
        if escolha:
            self._chamar(itens[escolha - 1][1])

    def texto(self, dica):
        if self.janela and self.dados.szTip != dica[:127]:
            with self.trava:
                self.dados.szTip, self.dados.uFlags = dica[:127], 4
                self.shell.Shell_NotifyIconW(1, ctypes.byref(self.dados))
                self.dados.uFlags = 7

    def avisar(self, titulo, texto):
        """Notificação do Windows."""
        if self.janela:
            with self.trava:
                self.dados.szInfoTitle, self.dados.szInfo = titulo[:63], texto[:255]
                self.dados.dwInfoFlags, self.dados.uFlags = 1, 0x10
                self.shell.Shell_NotifyIconW(1, ctypes.byref(self.dados))
                self.dados.szInfo, self.dados.uFlags = "", 7

    def tirar(self):
        if self.janela:
            self.shell.Shell_NotifyIconW(2, ctypes.byref(self.dados))
