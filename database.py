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


def _caminho_banco():
    """Resolve o banco a cada conexão para permitir configuração isolada nos testes."""
    return Path(os.environ.get("QUADRA_DB_PATH", DB_PATH))


def agora_local():
    return datetime.now(FUSO_LOCAL)


def _inicio_horario_local(data, hora):
    try:
        return datetime.strptime(f"{data} {hora}", "%Y-%m-%d %H:%M").replace(tzinfo=FUSO_LOCAL)
    except (TypeError, ValueError):
        return None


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

        conexao.execute(
            """CREATE TABLE quadras_nova (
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
                confirmacao_automatica INTEGER NOT NULL DEFAULT 0
            )"""
        )
        conexao.execute(
            """INSERT INTO quadras_nova
               (id, nome, preco_hora, estrelas, nota, categorias, endereco, descricao,
                owner_id, foto_url, abertura, fechamento, duracao_slot, comodidades,
                confirmacao_automatica)
               SELECT id, nome, preco_hora, estrelas, nota, categorias, endereco, descricao,
                      owner_id, foto_url, abertura, fechamento, duracao_slot, comodidades,
                      confirmacao_automatica
               FROM quadras"""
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

            CREATE TABLE IF NOT EXISTS quadras (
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
                confirmacao_automatica INTEGER NOT NULL DEFAULT 0
            );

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
            # Mantém os acessos demonstrativos e transfere quadras legadas sem dono.
            for usuario, senha, tipo in (
                ("gestor", "gestor1", "gestor"),
                ("jogador", "jogador1", "jogador"),
            ):
                salt, senha_hash = _gerar_hash(senha)
                conexao.execute(
                    "INSERT OR IGNORE INTO usuarios (usuario, salt, senha_hash, tipo) VALUES (?, ?, ?, ?)",
                    (usuario, salt, senha_hash, tipo),
                )
            id_gestor = conexao.execute(
                "SELECT id FROM usuarios WHERE usuario = 'gestor' COLLATE NOCASE"
            ).fetchone()["id"]
            conexao.execute("UPDATE quadras SET owner_id = ? WHERE owner_id IS NULL", (id_gestor,))

        # Troca a grade fictícia antiga pela grade móvel e completa os próximos
        # 14 dias sem sobrescrever horários já reservados.
        quadras_existentes = conexao.execute(
            "SELECT id, abertura, fechamento, duracao_slot FROM quadras"
        ).fetchall()
        for registro in quadras_existentes:
            quadra_id = registro["id"]
            conexao.execute(
                "DELETE FROM horarios WHERE quadra_id = ? AND data < ?",
                (quadra_id, agora_local().date().isoformat()),
            )
            grade_futura = gerar_grade_horarios(
                abertura=registro["abertura"],
                fechamento=registro["fechamento"],
                duracao_minutos=registro["duracao_slot"],
            )
            existentes = conexao.execute(
                "SELECT DISTINCT data FROM horarios WHERE quadra_id = ?", (quadra_id,)
            ).fetchall()
            for item in existentes:
                try:
                    date.fromisoformat(item["data"])
                except ValueError:
                    conexao.execute(
                        "DELETE FROM horarios WHERE quadra_id = ? AND data = ?",
                        (quadra_id, item["data"]),
                    )
            conexao.executemany(
                """INSERT OR IGNORE INTO horarios (quadra_id, dia, data, hora, livre)
                   VALUES (?, ?, ?, ?, 1)""",
                [
                    (quadra_id, dia["dia"], dia["data"], slot["hora"])
                    for dia in grade_futura
                    for slot in dia["slots"]
                ],
            )

    _migrar_quadras_autoincrement()
    if incluir_dados_exemplo:
        popular_dados_exemplo()
        _migrar_comodidades_dados_exemplo()


def criar_usuario(usuario, senha, tipo="gestor", nome_exibicao="", telefone=""):
    usuario = usuario.strip()
    if len(usuario) < 3:
        raise ValueError("O usuário precisa ter pelo menos 3 caracteres.")
    if len(senha) < 8:
        raise ValueError("A senha precisa ter pelo menos 8 caracteres.")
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
            "tipo": tipo,
        }


def autenticar_usuario(usuario, senha):
    with conectar() as conexao:
        registro = conexao.execute(
            """SELECT id, usuario, nome_exibicao, telefone, salt, senha_hash, tipo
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
        "tipo": registro["tipo"],
    }


def listar_quadras():
    agora = agora_local()
    with conectar() as conexao:
        quadras = conexao.execute(
            """SELECT q.*,
                      (SELECT COUNT(*) FROM avaliacoes a WHERE a.quadra_id = q.id)
                          AS total_avaliacoes
               FROM quadras q ORDER BY q.id"""
        ).fetchall()
        fotos_adicionais = conexao.execute(
            "SELECT quadra_id, url, ordem FROM fotos_quadra ORDER BY quadra_id, ordem, id"
        ).fetchall()
        fotos_por_quadra = {}
        for foto in fotos_adicionais:
            fotos_por_quadra.setdefault(foto["quadra_id"], []).append(
                {"url": foto["url"], "ordem": foto["ordem"]}
            )
        resultado = []
        for quadra in quadras:
            bloqueios = conexao.execute(
                """SELECT data, hora_inicio, hora_fim, motivo FROM bloqueios
                   WHERE quadra_id = ? AND owner_id = ?""",
                (quadra["id"], quadra["owner_id"]),
            ).fetchall()
            slots = conexao.execute(
                """SELECT dia, data, hora, livre FROM horarios
                   WHERE quadra_id = ? ORDER BY data, hora""",
                (quadra["id"],),
            ).fetchall()
            grade = []
            por_data = {}
            for slot in slots:
                inicio = _inicio_horario_local(slot["data"], slot["hora"])
                fim = inicio + timedelta(minutes=quadra["duracao_slot"]) if inicio else None
                bloqueio_slot = next(
                    (
                        b for b in bloqueios
                        if b["data"] == slot["data"]
                        and inicio is not None
                        and inicio < _inicio_horario_local(b["data"], b["hora_fim"])
                        and fim > _inicio_horario_local(b["data"], b["hora_inicio"])
                    ),
                    None,
                )
                if slot["data"] not in por_data:
                    dia = {"dia": slot["dia"], "data": slot["data"], "slots": []}
                    por_data[slot["data"]] = dia
                    grade.append(dia)
                por_data[slot["data"]]["slots"].append(
                    {
                        "hora": slot["hora"],
                        "livre": bool(slot["livre"]) and inicio is not None and inicio > agora,
                        "bloqueado": bloqueio_slot is not None,
                        "motivo_bloqueio": bloqueio_slot["motivo"] if bloqueio_slot else None,
                    }
                )
            fotos = []
            if quadra["foto_url"]:
                fotos.append({"url": quadra["foto_url"], "ordem": 0})
            fotos.extend(
                foto for foto in fotos_por_quadra.get(quadra["id"], [])
                if foto["url"] != quadra["foto_url"]
            )
            resultado.append(
                {
                    "id": quadra["id"],
                    "owner_id": quadra["owner_id"],
                    "nome": quadra["nome"],
                    "preco_hora": quadra["preco_hora"],
                    "estrelas": quadra["estrelas"],
                    "nota": quadra["nota"],
                    "categorias": json.loads(quadra["categorias"]),
                    "endereco": quadra["endereco"],
                    "descricao": quadra["descricao"],
                    "foto_url": quadra["foto_url"],
                    "fotos": fotos,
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


def _agora_consulta_horarios(agora=None):
    momento = agora or agora_local()
    if momento.tzinfo is None:
        return momento.replace(tzinfo=FUSO_LOCAL)
    return momento.astimezone(FUSO_LOCAL)


def listar_proximos_horarios_livres(quadra_id, limite=3, agora=None):
    """Lista os próximos horários livres de hoje para uma quadra, em hora local."""
    momento = _agora_consulta_horarios(agora)
    limite = max(1, min(int(limite), 100))
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT data, hora FROM horarios
               WHERE quadra_id = ? AND data = ? AND hora > ? AND livre = 1
               ORDER BY hora LIMIT ?""",
            (quadra_id, momento.date().isoformat(), momento.strftime("%H:%M"), limite),
        ).fetchall()
        return [dict(row) for row in rows]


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
                quadra["estrelas"], quadra["nota"],
                json.dumps(quadra["categorias"], ensure_ascii=False),
                quadra["endereco"], quadra["descricao"],
                quadra.get("foto_url", ""), quadra.get("abertura", "08:00"),
                quadra.get("fechamento", "00:00"), quadra.get("duracao_slot", 60),
                json.dumps(quadra.get("comodidades", []), ensure_ascii=False),
                int(bool(quadra.get("confirmacao_automatica", False))),
            ),
        )
        quadra_id = cursor.lastrowid
        conexao.executemany(
            """INSERT INTO horarios (quadra_id, dia, data, hora, livre)
               VALUES (?, ?, ?, ?, ?)""",
            [
                (quadra_id, dia["dia"], dia["data"], slot["hora"], int(slot["livre"]))
                for dia in quadra["grade_horarios"]
                for slot in dia["slots"]
            ],
        )
        return quadra_id


def popular_dados_exemplo():
    """Cria contas demonstrativas e quadras somente em um banco sem quadras."""
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        quantidade = conexao.execute("SELECT COUNT(*) FROM quadras").fetchone()[0]
        if quantidade:
            return False

        gestores = (
            ("gestor", "gestor1", "Gestor Demonstração 1"),
            ("gestor2", "gestor2", "Gestor Demonstração 2"),
        )
        ids_gestores = []
        for usuario, senha, nome in gestores:
            existente = conexao.execute(
                "SELECT id, tipo FROM usuarios WHERE usuario = ? COLLATE NOCASE",
                (usuario,),
            ).fetchone()
            if existente is None:
                salt, senha_hash = _gerar_hash(senha)
                cursor = conexao.execute(
                    """INSERT INTO usuarios
                       (usuario, nome_exibicao, salt, senha_hash, tipo)
                       VALUES (?, ?, ?, ?, 'gestor')""",
                    (usuario, nome, salt, senha_hash),
                )
                ids_gestores.append(cursor.lastrowid)
            elif existente["tipo"] == "gestor":
                ids_gestores.append(existente["id"])
            else:
                raise ValueError(f"A conta demonstrativa '{usuario}' não é um gestor.")

        exemplos = (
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

        for exemplo in exemplos:
            grade = gerar_grade_horarios(
                abertura=exemplo["abertura"],
                fechamento=exemplo["fechamento"],
                duracao_minutos=60,
            )
            cursor = conexao.execute(
                """INSERT INTO quadras
                   (owner_id, nome, preco_hora, estrelas, nota, categorias, endereco,
                    descricao, foto_url, abertura, fechamento, duracao_slot, comodidades)
                   VALUES (?, ?, ?, 0, '0,0', ?, ?, ?, ?, ?, ?, 60, ?)""",
                (
                    ids_gestores[exemplo["owner"]],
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
            quadra_id = cursor.lastrowid
            conexao.executemany(
                """INSERT INTO horarios (quadra_id, dia, data, hora, livre)
                   VALUES (?, ?, ?, ?, 1)""",
                [
                    (quadra_id, dia["dia"], dia["data"], slot["hora"])
                    for dia in grade
                    for slot in dia["slots"]
                ],
            )
    return True


def _migrar_comodidades_dados_exemplo():
    """Preenche comodidades dos exemplos antigos sem alterar perfis editados."""
    comodidades_por_nome = {
        "Arena Coral": ["Vestiário", "Estacionamento", "Churrasqueira", "Iluminação"],
        "Quadra Centro": ["Vestiário", "Iluminação", "Wi-Fi", "Acessibilidade"],
        "Estação Esportiva Conta Dinheiro": ["Estacionamento", "Iluminação", "Bar/Lanchonete"],
        "Arena Santa Helena": ["Estacionamento", "Churrasqueira", "Iluminação", "Wi-Fi"],
        "Complexo Universitário": [
            "Vestiário", "Estacionamento", "Churrasqueira", "Iluminação",
            "Bar/Lanchonete", "Acessibilidade",
        ],
        "Espaço Sagrado": ["Vestiário", "Churrasqueira", "Bar/Lanchonete", "Wi-Fi"],
    }
    with conectar() as conexao:
        for nome, comodidades in comodidades_por_nome.items():
            conexao.execute(
                """UPDATE quadras SET comodidades = ?
                   WHERE nome = ? COLLATE NOCASE
                     AND (comodidades IS NULL OR TRIM(comodidades) IN ('', '[]'))""",
                (json.dumps(comodidades, ensure_ascii=False), nome),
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
            conexao.execute("DELETE FROM fotos_quadra WHERE quadra_id = ?", (quadra_id,))
            urls = []
            principal = (dados.get("foto_url") or "").strip()
            for url in dados.get("fotos_adicionais", []):
                url = (url or "").strip()
                if url and url != principal and url not in urls:
                    urls.append(url)
            conexao.executemany(
                "INSERT INTO fotos_quadra (quadra_id, url, ordem) VALUES (?, ?, ?)",
                [(quadra_id, url, ordem) for ordem, url in enumerate(urls[:5], start=1)],
            )
        return True


def excluir_quadra(quadra_id, owner_id):
    with conectar() as conexao:
        quadra = conexao.execute(
            "SELECT nome FROM quadras WHERE id = ? AND owner_id = ?",
            (quadra_id, owner_id),
        ).fetchone()
        if quadra is None:
            return False
        jogadores = conexao.execute(
            """SELECT DISTINCT jogador_id FROM reservas
               WHERE quadra_id = ? AND status IN ('pendente', 'aceita')""",
            (quadra_id,),
        ).fetchall()
        conexao.executemany(
            """INSERT INTO notificacoes (usuario_id, titulo, mensagem, rota)
               VALUES (?, ?, ?, ?)""",
            [
                (
                    jogador["jogador_id"],
                    "Quadra removida",
                    f"A quadra {quadra['nome']} foi removida. Sua reserva ativa foi cancelada.",
                    "/minhas-reservas",
                )
                for jogador in jogadores
            ],
        )
        cursor = conexao.execute(
            "DELETE FROM quadras WHERE id = ? AND owner_id = ?", (quadra_id, owner_id)
        )
        return cursor.rowcount == 1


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
        inicio = _inicio_horario_local(data, hora)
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
               FROM quadras WHERE id = ?""",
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
            conexao.executemany(
                """INSERT INTO notificacoes (usuario_id, titulo, mensagem, rota)
                   VALUES (?, ?, ?, ?)""",
                [
                    (
                        jogador_id,
                        "Reserva confirmada",
                        f"Sua reserva para {local['nome']} em {data} às {hora} está confirmada.",
                        "/minhas-reservas",
                    ),
                    (
                        local["owner_id"],
                        "Nova reserva confirmada",
                        f"Uma reserva para {local['nome']} em {data} às {hora} foi confirmada automaticamente.",
                        "/gestor",
                    ),
                ],
            )
        else:
            conexao.execute(
                """INSERT INTO notificacoes (usuario_id, titulo, mensagem, rota)
                   VALUES (?, ?, ?, ?)""",
                (
                    local["owner_id"],
                    "Nova solicitação de reserva",
                    f"Uma reserva foi solicitada para {local['nome']} em {data} às {hora}.",
                    "/gestor",
                ),
            )
        return reserva.lastrowid, confirmada_automaticamente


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
               ORDER BY r.criada_em, r.id""",
            (owner_id,),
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
            """SELECT h.data, h.dia, h.hora, h.livre,
                      CASE WHEN EXISTS (
                          SELECT 1 FROM bloqueios b
                          WHERE b.quadra_id = h.quadra_id AND b.data = h.data
                            AND b.owner_id = ?
                            AND b.hora_inicio < time(
                                h.hora, '+' || q.duracao_slot || ' minutes'
                            )
                            AND b.hora_fim > h.hora
                      ) THEN 1 ELSE 0 END AS bloqueado,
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
            (owner_id, owner_id, quadra_id, inicio.isoformat(), fim.isoformat()),
        ).fetchall()
        return [dict(row) for row in rows]


def criar_bloqueio(quadra_id, owner_id, data, hora_inicio, hora_fim, motivo):
    """Bloqueia os slots sobrepostos após conferir dono e reservas ativas."""
    try:
        dia = date.fromisoformat(data)
        inicio_hora = datetime.strptime(hora_inicio, "%H:%M").time()
        fim_hora = datetime.strptime(hora_fim, "%H:%M").time()
    except (TypeError, ValueError) as erro:
        raise ValueError("Informe uma data e faixa de horários válidas.") from erro
    if dia < agora_local().date() or inicio_hora >= fim_hora:
        raise ValueError("A data deve ser atual ou futura e o horário final posterior ao inicial.")
    if motivo not in ("Manutenção", "Uso próprio"):
        raise ValueError("Selecione manutenção ou uso próprio.")

    inicio = datetime.combine(dia, inicio_hora).replace(tzinfo=FUSO_LOCAL)
    fim = datetime.combine(dia, fim_hora).replace(tzinfo=FUSO_LOCAL)
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        quadra = conexao.execute(
            "SELECT id, duracao_slot FROM quadras WHERE id = ? AND owner_id = ?",
            (quadra_id, owner_id),
        ).fetchone()
        if quadra is None:
            return False
        slots = conexao.execute(
            "SELECT hora FROM horarios WHERE quadra_id = ? AND data = ? ORDER BY hora",
            (quadra_id, data),
        ).fetchall()
        afetados = []
        for slot in slots:
            slot_inicio = _inicio_horario_local(data, slot["hora"])
            if slot_inicio is None:
                continue
            slot_fim = slot_inicio + timedelta(minutes=quadra["duracao_slot"])
            if slot_inicio < fim and slot_fim > inicio:
                afetados.append(slot["hora"])
        if not afetados:
            raise ValueError("Não há horários da agenda dentro da faixa selecionada.")

        reservas = conexao.execute(
            """SELECT data, hora, duracao_minutos FROM reservas
               WHERE quadra_id = ? AND data BETWEEN ? AND ?
                 AND status IN ('pendente', 'aceita')""",
            (quadra_id, (dia - timedelta(days=1)).isoformat(), data),
        ).fetchall()
        for reserva in reservas:
            reserva_inicio = _inicio_horario_local(reserva["data"], reserva["hora"])
            if reserva_inicio is None:
                continue
            reserva_fim = reserva_inicio + timedelta(minutes=reserva["duracao_minutos"])
            if reserva_inicio < fim and reserva_fim > inicio:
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
            """SELECT b.* FROM bloqueios b JOIN quadras q ON q.id = b.quadra_id
               WHERE b.id = ? AND b.owner_id = ? AND q.owner_id = ?""",
            (bloqueio_id, owner_id, owner_id),
        ).fetchone()
        if bloqueio is None:
            return False
        slots = conexao.execute(
            "SELECT hora FROM horarios WHERE quadra_id = ? AND data = ?",
            (bloqueio["quadra_id"], bloqueio["data"]),
        ).fetchall()
        inicio_bloqueio = _inicio_horario_local(bloqueio["data"], bloqueio["hora_inicio"])
        fim_bloqueio = _inicio_horario_local(bloqueio["data"], bloqueio["hora_fim"])
        conexao.execute("DELETE FROM bloqueios WHERE id = ? AND owner_id = ?", (bloqueio_id, owner_id))
        quadra = conexao.execute(
            "SELECT duracao_slot FROM quadras WHERE id = ? AND owner_id = ?",
            (bloqueio["quadra_id"], owner_id),
        ).fetchone()
        if quadra is None:
            return False
        for slot in slots:
            slot_inicio = _inicio_horario_local(bloqueio["data"], slot["hora"])
            if slot_inicio is None:
                continue
            slot_fim = slot_inicio + timedelta(minutes=quadra["duracao_slot"])
            if slot_inicio >= fim_bloqueio or slot_fim <= inicio_bloqueio:
                continue
            if slot_inicio <= agora_local():
                continue
            outros = conexao.execute(
                """SELECT 1 FROM bloqueios
                   WHERE quadra_id = ? AND data = ?
                     AND hora_inicio < ? AND hora_fim > ? LIMIT 1""",
                (bloqueio["quadra_id"], bloqueio["data"], slot_fim.strftime("%H:%M"), slot_inicio.strftime("%H:%M")),
            ).fetchone()
            reservado = conexao.execute(
                """SELECT 1 FROM reservas WHERE quadra_id = ? AND data = ? AND hora = ?
                     AND status IN ('pendente', 'aceita') LIMIT 1""",
                (bloqueio["quadra_id"], bloqueio["data"], slot["hora"]),
            ).fetchone()
            conexao.execute(
                "UPDATE horarios SET livre = ? WHERE quadra_id = ? AND data = ? AND hora = ?",
                (int(outros is None and reservado is None), bloqueio["quadra_id"], bloqueio["data"], slot["hora"]),
            )
        return True


def responder_reserva(reserva_id, owner_id, aceitar):
    status = "aceita" if aceitar else "recusada"
    with conectar() as conexao:
        reserva = conexao.execute(
            """SELECT r.id, r.quadra_id, r.jogador_id, r.data, r.hora,
                      r.valor_total, r.duracao_minutos, q.nome AS quadra
               FROM reservas r JOIN quadras q ON q.id = r.quadra_id
               WHERE r.id = ? AND q.owner_id = ? AND r.status = 'pendente'""",
            (reserva_id, owner_id),
        ).fetchone()
        if reserva is None:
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
        conexao.execute(
            """INSERT INTO notificacoes (usuario_id, titulo, mensagem, rota)
               VALUES (?, ?, ?, ?)""",
            (reserva["jogador_id"], titulo, mensagem, "/minhas-reservas"),
        )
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
                      g.telefone AS gestor_telefone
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
            inicio = _inicio_horario_local(reserva["data"], reserva["hora"])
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
            or (inicio := _inicio_horario_local(reserva["data"], reserva["hora"])) is None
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

        media = conexao.execute(
            "SELECT AVG(nota) AS media FROM avaliacoes WHERE quadra_id = ?",
            (reserva["quadra_id"],),
        ).fetchone()["media"]
        conexao.execute(
            "UPDATE quadras SET estrelas = ?, nota = ? WHERE id = ?",
            (int(media + 0.5), f"{media:.1f}".replace(".", ","), reserva["quadra_id"]),
        )
        conexao.execute(
            """INSERT INTO notificacoes (usuario_id, titulo, mensagem, rota)
               VALUES (?, ?, ?, ?)""",
            (
                reserva["owner_id"],
                "Nova avaliação recebida",
                f"{nota} estrelas para {reserva['quadra']}.",
                f"/quadra/{reserva['quadra_id']}",
            ),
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
               WHERE EXISTS (
                   SELECT 1 FROM reservas r
                   WHERE r.quadra_id = q.id AND r.jogador_id = ?
               )
               ORDER BY reservado_em DESC, q.id DESC LIMIT ?""",
            (jogador_id, jogador_id, jogador_id, max(1, min(int(limite), 10))),
        ).fetchall()
        return [dict(row) for row in rows]


def cancelar_reserva(reserva_id, jogador_id):
    with conectar() as conexao:
        reserva = conexao.execute(
            """SELECT r.quadra_id, r.data, r.hora, r.status, q.owner_id, q.nome AS quadra
               FROM reservas r JOIN quadras q ON q.id = r.quadra_id
               WHERE r.id = ? AND r.jogador_id = ?""",
            (reserva_id, jogador_id),
        ).fetchone()
        if reserva is None or reserva["status"] not in ("pendente", "aceita"):
            return False, "Esta reserva não pode mais ser cancelada."

        if reserva["status"] == "aceita":
            inicio = _inicio_horario_local(reserva["data"], reserva["hora"])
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
        conexao.execute(
            """INSERT INTO notificacoes (usuario_id, titulo, mensagem, rota)
               VALUES (?, ?, ?, ?)""",
            (
                reserva["owner_id"],
                "Reserva cancelada pelo jogador",
                f"A reserva de {reserva['quadra']} em {reserva['data']} às {reserva['hora']} foi cancelada.",
                "/gestor",
            ),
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


def marcar_notificacao_lida(notificacao_id, usuario_id):
    with conectar() as conexao:
        conexao.execute(
            """UPDATE notificacoes SET lida_em = CURRENT_TIMESTAMP
               WHERE id = ? AND usuario_id = ? AND lida_em IS NULL""",
            (notificacao_id, usuario_id),
        )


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
    slots_novos = {
        (dia["data"], slot["hora"])
        for dia in grade
        for slot in dia["slots"]
    }
    if not slots_novos:
        raise ValueError("O intervalo não gera nenhum horário de reserva.")

    hoje = agora_local().date().isoformat()
    with conectar() as conexao:
        quadra = conexao.execute(
            "SELECT id FROM quadras WHERE id = ? AND owner_id = ?",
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
        conexao.execute("DELETE FROM horarios WHERE quadra_id = ?", (quadra_id,))
        bloqueios = conexao.execute(
            """SELECT data, hora_inicio, hora_fim FROM bloqueios
               WHERE quadra_id = ? AND owner_id = ?""",
            (quadra_id, owner_id),
        ).fetchall()
        conexao.executemany(
            """INSERT INTO horarios (quadra_id, dia, data, hora, livre)
               VALUES (?, ?, ?, ?, ?)""",
            [
                (
                    quadra_id,
                    dia["dia"],
                    dia["data"],
                    slot["hora"],
                    int(
                        (dia["data"], slot["hora"]) not in ativos_chaves
                        and not any(
                            bloqueio["data"] == dia["data"]
                            and _inicio_horario_local(dia["data"], slot["hora"])
                            < _inicio_horario_local(dia["data"], bloqueio["hora_fim"])
                            and _inicio_horario_local(dia["data"], slot["hora"])
                            + timedelta(minutes=duracao_minutos)
                            > _inicio_horario_local(dia["data"], bloqueio["hora_inicio"])
                            for bloqueio in bloqueios
                        )
                    ),
                )
                for dia in grade
                for slot in dia["slots"]
            ],
        )
    return True


def renovar_grade_horarios():
    """Completa os próximos 14 dias preservando os estados já gravados."""
    agora = agora_local()
    hoje = agora.date().isoformat()
    with conectar() as conexao:
        quadras = conexao.execute(
            "SELECT id, abertura, fechamento, duracao_slot FROM quadras"
        ).fetchall()
        for quadra in quadras:
            grade = gerar_grade_horarios(
                abertura=quadra["abertura"],
                fechamento=quadra["fechamento"],
                duracao_minutos=quadra["duracao_slot"],
            )
            conexao.execute(
                "DELETE FROM horarios WHERE quadra_id = ? AND data < ?",
                (quadra["id"], hoje),
            )
            conexao.executemany(
                """INSERT OR IGNORE INTO horarios (quadra_id, dia, data, hora, livre)
                   VALUES (?, ?, ?, ?, 1)""",
                [
                    (quadra["id"], dia["dia"], dia["data"], slot["hora"])
                    for dia in grade
                    for slot in dia["slots"]
                ],
            )
            conexao.execute(
                """UPDATE horarios SET livre = 0
                   WHERE quadra_id = ? AND data = ? AND hora <= ?""",
                (quadra["id"], hoje, agora.strftime("%H:%M")),
            )


def gerar_grade_horarios(dias_a_frente=14, abertura="08:00", fechamento="00:00", duracao_minutos=60):
    nomes_dias = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")
    hoje = agora_local().date()
    try:
        inicio = int(abertura[:2]) * 60 + int(abertura[3:])
        fim = int(fechamento[:2]) * 60 + int(fechamento[3:])
    except (TypeError, ValueError, IndexError) as erro:
        raise ValueError("Informe horários válidos no formato HH:MM.") from erro
    if not 0 <= inicio < 24 * 60 or not 0 <= fim < 24 * 60:
        raise ValueError("Informe horários entre 00:00 e 23:59.")
    if fim <= inicio:
        fim += 24 * 60
    if duracao_minutos not in (30, 60, 90, 120):
        raise ValueError("A duração deve ser de 30, 60, 90 ou 120 minutos.")
    horarios = []
    minuto = inicio
    while minuto + duracao_minutos <= fim:
        horarios.append(f"{(minuto // 60) % 24:02d}:{minuto % 60:02d}")
        minuto += duracao_minutos
    return [
        {
            "dia": nomes_dias[(hoje + timedelta(days=offset)).weekday()],
            "data": (hoje + timedelta(days=offset)).isoformat(),
            "slots": [{"hora": hora, "livre": True} for hora in horarios],
        }
        for offset in range(dias_a_frente)
    ]


