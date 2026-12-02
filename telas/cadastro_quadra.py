"""Telas da aplicação Quadra Search."""

from ui.tema import ESPACAMENTO_1, ESPACAMENTO_2, ESPACAMENTO_3
from ui.tema import TAMANHO_TITULO_TELA, TAMANHO_TITULO_CARTAO, TAMANHO_TEXTO, TAMANHO_LEGENDA
from ui.tema import RAIO_CARTAO, RAIO_CONTROLE, RAIO_CHIP

import asyncio
import math
import sqlite3
import urllib.parse
from datetime import datetime

import flet as ft

from database import (
    gerar_grade_horarios,
    inserir_quadra,
)

from ui.componentes import (
    botao_principal,
    cartao,
    campo_formulario,
    criar_checkboxes_comodidades,
    listar_comodidades_selecionadas,
)

from ui.tema import (
    FUNDO,
    LARANJA,
    TEXTO,
    TEXTO_SUAVE,
)

def construir_tela_cadastro(ctx):
    page = ctx.page
    sessao_usuario = ctx.sessao_usuario
    estado_busca = ctx.estado_busca
    dialogo_reserva_aberto = ctx.dialogo_reserva_aberto
    botao_notificacao_atual = ctx.botao_notificacao_atual
    reserva_rapida = ctx.reserva_rapida
    navegar = ctx.navegar
    acoes_appbar = ctx.acoes_appbar
    # REQUISITO (R2): Campos de entrada para cadastrar uma quadra
    input_nome = campo_formulario("Nome da quadra", autofocus=True)
    input_preco = campo_formulario("Preço por hora (R$)", keyboard_type=ft.KeyboardType.NUMBER)
    input_categorias = campo_formulario("Categorias (ex.: Sintético, Areia)")
    input_endereco = campo_formulario("Endereço completo")
    input_descricao = campo_formulario("Descrição", multiline=True, min_lines=3)
    input_foto = campo_formulario("Link público da foto (opcional)", prefix_icon=ft.Icons.IMAGE)
    comodidades_checks = criar_checkboxes_comodidades()
    confirmacao_automatica = ft.Switch(
        label="Aprovar reservas automaticamente",
        value=False,
    )
    progresso_cadastro = ft.ProgressRing(visible=False, width=18, height=18, color=LARANJA, stroke_width=2)

    # REQUISITO (R3): Função de ação atrelada ao evento onClick para inserir no banco de dados
    async def salvar_nova_quadra(e):
        nome = (input_nome.value or "").strip()
        foto_url = (input_foto.value or "").strip()
        preco_texto = (input_preco.value or "").strip().replace(",", ".")
        try:
            preco = float(preco_texto)
        except ValueError:
            preco = math.nan
        if not nome or not math.isfinite(preco) or preco <= 0:
            page.snack_bar = ft.SnackBar(
                ft.Text("Informe um nome e um preço válido maior que zero.")
            )
            page.snack_bar.open = True
            page.update()
            return
        if foto_url and urllib.parse.urlparse(foto_url).scheme not in ("http", "https"):
            page.snack_bar = ft.SnackBar(ft.Text("O link da foto precisa começar com http:// ou https://."))
            page.snack_bar.open = True
            page.update()
            return

        cats = [c.strip() for c in (input_categorias.value or "Outros").split(",") if c.strip()]
        if not cats:
            cats = ["Outros"]

        # Monta o dicionário com as informações inseridas no formulário
        nova_quadra = {
            "owner_id": sessao_usuario["id"],
            "nome": nome,
            "preco_hora": preco,
            "estrelas": 0,      # Quadra nova começa com nota zerada
            "nota": "0,0",
            "categorias": cats,
            "endereco": input_endereco.value or "Lages/SC",
            "descricao": input_descricao.value or "Nova quadra cadastrada no sistema.",
            "foto_url": foto_url,
            "comodidades": listar_comodidades_selecionadas(comodidades_checks),
            "confirmacao_automatica": confirmacao_automatica.value,
            "abertura": "08:00",
            "fechamento": "00:00",
            "duracao_slot": 60,
            "grade_horarios": gerar_grade_horarios(),
        }

        botao_salvar.disabled = True
        progresso_cadastro.visible = True
        page.update()
        try:
            nova_quadra["id"] = await asyncio.to_thread(
                inserir_quadra, nova_quadra, sessao_usuario["id"]
            )
        except sqlite3.Error:
            botao_salvar.disabled = False
            progresso_cadastro.visible = False
            page.snack_bar = ft.SnackBar(ft.Text("Não foi possível salvar a quadra no banco de dados."))
            page.snack_bar.open = True
            page.update()
            return
        except Exception:
            botao_salvar.disabled = False
            progresso_cadastro.visible = False
            page.snack_bar = ft.SnackBar(ft.Text("Não foi possível concluir o cadastro. Revise os dados e tente novamente."))
            page.snack_bar.open = True
            page.update()
            return
        finally:
            progresso_cadastro.visible = False
        ctx.quadras.append(nova_quadra)
        navegar("/gestor")

    botao_salvar = botao_principal("Salvar quadra", salvar_nova_quadra, ft.Icons.SAVE)

    return ft.View(
        [
            ft.AppBar(
                title=ft.Text("Cadastrar quadra"),
                bgcolor=ft.Colors.TRANSPARENT,
                actions=acoes_appbar(),
            ),
            ft.Container(
                max_width=720,
                content=cartao(
                    ft.Column(
                        [
                            ft.Text("Dados da quadra", size=TAMANHO_TITULO_CARTAO, weight="bold", color=TEXTO),
                            ft.Text("Preencha as informações que os jogadores verão.", color=TEXTO_SUAVE),
                            input_nome,
                            input_preco,
                            input_categorias,
                            input_endereco,
                            input_descricao,
                            input_foto,
                            ft.Text("Comodidades", color=TEXTO, weight="bold"),
                            ft.Row(comodidades_checks, wrap=True, run_spacing=ESPACAMENTO_1, spacing=ESPACAMENTO_2),
                            confirmacao_automatica,
                            progresso_cadastro,
                            ft.Row(
                                [botao_salvar],
                                alignment=ft.MainAxisAlignment.END,
                            ),
                        ],
                        spacing=ESPACAMENTO_2,
                    ),
                    padding=ESPACAMENTO_3,
                ),
            ),
        ],
        route="/cadastrar",
        scroll=ft.ScrollMode.AUTO,
        padding=24,
        spacing=ESPACAMENTO_3,
        bgcolor=FUNDO,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )
