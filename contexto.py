"""Contexto por sessão para estado, navegação e ações compartilhadas da interface."""

from dataclasses import dataclass, field
import asyncio
import os
import time
import urllib.parse

import flet as ft

from database import (
    contar_notificacoes_nao_lidas,
    excluir_quadra as remover_quadra_db,
    listar_quadras,
    listar_reservas_pendentes,
    renovar_grade_horarios,
)
from ui.tema import AREA_TOQUE, FUNDO, LARANJA, TEXTO_ESCURO, TEXTO_SUAVE, VERMELHO_SUAVE


# Trocar a View enquanto um diálogo anima o fechamento deixa o diálogo preso na tela.
ESPERA_FECHAR_DIALOGO = 0.35


def _sessao_vazia():
    return {"tipo": None, "id": None, "usuario": None, "nome_exibicao": None, "telefone": None}


def _busca_padrao():
    return {
        "filtro_ativo": None,
        "texto": "",
        "ordem": "relevancia",
        "livre_hoje": False,
        "hora_hoje": "",
        "comodidades": set(),
        "so_favoritas": False,
    }


@dataclass
class Contexto:
    page: ft.Page
    sessao_usuario: dict = field(default_factory=_sessao_vazia)
    estado_busca: dict = field(default_factory=_busca_padrao)
    quadras: list = field(default_factory=list)
    # Horário a pré-selecionar ao abrir uma quadra: {"quadra_id", "hora", "data" (opcional)}.
    pre_selecao: dict = field(default_factory=dict)
    dialogo_reserva_id: int | None = None
    reservas_adiadas: set = field(default_factory=set)
    botao_notificacao: ft.IconButton | None = None
    geracao_carregamento: int = 0
    modo_agenda: str = "lista"
    semana_agenda: int = 0  # 0 = próximos 7 dias, 1 = os 7 seguintes
    quadra_dashboard: int | None = None  # filtro do dashboard (None = todas)
    periodo_dashboard: int = 30  # dias para trás considerados no dashboard
    _dialogos: list = field(default_factory=list)
    # Até quando um diálogo ainda está animando o fechamento (time.monotonic()).
    fechando_dialogo_ate: float = 0.0
    # Rota aberta por link antes do login (ex.: convite /racha/<codigo>); segue após entrar.
    rota_pendente: str | None = None

    def __post_init__(self):
        self.page.title = "Quadra Search - Lages"
        self.page.theme_mode = ft.ThemeMode.DARK
        self.page.theme = ft.Theme(color_scheme_seed=LARANJA, use_material3=True)
        self.page.bgcolor = FUNDO

    def recarregar_quadras(self):
        self.quadras = listar_quadras()
        return self.quadras

    # --- Avisos e diálogos -------------------------------------------------------------
    def avisar(self, mensagem):
        """Mostra um aviso rápido na parte de baixo da tela."""
        self.page.show_dialog(ft.SnackBar(ft.Text(mensagem)))

    def abrir_dialogo(self, dialogo):
        self._dialogos.append(dialogo)
        self.page.show_dialog(dialogo)

    def fechar_dialogo(self):
        """Fecha o último diálogo aberto por abrir_dialogo.

        Não usa page.pop_dialog() porque ele fecharia um SnackBar aberto por cima.
        """
        while self._dialogos:
            dialogo = self._dialogos.pop()
            if dialogo.open:
                dialogo.open = False
                dialogo.update()
                self.fechando_dialogo_ate = time.monotonic() + ESPERA_FECHAR_DIALOGO
                return

    # --- Navegação ---------------------------------------------------------------------
    def navegar(self, rota):
        # Flet 1.x sincroniza rota, histórico e evento através desta API.
        self.page.navigate(rota)

    def reconstruir_rota(self, evento=None):
        # Algumas ações atualizam a tela atual sem acrescentar uma rota ao histórico.
        from rotas import mudar_rota

        mudar_rota(self, evento)

    def abrir_quadra(self, quadra_id, hora=None, data=None):
        """Abre a quadra já sugerindo um horário (usado por "Reservar de novo" e chips)."""
        self.pre_selecao = {"quadra_id": quadra_id, "hora": hora, "data": data}
        self.navegar(f"/quadra/{quadra_id}")

    def rota_inicial(self):
        return "/gestor" if self.sessao_usuario["tipo"] == "gestor" else "/home"

    def rota_apos_login(self):
        rota, self.rota_pendente = self.rota_pendente, None
        if rota and self.sessao_usuario["tipo"] == "jogador":
            return rota
        return self.rota_inicial()

    def link_publico(self, rota):
        """Endereço completo de uma rota do app, para mandar por WhatsApp.

        Usa QUADRA_URL_PUBLICA (o endereço onde o app está publicado) ou, rodando
        no navegador, o endereço que o próprio usuário está usando.
        """
        base = os.environ.get("QUADRA_URL_PUBLICA", "").strip()
        if not base and self.page.web and self.page.url:
            partes = urllib.parse.urlsplit(self.page.url)
            base = f"{partes.scheme}://{partes.netloc}" if partes.netloc else ""
        return (base or "http://localhost:8550").rstrip("/") + rota

    # --- Ações compartilhadas ----------------------------------------------------------
    def excluir_quadra(self, quadra_id, nome):
        if self.sessao_usuario["tipo"] != "gestor":
            return

        def confirmar_exclusao(evento):
            self.fechar_dialogo()
            if not remover_quadra_db(quadra_id, self.sessao_usuario["id"]):
                self.avisar("Não foi possível excluir esta quadra.")
                return
            self.quadras = [item for item in self.quadras if item["id"] != quadra_id]
            self.avisar("Quadra excluída. As reservas futuras foram canceladas.")
            self.reconstruir_rota()

        self.abrir_dialogo(
            ft.AlertDialog(
                modal=True,
                title=ft.Text("Excluir quadra?"),
                content=ft.Text(
                    f"A quadra ‘{nome}’ deixará de aparecer e as reservas futuras serão "
                    "canceladas. O histórico dos jogadores é mantido."
                ),
                actions=[
                    ft.OutlinedButton("Cancelar", height=AREA_TOQUE, on_click=lambda e: self.fechar_dialogo()),
                    ft.FilledButton(
                        "Excluir",
                        height=AREA_TOQUE,
                        bgcolor=VERMELHO_SUAVE,
                        color=TEXTO_ESCURO,
                        on_click=confirmar_exclusao,
                    ),
                ],
            )
        )

    def _botao_appbar(self, icone, dica, ao_clicar, cor=TEXTO_SUAVE):
        return ft.IconButton(
            icon=icone,
            icon_color=cor,
            tooltip=dica,
            on_click=ao_clicar,
            width=AREA_TOQUE,
            height=AREA_TOQUE,
        )

    def acoes_appbar(self):
        quantidade = contar_notificacoes_nao_lidas(self.sessao_usuario["id"])
        self.botao_notificacao = self._botao_appbar(
            ft.Icons.NOTIFICATIONS_OUTLINED, "", lambda e: self.navegar("/notificacoes")
        )
        self._pintar_notificacoes(quantidade)
        acoes = []
        if self.sessao_usuario["tipo"] == "jogador":
            acoes.append(
                self._botao_appbar(
                    ft.Icons.EVENT_NOTE, "Minhas reservas", lambda e: self.navegar("/minhas-reservas")
                )
            )
            acoes.append(
                self._botao_appbar(ft.Icons.ACCOUNT_CIRCLE_OUTLINED, "Meu perfil", lambda e: self.navegar("/perfil"))
            )
        acoes.append(self.botao_notificacao)
        acoes.append(self._botao_appbar(ft.Icons.LOGOUT, "Sair", self.fazer_logout))
        return acoes

    def _pintar_notificacoes(self, quantidade):
        botao = self.botao_notificacao
        if botao is None:
            return
        botao.icon = ft.Icons.NOTIFICATIONS_ACTIVE if quantidade else ft.Icons.NOTIFICATIONS_OUTLINED
        botao.icon_color = LARANJA if quantidade else TEXTO_SUAVE
        botao.tooltip = f"Notificações ({quantidade})"

    def fazer_logout(self, e=None):
        self.sessao_usuario.clear()
        self.sessao_usuario.update(_sessao_vazia())
        self.estado_busca.clear()
        self.estado_busca.update(_busca_padrao())
        self.pre_selecao = {}
        self.dialogo_reserva_id = None
        self.reservas_adiadas.clear()
        self.rota_pendente = None
        self.navegar("/")


async def observar_notificacoes(ctx):
    """Atualiza o contador da AppBar, a grade do dia e mostra novas solicitações ao gestor."""
    usuario_observado = None
    quantidade_anterior = 0
    while True:
        await asyncio.sleep(8)
        usuario_id = ctx.sessao_usuario["id"]
        if usuario_id is None:
            usuario_observado = None
            quantidade_anterior = 0
            continue

        # Barato quando já rodou hoje; mantém a grade e os pedidos vencidos em dia.
        await asyncio.to_thread(renovar_grade_horarios)
        quantidade = await asyncio.to_thread(contar_notificacoes_nao_lidas, usuario_id)
        if usuario_observado != usuario_id:
            usuario_observado = usuario_id
        elif quantidade > quantidade_anterior:
            ctx.avisar("Você recebeu uma nova notificação.")
            if ctx.sessao_usuario["tipo"] == "gestor" and ctx.page.route == "/gestor":
                pendentes = listar_reservas_pendentes(usuario_id)
                if pendentes:
                    from telas.gestor import abrir_dialogo_reserva

                    abrir_dialogo_reserva(ctx, pendentes[0])
        quantidade_anterior = quantidade

        ctx._pintar_notificacoes(quantidade)
        ctx.page.update()
