"""Estado de edição atômica de pedidos PENDENTES e geração de log para o vendedor."""

from datetime import datetime, timezone
import json

import reflex as rx
from sqlalchemy import update
from sqlmodel import select

from loja_mumix.database import apply_row_lock, estoque_vendavel, get_session
from loja_mumix.models import (
    ListaItem,
    Loja,
    Pedido,
    PedidoEdicaoLog,
    PedidoItem,
    Produto,
)
from loja_mumix.schemas import (
    EdicaoLogView,
    PedidoItemEdit,
    ProdutoAdicionalEdit,
    format_brl,
    format_dt_br,
)
from loja_mumix.state.auth_state import AuthState
from loja_mumix.state.loja_state import LojaState


class EdicaoState(rx.State):
    """Gerencia edição atômica (WHERE status = 'PENDENTE') e exportação de logs."""

    modal_edicao_aberto: bool = False
    pedido_id: int = 0
    pedido_numero: str = ""
    pedido_status: str = ""
    loja_nome: str = ""

    itens_edicao: list[PedidoItemEdit] = []
    produtos_adicionais: list[ProdutoAdicionalEdit] = []
    produto_add_selecionado: str = ""
    erro_edicao: str = ""

    # Bloqueio quando pedido já foi BAIXADO pelo operador no Streamlit
    bloqueio_baixado_aberto: bool = False
    mensagem_bloqueio_baixado: str = ""

    # Modal de Log para o vendedor (.txt / clipboard)
    modal_log_aberto: bool = False
    ultimo_log_texto: str = ""
    ultimo_log_filename: str = "log_edicao.txt"
    logs_pedido: list[EdicaoLogView] = []

    @rx.var
    def total_edicao_formatado(self) -> str:
        total = sum(
            item.quantidade_nova * item.preco_unitario
            for item in self.itens_edicao
            if item.quantidade_nova > 0
        )
        return format_brl(round(total, 2))

    @rx.var
    def produtos_adicionais_opcoes(self) -> list[str]:
        return [
            f"{p.codigo_erp} | {p.descricao} (Disp: {p.estoque_vendavel} {p.unidade})"
            for p in self.produtos_adicionais
        ]

    @rx.event
    def set_produto_add_selecionado(self, value: str) -> None:
        self.produto_add_selecionado = value

    @rx.event
    def fechar_modal_edicao(self) -> None:
        self.modal_edicao_aberto = False
        self.erro_edicao = ""

    @rx.event
    def fechar_bloqueio_baixado(self) -> None:
        self.bloqueio_baixado_aberto = False
        self.mensagem_bloqueio_baixado = ""

    @rx.event
    def fechar_modal_log(self) -> None:
        self.modal_log_aberto = False

    @rx.event
    async def abrir_edicao(self, pedido_id: int):
        """Carrega os itens de um pedido PENDENTE para edição."""
        auth = await self.get_state(AuthState)
        if not auth.is_authenticated:
            return rx.redirect("/login")

        self.erro_edicao = ""
        with get_session() as session:
            pedido = session.get(Pedido, pedido_id)
            if pedido is None or pedido.loja_id != auth.loja_ativa_id:
                return rx.toast.error("Pedido não encontrado para a loja ativa.")

            if pedido.status != "PENDENTE":
                self.bloqueio_baixado_aberto = True
                self.mensagem_bloqueio_baixado = (
                    f"O pedido {pedido.numero_pedido} já foi baixado pelo operador para o ERP "
                    "e não pode mais ser editado."
                )
                loja_state = await self.get_state(LojaState)
                await loja_state._carregar_historico_interno(auth.loja_ativa_id)
                return

            loja = session.get(Loja, pedido.loja_id)
            itens_db = session.exec(
                select(PedidoItem, Produto)
                .join(Produto, Produto.id == PedidoItem.produto_id)
                .where(PedidoItem.pedido_id == pedido.id)
                .order_by(PedidoItem.descricao)
            ).all()

            edit_items: list[PedidoItemEdit] = []
            ids_no_pedido: set[int] = set()
            for pi, prod in itens_db:
                ids_no_pedido.add(pi.produto_id)
                vendavel_extra = estoque_vendavel(prod.estoque_real)
                edit_items.append(
                    PedidoItemEdit(
                        produto_id=pi.produto_id,
                        codigo_erp=pi.codigo_erp,
                        descricao=pi.descricao,
                        unidade=prod.unidade,
                        quantidade_original=pi.quantidade,
                        quantidade_nova=pi.quantidade,
                        preco_unitario=float(pi.preco_unitario),
                        preco_formatado=format_brl(float(pi.preco_unitario)),
                        subtotal_formatado=format_brl(float(pi.subtotal)),
                        estoque_maximo_edicao=pi.quantidade + vendavel_extra,
                    )
                )

            lista_rows = session.exec(
                select(ListaItem, Produto)
                .join(Produto, Produto.id == ListaItem.produto_id)
                .where(
                    ListaItem.lista_id == pedido.lista_id,
                    Produto.ativo == True,  # noqa: E712
                )
                .order_by(Produto.descricao)
            ).all()

            adicionais: list[ProdutoAdicionalEdit] = []
            for li, prod in lista_rows:
                if prod.id in ids_no_pedido:
                    continue
                vendavel = estoque_vendavel(prod.estoque_real)
                if vendavel <= 0:
                    continue
                preco = float(li.preco_lista if li.preco_lista is not None else prod.preco_venda)
                adicionais.append(
                    ProdutoAdicionalEdit(
                        produto_id=prod.id,
                        codigo_erp=prod.codigo_erp,
                        descricao=prod.descricao,
                        unidade=prod.unidade,
                        preco_unitario=preco,
                        preco_formatado=format_brl(preco),
                        estoque_vendavel=vendavel,
                    )
                )

            self.pedido_id = pedido.id
            self.pedido_numero = pedido.numero_pedido
            self.pedido_status = pedido.status
            self.loja_nome = f"{loja.codigo_erp} - {loja.nome}" if loja else ""
            self.itens_edicao = edit_items
            self.produtos_adicionais = adicionais
            self.produto_add_selecionado = (
                f"{adicionais[0].codigo_erp} | {adicionais[0].descricao} "
                f"(Disp: {adicionais[0].estoque_vendavel} {adicionais[0].unidade})"
                if adicionais
                else ""
            )
            self.modal_edicao_aberto = True

    @rx.event
    def alterar_qtd_item_edicao(self, produto_id: int, value: str) -> None:
        """Atualiza quantidade de um item na tela de edição (0 remove o item ao salvar)."""
        try:
            nova_qtd = max(0, int(value))
        except (TypeError, ValueError):
            nova_qtd = 0

        novos: list[PedidoItemEdit] = []
        for item in self.itens_edicao:
            if item.produto_id == produto_id:
                if nova_qtd > item.estoque_maximo_edicao:
                    nova_qtd = item.estoque_maximo_edicao
                    self.erro_edicao = (
                        f"Quantidade máxima disponível para {item.descricao} "
                        f"é {item.estoque_maximo_edicao} {item.unidade}."
                    )
                else:
                    self.erro_edicao = ""
                novos.append(
                    PedidoItemEdit(
                        produto_id=item.produto_id,
                        codigo_erp=item.codigo_erp,
                        descricao=item.descricao,
                        unidade=item.unidade,
                        quantidade_original=item.quantidade_original,
                        quantidade_nova=nova_qtd,
                        preco_unitario=item.preco_unitario,
                        preco_formatado=item.preco_formatado,
                        subtotal_formatado=format_brl(round(nova_qtd * item.preco_unitario, 2)),
                        estoque_maximo_edicao=item.estoque_maximo_edicao,
                    )
                )
            else:
                novos.append(item)
        self.itens_edicao = novos

    @rx.event
    def incluir_item_na_edicao(self) -> None:
        """Inclui um novo produto da lista no pedido em edição."""
        if not self.produto_add_selecionado:
            return
        codigo = self.produto_add_selecionado.split(" | ", 1)[0].strip()
        alvo = next(
            (p for p in self.produtos_adicionais if p.codigo_erp == codigo),
            None,
        )
        if alvo is None:
            return

        self.itens_edicao = [
            *self.itens_edicao,
            PedidoItemEdit(
                produto_id=alvo.produto_id,
                codigo_erp=alvo.codigo_erp,
                descricao=alvo.descricao,
                unidade=alvo.unidade,
                quantidade_original=0,
                quantidade_nova=1,
                preco_unitario=alvo.preco_unitario,
                preco_formatado=alvo.preco_formatado,
                subtotal_formatado=format_brl(alvo.preco_unitario),
                estoque_maximo_edicao=alvo.estoque_vendavel,
            ),
        ]
        restantes = [p for p in self.produtos_adicionais if p.produto_id != alvo.produto_id]
        self.produtos_adicionais = restantes
        self.produto_add_selecionado = (
            f"{restantes[0].codigo_erp} | {restantes[0].descricao} "
            f"(Disp: {restantes[0].estoque_vendavel} {restantes[0].unidade})"
            if restantes
            else ""
        )

    @rx.event
    async def salvar_edicao(self):
        """Executa validação atômica (status = 'PENDENTE'), ajusta estoque e gera log."""
        auth = await self.get_state(AuthState)
        if not auth.is_authenticated:
            return rx.redirect("/login")

        itens_finais = [i for i in self.itens_edicao if i.quantidade_nova > 0]
        if not itens_finais:
            self.erro_edicao = "O pedido precisa manter pelo menos 1 item com quantidade maior que zero."
            return rx.toast.warning(self.erro_edicao)

        now = datetime.now(timezone.utc)
        self.erro_edicao = ""

        with get_session() as session:
            pedido = session.exec(
                apply_row_lock(select(Pedido).where(Pedido.id == self.pedido_id), session)
            ).first()

            if pedido is None:
                self.modal_edicao_aberto = False
                return rx.toast.error("Pedido não encontrado.")

            # Validação atômica: se operador já baixou no Streamlit, bloqueia!
            if pedido.status != "PENDENTE":
                session.rollback()
                self.modal_edicao_aberto = False
                self.bloqueio_baixado_aberto = True
                self.mensagem_bloqueio_baixado = (
                    f"Alteração bloqueada! O pedido {pedido.numero_pedido} foi baixado pelo operador "
                    "para o ERP RP One durante sua edição. Status atualizado para BAIXADO."
                )
                loja_state = await self.get_state(LojaState)
                await loja_state._carregar_historico_interno(auth.loja_ativa_id)
                return rx.toast.error("Pedido já baixado pelo operador.")

            itens_atuais_db = session.exec(
                select(PedidoItem).where(PedidoItem.pedido_id == pedido.id)
            ).all()
            qtd_atual_map = {pi.produto_id: pi.quantidade for pi in itens_atuais_db}
            nova_qtd_map = {i.produto_id: i.quantidade_nova for i in itens_finais}

            todos_prod_ids = sorted(set(qtd_atual_map.keys()) | set(nova_qtd_map.keys()))
            produtos_locked = session.exec(
                apply_row_lock(
                    select(Produto).where(Produto.id.in_(todos_prod_ids)).order_by(Produto.id),
                    session,
                )
            ).all()
            prod_map = {p.id: p for p in produtos_locked}

            incluidos: list[str] = []
            removidos: list[str] = []
            alterados: list[str] = []
            detalhes_dict: dict[str, list[dict]] = {
                "incluidos": [],
                "removidos": [],
                "alterados": [],
            }

            # Valida delta de estoque antes de aplicar qualquer alteração
            for pid in todos_prod_ids:
                qtd_ant = qtd_atual_map.get(pid, 0)
                qtd_nov = nova_qtd_map.get(pid, 0)
                delta = qtd_nov - qtd_ant
                prod = prod_map.get(pid)
                if prod is None:
                    session.rollback()
                    self.erro_edicao = "Produto não encontrado no cadastro."
                    return rx.toast.error(self.erro_edicao)
                if delta > 0:
                    vendavel = estoque_vendavel(prod.estoque_real)
                    if delta > vendavel:
                        session.rollback()
                        self.erro_edicao = (
                            f"Estoque insuficiente para ampliar {prod.descricao}. "
                            f"Saldo adicional disponível (margem -3): {vendavel} {prod.unidade}."
                        )
                        return rx.toast.error(self.erro_edicao)

            # Atualiza estoque real conforme deltas
            for pid in todos_prod_ids:
                qtd_ant = qtd_atual_map.get(pid, 0)
                qtd_nov = nova_qtd_map.get(pid, 0)
                delta = qtd_nov - qtd_ant
                prod = prod_map[pid]
                if delta != 0:
                    prod.estoque_real -= delta
                    prod.updated_at = now

                if qtd_ant == 0 and qtd_nov > 0:
                    incluidos.append(f"+ {prod.codigo_erp} - {prod.descricao}: {qtd_nov} {prod.unidade}")
                    detalhes_dict["incluidos"].append(
                        {"codigo_erp": prod.codigo_erp, "descricao": prod.descricao, "qtd": qtd_nov}
                    )
                elif qtd_ant > 0 and qtd_nov == 0:
                    removidos.append(f"- {prod.codigo_erp} - {prod.descricao} (era {qtd_ant} {prod.unidade})")
                    detalhes_dict["removidos"].append(
                        {"codigo_erp": prod.codigo_erp, "descricao": prod.descricao, "qtd_anterior": qtd_ant}
                    )
                elif qtd_ant != qtd_nov:
                    alterados.append(
                        f"* {prod.codigo_erp} - {prod.descricao}: {qtd_ant} -> {qtd_nov} {prod.unidade}"
                    )
                    detalhes_dict["alterados"].append(
                        {
                            "codigo_erp": prod.codigo_erp,
                            "descricao": prod.descricao,
                            "de": qtd_ant,
                            "para": qtd_nov,
                        }
                    )

            if not incluidos and not removidos and not alterados:
                session.rollback()
                self.modal_edicao_aberto = False
                return rx.toast.info("Nenhuma alteração realizada no pedido.")

            valor_anterior = float(pedido.valor_total)
            novo_valor_total = round(
                sum(i.quantidade_nova * i.preco_unitario for i in itens_finais), 2
            )

            # UPDATE atômico exigindo status = 'PENDENTE'
            stmt = (
                update(Pedido)
                .where(Pedido.id == pedido.id, Pedido.status == "PENDENTE")
                .values(
                    editado=True,
                    valor_total=novo_valor_total,
                    updated_at=now,
                )
            )
            result = session.exec(stmt)
            if result.rowcount == 0:
                session.rollback()
                self.modal_edicao_aberto = False
                self.bloqueio_baixado_aberto = True
                self.mensagem_bloqueio_baixado = (
                    f"O pedido {pedido.numero_pedido} foi baixado pelo operador antes da gravação. "
                    "A edição foi cancelada."
                )
                loja_state = await self.get_state(LojaState)
                await loja_state._carregar_historico_interno(auth.loja_ativa_id)
                return rx.toast.error("Edição bloqueada: pedido já baixado.")

            for pi in itens_atuais_db:
                session.delete(pi)
            session.flush()

            for item in itens_finais:
                session.add(
                    PedidoItem(
                        pedido_id=pedido.id,
                        produto_id=item.produto_id,
                        codigo_erp=item.codigo_erp,
                        descricao=item.descricao,
                        quantidade=item.quantidade_nova,
                        preco_unitario=item.preco_unitario,
                        subtotal=round(item.quantidade_nova * item.preco_unitario, 2),
                    )
                )

            loja = session.get(Loja, pedido.loja_id)
            loja_txt = f"{loja.codigo_erp} - {loja.nome}" if loja else str(pedido.loja_id)
            resumo_linhas = [
                "=== LOG DE ALTERAÇÃO DE PEDIDO - LOJA MUMIX ===",
                f"Pedido: {pedido.numero_pedido}",
                f"Loja: {loja_txt}",
                f"Data/Hora: {format_dt_br(now)}",
                f"Usuário: {auth.user_name} ({auth.user_email})",
                f"Total Anterior: {format_brl(valor_anterior)} -> Novo Total: {format_brl(novo_valor_total)}",
                "",
            ]
            if incluidos:
                resumo_linhas.append("ITENS INCLUÍDOS:")
                resumo_linhas.extend(incluidos)
                resumo_linhas.append("")
            if removidos:
                resumo_linhas.append("ITENS REMOVIDOS:")
                resumo_linhas.extend(removidos)
                resumo_linhas.append("")
            if alterados:
                resumo_linhas.append("ALTERAÇÕES DE QUANTIDADE:")
                resumo_linhas.extend(alterados)
                resumo_linhas.append("")

            resumo_texto = "\n".join(resumo_linhas).strip()

            session.add(
                PedidoEdicaoLog(
                    pedido_id=pedido.id,
                    usuario_id=auth.user_id,
                    usuario_nome=auth.user_name,
                    resumo_texto=resumo_texto,
                    detalhes_json=json.dumps(detalhes_dict, ensure_ascii=False),
                    created_at=now,
                )
            )
            session.commit()

            self.ultimo_log_texto = resumo_texto
            self.ultimo_log_filename = f"log_{pedido.numero_pedido}.txt"

        self.modal_edicao_aberto = False
        # self.modal_log_aberto = True
        loja_state = await self.get_state(LojaState)
        await loja_state._carregar_historico_interno(auth.loja_ativa_id)
        return rx.toast.success("Pedido atualizado e log gerado!")

    @rx.event
    async def abrir_logs_pedido(self, pedido_id: int, numero_pedido: str):
        """Abre o histórico de logs de edição de um pedido para cópia -ou download-."""
        auth = await self.get_state(AuthState)
        if not auth.is_authenticated:
            return rx.redirect("/login")

        with get_session() as session:
            logs_db = session.exec(
                select(PedidoEdicaoLog)
                .where(PedidoEdicaoLog.pedido_id == pedido_id)
                .order_by(PedidoEdicaoLog.created_at.desc())
            ).all()

            self.logs_pedido = [
                EdicaoLogView(
                    id=log.id,
                    usuario_nome=log.usuario_nome,
                    criado_em_str=format_dt_br(log.created_at),
                    resumo_texto=log.resumo_texto,
                )
                for log in logs_db
            ]
            self.ultimo_log_texto = logs_db[0].resumo_texto if logs_db else ""
            self.ultimo_log_filename = f"log_{numero_pedido}.txt"
            self.modal_log_aberto = True

    @rx.event
    def copiar_log(self):
        """Copia o texto do log de edição para a área de transferência."""
        return [
            rx.set_clipboard(self.ultimo_log_texto),
            rx.toast.success("Log copiado para a área de transferência!"),
        ]

    @rx.event
    def baixar_log_txt(self):
        """Faz download do log de alteração em formato .txt."""
        return rx.download(
            data=self.ultimo_log_texto,
            filename=self.ultimo_log_filename,
            mime_type="text/plain;charset=utf-8",
        )
