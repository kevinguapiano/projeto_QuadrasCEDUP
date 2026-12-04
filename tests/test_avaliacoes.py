"""Testes das regras de avaliação de reservas concluídas."""

import pytest

import database


def test_avalia_apenas_quem_jogou_e_a_ultima_nota_vale(banco):
    quadra, jogador = banco["quadra_id"], banco["jogador_id"]
    primeira = banco["solicitar"]("08:00")[0]
    with pytest.raises(ValueError, match="já jogou"):  # pendente
        database.avaliar_quadra(quadra, jogador, 5, "Ótimo")
    assert database.responder_reserva(primeira, banco["gestor_id"], True)
    banco["relogio"]["agora"] = banco["relogio"]["agora"].replace(hour=9)

    outro = database.criar_usuario("avaliador_outro", "senha-avaliador-outro", "jogador", "Outro")
    with pytest.raises(ValueError, match="já jogou"):
        database.avaliar_quadra(quadra, outro["id"], 1, "Não joguei")
    assert database.avaliar_quadra(quadra, jogador, 5, "Ótimo")["nova"]
    assert not database.avaliar_quadra(quadra, jogador, 4, "Mudei de ideia")["nova"]  # edita

    segunda = banco["solicitar"]("10:00")[0]
    assert database.responder_reserva(segunda, banco["gestor_id"], True)
    banco["relogio"]["agora"] = banco["relogio"]["agora"].replace(hour=11)
    database.avaliar_quadra(quadra, jogador, 3, "Boa")

    # Uma avaliação por jogador em cada quadra: a última nota vale.
    dados = database.obter_quadra(quadra)
    assert (dados["total_avaliacoes"], dados["nota"], dados["estrelas"]) == (1, "3,0", 3)
