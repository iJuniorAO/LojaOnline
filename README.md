# Loja Mumix — Portal B2B de Pedidos (Reflex + Supabase)

Sistema web de pedidos B2B desenvolvido para eliminar o fluxo manual via WhatsApp e integrar diretamente a geração de listas ao layout de importação `.txt` do **ERP RP One**.

---

## 1. Contexto e Objetivo

### Fluxo Anterior (Manual)
`Geração de lista (Streamlit)` $\rightarrow$ `Envio via WhatsApp` $\rightarrow$ `Cliente envia pedido no WhatsApp` $\rightarrow$ `Usuário baixa .txt` $\rightarrow$ `Formatação no Streamlit` $\rightarrow$ `Importação no ERP RP One`

### Novo Fluxo (Automatizado)
1. **Operador:** Libera a lista de produtos diretamente no portal web Streamlit (com prazo limite configurável).
2. **Cliente:** Acessa a loja online (Reflex), seleciona a filial/loja (caso gerencie mais de uma), monta o carrinho respeitando o estoque em tempo real e confirma o pedido.
3. **Operador:** Visualiza os pedidos pendentes/editados no Streamlit e exporta o arquivo `.txt` formatado para importação direta no **ERP RP One** (travando automaticamente futuras edições naquele pedido).

---

## 2. Stack Tecnológica e Arquitetura

* **Framework Full-Stack:** [Reflex](https://reflex.dev/) (100% Python — frontend compilado para React + backend FastAPI).
* **Banco de Dados:** PostgreSQL via **Supabase** (compartilhado com o projeto Streamlit existente, isolado em um schema dedicado: `loja`).
* **Gerenciamento de Estado / Cache:** Redis (recomendado em produção para persistência de sessões WebSocket do Reflex).

---

## 3. Regras de Negócio Implementadas

### 3.1. Módulo Cliente (Portal Reflex)
* **Multi-loja e Multi-usuário:** Seletor rápido de troca de loja no cabeçalho (`navbar`) e suporte a múltiplos usuários vinculados por loja.
* **Listas e Unicidade de Pedido:** Visualização apenas de listas ativas dentro do prazo de validade, com regra estrita de **1 pedido por loja para cada lista liberada** (`UNIQUE (lista_id, loja_id)`).
* **Carrinho Persistente e Estoque (`-3`):**
  * Carrinho persistido imediatamente no banco de dados (rascunho) para evitar perda em oscilações de rede.
  * Estoque vendável calculado como `GREATEST(estoque_real - 3, 0)` e reserva atômica via `SELECT ... FOR UPDATE` no PostgreSQL.
* **Histórico de Pedidos (Limite de 7 dias):** Filtro com janela máxima de 7 dias (ajuste automático e alerta informativo caso uma data inicial anterior a 7 dias seja selecionada).
* **Edição de Pedidos e Log para Vendedor:**
  * Edição permitida enquanto o status for `PENDENTE`.
  * Validação atômica no banco (`UPDATE ... WHERE id = :id AND status = 'PENDENTE'`) — bloqueia edição e atualiza a tela para `BAIXADO` caso o operador já tenha baixado o pedido.
  * Log detalhado de alterações com download em `.txt` e cópia para a área de transferência.

### 3.2. Módulo Operador (Streamlit)
O módulo operador permanece no sistema Streamlit existente (`SistemaMumix`), compartilhando o schema `loja` no Supabase.

---

## 4. Como Executar e Testar

### Modo Teste Local (sem Supabase configurado)
Se não houver `.env` com `DATABASE_URL`, o sistema inicia automaticamente em **Modo Teste Local (SQLite)** com dados de exemplo (2 lojas, listas ativas, produtos com regra de estoque `-3` e pedidos `PENDENTE`/`BAIXADO` para testar todas as regras).

```powershell
.\.venv\Scripts\Activate.ps1
reflex run
```

**Credenciais de teste local:**
* **Usuário multi-loja:** `comprador@mumix.com.br` / `123456`
* **Usuário loja única:** `filial@mumix.com.br` / `123456`

### Modo Produção / Supabase
1. Execute o script [database/schema_loja.sql](database/schema_loja.sql) no SQL Editor do Supabase.
2. Copie `.env.example` para `.env` e preencha `DATABASE_URL` (porta `6543` — Transaction Pooler) e `SECRET_KEY`.
3. Execute `reflex run`.
