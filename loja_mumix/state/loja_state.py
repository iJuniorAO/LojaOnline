"""Estado do catálogo, carrinho persistente, estoque (-3) e histórico de 7 dias."""

from datetime import date, datetime, timedelta, timezone
import secrets

import reflex as rx
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from loja_mumix.database import apply_row_lock, estoque_vendavel, get_session
from loja_mumix.models import (
    Carrinho,
    CarrinhoItem,
    Lista,
    ListaItem,
    Loja,
    Pedido,
    PedidoEdicaoLog,
    PedidoItem,
    Produto,
)
from loja_mumix.schemas import (
    CarrinhoItemView,
    ListaInfo,
    PedidoResumo,
    ProdutoCatalogoItem,
    ensure_utc,
    format_brl,
    format_dt_br,
)
from loja_mumix.state.auth_state import AuthState


def _default_dates() -> tuple[str, str]:
    hoje = date.today()
    inicio = hoje - timedelta(days=6)
    return inicio.isoformat(), hoje.isoformat()


class LojaState(rx.State):
    """Gerencia catálogo da lista ativa, carrinho persistido no banco e histórico."""

    # Listas e Catálogo
    listas_ativas: list[ListaInfo] = []
    lista_ativa_id: int = 0
    lista_ativa_titulo: str = ""
    lista_ativa_prazo: str = ""
    lista_ja_pedida: bool = False
    pedido_existente_numero: str = ""
    pedido_existente_status: str = ""

    produtos_catalogo: list[ProdutoCatalogoItem] = []
    busca_produto: str = ""
    qtd_selecionada: dict[int, int] = {}

    # Carrinho persistente
    carrinho_itens: list[CarrinhoItemView] = []
    carrinho_total_valor: float = 0.0
    erro_catalogo: str = ""
    sucesso_pedido_numero: str = ""

    # Histórico de pedidos (janela máxima de 7 dias)
    data_inicio: str = _default_dates()[0]
    data_fim: str = _default_dates()[1]
    alerta_limite_7_dias: bool = False
    mensagem_limite_7_dias: str = ""
    pedidos_historico: list[PedidoResumo] = []

    @rx.var
    def listas_opcoes(self) -> list[str]:
        """Rótulos das listas ativas para seleção na tela."""
        return [f"#{lst.id} - {lst.titulo}" for lst in self.listas_ativas]

    @rx.var
    def lista_ativa_label(self) -> str:
        """Rótulo da lista selecionada."""
        if not self.lista_ativa_id:
            return ""
        return f"#{self.lista_ativa_id} - {self.lista_ativa_titulo}"

    @rx.var
    def produtos_filtrados(self) -> list[ProdutoCatalogoItem]:
        """Filtra os produtos exibidos por descrição, SKU ou código ERP."""
        termo = self.busca_produto.strip().lower()
        if not termo:
            return self.produtos_catalogo
        return [
            p
            for p in self.produtos_catalogo
            if termo in p.descricao.lower()
            or termo in p.codigo_erp.lower()
            or termo in p.sku.lower()
        ]

    @rx.var
    def carrinho_total_formatado(self) -> str:
        return format_brl(self.carrinho_total_valor)

    @rx.var
    def carrinho_qtd_itens(self) -> int:
        return sum(item.quantidade for item in self.carrinho_itens)

    @rx.var
    def tem_itens_carrinho(self) -> bool:
        return len(self.carrinho_itens) > 0

    @rx.event
    def set_busca_produto(self, value: str) -> None:
        self.busca_produto = value

    @rx.event
    def set_qtd_produto(self, produto_id: int, value: str) -> None:
        try:
            qtd = max(1, int(value))
        except (TypeError, ValueError):
            qtd = 1
        updated = dict(self.qtd_selecionada)
        updated[produto_id] = qtd
        self.qtd_selecionada = updated

    @rx.event
    def limpar_sucesso_pedido(self) -> None:
        self.sucesso_pedido_numero = ""

    @rx.event
    async def ao_abrir_catalogo(self):
        """Guard de autenticação e carregamento inicial do catálogo."""
        auth = await self.get_state(AuthState)
        if not auth.is_authenticated:
            return rx.redirect("/login")
        self.erro_catalogo = ""
        await self._carregar_catalogo_interno(auth.loja_ativa_id)

    @rx.event
    async def ao_abrir_pedidos(self):
        """Guard de autenticação e carregamento inicial do histórico (7 dias)."""
        auth = await self.get_state(AuthState)
        if not auth.is_authenticated:
            return rx.redirect("/login")
        await self._carregar_historico_interno(auth.loja_ativa_id)

    async def recarregar_tudo(self) -> None:
        """Recarrega catálogo e histórico após troca de loja ativa."""
        auth = await self.get_state(AuthState)
        if not auth.is_authenticated:
            return
        await self._carregar_catalogo_interno(auth.loja_ativa_id)
        await self._carregar_historico_interno(auth.loja_ativa_id)

    @rx.event
    async def selecionar_lista(self, label_lista: str):
        """Altera a lista ativa selecionada pelo cliente."""
        for lst in self.listas_ativas:
            if f"#{lst.id} - {lst.titulo}" == label_lista:
                self.lista_ativa_id = lst.id
                break
        auth = await self.get_state(AuthState)
        await self._carregar_catalogo_interno(auth.loja_ativa_id)

    async def _carregar_catalogo_interno(self, loja_id: int) -> None:
        """Consulta listas ativas, estoque vendável (-3) e carrinho persistente no banco."""
        now = datetime.now(timezone.utc)
        with get_session() as session:
            todas_ativas = session.exec(
                select(Lista)
                .where(Lista.status == "ATIVA")
                .order_by(Lista.prazo_limite)
            ).all()

            listas_validas = [
                lst for lst in todas_ativas if ensure_utc(lst.prazo_limite) >= now
            ]

            pedidos_loja = session.exec(
                select(Pedido).where(Pedido.loja_id == loja_id)
            ).all()
            pedido_por_lista = {p.lista_id: p for p in pedidos_loja}

            self.listas_ativas = [
                ListaInfo(
                    id=lst.id,
                    titulo=lst.titulo,
                    descricao=lst.descricao or "",
                    prazo_limite_str=format_dt_br(lst.prazo_limite),
                    ja_pedida=lst.id in pedido_por_lista,
                    pedido_numero=(
                        pedido_por_lista[lst.id].numero_pedido
                        if lst.id in pedido_por_lista
                        else ""
                    ),
                    pedido_status=(
                        pedido_por_lista[lst.id].status
                        if lst.id in pedido_por_lista
                        else ""
                    ),
                )
                for lst in listas_validas
            ]

            if not self.listas_ativas:
                self.lista_ativa_id = 0
                self.lista_ativa_titulo = ""
                self.lista_ativa_prazo = ""
                self.lista_ja_pedida = False
                self.pedido_existente_numero = ""
                self.pedido_existente_status = ""
                self.produtos_catalogo = []
                self.carrinho_itens = []
                self.carrinho_total_valor = 0.0
                return

            ids_validos = {lst.id for lst in self.listas_ativas}
            if self.lista_ativa_id not in ids_validos:
                # Prioriza uma lista ainda não pedida, se existir
                nao_pedida = next(
                    (lst for lst in self.listas_ativas if not lst.ja_pedida),
                    self.listas_ativas[0],
                )
                self.lista_ativa_id = nao_pedida.id

            lista_sel = next(
                lst for lst in self.listas_ativas if lst.id == self.lista_ativa_id
            )
            self.lista_ativa_titulo = lista_sel.titulo
            self.lista_ativa_prazo = lista_sel.prazo_limite_str
            self.lista_ja_pedida = lista_sel.ja_pedida
            self.pedido_existente_numero = lista_sel.pedido_numero
            self.pedido_existente_status = lista_sel.pedido_status

            # Carrega carrinho persistido para (lista_ativa_id, loja_id)
            carrinho = session.exec(
                select(Carrinho).where(
                    Carrinho.lista_id == self.lista_ativa_id,
                    Carrinho.loja_id == loja_id,
                )
            ).first()

            qtd_no_carrinho: dict[int, int] = {}
            carrinho_views: list[CarrinhoItemView] = []
            total_carrinho = 0.0

            rows = session.exec(
                select(ListaItem, Produto)
                .join(Produto, Produto.id == ListaItem.produto_id)
                .where(
                    ListaItem.lista_id == self.lista_ativa_id,
                    Produto.ativo == True,  # noqa: E712
                )
                .order_by(Produto.descricao)
            ).all()

            mapa_produtos: dict[int, tuple[ListaItem, Produto]] = {
                prod.id: (item_lista, prod) for item_lista, prod in rows
            }

            if carrinho is not None:
                itens_db = session.exec(
                    select(CarrinhoItem).where(CarrinhoItem.carrinho_id == carrinho.id)
                ).all()
                for ci in itens_db:
                    qtd_no_carrinho[ci.produto_id] = ci.quantidade
                    if ci.produto_id in mapa_produtos:
                        item_lista, prod = mapa_produtos[ci.produto_id]
                        preco = float(
                            item_lista.preco_lista
                            if item_lista.preco_lista is not None
                            else prod.preco_venda
                        )
                        subtotal = round(preco * ci.quantidade, 2)
                        total_carrinho += subtotal
                        carrinho_views.append(
                            CarrinhoItemView(
                                produto_id=prod.id,
                                codigo_erp=prod.codigo_erp,
                                descricao=prod.descricao,
                                unidade=prod.unidade,
                                quantidade=ci.quantidade,
                                preco_unitario=preco,
                                preco_formatado=format_brl(preco),
                                subtotal=subtotal,
                                subtotal_formatado=format_brl(subtotal),
                                estoque_vendavel=estoque_vendavel(prod.estoque_real),
                            )
                        )

            self.carrinho_itens = carrinho_views
            self.carrinho_total_valor = round(total_carrinho, 2)

            catalogo: list[ProdutoCatalogoItem] = []
            novas_qtds = dict(self.qtd_selecionada)
            for item_lista, prod in rows:
                preco = float(
                    item_lista.preco_lista
                    if item_lista.preco_lista is not None
                    else prod.preco_venda
                )
                vendavel = estoque_vendavel(prod.estoque_real)
                catalogo.append(
                    ProdutoCatalogoItem(
                        produto_id=prod.id,
                        codigo_erp=prod.codigo_erp,
                        sku=prod.sku or "",
                        descricao=prod.descricao,
                        unidade=prod.unidade,
                        preco_unitario=preco,
                        preco_formatado=format_brl(preco),
                        estoque_real=prod.estoque_real,
                        estoque_vendavel=vendavel,
                        no_carrinho=qtd_no_carrinho.get(prod.id, 0),
                    )
                )
                if prod.id not in novas_qtds:
                    novas_qtds[prod.id] = 1

            self.qtd_selecionada = novas_qtds
            self.produtos_catalogo = catalogo

    @rx.event
    async def adicionar_ao_carrinho(self, produto_id: int):
        """Adiciona ou soma quantidade ao carrinho persistido no banco."""
        auth = await self.get_state(AuthState)
        if not auth.is_authenticated:
            return rx.redirect("/login")

        if self.lista_ja_pedida:
            self.erro_catalogo = (
                f"Esta loja já possui o pedido {self.pedido_existente_numero} para esta lista."
            )
            return rx.toast.warning(self.erro_catalogo)

        qtd_add = max(1, int(self.qtd_selecionada.get(produto_id, 1)))
        self.erro_catalogo = ""

        with get_session() as session:
            lista = session.get(Lista, self.lista_ativa_id)
            if (
                lista is None
                or lista.status != "ATIVA"
                or ensure_utc(lista.prazo_limite) < datetime.now(timezone.utc)
            ):
                self.erro_catalogo = "Lista expirada ou encerrada."
                await self._carregar_catalogo_interno(auth.loja_ativa_id)
                return rx.toast.error(self.erro_catalogo)

            item_lista = session.exec(
                select(ListaItem).where(
                    ListaItem.lista_id == self.lista_ativa_id,
                    ListaItem.produto_id == produto_id,
                )
            ).first()
            prod = session.get(Produto, produto_id)
            if item_lista is None or prod is None or not prod.ativo:
                return rx.toast.error("Produto indisponível nesta lista.")

            vendavel = estoque_vendavel(prod.estoque_real)
            preco = float(
                item_lista.preco_lista
                if item_lista.preco_lista is not None
                else prod.preco_venda
            )

            carrinho = session.exec(
                select(Carrinho).where(
                    Carrinho.lista_id == self.lista_ativa_id,
                    Carrinho.loja_id == auth.loja_ativa_id,
                )
            ).first()

            if carrinho is None:
                carrinho = Carrinho(
                    lista_id=self.lista_ativa_id,
                    loja_id=auth.loja_ativa_id,
                    usuario_id=auth.user_id,
                )
                session.add(carrinho)
                session.flush()
            else:
                carrinho.usuario_id = auth.user_id
                carrinho.updated_at = datetime.now(timezone.utc)

            item_db = session.exec(
                select(CarrinhoItem).where(
                    CarrinhoItem.carrinho_id == carrinho.id,
                    CarrinhoItem.produto_id == produto_id,
                )
            ).first()

            nova_qtd = (item_db.quantidade if item_db else 0) + qtd_add
            if nova_qtd > vendavel:
                self.erro_catalogo = (
                    f"Estoque insuficiente para {prod.descricao}. "
                    f"Disponível (margem -3 aplicada): {vendavel} {prod.unidade}."
                )
                await self._carregar_catalogo_interno(auth.loja_ativa_id)
                return rx.toast.warning(self.erro_catalogo)

            if item_db is None:
                session.add(
                    CarrinhoItem(
                        carrinho_id=carrinho.id,
                        produto_id=produto_id,
                        quantidade=nova_qtd,
                        preco_unitario=preco,
                    )
                )
            else:
                item_db.quantidade = nova_qtd
                item_db.preco_unitario = preco

            session.commit()

        await self._carregar_catalogo_interno(auth.loja_ativa_id)
        return rx.toast.success("Item salvo no carrinho.")

    @rx.event
    async def alterar_qtd_carrinho(self, produto_id: int, delta: int):
        """Incrementa, decrementa ou remove item no carrinho persistido."""
        auth = await self.get_state(AuthState)
        if not auth.is_authenticated:
            return rx.redirect("/login")

        self.erro_catalogo = ""
        with get_session() as session:
            carrinho = session.exec(
                select(Carrinho).where(
                    Carrinho.lista_id == self.lista_ativa_id,
                    Carrinho.loja_id == auth.loja_ativa_id,
                )
            ).first()
            if carrinho is None:
                await self._carregar_catalogo_interno(auth.loja_ativa_id)
                return

            item_db = session.exec(
                select(CarrinhoItem).where(
                    CarrinhoItem.carrinho_id == carrinho.id,
                    CarrinhoItem.produto_id == produto_id,
                )
            ).first()
            if item_db is None:
                await self._carregar_catalogo_interno(auth.loja_ativa_id)
                return

            nova_qtd = item_db.quantidade + delta
            if nova_qtd <= 0:
                session.delete(item_db)
            else:
                prod = session.get(Produto, produto_id)
                vendavel = estoque_vendavel(prod.estoque_real) if prod else 0
                if nova_qtd > vendavel:
                    self.erro_catalogo = (
                        f"Limite de estoque atingido ({vendavel} disponível com margem -3)."
                    )
                    return rx.toast.warning(self.erro_catalogo)
                item_db.quantidade = nova_qtd

            carrinho.updated_at = datetime.now(timezone.utc)
            session.commit()

        await self._carregar_catalogo_interno(auth.loja_ativa_id)

    @rx.event
    async def remover_item_carrinho(self, produto_id: int):
        """Remove um item específico do carrinho persistido."""
        auth = await self.get_state(AuthState)
        if not auth.is_authenticated:
            return rx.redirect("/login")

        with get_session() as session:
            carrinho = session.exec(
                select(Carrinho).where(
                    Carrinho.lista_id == self.lista_ativa_id,
                    Carrinho.loja_id == auth.loja_ativa_id,
                )
            ).first()
            if carrinho is not None:
                item_db = session.exec(
                    select(CarrinhoItem).where(
                        CarrinhoItem.carrinho_id == carrinho.id,
                        CarrinhoItem.produto_id == produto_id,
                    )
                ).first()
                if item_db is not None:
                    session.delete(item_db)
                    session.commit()

        await self._carregar_catalogo_interno(auth.loja_ativa_id)

    @rx.event
    async def confirmar_pedido(self):
        """Valida estoque (-3) com lock transacional e grava pedido único por lista/loja."""
        auth = await self.get_state(AuthState)
        if not auth.is_authenticated:
            return rx.redirect("/login")

        self.erro_catalogo = ""
        self.sucesso_pedido_numero = ""
        now = datetime.now(timezone.utc)

        with get_session() as session:
            try:
                lista = session.get(Lista, self.lista_ativa_id)
                if (
                    lista is None
                    or lista.status != "ATIVA"
                    or ensure_utc(lista.prazo_limite) < now
                ):
                    self.erro_catalogo = "O prazo desta lista expirou ou ela foi encerrada."
                    await self._carregar_catalogo_interno(auth.loja_ativa_id)
                    return rx.toast.error(self.erro_catalogo)

                pedido_existente = session.exec(
                    select(Pedido).where(
                        Pedido.lista_id == self.lista_ativa_id,
                        Pedido.loja_id == auth.loja_ativa_id,
                    )
                ).first()
                if pedido_existente is not None:
                    self.erro_catalogo = (
                        f"Já existe o pedido {pedido_existente.numero_pedido} para esta loja e lista."
                    )
                    await self._carregar_catalogo_interno(auth.loja_ativa_id)
                    return rx.toast.warning(self.erro_catalogo)

                carrinho = session.exec(
                    select(Carrinho).where(
                        Carrinho.lista_id == self.lista_ativa_id,
                        Carrinho.loja_id == auth.loja_ativa_id,
                    )
                ).first()
                if carrinho is None:
                    self.erro_catalogo = "Seu carrinho está vazio."
                    return rx.toast.warning(self.erro_catalogo)

                itens_carrinho = session.exec(
                    select(CarrinhoItem).where(CarrinhoItem.carrinho_id == carrinho.id)
                ).all()
                if not itens_carrinho:
                    self.erro_catalogo = "Seu carrinho está vazio."
                    return rx.toast.warning(self.erro_catalogo)

                produto_ids = sorted({ci.produto_id for ci in itens_carrinho})
                produtos_locked = session.exec(
                    apply_row_lock(
                        select(Produto).where(Produto.id.in_(produto_ids)).order_by(Produto.id),
                        session,
                    )
                ).all()
                prod_map = {p.id: p for p in produtos_locked}

                lista_itens = session.exec(
                    select(ListaItem).where(
                        ListaItem.lista_id == self.lista_ativa_id,
                        ListaItem.produto_id.in_(produto_ids),
                    )
                ).all()
                lista_preco_map = {li.produto_id: li.preco_lista for li in lista_itens}

                # Validação estrita de estoque com margem -3
                for ci in itens_carrinho:
                    prod = prod_map.get(ci.produto_id)
                    if prod is None or not prod.ativo:
                        session.rollback()
                        self.erro_catalogo = "Um dos produtos do carrinho foi desativado."
                        return rx.toast.error(self.erro_catalogo)
                    vendavel = estoque_vendavel(prod.estoque_real)
                    if ci.quantidade > vendavel:
                        session.rollback()
                        self.erro_catalogo = (
                            f"Estoque alterado durante a compra: {prod.descricao} "
                            f"possui apenas {vendavel} {prod.unidade} disponíveis."
                        )
                        await self._carregar_catalogo_interno(auth.loja_ativa_id)
                        return rx.toast.error(self.erro_catalogo)

                numero_pedido = (
                    f"PED-{now.strftime('%Y%m%d')}-{secrets.token_hex(2).upper()}"
                )
                valor_total = 0.0
                pedido = Pedido(
                    numero_pedido=numero_pedido,
                    lista_id=self.lista_ativa_id,
                    loja_id=auth.loja_ativa_id,
                    usuario_id=auth.user_id,
                    status="PENDENTE",
                    editado=False,
                    valor_total=0.0,
                    created_at=now,
                    updated_at=now,
                )
                session.add(pedido)
                session.flush()

                for ci in itens_carrinho:
                    prod = prod_map[ci.produto_id]
                    preco_lista = lista_preco_map.get(ci.produto_id)
                    preco = float(preco_lista if preco_lista is not None else prod.preco_venda)
                    subtotal = round(preco * ci.quantidade, 2)
                    valor_total += subtotal

                    # Reserva / baixa atômica do estoque real
                    prod.estoque_real -= ci.quantidade
                    prod.updated_at = now

                    session.add(
                        PedidoItem(
                            pedido_id=pedido.id,
                            produto_id=prod.id,
                            codigo_erp=prod.codigo_erp,
                            descricao=prod.descricao,
                            quantidade=ci.quantidade,
                            preco_unitario=preco,
                            subtotal=subtotal,
                        )
                    )

                pedido.valor_total = round(valor_total, 2)

                # Limpa rascunho de carrinho após confirmação
                for ci in itens_carrinho:
                    session.delete(ci)
                session.delete(carrinho)

                session.commit()
                self.sucesso_pedido_numero = numero_pedido

            except IntegrityError:
                session.rollback()
                self.erro_catalogo = (
                    "Já foi registrado um pedido para esta loja nesta lista."
                )
                await self._carregar_catalogo_interno(auth.loja_ativa_id)
                return rx.toast.error(self.erro_catalogo)

        await self._carregar_catalogo_interno(auth.loja_ativa_id)
        return rx.toast.success(f"Pedido {self.sucesso_pedido_numero} confirmado!")

    @rx.event
    async def set_data_inicio(self, value: str):
        self.data_inicio = value
        auth = await self.get_state(AuthState)
        await self._carregar_historico_interno(auth.loja_ativa_id)

    @rx.event
    async def set_data_fim(self, value: str):
        self.data_fim = value
        auth = await self.get_state(AuthState)
        await self._carregar_historico_interno(auth.loja_ativa_id)

    @rx.event
    async def filtrar_historico(self):
        auth = await self.get_state(AuthState)
        await self._carregar_historico_interno(auth.loja_ativa_id)

    async def _carregar_historico_interno(self, loja_id: int) -> None:
        """Carrega pedidos da loja ativa aplicando janela máxima de 7 dias."""
        hoje = date.today()
        limite_minimo = hoje - timedelta(days=7)

        try:
            dt_ini = date.fromisoformat(self.data_inicio)
        except ValueError:
            dt_ini = hoje - timedelta(days=6)

        try:
            dt_fim = date.fromisoformat(self.data_fim)
        except ValueError:
            dt_fim = hoje

        if dt_fim > hoje:
            dt_fim = hoje
            self.data_fim = dt_fim.isoformat()

        if dt_ini < limite_minimo:
            dt_ini = limite_minimo
            self.data_inicio = dt_ini.isoformat()
            self.alerta_limite_7_dias = True
            self.mensagem_limite_7_dias = (
                "O histórico de pedidos possui janela máxima de 7 dias. "
                f"A data inicial foi ajustada automaticamente para {dt_ini.strftime('%d/%m/%Y')}."
            )
        else:
            self.alerta_limite_7_dias = False
            self.mensagem_limite_7_dias = ""

        if dt_ini > dt_fim:
            dt_ini = dt_fim
            self.data_inicio = dt_ini.isoformat()

        inicio_utc = datetime.combine(dt_ini, datetime.min.time()).astimezone(timezone.utc)
        fim_utc = datetime.combine(dt_fim, datetime.max.time()).astimezone(timezone.utc)

        with get_session() as session:
            pedidos_db = session.exec(
                select(Pedido, Lista, Loja)
                .join(Lista, Lista.id == Pedido.lista_id)
                .join(Loja, Loja.id == Pedido.loja_id)
                .where(Pedido.loja_id == loja_id)
                .order_by(Pedido.created_at.desc())
            ).all()

            resumos: list[PedidoResumo] = []
            for ped, lst, loja in pedidos_db:
                criado_utc = ensure_utc(ped.created_at)
                if criado_utc < inicio_utc or criado_utc > fim_utc:
                    continue

                itens = session.exec(
                    select(PedidoItem).where(PedidoItem.pedido_id == ped.id)
                ).all()
                qtd_itens = sum(i.quantidade for i in itens)
                tem_log = (
                    session.exec(
                        select(PedidoEdicaoLog.id).where(
                            PedidoEdicaoLog.pedido_id == ped.id
                        )
                    ).first()
                    is not None
                )

                resumos.append(
                    PedidoResumo(
                        id=ped.id,
                        numero_pedido=ped.numero_pedido,
                        lista_id=ped.lista_id,
                        lista_titulo=lst.titulo,
                        loja_id=ped.loja_id,
                        loja_nome=f"{loja.codigo_erp} - {loja.nome}",
                        status=ped.status,
                        editado=ped.editado,
                        valor_total=float(ped.valor_total),
                        valor_total_formatado=format_brl(float(ped.valor_total)),
                        criado_em_str=format_dt_br(ped.created_at),
                        atualizado_em_str=format_dt_br(ped.updated_at),
                        qtd_itens=qtd_itens,
                        pode_editar=ped.status == "PENDENTE",
                        tem_log=tem_log,
                    )
                )

            self.pedidos_historico = resumos
