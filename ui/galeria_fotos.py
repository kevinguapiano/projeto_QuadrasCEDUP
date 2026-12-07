"""Seletor de fotos do aparelho (galeria/computador) com miniaturas e foto de capa."""

import asyncio
from pathlib import Path

import flet as ft

from armazenamento import EXTENSOES_PERMITIDAS, TAMANHO_MAXIMO, salvar_imagem
from ui.tema import (
    BORDA,
    ESPACAMENTO_1,
    ESPACAMENTO_2,
    LARANJA,
    RAIO_CONTROLE,
    SUPERFICIE_ELEVADA,
    TAMANHO_LEGENDA,
    TEXTO,
    TEXTO_ESCURO,
    TEXTO_SUAVE,
)

TAMANHO_MINIATURA = 104


def _ler_arquivo(arquivo):
    """Bytes do arquivo escolhido: na web vêm prontos; no app de computador, pelo caminho."""
    if arquivo.bytes:
        return arquivo.bytes
    if arquivo.path and Path(arquivo.path).is_file():
        if Path(arquivo.path).stat().st_size > TAMANHO_MAXIMO:
            raise ValueError("Cada foto pode ter no máximo 5 MB.")
        return Path(arquivo.path).read_bytes()
    return b""


async def escolher_e_salvar_fotos(ctx, seletor, multiplas=True, limite=None):
    """Abre o seletor do aparelho, grava as imagens e devolve os caminhos públicos."""
    arquivos = await seletor.pick_files(
        dialog_title="Escolha as fotos",
        file_type=ft.FilePickerFileType.CUSTOM,
        allowed_extensions=EXTENSOES_PERMITIDAS,
        allow_multiple=multiplas,
        with_data=True,
    )
    if limite is not None and len(arquivos) > limite:
        ctx.avisar(f"Só cabem mais {limite} foto(s); as demais foram ignoradas.")
        arquivos = arquivos[:limite]
    caminhos, recusadas = [], 0
    for arquivo in arquivos:
        try:
            conteudo = _ler_arquivo(arquivo)
            caminhos.append(await asyncio.to_thread(salvar_imagem, conteudo))
        except (OSError, ValueError) as erro:
            recusadas += 1
            ultimo_erro = str(erro)
    if recusadas:
        ctx.avisar(ultimo_erro if recusadas == 1 else f"{recusadas} fotos foram recusadas: {ultimo_erro}")
    return caminhos


class GaleriaFotos:
    """Lista editável de fotos; a primeira é a capa mostrada nos cartões."""

    def __init__(self, ctx, fotos=None, maximo=6):
        self.ctx = ctx
        self.maximo = maximo
        self.fotos = [url for url in (fotos or []) if url][:maximo]
        self._seletor = None
        self.miniaturas = ft.Row(wrap=True, spacing=ESPACAMENTO_1, run_spacing=ESPACAMENTO_1)
        self.botao_adicionar = ft.OutlinedButton(
            "Adicionar fotos", icon=ft.Icons.ADD_PHOTO_ALTERNATE_OUTLINED, height=48, on_click=self._adicionar
        )
        self.carregando = ft.ProgressRing(visible=False, width=18, height=18, color=LARANJA, stroke_width=2)
        self.legenda = ft.Text(color=TEXTO_SUAVE, size=TAMANHO_LEGENDA)
        self._redesenhar()

    @property
    def capa(self):
        return self.fotos[0] if self.fotos else ""

    @property
    def adicionais(self):
        return self.fotos[1:]

    def controle(self):
        return ft.Column(
            [
                ft.Text("Fotos", color=TEXTO, weight="bold"),
                self.legenda,
                self.miniaturas,
                ft.Row([self.botao_adicionar, self.carregando], spacing=ESPACAMENTO_2),
            ],
            spacing=ESPACAMENTO_1,
        )

    def _redesenhar(self):
        self.miniaturas.controls = [self._miniatura(indice, url) for indice, url in enumerate(self.fotos)]
        restantes = self.maximo - len(self.fotos)
        self.botao_adicionar.disabled = restantes <= 0
        self.legenda.value = (
            "Envie fotos da galeria do celular ou do computador (até 5 MB cada). "
            f"A primeira é a capa. {len(self.fotos)}/{self.maximo}"
        )

    def _miniatura(self, indice, url):
        capa = indice == 0
        acoes = [
            ft.IconButton(
                ft.Icons.CLOSE, icon_size=16, icon_color=TEXTO, tooltip="Remover foto",
                bgcolor=ft.Colors.with_opacity(0.6, ft.Colors.BLACK), width=32, height=32,
                on_click=lambda e, i=indice: self._remover(i),
            )
        ]
        if not capa:
            acoes.insert(0, ft.IconButton(
                ft.Icons.STAR_OUTLINE, icon_size=16, icon_color=TEXTO, tooltip="Usar como capa",
                bgcolor=ft.Colors.with_opacity(0.6, ft.Colors.BLACK), width=32, height=32,
                on_click=lambda e, i=indice: self._tornar_capa(i),
            ))
        camadas = [
            ft.Image(
                src=url, width=TAMANHO_MINIATURA, height=TAMANHO_MINIATURA, fit=ft.BoxFit.COVER,
                error_content=ft.Icon(ft.Icons.BROKEN_IMAGE_OUTLINED, color=TEXTO_SUAVE),
            ),
            ft.Row(acoes, spacing=2, right=2, top=2),
        ]
        if capa:
            camadas.append(
                ft.Container(
                    ft.Text("Capa", size=11, color=TEXTO_ESCURO, weight="bold"),
                    bgcolor=LARANJA, border_radius=RAIO_CONTROLE,
                    padding=ft.Padding.symmetric(horizontal=6, vertical=2), left=4, bottom=4,
                )
            )
        return ft.Container(
            ft.Stack(camadas, width=TAMANHO_MINIATURA, height=TAMANHO_MINIATURA),
            border=ft.Border.all(2 if capa else 1, LARANJA if capa else BORDA),
            border_radius=RAIO_CONTROLE,
            bgcolor=SUPERFICIE_ELEVADA,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        )

    def _atualizar(self):
        self._redesenhar()
        self.ctx.page.update()

    def _remover(self, indice):
        del self.fotos[indice]
        self._atualizar()

    def _tornar_capa(self, indice):
        self.fotos.insert(0, self.fotos.pop(indice))
        self._atualizar()

    async def _adicionar(self, e):
        if self._seletor is None:
            # Criado no clique: o FilePicker se registra na página atual ao ser construído.
            self._seletor = ft.FilePicker()
        self.botao_adicionar.disabled = True
        self.carregando.visible = True
        self.ctx.page.update()
        try:
            novas = await escolher_e_salvar_fotos(
                self.ctx, self._seletor, limite=self.maximo - len(self.fotos)
            )
            self.fotos.extend(novas)
        finally:
            self.carregando.visible = False
            self._atualizar()
