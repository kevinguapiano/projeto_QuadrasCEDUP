"""Acesso ao banco SQLite local do Quadra Search."""

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from contextlib import contextmanager
from pathlib import Path
from zoneinfo import ZoneInfo


DB_PATH = Path(
    os.environ.get("QUADRA_DB_PATH", Path(__file__).resolve().with_name("quadras.db"))
)
ITERACOES_HASH = 310_000
FUSO_LOCAL = ZoneInfo("America/Sao_Paulo")
POLITICA_CANCELAMENTO_HORAS = 2
DIAS_GRADE = 14
DIAS_HISTORICO = 30
TIPOS_USUARIO = ("jogador", "gestor")
MINUTOS_DIA = 24 * 60

COLUNAS_QUADRAS = (
    "id, nome, preco_hora, estrelas, nota, categorias, endereco, descricao, owner_id, "
    "foto_url, abertura, fechamento, duracao_slot, comodidades, confirmacao_automatica, ativa"
)
SQL_TABELA_QUADRAS = """CREATE TABLE IF NOT EXISTS {nome} (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    preco_hora REAL NOT NULL CHECK (preco_hora > 0),
    estrelas INTEGER NOT NULL DEFAULT 0,
    nota TEXT NOT NULL DEFAULT '0,0',
    categorias TEXT NOT NULL,
    endereco TEXT NOT NULL,
    descricao TEXT NOT NULL,
    owner_id INTEGER REFERENCES usuarios(id),
    foto_url TEXT NOT NULL DEFAULT '',
    abertura TEXT NOT NULL DEFAULT '08:00',
    fechamento TEXT NOT NULL DEFAULT '00:00',
    duracao_slot INTEGER NOT NULL DEFAULT 60,
    comodidades TEXT NOT NULL DEFAULT '[]',
    confirmacao_automatica INTEGER NOT NULL DEFAULT 0,
    ativa INTEGER NOT NULL DEFAULT 1
)"""

# Data da última renovação da grade, para não repetir o trabalho a cada tela aberta.
_ultima_renovacao = {"data": None}


def _caminho_banco():
    """Resolve o banco a cada conexão para permitir configuração isolada nos testes."""
    return Path(os.environ.get("QUADRA_DB_PATH", DB_PATH))


def agora_local():
    return datetime.now(FUSO_LOCAL)


def inicio_horario(data, hora):
    """Converte data (AAAA-MM-DD) e hora (HH:MM) em datetime no fuso de Lages."""
    try:
        return datetime.strptime(f"{data} {hora}", "%Y-%m-%d %H:%M").replace(tzinfo=FUSO_LOCAL)
    except (TypeError, ValueError):
        return None


def _minutos(hora, fim=False):
    """Converte HH:MM em minutos; como fim de faixa, 00:00 significa meia-noite (24:00)."""
    total = int(hora[:2]) * 60 + int(hora[3:5])
    if not 0 <= total < MINUTOS_DIA or hora[2] != ":":
        raise ValueError("Informe horários válidos no formato HH:MM.")
    return MINUTOS_DIA if fim and total == 0 else total


def _sobrepoe(hora_slot, duracao, hora_inicio, hora_fim):
    """Indica se o slot [hora_slot, +duracao) cruza a faixa [hora_inicio, hora_fim)."""
    inicio_slot = _minutos(hora_slot)
    return inicio_slot < _minutos(hora_fim, fim=True) and inicio_slot + duracao > _minutos(hora_inicio)


def _data_br(data):
    """'2026-12-03' -> '03/12/2026' para as mensagens das notificações."""
    try:
        return datetime.strptime(data, "%Y-%m-%d").strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return data


def _notificar(conexao, usuario_id, titulo, mensagem, rota):
    conexao.execute(
        "INSERT INTO notificacoes (usuario_id, titulo, mensagem, rota) VALUES (?, ?, ?, ?)",
        (usuario_id, titulo, mensagem, rota),
    )


def _avisar_racha(conexao, reserva_id, titulo, mensagem):
    """Notifica quem entrou (ou foi chamado) para o racha de uma reserva."""
    for participante in conexao.execute(
        "SELECT usuario_id FROM racha_participantes WHERE reserva_id = ?", (reserva_id,)
    ).fetchall():
        _notificar(conexao, participante["usuario_id"], titulo, mensagem, "/minhas-reservas")


def _migrar_quadras_autoincrement():
    """Recria quadras preservando IDs e referências das tabelas dependentes."""
    conexao = sqlite3.connect(_caminho_banco(), timeout=10)
    try:
        conexao.execute("PRAGMA foreign_keys = OFF")
        conexao.execute("BEGIN IMMEDIATE")
        registro = conexao.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'quadras'"
        ).fetchone()
        if registro is None or "AUTOINCREMENT" in registro[0].upper():
            conexao.commit()
            return

        conexao.execute(SQL_TABELA_QUADRAS.format(nome="quadras_nova"))
        conexao.execute(
            f"INSERT INTO quadras_nova ({COLUNAS_QUADRAS}) SELECT {COLUNAS_QUADRAS} FROM quadras"
        )
        conexao.execute("DROP TABLE quadras")
        conexao.execute("ALTER TABLE quadras_nova RENAME TO quadras")
        conexao.commit()
        conexao.execute("PRAGMA foreign_keys = ON")
        problemas_fk = conexao.execute("PRAGMA foreign_key_check").fetchall()
        if problemas_fk:
            raise sqlite3.IntegrityError("A migração de quadras gerou referências inválidas.")
    except Exception:
        conexao.rollback()
        raise
    finally:
        conexao.close()


@contextmanager
def conectar():
    conexao = sqlite3.connect(_caminho_banco(), timeout=10)
    conexao.row_factory = sqlite3.Row
    conexao.execute("PRAGMA foreign_keys = ON")
    try:
        yield conexao
        conexao.commit()
    except Exception:
        conexao.rollback()
        raise
    finally:
        conexao.close()


def _gerar_hash(senha, salt=None):
    salt = salt or secrets.token_bytes(16)
    senha_hash = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), salt, ITERACOES_HASH)
    return salt.hex(), senha_hash.hex()


def inicializar_banco(incluir_dados_exemplo=True):
    with conectar() as conexao:
        conexao.executescript(
            """
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario TEXT NOT NULL COLLATE NOCASE UNIQUE,
                nome_exibicao TEXT NOT NULL DEFAULT '',
                telefone TEXT NOT NULL DEFAULT '',
                salt TEXT NOT NULL,
                senha_hash TEXT NOT NULL,
                tipo TEXT NOT NULL CHECK (tipo IN ('jogador', 'gestor'))
            );

            """
            + SQL_TABELA_QUADRAS.format(nome="quadras")
            + """;

            CREATE TABLE IF NOT EXISTS horarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quadra_id INTEGER NOT NULL REFERENCES quadras(id) ON DELETE CASCADE,
                dia TEXT NOT NULL,
                data TEXT NOT NULL,
                hora TEXT NOT NULL,
                livre INTEGER NOT NULL CHECK (livre IN (0, 1)),
                UNIQUE (quadra_id, data, hora)
            );

            CREATE TABLE IF NOT EXISTS fotos_quadra (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quadra_id INTEGER NOT NULL REFERENCES quadras(id) ON DELETE CASCADE,
                url TEXT NOT NULL,
                ordem INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS bloqueios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quadra_id INTEGER NOT NULL REFERENCES quadras(id) ON DELETE CASCADE,
                owner_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
                data TEXT NOT NULL,
                hora_inicio TEXT NOT NULL,
                hora_fim TEXT NOT NULL,
                motivo TEXT NOT NULL CHECK (motivo IN ('Manutenção', 'Uso próprio')),
                criada_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS reservas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quadra_id INTEGER NOT NULL REFERENCES quadras(id) ON DELETE CASCADE,
                jogador_id INTEGER NOT NULL REFERENCES usuarios(id),
                dia TEXT NOT NULL,
                data TEXT NOT NULL,
                hora TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pendente'
                    CHECK (status IN ('pendente', 'aceita', 'recusada', 'cancelada')),
                duracao_minutos INTEGER NOT NULL DEFAULT 60,
                valor_total REAL NOT NULL DEFAULT 0,
                jogadores_previstos INTEGER NOT NULL DEFAULT 10,
                criada_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS notificacoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
                titulo TEXT NOT NULL,
                mensagem TEXT NOT NULL,
                rota TEXT NOT NULL DEFAULT '',
                criada_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                lida_em TEXT
            );

            CREATE UNIQUE INDEX IF NOT EXISTS idx_reserva_horario_ativo
            ON reservas(quadra_id, data, hora)
            WHERE status IN ('pendente', 'aceita');
            """
        )

        # Migra bancos já criados em versões anteriores do protótipo.
        colunas_usuario = {linha["name"] for linha in conexao.execute("PRAGMA table_info(usuarios)")}
        for nome, definicao in (
            ("nome_exibicao", "TEXT NOT NULL DEFAULT ''"),
            ("telefone", "TEXT NOT NULL DEFAULT ''"),
            ("foto_url", "TEXT NOT NULL DEFAULT ''"),
        ):
            if nome not in colunas_usuario:
                conexao.execute(f"ALTER TABLE usuarios ADD COLUMN {nome} {definicao}")

        colunas_quadra = {linha["name"] for linha in conexao.execute("PRAGMA table_info(quadras)")}
        for nome, definicao in (
            ("owner_id", "INTEGER REFERENCES usuarios(id)"),
            ("foto_url", "TEXT NOT NULL DEFAULT ''"),
            ("abertura", "TEXT NOT NULL DEFAULT '08:00'"),
            ("fechamento", "TEXT NOT NULL DEFAULT '00:00'"),
            ("duracao_slot", "INTEGER NOT NULL DEFAULT 60"),
            ("comodidades", "TEXT NOT NULL DEFAULT '[]'"),
            ("confirmacao_automatica", "INTEGER NOT NULL DEFAULT 0"),
            ("ativa", "INTEGER NOT NULL DEFAULT 1"),
        ):
            if nome not in colunas_quadra:
                conexao.execute(f"ALTER TABLE quadras ADD COLUMN {nome} {definicao}")

        schema_reservas = conexao.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'reservas'"
        ).fetchone()["sql"]
        if "cancelada" not in schema_reservas:
            conexao.execute("DROP INDEX IF EXISTS idx_reserva_horario_ativo")
            conexao.execute("ALTER TABLE reservas RENAME TO reservas_anteriores")
            conexao.execute(
                """CREATE TABLE reservas (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    quadra_id INTEGER NOT NULL REFERENCES quadras(id) ON DELETE CASCADE,
                    jogador_id INTEGER NOT NULL REFERENCES usuarios(id),
                    dia TEXT NOT NULL,
                    data TEXT NOT NULL,
                    hora TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pendente'
                        CHECK (status IN ('pendente', 'aceita', 'recusada', 'cancelada')),
                    duracao_minutos INTEGER NOT NULL DEFAULT 60,
                    valor_total REAL NOT NULL DEFAULT 0,
                    jogadores_previstos INTEGER NOT NULL DEFAULT 10,
                    criada_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )
            conexao.execute(
                """INSERT INTO reservas
                   (id, quadra_id, jogador_id, dia, data, hora, status, duracao_minutos, valor_total, jogadores_previstos, criada_em)
                   SELECT id, quadra_id, jogador_id, dia, data, hora, status, 60, 0, 10, criada_em
                   FROM reservas_anteriores"""
            )
            conexao.execute("DROP TABLE reservas_anteriores")
            conexao.execute(
                """CREATE UNIQUE INDEX idx_reserva_horario_ativo
                   ON reservas(quadra_id, data, hora)
                   WHERE status IN ('pendente', 'aceita')"""
            )

        colunas_reserva = {linha["name"] for linha in conexao.execute("PRAGMA table_info(reservas)")}
        if "duracao_minutos" not in colunas_reserva:
            conexao.execute("ALTER TABLE reservas ADD COLUMN duracao_minutos INTEGER NOT NULL DEFAULT 60")
        if "valor_total" not in colunas_reserva:
            conexao.execute("ALTER TABLE reservas ADD COLUMN valor_total REAL NOT NULL DEFAULT 0")
        if "jogadores_previstos" not in colunas_reserva:
            conexao.execute(
                "ALTER TABLE reservas ADD COLUMN jogadores_previstos INTEGER NOT NULL DEFAULT 10"
            )
        if "codigo_racha" not in colunas_reserva:
            # Código do link de convite (/racha/<codigo>), criado quando o dono abre o racha.
            conexao.execute("ALTER TABLE reservas ADD COLUMN codigo_racha TEXT")
        conexao.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_reserva_codigo_racha ON reservas(codigo_racha)"
        )
        conexao.execute(
            """CREATE TABLE IF NOT EXISTS racha_participantes (
                reserva_id INTEGER NOT NULL REFERENCES reservas(id) ON DELETE CASCADE,
                usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
                status TEXT NOT NULL CHECK (status IN ('convidado', 'confirmado')),
                criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (reserva_id, usuario_id)
            )"""
        )
        conexao.execute(
            """UPDATE reservas SET valor_total = (
                   SELECT q.preco_hora * reservas.duracao_minutos / 60.0
                   FROM quadras q WHERE q.id = reservas.quadra_id
               ) WHERE valor_total = 0"""
        )

        conexao.execute(
            """CREATE TABLE IF NOT EXISTS pagamentos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reserva_id INTEGER NOT NULL UNIQUE REFERENCES reservas(id) ON DELETE CASCADE,
                valor REAL NOT NULL,
                moeda TEXT NOT NULL DEFAULT 'BRL',
                status TEXT NOT NULL DEFAULT 'aguardando_integracao'
                    CHECK (status IN ('aguardando_integracao', 'pendente', 'pago', 'cancelado', 'falhou')),
                metodo TEXT,
                gateway TEXT,
                referencia_gateway TEXT,
                criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )

        conexao.execute(
            """CREATE TABLE IF NOT EXISTS avaliacoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reserva_id INTEGER NOT NULL UNIQUE REFERENCES reservas(id) ON DELETE CASCADE,
                quadra_id INTEGER NOT NULL REFERENCES quadras(id) ON DELETE CASCADE,
                jogador_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
                nota INTEGER NOT NULL CHECK (nota BETWEEN 1 AND 5),
                comentario TEXT NOT NULL DEFAULT '',
                criada_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )

        conexao.execute(
            """CREATE TABLE IF NOT EXISTS favoritos (
                usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
                quadra_id INTEGER NOT NULL REFERENCES quadras(id) ON DELETE CASCADE,
                PRIMARY KEY (usuario_id, quadra_id)
            )"""
        )

        if incluir_dados_exemplo:
            ids_demo = _criar_contas_demo(conexao)
            # Quadras legadas sem dono passam para o gestor demonstrativo.
            conexao.execute(
                "UPDATE quadras SET owner_id = ? WHERE owner_id IS NULL", (ids_demo["gestor"],)
            )

    _migrar_quadras_autoincrement()
    if incluir_dados_exemplo:
        popular_dados_exemplo()
        _migrar_comodidades_dados_exemplo()
    renovar_grade_horarios(forcar=True)


def criar_usuario(usuario, senha, tipo="gestor", nome_exibicao="", telefone=""):
    usuario = usuario.strip()
    if len(usuario) < 3:
        raise ValueError("O usuário precisa ter pelo menos 3 caracteres.")
    if len(senha) < 8:
        raise ValueError("A senha precisa ter pelo menos 8 caracteres.")
    if tipo not in TIPOS_USUARIO:
        raise ValueError("Tipo de conta inválido.")
    salt, senha_hash = _gerar_hash(senha)
    with conectar() as conexao:
        try:
            cursor = conexao.execute(
                """INSERT INTO usuarios
                   (usuario, nome_exibicao, telefone, salt, senha_hash, tipo)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (usuario, nome_exibicao.strip(), telefone.strip(), salt, senha_hash, tipo),
            )
        except sqlite3.IntegrityError as erro:
            raise ValueError("Esse nome de usuário já está em uso.") from erro
        return {
            "id": cursor.lastrowid,
            "usuario": usuario,
            "nome_exibicao": nome_exibicao.strip() or usuario,
            "telefone": telefone.strip(),
            "foto_url": "",
            "tipo": tipo,
        }


def autenticar_usuario(usuario, senha):
    with conectar() as conexao:
        registro = conexao.execute(
            """SELECT id, usuario, nome_exibicao, telefone, foto_url, salt, senha_hash, tipo
               FROM usuarios WHERE usuario = ? COLLATE NOCASE""",
            (usuario.strip(),),
        ).fetchone()
    if registro is None:
        return None
    _, senha_hash = _gerar_hash(senha, bytes.fromhex(registro["salt"]))
    if not hmac.compare_digest(senha_hash, registro["senha_hash"]):
        return None
    return {
        "id": registro["id"],
        "usuario": registro["usuario"],
        "nome_exibicao": registro["nome_exibicao"] or registro["usuario"],
        "telefone": registro["telefone"],
        "foto_url": registro["foto_url"],
        "tipo": registro["tipo"],
    }


def _formatar_nota(media):
    return f"{media:.1f}".replace(".", ",")


def listar_quadras(quadra_ids=None):
    """Lista quadras ativas com fotos, nota calculada e grade a partir de hoje.

    Usa uma consulta por tabela (sem consultas por quadra) para manter a Home rápida.
    """
    agora = agora_local()
    hoje = agora.date().isoformat()
    filtro, parametros = "", []
    if quadra_ids is not None:
        ids = [int(quadra_id) for quadra_id in quadra_ids]
        if not ids:
            return []
        filtro = f" AND q.id IN ({','.join('?' for _ in ids)})"
        parametros = ids

    with conectar() as conexao:
        quadras = conexao.execute(
            f"""SELECT q.*, COUNT(a.id) AS total_avaliacoes, AVG(a.nota) AS media_avaliacoes
                FROM quadras q LEFT JOIN avaliacoes a ON a.quadra_id = q.id
                WHERE q.ativa = 1{filtro}
                GROUP BY q.id ORDER BY q.id""",
            parametros,
        ).fetchall()
        ids_encontrados = [quadra["id"] for quadra in quadras]
        if not ids_encontrados:
            return []
        marcadores = ",".join("?" for _ in ids_encontrados)
        fotos = conexao.execute(
            f"""SELECT quadra_id, url, ordem FROM fotos_quadra
                WHERE quadra_id IN ({marcadores}) ORDER BY quadra_id, ordem, id""",
            ids_encontrados,
        ).fetchall()
        bloqueios = conexao.execute(
            f"""SELECT b.quadra_id, b.data, b.hora_inicio, b.hora_fim, b.motivo
                FROM bloqueios b JOIN quadras q ON q.id = b.quadra_id AND q.owner_id = b.owner_id
                WHERE b.quadra_id IN ({marcadores}) AND b.data >= ?""",
            [*ids_encontrados, hoje],
        ).fetchall()
        slots = conexao.execute(
            f"""SELECT quadra_id, dia, data, hora, livre FROM horarios
                WHERE quadra_id IN ({marcadores}) AND data >= ?
                ORDER BY quadra_id, data, hora""",
            [*ids_encontrados, hoje],
        ).fetchall()

    fotos_por_quadra, bloqueios_por_dia, slots_por_quadra = {}, {}, {}
    for foto in fotos:
        fotos_por_quadra.setdefault(foto["quadra_id"], []).append(
            {"url": foto["url"], "ordem": foto["ordem"]}
        )
    for bloqueio in bloqueios:
        bloqueios_por_dia.setdefault((bloqueio["quadra_id"], bloqueio["data"]), []).append(bloqueio)
    for slot in slots:
        slots_por_quadra.setdefault(slot["quadra_id"], []).append(slot)

    resultado = []
    for quadra in quadras:
        grade, por_data = [], {}
        for slot in slots_por_quadra.get(quadra["id"], []):
            inicio = inicio_horario(slot["data"], slot["hora"])
            bloqueio_slot = next(
                (
                    b for b in bloqueios_por_dia.get((quadra["id"], slot["data"]), [])
                    if _sobrepoe(slot["hora"], quadra["duracao_slot"], b["hora_inicio"], b["hora_fim"])
                ),
                None,
            )
            if slot["data"] not in por_data:
                por_data[slot["data"]] = {"dia": slot["dia"], "data": slot["data"], "slots": []}
                grade.append(por_data[slot["data"]])
            por_data[slot["data"]]["slots"].append(
                {
                    "hora": slot["hora"],
                    "livre": bool(slot["livre"]) and inicio is not None and inicio > agora,
                    "bloqueado": bloqueio_slot is not None,
                    "motivo_bloqueio": bloqueio_slot["motivo"] if bloqueio_slot else None,
                }
            )
        lista_fotos = [{"url": quadra["foto_url"], "ordem": 0}] if quadra["foto_url"] else []
        lista_fotos.extend(
            foto for foto in fotos_por_quadra.get(quadra["id"], [])
            if foto["url"] != quadra["foto_url"]
        )
        media = quadra["media_avaliacoes"] or 0.0
        resultado.append(
            {
                "id": quadra["id"],
                "owner_id": quadra["owner_id"],
                "nome": quadra["nome"],
                "preco_hora": quadra["preco_hora"],
                "nota_media": media,
                "nota": _formatar_nota(media),
                "estrelas": int(media + 0.5),
                "categorias": json.loads(quadra["categorias"]),
                "endereco": quadra["endereco"],
                "descricao": quadra["descricao"],
                "foto_url": quadra["foto_url"],
                "fotos": lista_fotos,
                "total_avaliacoes": quadra["total_avaliacoes"],
                "abertura": quadra["abertura"],
                "fechamento": quadra["fechamento"],
                "duracao_slot": quadra["duracao_slot"],
                "comodidades": json.loads(quadra["comodidades"] or "[]"),
                "confirmacao_automatica": bool(quadra["confirmacao_automatica"]),
                "grade_horarios": grade,
            }
        )
    return resultado


def obter_quadra(quadra_id):
    """Busca uma quadra ativa direto do banco (evita dados desatualizados na memória)."""
    quadras = listar_quadras([quadra_id])
    return quadras[0] if quadras else None


def listar_quadras_gestor(owner_id):
    """Versão leve para o painel do gestor: só os dados exibidos na lista."""
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT id, nome, abertura, fechamento, duracao_slot FROM quadras
               WHERE owner_id = ? AND ativa = 1 ORDER BY id""",
            (owner_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def _agora_consulta_horarios(agora=None):
    momento = agora or agora_local()
    if momento.tzinfo is None:
        return momento.replace(tzinfo=FUSO_LOCAL)
    return momento.astimezone(FUSO_LOCAL)


def listar_proximos_horarios_livres_todas(quadra_ids=None, limite=3, agora=None):
    """Busca em uma consulta os próximos horários livres de hoje por quadra."""
    momento = _agora_consulta_horarios(agora)
    limite = max(1, min(int(limite), 100))
    parametros = [momento.date().isoformat(), momento.strftime("%H:%M")]
    filtro_ids = ""
    if quadra_ids is not None:
        ids = list(dict.fromkeys(int(quadra_id) for quadra_id in quadra_ids))
        if not ids:
            return {}
        filtro_ids = f" AND quadra_id IN ({','.join('?' for _ in ids)})"
        parametros.extend(ids)

    with conectar() as conexao:
        rows = conexao.execute(
            f"""SELECT quadra_id, data, hora FROM horarios
                WHERE data = ? AND hora > ? AND livre = 1{filtro_ids}
                ORDER BY quadra_id, hora""",
            parametros,
        ).fetchall()

    resultado = {}
    for row in rows:
        horarios = resultado.setdefault(row["quadra_id"], [])
        if len(horarios) < limite:
            horarios.append({"data": row["data"], "hora": row["hora"]})
    return resultado


def inserir_quadra(quadra, owner_id):
    with conectar() as conexao:
        cursor = conexao.execute(
            """INSERT INTO quadras
               (owner_id, nome, preco_hora, estrelas, nota, categorias, endereco, descricao,
                foto_url, abertura, fechamento, duracao_slot, comodidades, confirmacao_automatica)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                owner_id, quadra["nome"], quadra["preco_hora"],
                quadra.get("estrelas", 0), quadra.get("nota", "0,0"),  # colunas legadas
                json.dumps(quadra["categorias"], ensure_ascii=False),
                quadra["endereco"], quadra["descricao"],
                quadra.get("foto_url", ""), quadra.get("abertura", "08:00"),
                quadra.get("fechamento", "00:00"), quadra.get("duracao_slot", 60),
                json.dumps(quadra.get("comodidades", []), ensure_ascii=False),
                int(bool(quadra.get("confirmacao_automatica", False))),
            ),
        )
        quadra_id = cursor.lastrowid
        if quadra.get("fotos_adicionais"):
            _salvar_fotos_adicionais(conexao, quadra_id, quadra.get("foto_url"), quadra["fotos_adicionais"])
        grade = quadra.get("grade_horarios") or gerar_grade_horarios(
            abertura=quadra.get("abertura", "08:00"),
            fechamento=quadra.get("fechamento", "00:00"),
            duracao_minutos=quadra.get("duracao_slot", 60),
        )
        conexao.executemany(
            """INSERT INTO horarios (quadra_id, dia, data, hora, livre)
               VALUES (?, ?, ?, ?, ?)""",
            [
                (quadra_id, dia["dia"], dia["data"], slot["hora"], int(slot["livre"]))
                for dia in grade
                for slot in dia["slots"]
            ],
        )
        return quadra_id


CONTAS_DEMO = (
    # usuario, senha, tipo, nome exibido — senhas simples só para demonstração local.
    ("gestor", "gestor1", "gestor", "Gestor Demonstração 1"),
    ("gestor2", "gestor2", "gestor", "Gestor Demonstração 2"),
    ("jogador", "jogador1", "jogador", ""),
)

QUADRAS_DEMO = (
    {
        "nome": "Arena Coral",
        "preco": 120,
        "categorias": ["Sintético", "Espaço Gourmet"],
        "comodidades": ["Vestiário", "Estacionamento", "Churrasqueira", "Iluminação"],
        "endereco": "Av. Luiz de Camões, bairro Coral, Lages - SC",
        "descricao": "Campo sintético demonstrativo com espaço para confraternização.",
        "foto_url": "https://images.unsplash.com/photo-1521412644187-c49fa049e84d?auto=format&fit=crop&w=1200&q=80",
        "abertura": "08:00",
        "fechamento": "23:00",
        "owner": 0,
    },
    {
        "nome": "Quadra Centro",
        "preco": 90,
        "categorias": ["Salão"],
        "comodidades": ["Vestiário", "Iluminação", "Wi-Fi", "Acessibilidade"],
        "endereco": "Rua Correia Pinto, Centro, Lages - SC",
        "descricao": "Quadra coberta para futsal e atividades em grupo.",
        "foto_url": "https://images.unsplash.com/photo-1574629810360-7efbbe195018?auto=format&fit=crop&w=1200&q=80",
        "abertura": "14:00",
        "fechamento": "00:00",
        "owner": 0,
    },
    {
        "nome": "Estação Esportiva Conta Dinheiro",
        "preco": 150,
        "categorias": ["Sintético"],
        "comodidades": ["Estacionamento", "Iluminação", "Bar/Lanchonete"],
        "endereco": "Rua Frei Gabriel, bairro Conta Dinheiro, Lages - SC",
        "descricao": "Campo de grama sintética para jogos entre amigos.",
        "foto_url": "https://images.unsplash.com/photo-1526232761682-d26e03ac148e?auto=format&fit=crop&w=1200&q=80",
        "abertura": "09:00",
        "fechamento": "22:00",
        "owner": 1,
    },
    {
        "nome": "Arena Santa Helena",
        "preco": 75,
        "categorias": ["Areia"],
        "comodidades": ["Estacionamento", "Churrasqueira", "Iluminação", "Wi-Fi"],
        "endereco": "Rua Cirilo Vieira Ramos, bairro Santa Helena, Lages - SC",
        "descricao": "Espaço demonstrativo para vôlei e futebol de areia.",
        "foto_url": "https://images.unsplash.com/photo-1505666287802-931dc83948e9?auto=format&fit=crop&w=1200&q=80",
        "abertura": "08:00",
        "fechamento": "21:00",
        "owner": 1,
    },
    {
        "nome": "Complexo Universitário",
        "preco": 180,
        "categorias": ["Sintético", "Salão", "Espaço Gourmet"],
        "comodidades": ["Vestiário", "Estacionamento", "Churrasqueira", "Iluminação", "Bar/Lanchonete", "Acessibilidade"],
        "endereco": "Av. Castelo Branco, bairro Universitário, Lages - SC",
        "descricao": "Complexo demonstrativo com opções para diferentes modalidades.",
        "foto_url": "https://images.unsplash.com/photo-1519861531473-9200262188bf?auto=format&fit=crop&w=1200&q=80",
        "abertura": "10:00",
        "fechamento": "00:00",
        "owner": 0,
    },
    {
        "nome": "Espaço Sagrado",
        "preco": 60,
        "categorias": ["Salão", "Espaço Gourmet"],
        "comodidades": ["Vestiário", "Churrasqueira", "Bar/Lanchonete", "Wi-Fi"],
        "endereco": "Rua João de Castro, bairro Sagrado Coração de Jesus, Lages - SC",
        "descricao": "Quadra coberta demonstrativa com espaço de apoio para grupos.",
        "foto_url": "https://images.unsplash.com/photo-1540747913346-19e32dc3e97e?auto=format&fit=crop&w=1200&q=80",
        "abertura": "12:00",
        "fechamento": "23:00",
        "owner": 1,
    },
)


def _criar_contas_demo(conexao):
    """Garante as contas demonstrativas e devolve {usuario: id}."""
    ids = {}
    for usuario, senha, tipo, nome in CONTAS_DEMO:
        existente = conexao.execute(
            "SELECT id, tipo FROM usuarios WHERE usuario = ? COLLATE NOCASE", (usuario,)
        ).fetchone()
        if existente is None:
            salt, senha_hash = _gerar_hash(senha)
            ids[usuario] = conexao.execute(
                """INSERT INTO usuarios (usuario, nome_exibicao, salt, senha_hash, tipo)
                   VALUES (?, ?, ?, ?, ?)""",
                (usuario, nome, salt, senha_hash, tipo),
            ).lastrowid
        elif existente["tipo"] == tipo:
            ids[usuario] = existente["id"]
        else:
            raise ValueError(f"A conta demonstrativa '{usuario}' não é do tipo {tipo}.")
    return ids


def popular_dados_exemplo():
    """Cria as quadras demonstrativas somente em um banco sem quadras."""
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        if conexao.execute("SELECT COUNT(*) FROM quadras").fetchone()[0]:
            return False
        ids = _criar_contas_demo(conexao)
        donos = (ids["gestor"], ids["gestor2"])
        for exemplo in QUADRAS_DEMO:
            conexao.execute(
                """INSERT INTO quadras
                   (owner_id, nome, preco_hora, categorias, endereco, descricao, foto_url,
                    abertura, fechamento, duracao_slot, comodidades)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 60, ?)""",
                (
                    donos[exemplo["owner"]],
                    exemplo["nome"],
                    exemplo["preco"],
                    json.dumps(exemplo["categorias"], ensure_ascii=False),
                    exemplo["endereco"],
                    exemplo["descricao"],
                    exemplo["foto_url"],
                    exemplo["abertura"],
                    exemplo["fechamento"],
                    json.dumps(exemplo["comodidades"], ensure_ascii=False),
                ),
            )
    # A grade dos próximos dias é criada por renovar_grade_horarios.
    return True


def _migrar_comodidades_dados_exemplo():
    """Preenche comodidades dos exemplos antigos sem alterar perfis editados."""
    with conectar() as conexao:
        conexao.executemany(
            """UPDATE quadras SET comodidades = ?
               WHERE nome = ? COLLATE NOCASE
                 AND (comodidades IS NULL OR TRIM(comodidades) IN ('', '[]'))""",
            [
                (json.dumps(exemplo["comodidades"], ensure_ascii=False), exemplo["nome"])
                for exemplo in QUADRAS_DEMO
            ],
        )


def atualizar_quadra(quadra_id, owner_id, dados):
    with conectar() as conexao:
        cursor = conexao.execute(
            """UPDATE quadras SET nome = ?, preco_hora = ?, categorias = ?,
                      endereco = ?, descricao = ?, foto_url = ?, comodidades = ?,
                      confirmacao_automatica = ?
               WHERE id = ? AND owner_id = ?""",
            (
                dados["nome"],
                dados["preco_hora"],
                json.dumps(dados["categorias"], ensure_ascii=False),
                dados["endereco"],
                dados["descricao"],
                dados["foto_url"],
                json.dumps(dados.get("comodidades", []), ensure_ascii=False),
                int(bool(dados.get("confirmacao_automatica", False))),
                quadra_id,
                owner_id,
            ),
        )
        if cursor.rowcount != 1:
            return False
        if "fotos_adicionais" in dados:
            _salvar_fotos_adicionais(conexao, quadra_id, dados.get("foto_url"), dados["fotos_adicionais"])
        return True


def _salvar_fotos_adicionais(conexao, quadra_id, principal, fotos):
    """Substitui as fotos extras (até 5, sem repetir a capa)."""
    conexao.execute("DELETE FROM fotos_quadra WHERE quadra_id = ?", (quadra_id,))
    principal = (principal or "").strip()
    urls = []
    for url in fotos:
        url = (url or "").strip()
        if url and url != principal and url not in urls:
            urls.append(url)
    conexao.executemany(
        "INSERT INTO fotos_quadra (quadra_id, url, ordem) VALUES (?, ?, ?)",
        [(quadra_id, url, ordem) for ordem, url in enumerate(urls[:5], start=1)],
    )


def excluir_quadra(quadra_id, owner_id):
    """Desativa a quadra, cancela reservas futuras e preserva o histórico dos jogadores."""
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        quadra = conexao.execute(
            "SELECT nome FROM quadras WHERE id = ? AND owner_id = ? AND ativa = 1",
            (quadra_id, owner_id),
        ).fetchone()
        if quadra is None:
            return False
        ativas = conexao.execute(
            """SELECT id, jogador_id, data, hora FROM reservas
               WHERE quadra_id = ? AND status IN ('pendente', 'aceita')""",
            (quadra_id,),
        ).fetchall()
        for reserva in ativas:
            conexao.execute("UPDATE reservas SET status = 'cancelada' WHERE id = ?", (reserva["id"],))
            conexao.execute(
                "UPDATE pagamentos SET status = 'cancelado' WHERE reserva_id = ?", (reserva["id"],)
            )
            _notificar(
                conexao,
                reserva["jogador_id"],
                "Quadra removida",
                f"A quadra {quadra['nome']} foi removida. Sua reserva de {_data_br(reserva['data'])} "
                f"às {reserva['hora']} foi cancelada.",
                "/minhas-reservas",
            )
            _avisar_racha(
                conexao, reserva["id"], "Racha cancelado",
                f"A quadra {quadra['nome']} foi removida e o racha de {_data_br(reserva['data'])} "
                f"às {reserva['hora']} foi cancelado.",
            )
        conexao.execute(
            "DELETE FROM horarios WHERE quadra_id = ? AND data >= ?",
            (quadra_id, agora_local().date().isoformat()),
        )
        conexao.execute("DELETE FROM favoritos WHERE quadra_id = ?", (quadra_id,))
        conexao.execute("UPDATE quadras SET ativa = 0 WHERE id = ?", (quadra_id,))
        return True


def solicitar_reserva(quadra_id, jogador_id, dia, data, hora, jogadores_previstos=10):
    """Reserva atomicamente um horário, aceitando-o se a quadra confirmar automaticamente."""
    try:
        jogadores_previstos = int(jogadores_previstos)
    except (TypeError, ValueError) as erro:
        raise ValueError("A quantidade de jogadores deve ser de 2 a 22.") from erro
    if not 2 <= jogadores_previstos <= 22:
        raise ValueError("A quantidade de jogadores deve ser de 2 a 22.")
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        inicio = inicio_horario(data, hora)
        if inicio is None or inicio <= agora_local():
            return None
        cursor = conexao.execute(
            """UPDATE horarios SET livre = 0
               WHERE quadra_id = ? AND data = ? AND hora = ? AND livre = 1""",
            (quadra_id, data, hora),
        )
        if cursor.rowcount != 1:
            return None
        local = conexao.execute(
            """SELECT owner_id, nome, preco_hora, duracao_slot, confirmacao_automatica
               FROM quadras WHERE id = ? AND ativa = 1""",
            (quadra_id,),
        ).fetchone()
        if local is None:
            conexao.rollback()
            return None
        valor_total = local["preco_hora"] * local["duracao_slot"] / 60
        confirmada_automaticamente = bool(local["confirmacao_automatica"])
        status = "aceita" if confirmada_automaticamente else "pendente"
        try:
            reserva = conexao.execute(
                """INSERT INTO reservas
                   (quadra_id, jogador_id, dia, data, hora, status, duracao_minutos, valor_total, jogadores_previstos)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    quadra_id,
                    jogador_id,
                    dia,
                    data,
                    hora,
                    status,
                    local["duracao_slot"],
                    valor_total,
                    jogadores_previstos,
                ),
            )
        except sqlite3.IntegrityError:
            conexao.rollback()
            return None
        if confirmada_automaticamente:
            _notificar(
                conexao, jogador_id, "Reserva confirmada",
                f"Sua reserva para {local['nome']} em {_data_br(data)} às {hora} está confirmada.",
                "/minhas-reservas",
            )
            _notificar(
                conexao, local["owner_id"], "Nova reserva confirmada",
                f"Uma reserva para {local['nome']} em {_data_br(data)} às {hora} foi confirmada automaticamente.",
                "/gestor",
            )
        else:
            _notificar(
                conexao, local["owner_id"], "Nova solicitação de reserva",
                f"Uma reserva foi solicitada para {local['nome']} em {_data_br(data)} às {hora}.",
                "/gestor",
            )
        return reserva.lastrowid, confirmada_automaticamente


def _hoje_e_hora():
    """(hoje, hoje, HH:MM atual) para filtrar reservas que ainda não começaram."""
    agora = agora_local()
    hoje = agora.date().isoformat()
    return hoje, hoje, agora.strftime("%H:%M")


def listar_reservas_pendentes(owner_id):
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT r.id, r.dia, r.data, r.hora, r.status, q.id AS quadra_id,
                      q.nome AS quadra, r.valor_total, r.duracao_minutos,
                      COALESCE(NULLIF(u.nome_exibicao, ''), u.usuario) AS jogador
               FROM reservas r
               JOIN quadras q ON q.id = r.quadra_id
               JOIN usuarios u ON u.id = r.jogador_id
               WHERE q.owner_id = ? AND r.status = 'pendente'
                 AND (r.data > ? OR (r.data = ? AND r.hora > ?))
               ORDER BY r.criada_em, r.id""",
            (owner_id, *_hoje_e_hora()),
        ).fetchall()
        return [dict(row) for row in rows]


def resumo_gestor(owner_id):
    """Retorna indicadores mensais e de ocupação apenas das quadras do gestor."""
    agora = agora_local()
    primeiro_dia_mes = agora.date().replace(day=1).isoformat()
    if agora.month == 12:
        proximo_mes = agora.date().replace(year=agora.year + 1, month=1, day=1).isoformat()
    else:
        proximo_mes = agora.date().replace(month=agora.month + 1, day=1).isoformat()
    inicio_30_dias = (agora.date() - timedelta(days=29)).isoformat()
    hoje = agora.date().isoformat()
    with conectar() as conexao:
        mensal = conexao.execute(
            """SELECT q.owner_id, COUNT(r.id) AS reservas_mes,
                      COALESCE(SUM(CASE WHEN r.status = 'aceita' THEN 1 ELSE 0 END), 0)
                          AS reservas_aceitas,
                      COALESCE(SUM(CASE WHEN r.status = 'aceita' THEN r.valor_total ELSE 0 END), 0)
                          AS faturamento_estimado
               FROM quadras q
               LEFT JOIN reservas r ON r.quadra_id = q.id
                    AND r.data >= ? AND r.data < ?
               WHERE q.owner_id = ?
               GROUP BY q.owner_id""",
            (primeiro_dia_mes, proximo_mes, owner_id),
        ).fetchone()
        ocupacao = conexao.execute(
            """SELECT q.owner_id, COUNT(h.id) AS slots_totais,
                      COALESCE(SUM(CASE WHEN EXISTS (
                          SELECT 1 FROM reservas r
                          WHERE r.quadra_id = q.id AND r.data = h.data AND r.hora = h.hora
                            AND r.status IN ('pendente', 'aceita')
                      ) THEN 1 ELSE 0 END), 0) AS slots_reservados
               FROM quadras q
               LEFT JOIN horarios h ON h.quadra_id = q.id
                    AND h.data >= ? AND h.data <= ?
               WHERE q.owner_id = ?
               GROUP BY q.owner_id""",
            (inicio_30_dias, hoje, owner_id),
        ).fetchone()
        mais_procurado = conexao.execute(
            """SELECT q.owner_id, r.hora, COUNT(*) AS quantidade
               FROM reservas r JOIN quadras q ON q.id = r.quadra_id
               WHERE q.owner_id = ? AND r.status IN ('pendente', 'aceita')
                 AND r.data >= ? AND r.data < ?
               GROUP BY q.owner_id, r.hora
               ORDER BY quantidade DESC, r.hora
               LIMIT 1""",
            (owner_id, primeiro_dia_mes, proximo_mes),
        ).fetchone()
    total = ocupacao["slots_totais"] if ocupacao else 0
    reservados = ocupacao["slots_reservados"] if ocupacao else 0
    return {
        "reservas_mes": mensal["reservas_mes"] if mensal else 0,
        "reservas_aceitas": mensal["reservas_aceitas"] if mensal else 0,
        "faturamento_estimado": mensal["faturamento_estimado"] if mensal else 0,
        "slots_reservados": reservados,
        "slots_totais": total,
        "taxa_ocupacao": (reservados / total * 100) if total else 0,
        "horario_mais_procurado": mais_procurado["hora"] if mais_procurado else "—",
    }


def listar_proximos_jogos(owner_id):
    hoje = agora_local().date()
    amanha = (hoje + timedelta(days=1)).isoformat()
    hora_atual = agora_local().strftime("%H:%M")
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT r.id, r.data, r.hora, r.duracao_minutos, r.valor_total,
                      q.id AS quadra_id, q.nome AS quadra,
                      COALESCE(NULLIF(u.nome_exibicao, ''), u.usuario) AS jogador,
                      u.telefone
               FROM reservas r
               JOIN quadras q ON q.id = r.quadra_id
               JOIN usuarios u ON u.id = r.jogador_id
               WHERE q.owner_id = ? AND r.status = 'aceita'
                 AND r.data BETWEEN ? AND ?
                 AND (r.data > ? OR r.hora >= ?)
               ORDER BY r.data, r.hora, r.id""",
            (owner_id, hoje.isoformat(), amanha, hoje.isoformat(), hora_atual),
        ).fetchall()
        return [dict(row) for row in rows]


def obter_grade_semana(quadra_id, owner_id, data_inicial):
    """Retorna a grade de sete dias com situação e reserva, validando o dono da quadra."""
    try:
        inicio = date.fromisoformat(str(data_inicial))
    except (TypeError, ValueError) as erro:
        raise ValueError("Informe uma data inicial válida.") from erro
    fim = inicio + timedelta(days=7)
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT h.data, h.dia, h.hora, h.livre, q.duracao_slot,
                      r.id AS reserva_id, r.status AS reserva_status,
                      r.duracao_minutos, r.valor_total,
                      COALESCE(NULLIF(u.nome_exibicao, ''), u.usuario) AS jogador,
                      u.telefone AS telefone
               FROM horarios h
               JOIN quadras q ON q.id = h.quadra_id AND q.owner_id = ?
               LEFT JOIN reservas r ON r.quadra_id = h.quadra_id
                    AND r.data = h.data AND r.hora = h.hora
                    AND r.status IN ('pendente', 'aceita')
               LEFT JOIN usuarios u ON u.id = r.jogador_id
               WHERE h.quadra_id = ? AND h.data >= ? AND h.data < ?
               ORDER BY h.hora, h.data""",
            (owner_id, quadra_id, inicio.isoformat(), fim.isoformat()),
        ).fetchall()
        bloqueios = conexao.execute(
            """SELECT data, hora_inicio, hora_fim FROM bloqueios
               WHERE quadra_id = ? AND owner_id = ? AND data >= ? AND data < ?""",
            (quadra_id, owner_id, inicio.isoformat(), fim.isoformat()),
        ).fetchall()
    resultado = []
    for row in rows:
        item = dict(row)
        item["bloqueado"] = any(
            b["data"] == item["data"]
            and _sobrepoe(item["hora"], item["duracao_slot"], b["hora_inicio"], b["hora_fim"])
            for b in bloqueios
        )
        resultado.append(item)
    return resultado


def criar_bloqueio(quadra_id, owner_id, data, hora_inicio, hora_fim, motivo):
    """Bloqueia os slots sobrepostos após conferir dono e reservas ativas.

    O fim "00:00" significa meia-noite, para permitir bloquear o último horário do dia.
    """
    try:
        dia = date.fromisoformat(data)
        inicio_minutos = _minutos(hora_inicio)
        fim_minutos = _minutos(hora_fim, fim=True)
    except (TypeError, ValueError) as erro:
        raise ValueError("Informe uma data (AAAA-MM-DD) e uma faixa de horários válidas.") from erro
    if dia < agora_local().date():
        raise ValueError("A data do bloqueio deve ser hoje ou uma data futura.")
    if inicio_minutos >= fim_minutos:
        raise ValueError("O horário final deve ser posterior ao inicial.")
    if motivo not in ("Manutenção", "Uso próprio"):
        raise ValueError("Selecione manutenção ou uso próprio.")

    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        quadra = conexao.execute(
            "SELECT id, duracao_slot FROM quadras WHERE id = ? AND owner_id = ? AND ativa = 1",
            (quadra_id, owner_id),
        ).fetchone()
        if quadra is None:
            return False
        slots = conexao.execute(
            "SELECT hora FROM horarios WHERE quadra_id = ? AND data = ? ORDER BY hora",
            (quadra_id, data),
        ).fetchall()
        afetados = [
            slot["hora"] for slot in slots
            if _sobrepoe(slot["hora"], quadra["duracao_slot"], hora_inicio, hora_fim)
        ]
        if not afetados:
            raise ValueError("Não há horários da agenda dentro da faixa selecionada.")

        reservas = conexao.execute(
            """SELECT hora, duracao_minutos FROM reservas
               WHERE quadra_id = ? AND data = ? AND status IN ('pendente', 'aceita')""",
            (quadra_id, data),
        ).fetchall()
        if any(
            _sobrepoe(reserva["hora"], reserva["duracao_minutos"], hora_inicio, hora_fim)
            for reserva in reservas
        ):
            raise ValueError("Há reservas pendentes ou aceitas nessa faixa; resolva-as antes do bloqueio.")

        cursor = conexao.execute(
            """INSERT INTO bloqueios
               (quadra_id, owner_id, data, hora_inicio, hora_fim, motivo)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (quadra_id, owner_id, data, hora_inicio, hora_fim, motivo),
        )
        conexao.executemany(
            "UPDATE horarios SET livre = 0 WHERE quadra_id = ? AND data = ? AND hora = ?",
            [(quadra_id, data, hora) for hora in afetados],
        )
        return cursor.lastrowid


def listar_bloqueios(quadra_id, owner_id):
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT b.id, b.quadra_id, b.data, b.hora_inicio, b.hora_fim, b.motivo
               FROM bloqueios b JOIN quadras q ON q.id = b.quadra_id
               WHERE b.quadra_id = ? AND q.owner_id = ? AND b.owner_id = ?
               ORDER BY b.data, b.hora_inicio""",
            (quadra_id, owner_id, owner_id),
        ).fetchall()
        return [dict(row) for row in rows]


def remover_bloqueio(bloqueio_id, owner_id):
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        bloqueio = conexao.execute(
            """SELECT b.*, q.duracao_slot FROM bloqueios b JOIN quadras q ON q.id = b.quadra_id
               WHERE b.id = ? AND b.owner_id = ? AND q.owner_id = ?""",
            (bloqueio_id, owner_id, owner_id),
        ).fetchone()
        if bloqueio is None:
            return False
        conexao.execute("DELETE FROM bloqueios WHERE id = ?", (bloqueio_id,))
        quadra_id, data, duracao = bloqueio["quadra_id"], bloqueio["data"], bloqueio["duracao_slot"]
        outros = conexao.execute(
            "SELECT hora_inicio, hora_fim FROM bloqueios WHERE quadra_id = ? AND data = ?",
            (quadra_id, data),
        ).fetchall()
        reservados = {
            row["hora"]
            for row in conexao.execute(
                """SELECT hora FROM reservas WHERE quadra_id = ? AND data = ?
                     AND status IN ('pendente', 'aceita')""",
                (quadra_id, data),
            )
        }
        slots = conexao.execute(
            "SELECT hora FROM horarios WHERE quadra_id = ? AND data = ?", (quadra_id, data)
        ).fetchall()
        for slot in slots:
            hora = slot["hora"]
            if not _sobrepoe(hora, duracao, bloqueio["hora_inicio"], bloqueio["hora_fim"]):
                continue
            ainda_bloqueado = any(
                _sobrepoe(hora, duracao, outro["hora_inicio"], outro["hora_fim"]) for outro in outros
            )
            conexao.execute(
                "UPDATE horarios SET livre = ? WHERE quadra_id = ? AND data = ? AND hora = ?",
                (int(not ainda_bloqueado and hora not in reservados), quadra_id, data, hora),
            )
        return True


def responder_reserva(reserva_id, owner_id, aceitar):
    status = "aceita" if aceitar else "recusada"
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        reserva = conexao.execute(
            """SELECT r.id, r.quadra_id, r.jogador_id, r.data, r.hora,
                      r.valor_total, r.duracao_minutos, q.nome AS quadra
               FROM reservas r JOIN quadras q ON q.id = r.quadra_id
               WHERE r.id = ? AND q.owner_id = ? AND r.status = 'pendente'""",
            (reserva_id, owner_id),
        ).fetchone()
        if reserva is None:
            return False
        inicio = inicio_horario(reserva["data"], reserva["hora"])
        if aceitar and (inicio is None or inicio <= agora_local()):
            return False
        conexao.execute("UPDATE reservas SET status = ? WHERE id = ?", (status, reserva_id))
        if not aceitar:
            conexao.execute(
                """UPDATE horarios SET livre = 1
                   WHERE quadra_id = ? AND data = ? AND hora = ?""",
                (reserva["quadra_id"], reserva["data"], reserva["hora"]),
            )
            titulo = "Reserva recusada"
            mensagem = f"O pedido para {reserva['quadra']} não foi aceito."
        else:
            conexao.execute(
                """INSERT OR IGNORE INTO pagamentos (reserva_id, valor, status)
                   VALUES (?, ?, 'aguardando_integracao')""",
                (reserva_id, reserva["valor_total"]),
            )
            titulo = "Reserva aprovada"
            mensagem = (
                f"Sua reserva para {reserva['quadra']} foi aprovada. "
                "A forma de pagamento será combinada diretamente com o local nesta versão."
            )
        _notificar(conexao, reserva["jogador_id"], titulo, mensagem, "/minhas-reservas")
        quando = f"{reserva['quadra']} em {_data_br(reserva['data'])} às {reserva['hora']}"
        if aceitar:
            _avisar_racha(conexao, reserva_id, "Racha confirmado", f"O gestor aprovou o racha de {quando}.")
        else:
            _avisar_racha(conexao, reserva_id, "Racha cancelado", f"O gestor recusou o pedido do racha de {quando}.")
        return True


def listar_reservas_jogador(jogador_id):
    agora = agora_local()
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT r.id, r.dia, r.data, r.hora, r.status, q.id AS quadra_id,
                      q.nome AS quadra, q.endereco, q.preco_hora,
                      r.valor_total, r.duracao_minutos, r.jogadores_previstos,
                      p.status AS pagamento_status, a.id AS avaliacao_id,
                      COALESCE(NULLIF(g.nome_exibicao, ''), g.usuario) AS gestor_nome,
                      g.telefone AS gestor_telefone, r.codigo_racha,
                      (SELECT COUNT(*) FROM racha_participantes rp
                       WHERE rp.reserva_id = r.id AND rp.status = 'confirmado') AS racha_confirmados
               FROM reservas r
               JOIN quadras q ON q.id = r.quadra_id
               LEFT JOIN usuarios g ON g.id = q.owner_id
               LEFT JOIN pagamentos p ON p.reserva_id = r.id
               LEFT JOIN avaliacoes a ON a.reserva_id = r.id
               WHERE r.jogador_id = ?
               ORDER BY r.data DESC, r.hora DESC, r.id DESC""",
            (jogador_id,),
        ).fetchall()
        resultado = []
        for row in rows:
            reserva = dict(row)
            inicio = inicio_horario(reserva["data"], reserva["hora"])
            reserva["concluida"] = (
                inicio is not None
                and inicio + timedelta(minutes=reserva["duracao_minutos"]) <= agora
            )
            resultado.append(reserva)
        return resultado


def avaliar_reserva(reserva_id, jogador_id, nota, comentario):
    try:
        nota = int(nota)
    except (TypeError, ValueError) as erro:
        raise ValueError("A nota deve ser um número de 1 a 5.") from erro
    if not 1 <= nota <= 5:
        raise ValueError("A nota deve ser um número de 1 a 5.")

    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        reserva = conexao.execute(
            """SELECT r.id, r.quadra_id, r.data, r.hora, r.status, r.duracao_minutos,
                      q.owner_id, q.nome AS quadra
               FROM reservas r JOIN quadras q ON q.id = r.quadra_id
               WHERE r.id = ? AND r.jogador_id = ?""",
            (reserva_id, jogador_id),
        ).fetchone()
        if (
            reserva is None
            or reserva["status"] != "aceita"
            or (inicio := inicio_horario(reserva["data"], reserva["hora"])) is None
            or inicio + timedelta(minutes=reserva["duracao_minutos"]) > agora_local()
        ):
            return False

        try:
            conexao.execute(
                """INSERT INTO avaliacoes
                   (reserva_id, quadra_id, jogador_id, nota, comentario)
                   VALUES (?, ?, ?, ?, ?)""",
                (reserva_id, reserva["quadra_id"], jogador_id, nota, (comentario or "").strip()),
            )
        except sqlite3.IntegrityError:
            return False

        # A nota média é calculada a partir de avaliacoes em listar_quadras.
        _notificar(
            conexao, reserva["owner_id"], "Nova avaliação recebida",
            f"{nota} estrelas para {reserva['quadra']}.", f"/quadra/{reserva['quadra_id']}",
        )
    return True


def listar_avaliacoes(quadra_id):
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT a.id, a.reserva_id, a.quadra_id, a.jogador_id, a.nota,
                      a.comentario, a.criada_em,
                      COALESCE(NULLIF(u.nome_exibicao, ''), u.usuario) AS jogador
               FROM avaliacoes a
               JOIN usuarios u ON u.id = a.jogador_id
               WHERE a.quadra_id = ?
               ORDER BY a.criada_em DESC, a.id DESC""",
            (quadra_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def alternar_favorito(usuario_id, quadra_id):
    """Alterna favorito e retorna True quando a quadra passa a ser favorita."""
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        existe = conexao.execute(
            "SELECT 1 FROM favoritos WHERE usuario_id = ? AND quadra_id = ?",
            (usuario_id, quadra_id),
        ).fetchone()
        if existe:
            conexao.execute(
                "DELETE FROM favoritos WHERE usuario_id = ? AND quadra_id = ?",
                (usuario_id, quadra_id),
            )
            return False
        cursor = conexao.execute(
            "INSERT OR IGNORE INTO favoritos (usuario_id, quadra_id) VALUES (?, ?)",
            (usuario_id, quadra_id),
        )
        return cursor.rowcount == 1


def listar_favoritos_ids(usuario_id):
    with conectar() as conexao:
        rows = conexao.execute(
            "SELECT quadra_id FROM favoritos WHERE usuario_id = ? ORDER BY quadra_id",
            (usuario_id,),
        ).fetchall()
        return [row["quadra_id"] for row in rows]


def listar_ultimas_quadras_reservadas(jogador_id, limite=3):
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT q.id, q.nome, q.foto_url,
                      (SELECT r2.hora FROM reservas r2
                       WHERE r2.quadra_id = q.id AND r2.jogador_id = ?
                       ORDER BY r2.criada_em DESC, r2.id DESC LIMIT 1) AS ultima_hora,
                      (SELECT MAX(r3.criada_em) FROM reservas r3
                       WHERE r3.quadra_id = q.id AND r3.jogador_id = ?) AS reservado_em
               FROM quadras q
               WHERE q.ativa = 1 AND EXISTS (
                   SELECT 1 FROM reservas r
                   WHERE r.quadra_id = q.id AND r.jogador_id = ?
               )
               ORDER BY reservado_em DESC, q.id DESC LIMIT ?""",
            (jogador_id, jogador_id, jogador_id, max(1, min(int(limite), 10))),
        ).fetchall()
        return [dict(row) for row in rows]


def cancelar_reserva(reserva_id, jogador_id):
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        reserva = conexao.execute(
            """SELECT r.quadra_id, r.data, r.hora, r.status, q.owner_id, q.nome AS quadra
               FROM reservas r JOIN quadras q ON q.id = r.quadra_id
               WHERE r.id = ? AND r.jogador_id = ?""",
            (reserva_id, jogador_id),
        ).fetchone()
        if reserva is None or reserva["status"] not in ("pendente", "aceita"):
            return False, "Esta reserva não pode mais ser cancelada."

        if reserva["status"] == "aceita":
            inicio = inicio_horario(reserva["data"], reserva["hora"])
            if inicio is None or inicio - agora_local() < timedelta(hours=POLITICA_CANCELAMENTO_HORAS):
                return False, (
                    "Reservas aceitas só podem ser canceladas com "
                    f"{POLITICA_CANCELAMENTO_HORAS} horas de antecedência."
                )

        conexao.execute("UPDATE reservas SET status = 'cancelada' WHERE id = ?", (reserva_id,))
        conexao.execute(
            """UPDATE horarios SET livre = 1
               WHERE quadra_id = ? AND data = ? AND hora = ?""",
            (reserva["quadra_id"], reserva["data"], reserva["hora"]),
        )
        conexao.execute(
            "UPDATE pagamentos SET status = 'cancelado' WHERE reserva_id = ?",
            (reserva_id,),
        )
        _notificar(
            conexao, reserva["owner_id"], "Reserva cancelada pelo jogador",
            f"A reserva de {reserva['quadra']} em {_data_br(reserva['data'])} às {reserva['hora']} foi cancelada.",
            "/gestor",
        )
        _avisar_racha(
            conexao, reserva_id, "Racha cancelado",
            f"O racha de {reserva['quadra']} em {_data_br(reserva['data'])} às {reserva['hora']} "
            "foi cancelado pelo responsável.",
        )
        return True, "Reserva cancelada e horário liberado."


def listar_notificacoes(usuario_id):
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT id, titulo, mensagem, rota, criada_em, lida_em
               FROM notificacoes WHERE usuario_id = ?
               ORDER BY id DESC LIMIT 100""",
            (usuario_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def contar_notificacoes_nao_lidas(usuario_id):
    with conectar() as conexao:
        return conexao.execute(
            "SELECT COUNT(*) FROM notificacoes WHERE usuario_id = ? AND lida_em IS NULL",
            (usuario_id,),
        ).fetchone()[0]


def marcar_todas_notificacoes_lidas(usuario_id):
    with conectar() as conexao:
        conexao.execute(
            """UPDATE notificacoes SET lida_em = CURRENT_TIMESTAMP
               WHERE usuario_id = ? AND lida_em IS NULL""",
            (usuario_id,),
        )


def configurar_horarios(quadra_id, owner_id, abertura, fechamento, duracao_minutos):
    grade = gerar_grade_horarios(
        abertura=abertura,
        fechamento=fechamento,
        duracao_minutos=duracao_minutos,
    )
    slots_novos = {(dia["data"], slot["hora"]) for dia in grade for slot in dia["slots"]}
    if not slots_novos:
        raise ValueError("O intervalo não gera nenhum horário de reserva.")

    hoje = agora_local().date().isoformat()
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        quadra = conexao.execute(
            "SELECT id FROM quadras WHERE id = ? AND owner_id = ? AND ativa = 1",
            (quadra_id, owner_id),
        ).fetchone()
        if quadra is None:
            return False
        ativos = conexao.execute(
            """SELECT data, hora FROM reservas
               WHERE quadra_id = ? AND data >= ? AND status IN ('pendente', 'aceita')""",
            (quadra_id, hoje),
        ).fetchall()
        ativos_chaves = {(item["data"], item["hora"]) for item in ativos}
        if not ativos_chaves.issubset(slots_novos):
            raise ValueError("Há reservas ativas fora do novo horário. Resolva-as antes de alterar a agenda.")

        conexao.execute(
            """UPDATE quadras SET abertura = ?, fechamento = ?, duracao_slot = ?
               WHERE id = ? AND owner_id = ?""",
            (abertura, fechamento, duracao_minutos, quadra_id, owner_id),
        )
        # Dias passados ficam guardados para o cálculo de ocupação.
        conexao.execute("DELETE FROM horarios WHERE quadra_id = ? AND data >= ?", (quadra_id, hoje))
        bloqueios = conexao.execute(
            """SELECT data, hora_inicio, hora_fim FROM bloqueios
               WHERE quadra_id = ? AND owner_id = ? AND data >= ?""",
            (quadra_id, owner_id, hoje),
        ).fetchall()

        def livre(data, hora):
            if (data, hora) in ativos_chaves:
                return 0
            return int(not any(
                b["data"] == data and _sobrepoe(hora, duracao_minutos, b["hora_inicio"], b["hora_fim"])
                for b in bloqueios
            ))

        conexao.executemany(
            "INSERT INTO horarios (quadra_id, dia, data, hora, livre) VALUES (?, ?, ?, ?, ?)",
            [
                (quadra_id, dia["dia"], dia["data"], slot["hora"], livre(dia["data"], slot["hora"]))
                for dia in grade
                for slot in dia["slots"]
            ],
        )
    return True


def _expirar_pedidos_pendentes(conexao, agora):
    """Recusa pedidos pendentes cujo horário já começou sem resposta do gestor."""
    hoje, hora = agora.date().isoformat(), agora.strftime("%H:%M")
    vencidas = conexao.execute(
        """SELECT r.id, r.jogador_id, r.data, r.hora, q.nome AS quadra
           FROM reservas r JOIN quadras q ON q.id = r.quadra_id
           WHERE r.status = 'pendente' AND (r.data < ? OR (r.data = ? AND r.hora <= ?))""",
        (hoje, hoje, hora),
    ).fetchall()
    for reserva in vencidas:
        conexao.execute("UPDATE reservas SET status = 'recusada' WHERE id = ?", (reserva["id"],))
        _notificar(
            conexao, reserva["jogador_id"], "Pedido expirado",
            f"O gestor não respondeu ao pedido para {reserva['quadra']} em "
            f"{_data_br(reserva['data'])} às {reserva['hora']} a tempo.",
            "/minhas-reservas",
        )
        _avisar_racha(
            conexao, reserva["id"], "Racha cancelado",
            f"O pedido do racha de {reserva['quadra']} em {_data_br(reserva['data'])} expirou sem resposta.",
        )


def renovar_grade_horarios(forcar=False):
    """Completa os próximos dias preservando os estados já gravados.

    Roda no máximo uma vez por dia (ou sempre, com forcar=True): apaga horários com mais de
    DIAS_HISTORICO dias, cria os que faltam e expira pedidos pendentes vencidos.
    """
    agora = agora_local()
    hoje = agora.date()
    if not forcar and _ultima_renovacao["data"] == hoje:
        with conectar() as conexao:
            _expirar_pedidos_pendentes(conexao, agora)
        return
    limite_historico = (hoje - timedelta(days=DIAS_HISTORICO)).isoformat()
    with conectar() as conexao:
        conexao.execute("DELETE FROM horarios WHERE data < ? OR date(data) IS NULL", (limite_historico,))
        quadras = conexao.execute(
            "SELECT id, abertura, fechamento, duracao_slot FROM quadras WHERE ativa = 1"
        ).fetchall()
        for quadra in quadras:
            try:
                grade = gerar_grade_horarios(
                    abertura=quadra["abertura"],
                    fechamento=quadra["fechamento"],
                    duracao_minutos=quadra["duracao_slot"],
                )
            except ValueError:
                continue  # Configuração antiga inválida: o gestor precisa ajustar a agenda.
            conexao.executemany(
                """INSERT OR IGNORE INTO horarios (quadra_id, dia, data, hora, livre)
                   VALUES (?, ?, ?, ?, 1)""",
                [
                    (quadra["id"], dia["dia"], dia["data"], slot["hora"])
                    for dia in grade
                    for slot in dia["slots"]
                ],
            )
        _expirar_pedidos_pendentes(conexao, agora)
    _ultima_renovacao["data"] = hoje


def gerar_grade_horarios(dias_a_frente=DIAS_GRADE, abertura="08:00", fechamento="00:00", duracao_minutos=60):
    """Gera os slots diários; fechamento 00:00 significa meia-noite.

    Horários que atravessam a meia-noite (ex.: 20:00–02:00) não são aceitos, porque cada
    slot é gravado com a data do dia em que começa.
    """
    nomes_dias = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")
    hoje = agora_local().date()
    try:
        inicio = _minutos(abertura)
        fim = _minutos(fechamento, fim=True)
    except (TypeError, ValueError, IndexError) as erro:
        raise ValueError("Informe horários válidos no formato HH:MM.") from erro
    if fim <= inicio:
        raise ValueError(
            "O fechamento deve ser depois da abertura (escolha 24:00 para fechar à meia-noite)."
        )
    if duracao_minutos not in (30, 60, 90, 120):
        raise ValueError("A duração deve ser de 30, 60, 90 ou 120 minutos.")
    horarios = [
        f"{minuto // 60:02d}:{minuto % 60:02d}"
        for minuto in range(inicio, fim - duracao_minutos + 1, duracao_minutos)
    ]
    return [
        {
            "dia": nomes_dias[(hoje + timedelta(days=offset)).weekday()],
            "data": (hoje + timedelta(days=offset)).isoformat(),
            "slots": [{"hora": hora, "livre": True} for hora in horarios],
        }
        for offset in range(dias_a_frente)
    ]


# --- Perfil do jogador -------------------------------------------------------------------------
LIMITE_NOME = 40


def _somente_digitos(texto):
    return "".join(caractere for caractere in (texto or "") if caractere.isdigit())


def obter_perfil(usuario_id):
    """Dados da conta e números de uso do jogador (reservas, partidas, rachas...)."""
    agora = agora_local().strftime("%Y-%m-%d %H:%M")
    with conectar() as conexao:
        usuario = conexao.execute(
            "SELECT id, usuario, nome_exibicao, telefone, foto_url, tipo FROM usuarios WHERE id = ?",
            (usuario_id,),
        ).fetchone()
        if usuario is None:
            return None
        numeros = conexao.execute(
            """SELECT COUNT(*) AS reservas,
                      COALESCE(SUM(status = 'aceita' AND data || ' ' || hora <= ?), 0) AS partidas,
                      COALESCE(SUM(status IN ('pendente', 'aceita') AND data || ' ' || hora > ?), 0) AS proximas,
                      COUNT(DISTINCT CASE WHEN status = 'aceita' THEN quadra_id END) AS quadras_diferentes
               FROM reservas WHERE jogador_id = ?""",
            (agora, agora, usuario_id),
        ).fetchone()
        rachas = conexao.execute(
            "SELECT COUNT(*) FROM racha_participantes WHERE usuario_id = ? AND status = 'confirmado'",
            (usuario_id,),
        ).fetchone()[0]
        avaliacoes = conexao.execute(
            "SELECT COUNT(*) FROM avaliacoes WHERE jogador_id = ?", (usuario_id,)
        ).fetchone()[0]
        favoritas = conexao.execute(
            "SELECT COUNT(*) FROM favoritos WHERE usuario_id = ?", (usuario_id,)
        ).fetchone()[0]
        preferida = conexao.execute(
            """SELECT q.id, q.nome, COUNT(*) AS vezes
               FROM reservas r JOIN quadras q ON q.id = r.quadra_id
               WHERE r.jogador_id = ? AND r.status = 'aceita'
               GROUP BY q.id ORDER BY vezes DESC, MAX(r.data) DESC LIMIT 1""",
            (usuario_id,),
        ).fetchone()
    perfil = dict(usuario)
    perfil["nome_exibicao"] = perfil["nome_exibicao"] or perfil["usuario"]
    perfil.update(dict(numeros))
    perfil.update(
        rachas=rachas,
        avaliacoes=avaliacoes,
        favoritas=favoritas,
        quadra_preferida=dict(preferida) if preferida else None,
    )
    return perfil


def atualizar_perfil(usuario_id, nome_exibicao, telefone, foto_url=None):
    """Atualiza nome, telefone e (opcionalmente) a foto. Levanta ValueError se inválido."""
    nome = (nome_exibicao or "").strip()
    if not nome:
        raise ValueError("Informe como você quer ser chamado.")
    if len(nome) > LIMITE_NOME:
        raise ValueError(f"O nome pode ter no máximo {LIMITE_NOME} caracteres.")
    digitos = _somente_digitos(telefone)
    if digitos and not 10 <= len(digitos) <= 13:
        raise ValueError("Informe o WhatsApp com DDD, por exemplo (49) 99999-9999.")
    telefone = (telefone or "").strip() if digitos else ""
    with conectar() as conexao:
        if foto_url is None:
            cursor = conexao.execute(
                "UPDATE usuarios SET nome_exibicao = ?, telefone = ? WHERE id = ?",
                (nome, telefone, usuario_id),
            )
        else:
            cursor = conexao.execute(
                "UPDATE usuarios SET nome_exibicao = ?, telefone = ?, foto_url = ? WHERE id = ?",
                (nome, telefone, foto_url, usuario_id),
            )
        if cursor.rowcount != 1:
            raise ValueError("Conta não encontrada.")
    dados = {"nome_exibicao": nome, "telefone": telefone}
    if foto_url is not None:
        dados["foto_url"] = foto_url
    return dados


# --- Racha (dividir o valor da reserva) ------------------------------------------------------
SQL_RACHA = """SELECT r.id, r.jogador_id, r.data, r.hora, r.status, r.valor_total,
                      r.duracao_minutos, r.jogadores_previstos, r.codigo_racha,
                      q.id AS quadra_id, q.nome AS quadra, q.endereco,
                      COALESCE(NULLIF(u.nome_exibicao, ''), u.usuario) AS dono_nome,
                      u.foto_url AS dono_foto
               FROM reservas r
               JOIN quadras q ON q.id = r.quadra_id
               JOIN usuarios u ON u.id = r.jogador_id"""


def _formatar_valor(valor):
    return f"R$ {valor:.2f}".replace(".", ",")


def _racha_aberto(reserva):
    inicio = inicio_horario(reserva["data"], reserva["hora"])
    return reserva["status"] in ("pendente", "aceita") and inicio is not None and inicio > agora_local()


def _confirmados(conexao, reserva_id):
    return conexao.execute(
        "SELECT COUNT(*) FROM racha_participantes WHERE reserva_id = ? AND status = 'confirmado'",
        (reserva_id,),
    ).fetchone()[0]


def codigo_do_racha(reserva_id, dono_id):
    """Devolve (criando se preciso) o código do link de convite da reserva do jogador."""
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        reserva = conexao.execute(
            SQL_RACHA + " WHERE r.id = ? AND r.jogador_id = ?", (reserva_id, dono_id)
        ).fetchone()
        if reserva is None:
            raise ValueError("Reserva não encontrada.")
        if reserva["codigo_racha"]:
            return reserva["codigo_racha"]
        if not _racha_aberto(reserva):
            raise ValueError("Só dá para rachar reservas ativas que ainda não começaram.")
        while True:
            codigo = secrets.token_urlsafe(6)
            try:
                conexao.execute("UPDATE reservas SET codigo_racha = ? WHERE id = ?", (codigo, reserva_id))
                return codigo
            except sqlite3.IntegrityError:
                continue  # Código repetido (raríssimo): sorteia outro.


def obter_racha(codigo, usuario_id):
    """Detalhes do racha para a tela /racha/<codigo>, do ponto de vista de `usuario_id`."""
    with conectar() as conexao:
        reserva = conexao.execute(SQL_RACHA + " WHERE r.codigo_racha = ?", (codigo,)).fetchone()
        if reserva is None:
            return None
        participantes = [
            dict(linha)
            for linha in conexao.execute(
                """SELECT p.usuario_id, p.status, u.usuario, u.foto_url,
                          COALESCE(NULLIF(u.nome_exibicao, ''), u.usuario) AS nome
                   FROM racha_participantes p JOIN usuarios u ON u.id = p.usuario_id
                   WHERE p.reserva_id = ?
                   ORDER BY p.status = 'confirmado' DESC, p.criado_em""",
                (reserva["id"],),
            )
        ]
    racha = dict(reserva)
    confirmados = sum(1 for p in participantes if p["status"] == "confirmado")
    pessoas = 1 + confirmados  # o responsável pela reserva também paga a parte dele
    meu = next((p["status"] for p in participantes if p["usuario_id"] == usuario_id), None)
    racha.update(
        participantes=participantes,
        pessoas=pessoas,
        valor_por_pessoa=round(racha["valor_total"] / pessoas, 2),
        vagas=max(0, racha["jogadores_previstos"] - pessoas),
        aberto=_racha_aberto(racha),
        papel="dono" if usuario_id == racha["jogador_id"] else meu,
    )
    return racha


def entrar_no_racha(codigo, usuario_id):
    """Confirma o jogador no racha. Devolve False se ele já estava confirmado."""
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        reserva = conexao.execute(SQL_RACHA + " WHERE r.codigo_racha = ?", (codigo,)).fetchone()
        if reserva is None:
            raise ValueError("Convite de racha não encontrado.")
        usuario = conexao.execute(
            "SELECT tipo, COALESCE(NULLIF(nome_exibicao, ''), usuario) AS nome FROM usuarios WHERE id = ?",
            (usuario_id,),
        ).fetchone()
        if usuario is None or usuario["tipo"] != "jogador":
            raise ValueError("Só contas de jogador podem entrar em um racha.")
        if usuario_id == reserva["jogador_id"]:
            raise ValueError("Você é o responsável por esta reserva.")
        if not _racha_aberto(reserva):
            raise ValueError("Este racha já foi encerrado.")
        atual = conexao.execute(
            "SELECT status FROM racha_participantes WHERE reserva_id = ? AND usuario_id = ?",
            (reserva["id"], usuario_id),
        ).fetchone()
        if atual is not None and atual["status"] == "confirmado":
            return False
        if 1 + _confirmados(conexao, reserva["id"]) >= reserva["jogadores_previstos"]:
            raise ValueError("O racha já está completo.")
        conexao.execute(
            """INSERT INTO racha_participantes (reserva_id, usuario_id, status) VALUES (?, ?, 'confirmado')
               ON CONFLICT (reserva_id, usuario_id) DO UPDATE SET status = 'confirmado'""",
            (reserva["id"], usuario_id),
        )
        pessoas = 1 + _confirmados(conexao, reserva["id"])  # já conta quem acabou de entrar
        _notificar(
            conexao, reserva["jogador_id"], "Novo jogador no racha",
            f"{usuario['nome']} entrou no racha de {reserva['quadra']} em {_data_br(reserva['data'])} "
            f"às {reserva['hora']}. Agora fica {_formatar_valor(reserva['valor_total'] / pessoas)} por pessoa.",
            f"/racha/{codigo}",
        )
        return True


def sair_do_racha(codigo, usuario_id):
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        reserva = conexao.execute(SQL_RACHA + " WHERE r.codigo_racha = ?", (codigo,)).fetchone()
        if reserva is None:
            return False
        nome = conexao.execute(
            "SELECT COALESCE(NULLIF(nome_exibicao, ''), usuario) FROM usuarios WHERE id = ?", (usuario_id,)
        ).fetchone()
        cursor = conexao.execute(
            "DELETE FROM racha_participantes WHERE reserva_id = ? AND usuario_id = ? AND status = 'confirmado'",
            (reserva["id"], usuario_id),
        )
        if cursor.rowcount != 1:
            return False
        if _racha_aberto(reserva):
            _notificar(
                conexao, reserva["jogador_id"], "Jogador saiu do racha",
                f"{nome[0]} saiu do racha de {reserva['quadra']} em {_data_br(reserva['data'])} às {reserva['hora']}.",
                f"/racha/{codigo}",
            )
        return True


def convidar_para_racha(reserva_id, dono_id, usuario_convidado):
    """Chama outro jogador pelo nome de usuário; ele recebe uma notificação com o link."""
    codigo = codigo_do_racha(reserva_id, dono_id)
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        reserva = conexao.execute(SQL_RACHA + " WHERE r.id = ?", (reserva_id,)).fetchone()
        alvo = conexao.execute(
            "SELECT id, tipo, usuario FROM usuarios WHERE usuario = ? COLLATE NOCASE",
            ((usuario_convidado or "").strip().lstrip("@"),),
        ).fetchone()
        if alvo is None:
            raise ValueError("Nenhum jogador encontrado com esse usuário.")
        if alvo["tipo"] != "jogador":
            raise ValueError("Só dá para chamar contas de jogador.")
        if alvo["id"] == dono_id:
            raise ValueError("Você já está neste racha.")
        atual = conexao.execute(
            "SELECT status FROM racha_participantes WHERE reserva_id = ? AND usuario_id = ?",
            (reserva_id, alvo["id"]),
        ).fetchone()
        if atual is not None and atual["status"] == "confirmado":
            raise ValueError(f"{alvo['usuario']} já está no racha.")
        if atual is None:
            conexao.execute(
                "INSERT INTO racha_participantes (reserva_id, usuario_id, status) VALUES (?, ?, 'convidado')",
                (reserva_id, alvo["id"]),
            )
        pessoas = 2 + _confirmados(conexao, reserva_id)  # se ele entrar
        _notificar(
            conexao, alvo["id"], "Convite para racha",
            f"{reserva['dono_nome']} chamou você para rachar {reserva['quadra']} em "
            f"{_data_br(reserva['data'])} às {reserva['hora']} "
            f"(cerca de {_formatar_valor(reserva['valor_total'] / pessoas)} por pessoa).",
            f"/racha/{codigo}",
        )
        return alvo["usuario"]


def listar_rachas_jogador(usuario_id):
    """Reservas de outros jogadores em que `usuario_id` entrou no racha (ainda por jogar)."""
    agora = agora_local().strftime("%Y-%m-%d %H:%M")
    with conectar() as conexao:
        linhas = conexao.execute(
            SQL_RACHA
            + """ JOIN racha_participantes p ON p.reserva_id = r.id
               WHERE p.usuario_id = ? AND p.status = 'confirmado'
                 AND r.status IN ('pendente', 'aceita') AND r.data || ' ' || r.hora > ?
               ORDER BY r.data, r.hora""",
            (usuario_id, agora),
        ).fetchall()
        rachas = []
        for linha in linhas:
            racha = dict(linha)
            pessoas = 1 + _confirmados(conexao, racha["id"])
            racha.update(pessoas=pessoas, valor_por_pessoa=round(racha["valor_total"] / pessoas, 2))
            rachas.append(racha)
    return rachas
