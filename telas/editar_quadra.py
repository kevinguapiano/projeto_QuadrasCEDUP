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
    atualizar_quadra as atualizar_quadra_db,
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
    VERMELHO_SUAVE,
)

def construir_tela_editar_quadra(ctx, quadra_id):
    page = ctx.page
    sessao_usuario = ctx.sessao_usuario
    estado_busca = ctx.estado_busca
    dialogo_reserva_aberto = ctx.dialogo_reserva_aberto
    botao_notificacao_atual = ctx.botao_notificacao_atual
    reserva_rapida = ctx.reserva_rapida
    navegar = ctx.navegar
    acoes_appbar = ctx.acoes_appbar
    quadra = next(
        (
            item for item in ctx.quadras
            if item["id"] == quadra_id and item.get("owner_id") == sessao_usuario["id"]
        ),
        None,
    )
    if quadra is None or sessao_usuario["tipo"] != "gestor":
        return ft.View(
            [ft.Text("Você não tem permissão para editar esta quadra.", color=VERMELHO_SUAVE)],
            route="/gestor",
            bgcolor=FUNDO,
        )

    nome = campo_formulario("Nome da quadra", value=quadra["nome"])
    preco = campo_formulario("Preço por hora (R$)", value=str(quadra["preco_hora"]), keyboard_type=ft.KeyboardType.NUMBER)
    categorias = campo_formulario("Categorias", value=", ".join(quadra["categorias"]))
    endereco = campo_formulario("Endereço completo", value=quadra["endereco"])
    descricao = campo_formulario("Descrição", value=quadra["descricao"], multiline=True, min_lines=3)
    foto = campo_formulario("Link público da foto", value=quadra.get("foto_url", ""), prefix_icon=ft.Icons.IMAGE)
    fotos_existentes = [
        item["url"] for item in quadra.get("fotos", [])
        if item["url"] != quadra.get("foto_url", "")
    ][:5]
    campos_fotos_adicionais = [
        campo_formulario(
            f"Foto adicional {indice + 1} (link público)",
            value=fotos_existentes[indice] if indice < len(fotos_existentes) else "",
            prefix_icon=ft.Icons.IMAGE_OUTLINED,
        )
        for indice in range(5)
    ]
    editor_fotos_adicionais = ft.ExpansionTile(
        title=ft.Text("Fotos adicionais"),
        subtitle="Até 5 links além da foto principal",
        leading=ft.Icons.ADD_PHOTO_ALTERNATE_OUTLINED,
        controls=[ft.Column(campos_fotos_adicionais, spacing=ESPACAMENTO_2)],
        text_color=TEXTO,
        collapsed_text_color=TEXTO,
    )
    comodidades_checks = criar_checkboxes_comodidades(quadra.get("comodidades", []))
    confirmacao_automatica = ft.Switch(
        label="Aprovar reservas automaticamente",
        value=bool(quadra.get("confirmacao_automatica", False)),
    )
    erro = ft.Text(color=VERMELHO_SUAVE, size=TAMANHO_LEGENDA)
    progresso_salvar = ft.ProgressRing(visible=False, width=18, height=18, color=LARANJA, stroke_width=2)

    async def salvar(e):
        preco_texto = (preco.value or "").strip().replace(",", ".")
        try:
            preco_numero = float(preco_texto)
        except ValueError:
            preco_numero = math.nan
        foto_url = (foto.value or "").strip()
        if not (nome.value or "").strip() or not math.isfinite(preco_numero) or preco_numero <= 0:
            erro.value = "Informe um nome e um preço válido maior que zero."
            page.update()
            return
        if foto_url and urllib.parse.urlparse(foto_url).scheme not in ("http", "https"):
            erro.value = "O link da foto precisa começar com http:// ou https://."
            page.update()
            return
        fotos_adicionais = []
        for campo_foto in campos_fotos_adicionais:
            url = (campo_foto.value or "").strip()
            if not url:
                continue
            if urllib.parse.urlparse(url).scheme not in ("http", "https"):
                erro.value = "Os links das fotos adicionais precisam começar com http:// ou https://."
                page.update()
                return
            fotos_adicionais.append(url)
        dados = {
            "nome": nome.value.strip(),
            "preco_hora": preco_numero,
            "categorias": [item.strip() for item in (categorias.value or "Outros").split(",") if item.strip()] or ["Outros"],
            "endereco": (endereco.value or "Lages/SC").strip(),
            "descricao": (descricao.value or "").strip(),
            "foto_url": foto_url,
            "fotos_adicionais": fotos_adicionais,
            "comodidades": listar_comodidades_selecionadas(comodidades_checks),
            "confirmacao_automatica": confirmacao_automatica.value,
        }
        botao_salvar.disabled = True
        progresso_salvar.visible = True
        page.update()
        try:
            atualizado = await asyncio.to_thread(
                atualizar_quadra_db, quadra_id, sessao_usuario["id"], dados
            )
        except sqlite3.Error:
            botao_salvar.disabled = False
            progresso_salvar.visible = False
            erro.value = "Não foi possível salvar as alterações."
            page.update()
            return
        except Exception:
            botao_salvar.disabled = False
            progresso_salvar.visible = False
            erro.value = "Não foi possível concluir as alterações. Tente novamente."
            page.update()
            return
        if not atualizado:
            botao_salvar.disabled = False
            progresso_salvar.visible = False
            erro.value = "A quadra não pertence a esta conta."
            page.update()
            return
        ctx.recarregar_quadras()
        page.snack_bar = ft.SnackBar(ft.Text("Perfil da quadra atualizado."))
        page.snack_bar.open = True
        navegar("/gestor")

    botao_salvar = botao_principal("Salvar perfil", salvar, ft.Icons.SAVE)

    return ft.View(
        [
            ft.AppBar(title=ft.Text("Editar perfil da quadra"), bgcolor=ft.Colors.TRANSPARENT, actions=acoes_appbar()),
            ft.Container(
                max_width=720,
                content=cartao(
                    ft.Column(
                        [
                            ft.Text(quadra["nome"], size=TAMANHO_TITULO_TELA, weight="bold", color=TEXTO),
                            ft.Text("Atualize como sua quadra aparece para os jogadores.", color=TEXTO_SUAVE),
                            nome,
                            preco,
                            categorias,
                            endereco,
                            descricao,
                            foto,
                            editor_fotos_adicionais,
                            ft.Text("Comodidades", color=TEXTO, weight="bold"),
                            ft.Row(comodidades_checks, wrap=True, run_spacing=ESPACAMENTO_1, spacing=ESPACAMENTO_2),
                            confirmacao_automatica,
                            erro,
                            ft.Row([progresso_salvar, botao_salvar], alignment=ft.MainAxisAlignment.END),
                        ],
                        spacing=ESPACAMENTO_2,
                    ),
                    padding=ESPACAMENTO_3,
                ),
            ),
        ],
        route=f"/editar-quadra/{quadra_id}",
        scroll=ft.ScrollMode.AUTO,
        padding=24,
        bgcolor=FUNDO,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )
