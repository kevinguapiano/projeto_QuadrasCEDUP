"""Testes para o cálculo informativo de divisão do valor da reserva."""

import database


def test_valor_por_pessoa_usa_jogadores_previstos(banco):
    resultado = banco["solicitar"]("18:00", jogadores_previstos=4)
    reserva_id = resultado[0]
    reserva = next(
        item for item in database.listar_reservas_jogador(banco["jogador_id"])
        if item["id"] == reserva_id
    )

    assert reserva["valor_total"] == 100.0
    assert reserva["jogadores_previstos"] == 4
    assert reserva["valor_total"] / reserva["jogadores_previstos"] == 25.0
