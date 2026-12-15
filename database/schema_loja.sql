-- ============================================================================
-- Loja Mumix — DDL do Schema 'public' para Supabase (PostgreSQL)
-- Utiliza Supabase Auth (auth.users), public.perfis e public.login_lojas.
-- ============================================================================

-- 1. Clientes (grupos / redes compradoras)
CREATE TABLE IF NOT EXISTS public.clientes (
    id          BIGSERIAL PRIMARY KEY,
    nome        VARCHAR(150) NOT NULL,
    cnpj        VARCHAR(20),
    ativo       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Lojas / Filiais vinculadas aos clientes
CREATE TABLE IF NOT EXISTS public.lojas (
    id          BIGSERIAL PRIMARY KEY,
    cliente_id  BIGINT NOT NULL REFERENCES public.clientes(id) ON DELETE RESTRICT,
    codigo_erp  VARCHAR(40) NOT NULL UNIQUE,
    nome        VARCHAR(150) NOT NULL,
    cnpj        VARCHAR(20),
    ativo       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Perfis e permissões vinculados ao Supabase Auth (auth.users)
CREATE TABLE IF NOT EXISTS public.perfis (
    user_id     UUID NOT NULL DEFAULT auth.uid(),
    created_at  TIMESTAMPTZ NULL DEFAULT NOW(),
    nome        TEXT NULL,
    role        TEXT NULL DEFAULT 'cliente'::text,
    status      TEXT NULL DEFAULT 'pendente'::text,
    dept        TEXT NULL DEFAULT 'cliente'::text,
    CONSTRAINT perfis_pkey PRIMARY KEY (user_id),
    CONSTRAINT perfis_user_id_fkey FOREIGN KEY (user_id) REFERENCES auth.users (id)
);

-- 4. Vínculo N:N entre usuários (UUID) e lojas
CREATE TABLE IF NOT EXISTS public.login_lojas (
    login_id    UUID NOT NULL REFERENCES public.perfis(user_id) ON DELETE CASCADE,
    loja_id     BIGINT NOT NULL REFERENCES public.lojas(id) ON DELETE CASCADE,
    PRIMARY KEY (login_id, loja_id)
);

-- 5. Produtos sincronizados com o ERP / Streamlit
CREATE TABLE IF NOT EXISTS public.produtos (
    id            BIGSERIAL PRIMARY KEY,
    codigo_erp    VARCHAR(40) NOT NULL UNIQUE,
    sku           VARCHAR(60),
    descricao     VARCHAR(220) NOT NULL,
    unidade       VARCHAR(20) NOT NULL DEFAULT 'UN',
    preco_venda   NUMERIC(12, 2) NOT NULL DEFAULT 0 CHECK (preco_venda >= 0),
    estoque_real  INTEGER NOT NULL DEFAULT 0,
    ativo         BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. Listas liberadas pelo operador (via Streamlit)
CREATE TABLE IF NOT EXISTS public.listas (
    id            BIGSERIAL PRIMARY KEY,
    titulo        VARCHAR(160) NOT NULL,
    descricao     TEXT,
    status        VARCHAR(20) NOT NULL DEFAULT 'ATIVA'
                  CHECK (status IN ('RASCUNHO', 'ATIVA', 'ENCERRADA')),
    prazo_limite  TIMESTAMPTZ NOT NULL,
    created_by    VARCHAR(120),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. Itens habilitados em cada lista
CREATE TABLE IF NOT EXISTS public.lista_itens (
    id           BIGSERIAL PRIMARY KEY,
    lista_id     BIGINT NOT NULL REFERENCES public.listas(id) ON DELETE CASCADE,
    produto_id   BIGINT NOT NULL REFERENCES public.produtos(id) ON DELETE RESTRICT,
    preco_lista  NUMERIC(12, 2),
    CONSTRAINT uq_lista_produto UNIQUE (lista_id, produto_id)
);

-- 8. View de catálogo com regra de Estoque Zero (-3):
--    estoque_vendavel = GREATEST(estoque_real - 3, 0)
CREATE OR REPLACE VIEW public.vw_catalogo_disponivel AS
SELECT
    l.id                                    AS lista_id,
    l.titulo                                AS lista_titulo,
    l.prazo_limite                          AS prazo_limite,
    l.status                                AS lista_status,
    p.id                                    AS produto_id,
    p.codigo_erp,
    p.sku,
    p.descricao,
    p.unidade,
    COALESCE(li.preco_lista, p.preco_venda) AS preco_unitario,
    p.estoque_real,
    GREATEST(p.estoque_real - 3, 0)         AS estoque_vendavel
FROM public.listas l
JOIN public.lista_itens li ON li.lista_id = l.id
JOIN public.produtos p     ON p.id = li.produto_id
WHERE l.status = 'ATIVA'
  AND l.prazo_limite >= NOW()
  AND p.ativo = TRUE;

-- 9. Carrinho persistente no banco por (lista_id, loja_id)
CREATE TABLE IF NOT EXISTS public.carrinhos (
    id          BIGSERIAL PRIMARY KEY,
    lista_id    BIGINT NOT NULL REFERENCES public.listas(id) ON DELETE CASCADE,
    loja_id     BIGINT NOT NULL REFERENCES public.lojas(id) ON DELETE CASCADE,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_carrinho_lista_loja UNIQUE (lista_id, loja_id)
);

CREATE TABLE IF NOT EXISTS public.carrinho_itens (
    id              BIGSERIAL PRIMARY KEY,
    carrinho_id     BIGINT NOT NULL REFERENCES public.carrinhos(id) ON DELETE CASCADE,
    produto_id      BIGINT NOT NULL REFERENCES public.produtos(id) ON DELETE RESTRICT,
    quantidade      INTEGER NOT NULL CHECK (quantidade > 0),
    preco_unitario  NUMERIC(12, 2) NOT NULL CHECK (preco_unitario >= 0),
    CONSTRAINT uq_carrinho_produto UNIQUE (carrinho_id, produto_id)
);

-- 10. Pedidos confirmados (1 pedido por loja para cada lista liberada)
CREATE TABLE IF NOT EXISTS public.pedidos (
    id             BIGSERIAL PRIMARY KEY,
    numero_pedido  VARCHAR(30) NOT NULL UNIQUE,
    lista_id       BIGINT NOT NULL REFERENCES public.listas(id) ON DELETE RESTRICT,
    loja_id        BIGINT NOT NULL REFERENCES public.lojas(id) ON DELETE RESTRICT,
    status         VARCHAR(20) NOT NULL DEFAULT 'PENDENTE'
                   CHECK (status IN ('PENDENTE', 'BAIXADO')),
    editado        BOOLEAN NOT NULL DEFAULT FALSE,
    valor_total    NUMERIC(12, 2) NOT NULL DEFAULT 0,
    baixado_em     TIMESTAMPTZ,
    baixado_por    VARCHAR(120),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_pedido_lista_loja UNIQUE (lista_id, loja_id)
);

CREATE INDEX IF NOT EXISTS idx_pedidos_loja_created
    ON public.pedidos (loja_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_pedidos_status
    ON public.pedidos (status);

-- 11. Itens do pedido confirmado
CREATE TABLE IF NOT EXISTS public.pedido_itens (
    id              BIGSERIAL PRIMARY KEY,
    pedido_id       BIGINT NOT NULL REFERENCES public.pedidos(id) ON DELETE CASCADE,
    produto_id      BIGINT NOT NULL REFERENCES public.produtos(id) ON DELETE RESTRICT,
    codigo_erp      VARCHAR(40) NOT NULL,
    descricao       VARCHAR(220) NOT NULL,
    quantidade      INTEGER NOT NULL CHECK (quantidade > 0),
    preco_unitario  NUMERIC(12, 2) NOT NULL CHECK (preco_unitario >= 0),
    subtotal        NUMERIC(12, 2) NOT NULL CHECK (subtotal >= 0),
    CONSTRAINT uq_pedido_produto UNIQUE (pedido_id, produto_id)
);

-- 12. Log detalhado de alterações em pedidos PENDENTES (envio ao vendedor)
CREATE TABLE IF NOT EXISTS public.pedido_edicao_logs (
    id             BIGSERIAL PRIMARY KEY,
    pedido_id      BIGINT NOT NULL REFERENCES public.pedidos(id) ON DELETE CASCADE,
    usuario_nome   VARCHAR(120) NOT NULL,
    resumo_texto   TEXT NOT NULL,
    detalhes_json  TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_edicao_logs_pedido
    ON public.pedido_edicao_logs (pedido_id, created_at DESC);
