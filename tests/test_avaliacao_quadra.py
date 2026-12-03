"""Avaliação da quadra por estrelas: só quem já jogou, uma por jogador e editável."""

import sqlite3
from datetime import timedelta

import pytest

import database


def _jogo_aceito(banco, hora="08:00"):
    reserva_id = banco["solicitar"](hora)[0]
    assert database.responder_reserva(reserva_id, banco["gestor_id"], True)
    return reserva_id


def test_quem_nunca_jogou_nao_pode_avaliar(banco):
    with pytest.raises(ValueError, match="já jogou"):
        database.avaliar_quadra(banco["quadra_id"], banco["jogador_id"], 5)
    assert database.minha_avaliacao(banco["quadra_id"], banco["jogador_id"]) == {
        "jogou": False, "nota": 0, "comentario": "",
    }


def test_reserva_futura_pendente_ou_recusada_nao_libera(banco):
    pendente = banco["solicitar"]("08:00")[0]
    recusada = banco["solicitar"]("09:00")[0]
    assert database.responder_reserva(recusada, banco["gestor_id"], False)
    _jogo_aceito(banco, "10:00")  # aceita, mas ainda não aconteceu
    banco["relogio"]["agora"] += timedelta(hours=3)  # 10:00: as das 08 e 09 já passaram
    assert pendente  # pendente expira, não conta como jogo
    with pytest.raises(ValueError, match="já jogou"):
        database.avaliar_quadra(banco["quadra_id"], banco["jogador_id"], 4)
    assert not database.minha_avaliacao(banco["quadra_id"], banco["jogador_id"])["jogou"]


def test_quem_jogou_avalia_por_estrelas_e_pode_mudar_a_nota(banco):
    _jogo_aceito(banco)
    banco["relogio"]["agora"] += timedelta(hours=2)  # 09:00, o jogo das 08:00 acabou
    assert database.minha_avaliacao(banco["quadra_id"], banco["jogador_id"])["jogou"]

    assert database.avaliar_quadra(banco["quadra_id"], banco["jogador_id"], 2, "  Piso liso ") == {
        "nova": True, "nota": 2,
    }
    assert database.avaliar_quadra(banco["quadra_id"], banco["jogador_id"], 5) == {"nova": False, "nota": 5}

    assert database.minha_avaliacao(banco["quadra_id"], banco["jogador_id"]) == {
        "jogou": True, "nota": 5, "comentario": "",
    }
    quadra = database.obter_quadra(banco["quadra_id"])
    assert (quadra["total_avaliacoes"], quadra["nota"]) == (1, "5,0")
    # O gestor é avisado só da primeira avaliação, não de cada edição.
    avisos = [n for n in database.listar_notificacoes(banco["gestor_id"]) if n["titulo"] == "Nova avaliação recebida"]
    assert len(avisos) == 1
    # Já avaliada: não aparece mais como pendente.
    assert database.partidas_para_avaliar(banco["jogador_id"]) == []


@pytest.mark.parametrize("nota", [0, 6, "cinco", None])
def test_nota_fora_de_1_a_5_e_recusada(banco, nota):
    with pytest.raises(ValueError, match="1 a 5"):
        database.avaliar_quadra(banco["quadra_id"], banco["jogador_id"], nota)


def test_pendentes_vem_uma_vez_por_quadra(banco):
    _jogo_aceito(banco, "08:00")
    _jogo_aceito(banco, "09:00")
    banco["relogio"]["agora"] += timedelta(hours=4)
    pendentes = database.partidas_para_avaliar(banco["jogador_id"])
    assert [(p["quadra_id"], p["hora"]) for p in pendentes] == [(banco["quadra_id"], "09:00")]


def test_migracao_deixa_so_a_avaliacao_mais_recente_por_jogador(banco):
    primeira = _jogo_aceito(banco, "08:00")
    segunda = _jogo_aceito(banco, "09:00")
    with sqlite3.connect(banco["caminho"]) as conexao:  # banco antigo: uma avaliação por reserva
        conexao.execute("DROP INDEX idx_avaliacao_quadra_jogador")
        for reserva_id, nota in ((primeira, 1), (segunda, 4)):
            conexao.execute(
                "INSERT INTO avaliacoes (reserva_id, quadra_id, jogador_id, nota) VALUES (?, ?, ?, ?)",
                (reserva_id, banco["quadra_id"], banco["jogador_id"], nota),
            )
    database.inicializar_banco(incluir_dados_exemplo=False)
    assert [a["nota"] for a in database.listar_avaliacoes(banco["quadra_id"])] == [4]
