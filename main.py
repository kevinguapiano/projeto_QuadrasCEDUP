"""Inicialização do Quadra Search e conexão dos eventos do Flet."""

import flet as ft

from armazenamento import PASTA_ASSETS
from contexto import Contexto, observar_notificacoes
from database import inicializar_banco
from rotas import mudar_rota, voltar_tela


def main(page: ft.Page):
    ctx = Contexto(page)
    page.on_route_change = lambda e: mudar_rota(ctx, e)
    page.on_view_pop = lambda e: voltar_tela(ctx, e)
    page.run_task(observar_notificacoes, ctx)
    mudar_rota(ctx)


if __name__ == "__main__":
    # Migrações e grade rodam uma vez ao iniciar, não a cada sessão aberta.
    inicializar_banco()
    # assets/ guarda as fotos enviadas pelo app (servidas em /uploads/...).
    ft.run(main, assets_dir=str(PASTA_ASSETS))
