"""Fixtures de banco SQLite temporário para a suíte do Quadra Search."""

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

import database


FUSO = ZoneInfo("America/Sao_Paulo")
AGORA_FIXO = datetime(2035, 6, 15, 7, 0, tzinfo=FUSO)


@pytest.fixture
def banco(tmp_path, monkeypatch):
    caminho = tmp_path / "quadra_teste.sqlite3"
    monkeypatch.setenv("QUADRA_DB_PATH", str(caminho))
    relogio = {"agora": AGORA_FIXO}
    monkeypatch.setattr(database, "agora_local", lambda: relogio["agora"])
    database.inicializar_banco(incluir_dados_exemplo=False)

    gestor = database.criar_usuario(
        "gestor_teste", "senha-gestor-teste", "gestor", "Gestor de Teste"
    )
    jogador = database.criar_usuario(
        "jogador_teste", "senha-jogador-teste", "jogador", "Jogador de Teste", "48999990000"
    )
    grade = database.gerar_grade_horarios(
        abertura="08:00", fechamento="23:00", duracao_minutos=60
    )
    quadra_id = database.inserir_quadra(
        {
            "nome": "Quadra de Teste",
            "preco_hora": 100.0,
            "estrelas": 0,
            "nota": "0,0",
            "categorias": ["Salão"],
            "endereco": "Rua de Teste, Lages/SC",
            "descricao": "Quadra criada pela fixture.",
            "foto_url": "",
            "abertura": "08:00",
            "fechamento": "23:00",
            "duracao_slot": 60,
            "comodidades": [],
            "confirmacao_automatica": False,
            "grade_horarios": grade,
        },
        gestor["id"],
    )
    dia = grade[0]

    def solicitar(hora, jogador_id=None, data=None, jogadores_previstos=10):
        data_reserva = data or dia["data"]
        info_dia = next(item for item in grade if item["data"] == data_reserva)
        return database.solicitar_reserva(
            quadra_id,
            jogador_id or jogador["id"],
            info_dia["dia"],
            data_reserva,
            hora,
            jogadores_previstos,
        )

    return {
        "caminho": Path(caminho),
        "gestor_id": gestor["id"],
        "jogador_id": jogador["id"],
        "quadra_id": quadra_id,
        "data": dia["data"],
        "dia": dia["dia"],
        "grade": grade,
        "relogio": relogio,
        "solicitar": solicitar,
    }
