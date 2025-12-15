# database/db.py

import pymysql.cursors
from contextlib import contextmanager
import os

# =========================================================
# CONFIGURACAO DE BANCO DE DADOS (MUDE AQUI)
# =========================================================
# Necessario para que o Flask se conecte ao MySQL
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',  # <-- SUBSTITUA PELO SEU USUARIO
    'password': '',  # <-- SUBSTITUA PELA SUA SENHA
    'database': 'FAZENDA_PORTEIRA_AZUL',
    'charset': 'utf8mb4',
    'cursorclass': pymysql.cursors.DictCursor
}
# =========================================================

# --- Funcoes de Conexao Genéricas ---

@contextmanager
def conectar():
    """Gerencia a conexao com o banco de dados (abre e fecha automaticamente)."""
    conn = None
    try:
        conn = pymysql.connect(**DB_CONFIG)
        cursor = conn.cursor()
        yield conn, cursor
    finally:
        if conn:
            conn.close()

def executar_select(query, params=None):
    """Executa consultas SELECT."""
    with conectar() as (conn, cursor):
        cursor.execute(query, params)
        return cursor.fetchall()

def executar_insert_update_delete(query, params=None):
    """Executa consultas de modificacao (INSERT/UPDATE/DELETE)."""
    with conectar() as (conn, cursor):
        cursor.execute(query, params)
        conn.commit()
        return cursor.rowcount

# --- Funcoes de Apoio ---

def listar_culturas_simples():
    """Retorna IDs e nomes das culturas."""
    query = "SELECT id, nome_cultura FROM Culturas;"
    return executar_select(query)

def listar_funcionarios_simples():
    """Retorna IDs, nomes e cargos dos funcionarios (para dropdowns como motorista)."""
    query = "SELECT id, nome, cargo FROM Funcionarios ORDER BY nome;"
    return executar_select(query)

# --- Logica do MODULO DE TOMADA DE DECISAO (MTD) ---

def buscar_dados_mtd():
    """
    Busca Cotacoes e Custos e aplica a logica de decisao (PE, Margem, Alerta).
    """
    query = """
    SELECT
        c.nome_cultura,
        cp.custo_total_saca,
        ct.preco_saca_mercado AS cotacao_atual
    FROM
        Culturas c
    LEFT JOIN
        Custos_Producao cp ON c.id = cp.cultura_id AND cp.id = (SELECT MAX(id) FROM Custos_Producao WHERE cultura_id = c.id)
    LEFT JOIN
        Cotacoes ct ON c.id = ct.cultura_id AND ct.id = (SELECT MAX(id) FROM Cotacoes WHERE cultura_id = c.id)
    ORDER BY
        c.id;
    """
    resultados = executar_select(query)

    dados_analise = []
    
    for item in resultados:
        pe = item.get('custo_total_saca') or 0.00
        cotacao = item.get('cotacao_atual') or 0.00
        MARGEM_DESEJADA = 0.30  # Criterio de lucro padrao de 30%

        preco_venda_desejado = pe * (1 + MARGEM_DESEJADA) if pe > 0 else 0

        # Logica de Alerta
        if cotacao == 0:
            alerta = '❌ SEM COTAÇÃO DE MERCADO HOJE.'
            alerta_class = 'amarelo'
        elif pe == 0:
            alerta = '❗ CUSTO DE PRODUÇÃO NÃO CADASTRADO. Impossível calcular PE.'
            alerta_class = 'vermelho'
        elif cotacao >= preco_venda_desejado:
            alerta = f'✅ MOMENTO IDEAL! Cotação ({cotacao:.2f}) atingiu a Margem Desejada ({preco_venda_desejado:.2f}).'
            alerta_class = 'verde'
        elif cotacao > pe:
            alerta = f'🟡 Acima do Ponto de Equilíbrio ({pe:.2f}). Preço atual: {cotacao:.2f}. Monitore!'
            alerta_class = 'amarelo'
        else:
            alerta = f'🔴 ALERTA CRÍTICO! Cotação ({cotacao:.2f}) abaixo do Ponto de Equilíbrio ({pe:.2f}).'
            alerta_class = 'vermelho'

        dados_analise.append({
            'cultura': item['nome_cultura'],
            'cotacao_atual': cotacao,
            'custo_total_saca': pe,
            'ponto_equilibrio': pe,
            'margem_desejada': MARGEM_DESEJADA * 100,
            'preco_venda_desejado': preco_venda_desejado,
            'alerta_venda': alerta,
            'alerta_class': alerta_class
        })

    return dados_analise

# --- Logica do CRUD de FUNCIONARIOS ---

def listar_funcionarios():
    """Retorna todos os funcionarios com a cultura de atuacao."""
    query = """
    SELECT f.id, f.nome, f.cpf, f.cargo, f.salario_mensal, c.nome_cultura
    FROM Funcionarios f
    JOIN Culturas c ON f.cultura_id = c.id
    ORDER BY f.nome;
    """
    return executar_select(query)

def cadastrar_funcionario(nome, cpf, cargo, cultura_id, salario_mensal):
    """Insere um novo funcionario."""
    query = """
    INSERT INTO Funcionarios (nome, cpf, cargo, cultura_id, salario_mensal)
    VALUES (%s, %s, %s, %s, %s);
    """
    params = (nome, cpf, cargo, cultura_id, salario_mensal)
    return executar_insert_update_delete(query, params)

# --- Logica do CRUD de MAQUINARIO ---

def listar_maquinario():
    """Lista todos os veiculos cadastrados."""
    query = "SELECT id, descricao, tipo, placa, horas_trabalhadas_total FROM Maquinario ORDER BY descricao;"
    return executar_select(query)

def cadastrar_maquina(descricao, tipo, placa):
    """Insere um novo equipamento."""
    query = "INSERT INTO Maquinario (descricao, tipo, placa) VALUES (%s, %s, %s);"
    params = (descricao, tipo, placa)
    return executar_insert_update_delete(query, params)

def registrar_uso_maquinario(maquinario_id, motorista_id, cultura_id, data_uso, tempo_horas, consumo):
    """Registra o uso do maquinario e atualiza o total de horas."""
    query_insert = """
    INSERT INTO Uso_Maquinario (maquinario_id, motorista_id, cultura_utilizada_id, data_uso, tempo_utilizacao_horas, consumo_combustivel)
    VALUES (%s, %s, %s, %s, %s, %s);
    """
    params_insert = (maquinario_id, motorista_id, cultura_id, data_uso, tempo_horas, consumo)
    executar_insert_update_delete(query_insert, params_insert)

    query_update = "UPDATE Maquinario SET horas_trabalhadas_total = horas_trabalhadas_total + %s WHERE id = %s;"
    params_update = (tempo_horas, maquinario_id)
    return executar_insert_update_delete(query_update, params_update)

def buscar_maquina_por_id(maquina_id):
    """Retorna dados de uma unica maquina."""
    query = "SELECT id, descricao, tipo, horas_trabalhadas_total FROM Maquinario WHERE id = %s"
    resultado = executar_select(query, (maquina_id,))
    return resultado[0] if resultado else None