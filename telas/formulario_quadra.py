"""Formulário compartilhado pelas telas de cadastro e de edição de quadra."""

import math

import flet as ft

from ui.componentes import (
    botao_principal,
    campo_formulario,
    cartao,
    criar_checkboxes_comodidades,
    listar_comodidades_selecionadas,
)
from ui.galeria_fotos import GaleriaFotos
from ui.tema import (
    ESPACAMENTO_1,
    ESPACAMENTO_2,
    ESPACAMENTO_3,
    FUNDO,
    LARANJA,
    TAMANHO_LEGENDA,
    TAMANHO_TITULO_TELA,
    TEXTO,
    TEXTO_SUAVE,
    VERMELHO_SUAVE,
)

MAX_FOTOS = 6  # capa + 5 adicionais


class FormularioQuadra:
    """Campos, validação e layout da quadra. `quadra=None` cria um formulário vazio."""

    def __init__(self, ctx, quadra=None):
        quadra = quadra or {}
        preco = quadra.get("preco_hora")
        self.nome = campo_formulario("Nome da quadra", value=quadra.get("nome", ""), autofocus=not quadra)
        self.preco = campo_formulario(
            "Preço por hora (R$)",
            value=f"{preco:.2f}".replace(".", ",") if preco else "",
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        self.categorias = campo_formulario(
            "Categorias (ex.: Sintético, Areia)", value=", ".join(quadra.get("categorias", []))
        )
        self.endereco = campo_formulario("Endereço completo", value=quadra.get("endereco", ""))
        self.descricao = campo_formulario(
            "Descrição", value=quadra.get("descricao", ""), multiline=True, min_lines=3
        )
        # Fotos enviadas do aparelho; as antigas (links do protótipo) continuam aparecendo.
        capa = quadra.get("foto_url", "")
        fotos = [capa] + [item["url"] for item in quadra.get("fotos", []) if item["url"] != capa]
        self.galeria = GaleriaFotos(ctx, fotos, maximo=MAX_FOTOS)
        self.comodidades = criar_checkboxes_comodidades(quadra.get("comodidades", []))
        self.confirmacao_automatica = ft.Switch(
            label="Aprovar reservas automaticamente",
            value=bool(quadra.get("confirmacao_automatica", False)),
        )
        self.erro = ft.Text(color=VERMELHO_SUAVE, size=TAMANHO_LEGENDA)
        self.progresso = ft.ProgressRing(visible=False, width=18, height=18, color=LARANJA, stroke_width=2)

    def ler_dados(self):
        """Valida os campos e devolve o dicionário da quadra; levanta ValueError se inválido."""
        nome = (self.nome.value or "").strip()
        try:
            preco = float((self.preco.value or "").strip().replace(",", "."))
        except ValueError:
            preco = math.nan
        if not nome or not math.isfinite(preco) or preco <= 0:
            raise ValueError("Informe um nome e um preço válido maior que zero.")
        dados = {
            "nome": nome,
            "preco_hora": preco,
            "categorias": [
                item.strip() for item in (self.categorias.value or "").split(",") if item.strip()
            ] or ["Outros"],
            "endereco": (self.endereco.value or "").strip() or "Lages/SC",
            "descricao": (self.descricao.value or "").strip() or "Sem descrição informada.",
            "foto_url": self.galeria.capa,
            "fotos_adicionais": self.galeria.adicionais,
            "comodidades": listar_comodidades_selecionadas(self.comodidades),
            "confirmacao_automatica": bool(self.confirmacao_automatica.value),
        }
        return dados

    def ocupado(self, valor):
        self.progresso.visible = valor

    def construir_view(self, ctx, rota, titulo, subtitulo, botao_salvar):
        controles = [
            ft.Text(titulo, size=TAMANHO_TITULO_TELA, weight="bold", color=TEXTO),
            ft.Text(subtitulo, color=TEXTO_SUAVE),
            self.nome,
            self.preco,
            self.categorias,
            self.endereco,
            self.descricao,
            self.galeria.controle(),
        ]
        controles += [
            ft.Text("Comodidades", color=TEXTO, weight="bold"),
            ft.Row(self.comodidades, wrap=True, run_spacing=ESPACAMENTO_1, spacing=ESPACAMENTO_2),
            self.confirmacao_automatica,
            self.erro,
            ft.Row([self.progresso, botao_salvar], alignment=ft.MainAxisAlignment.END),
        ]
        return ft.View(
            [
                ft.AppBar(title=ft.Text(titulo), bgcolor=ft.Colors.TRANSPARENT, actions=ctx.acoes_appbar()),
                ft.Container(
                    max_width=720,
                    content=cartao(ft.Column(controles, spacing=ESPACAMENTO_2), padding=ESPACAMENTO_3),
                ),
            ],
            route=rota,
            scroll=ft.ScrollMode.AUTO,
            padding=24,
            bgcolor=FUNDO,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )


def criar_botao_salvar(rotulo):
    return botao_principal(rotulo, None, ft.Icons.SAVE)
