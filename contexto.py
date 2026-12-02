"""Contexto por sessão para estado, navegação e ações compartilhadas da interface."""

from dataclasses import dataclass, field
import asyncio

import flet as ft

from database import (
    contar_notificacoes_nao_lidas,
    excluir_quadra as remover_quadra_db,
    listar_quadras,
    listar_reservas_pendentes,
)
from ui.tema import AREA_TOQUE, FUNDO, LARANJA, TEXTO_ESCURO, TEXTO_SUAVE, VERMELHO_SUAVE


@dataclass
class Contexto:
    page: ft.Page
    sessao_usuario: dict = field(
        default_factory=lambda: {
            "tipo": None,
            "id": None,
            "usuario": None,
            "nome_exibicao": None,
            "telefone": None,
        }
    )
    estado_busca: dict = field(
        default_factory=lambda: {
            "filtro_ativo": None,
            "texto": "",
            "ordem": "relevancia",
            "livre_hoje": False,
            "hora_hoje": "",
            "comodidades": set(),
            "so_favoritas": False,
        }
    )
    dialogo_reserva_aberto: dict = field(default_factory=lambda: {"id": None})
    botao_notificacao_atual: dict = field(default_factory=lambda: {"controle": None})
    quadras: list = field(default_factory=list)
    reserva_rapida: dict = field(default_factory=lambda: {"quadra_id": None, "hora": None})
    selecao_pendente: dict = field(default_factory=dict)
    geracao_carregamento: int = 0
    modo_agenda: str = "lista"
    reservas_jogador_cache: dict = field(default_factory=dict)

    def __post_init__(self):
        self.page.title = "Quadra Search - Lages"
        self.page.theme_mode = ft.ThemeMode.DARK
        self.page.theme = ft.Theme(color_scheme_seed=LARANJA, use_material3=True)
        self.page.bgcolor = FUNDO
        self.recarregar_quadras()

    def recarregar_quadras(self):
        self.quadras = listar_quadras()
        return self.quadras

    def navegar(self, rota):
        # Flet 1.x sincroniza rota, histórico e evento através desta API.
        self.page.navigate(rota)

    def reconstruir_rota(self, evento=None):
        # Algumas ações atualizam a tela atual sem acrescentar uma rota ao histórico.
        from rotas import mudar_rota

        mudar_rota(self, evento)

    def reservar_novamente(self, quadra_id, hora):
        self.reserva_rapida.update({"quadra_id": quadra_id, "hora": hora})
        self.navegar(f"/quadra/{quadra_id}")

    def excluir_quadra(self, e, quadra_id):
        quadra = next(
            (
                item for item in self.quadras
                if item["id"] == quadra_id and item.get("owner_id") == self.sessao_usuario["id"]
            ),
            None,
        )
        if self.sessao_usuario["tipo"] != "gestor" or quadra is None:
            return

        def confirmar_exclusao(evento):
            self.page.pop_dialog()
            if not remover_quadra_db(quadra_id, self.sessao_usuario["id"]):
                self.page.snack_bar = ft.SnackBar(ft.Text("Não foi possível excluir esta quadra."))
                self.page.snack_bar.open = True
                self.page.update()
                return
            self.quadras = [item for item in self.quadras if item["id"] != quadra_id]
            self.page.snack_bar = ft.SnackBar(ft.Text("Quadra excluída."))
            self.page.snack_bar.open = True
            self.reconstruir_rota(self.page.route)

        self.page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Text("Excluir quadra?"),
                content=ft.Text(f"A quadra ‘{quadra['nome']}’ e suas reservas serão removidas."),
                actions=[
                    ft.OutlinedButton("Cancelar", height=AREA_TOQUE, on_click=lambda evento: self.page.pop_dialog()),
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

    def acoes_appbar(self):
        quantidade = contar_notificacoes_nao_lidas(self.sessao_usuario["id"])
        controle_notificacoes = ft.IconButton(
            icon=ft.Icons.NOTIFICATIONS_ACTIVE if quantidade else ft.Icons.NOTIFICATIONS_OUTLINED,
            icon_color=LARANJA if quantidade else TEXTO_SUAVE,
            tooltip=f"Notificações ({quantidade})",
            on_click=lambda e: self.navegar("/notificacoes"),
            width=AREA_TOQUE,
            height=AREA_TOQUE,
        )
        self.botao_notificacao_atual["controle"] = controle_notificacoes
        acoes = [controle_notificacoes]
        if self.sessao_usuario["tipo"] == "jogador":
            acoes.insert(
                0,
                ft.IconButton(
                    icon=ft.Icons.EVENT_NOTE,
                    icon_color=TEXTO_SUAVE,
                    tooltip="Minhas reservas",
                    on_click=lambda e: self.navegar("/minhas-reservas"),
                    width=AREA_TOQUE,
                    height=AREA_TOQUE,
                ),
            )
        acoes.append(
            ft.IconButton(
                icon=ft.Icons.LOGOUT,
                icon_color=TEXTO_SUAVE,
                tooltip="Sair",
                on_click=self.fazer_logout,
                width=AREA_TOQUE,
                height=AREA_TOQUE,
            )
        )
        return acoes

    def fazer_logout(self, e=None):
        self.sessao_usuario.clear()
        self.sessao_usuario.update(
            {"tipo": None, "id": None, "usuario": None, "nome_exibicao": None, "telefone": None}
        )
        self.navegar("/")


async def observar_notificacoes(ctx):
    """Atualiza o contador da AppBar e exibe novas solicitações ao gestor."""
    usuario_observado = None
    quantidade_anterior = 0
    while True:
        await asyncio.sleep(8)
        usuario_id = ctx.sessao_usuario["id"]
        if usuario_id is None:
            usuario_observado = None
            quantidade_anterior = 0
            continue

        quantidade = contar_notificacoes_nao_lidas(usuario_id)
        if usuario_observado != usuario_id:
            usuario_observado = usuario_id
            quantidade_anterior = quantidade
        elif quantidade > quantidade_anterior:
            ctx.page.snack_bar = ft.SnackBar(ft.Text("Você recebeu uma nova notificação."))
            ctx.page.snack_bar.open = True
            if ctx.sessao_usuario["tipo"] == "gestor" and ctx.page.route == "/gestor":
                pendentes = listar_reservas_pendentes(usuario_id)
                if pendentes:
                    from telas.gestor import abrir_dialogo_reserva

                    abrir_dialogo_reserva(ctx, pendentes[0])
        quantidade_anterior = quantidade

        controle = ctx.botao_notificacao_atual["controle"]
        if controle is not None:
            controle.icon = (
                ft.Icons.NOTIFICATIONS_ACTIVE if quantidade else ft.Icons.NOTIFICATIONS_OUTLINED
            )
            controle.icon_color = LARANJA if quantidade else TEXTO_SUAVE
            controle.tooltip = f"Notificações ({quantidade})"
        ctx.page.update()
