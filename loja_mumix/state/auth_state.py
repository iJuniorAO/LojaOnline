"""Estado de autenticação, vínculo multi-loja e controle de loja ativa."""

import asyncio

import reflex as rx
from sqlmodel import select

from loja_mumix.database import get_session, is_local_sqlite, verify_password
from loja_mumix.models import LoginLoja, Loja, Perfil, Usuario
from loja_mumix.schemas import LojaInfo
from loja_mumix.supabase_auth import autenticar_supabase


class AuthState(rx.State):
    """Gerencia sessão do usuário autenticado e troca rápida de loja."""

    is_authenticated: bool = False
    user_id: str = ""
    user_name: str = ""
    user_email: str = ""
    user_role: str = ""

    lojas: list[LojaInfo] = []
    loja_ativa_id: int = 0
    loja_ativa_nome: str = ""
    loja_ativa_codigo: str = ""

    login_email: str = ""
    login_password: str = ""
    login_error: str = ""

    @rx.var
    def is_local_mode(self) -> bool:
        """Indica se o sistema está operando no SQLite local de testes."""
        return is_local_sqlite()

    @rx.var
    def has_multiple_lojas(self) -> bool:
        """Retorna True quando o usuário gerencia mais de uma loja."""
        return len(self.lojas) > 1

    @rx.var
    def lojas_opcoes(self) -> list[str]:
        """Opções formatadas para o seletor rápido de loja no cabeçalho."""
        return [f"{loja.codigo_erp} - {loja.nome}" for loja in self.lojas]

    @rx.var
    def loja_ativa_label(self) -> str:
        """Label atualmente selecionada no seletor de loja."""
        if not self.loja_ativa_id:
            return ""
        return f"{self.loja_ativa_codigo} - {self.loja_ativa_nome}"

    @rx.event
    def set_login_email(self, value: str) -> None:
        self.login_email = value
        self.login_error = ""

    @rx.event
    def set_login_password(self, value: str) -> None:
        self.login_password = value
        self.login_error = ""

    @rx.event
    def preencher_demo_multi(self) -> None:
        """Preenche credenciais de demonstração multi-loja (apenas modo local)."""
        if not is_local_sqlite():
            return
        self.login_email = "comprador@mumix.com.br"
        self.login_password = "123456"
        self.login_error = ""

    @rx.event
    def preencher_demo_filial(self) -> None:
        """Preenche credenciais de demonstração loja única (apenas modo local)."""
        if not is_local_sqlite():
            return
        self.login_email = "filial@mumix.com.br"
        self.login_password = "123456"
        self.login_error = ""

    @rx.event
    async def fazer_login(self, _form_data: dict | None = None):
        """Autentica usuário (Supabase Auth em produção ou SQLite local) e valida public.perfis."""
        email = self.login_email.strip().lower()
        password = self.login_password

        if not email or not password:
            self.login_error = "Informe seu e-mail e senha."
            return

        if is_local_sqlite():
            with get_session() as session:
                usuario = session.exec(
                    select(Usuario).where(
                        Usuario.email == email,
                        Usuario.ativo == True,  # noqa: E712
                    )
                ).first()

                if usuario is None or not verify_password(password, usuario.senha_hash):
                    self.login_error = "E-mail ou senha inválidos."
                    return

                user_uuid = str(usuario.auth_user_id)
                auth_email = usuario.email
        else:
            auth_res = await asyncio.to_thread(autenticar_supabase, email, password)
            if not auth_res.ok:
                self.login_error = auth_res.error_message
                return
            user_uuid = auth_res.user_id
            auth_email = auth_res.email or email

        with get_session() as session:
            perfil = session.exec(
                select(Perfil).where(Perfil.user_id == user_uuid)
            ).first()

            if perfil is None:
                self.login_error = (
                    "Perfil de acesso não encontrado. Contate o administrador."
                )
                return

            status = (perfil.status or "").strip().lower()
            role = (perfil.role or "").strip().lower()

            if status == "pendente":
                self.login_error = (
                    "Seu cadastro está pendente de aprovação. Contate o administrador."
                )
                return

            if status != "ativo":
                self.login_error = (
                    "Seu perfil está inativo ou bloqueado. Contate o administrador."
                )
                return

            if role not in ("cliente", "adm"):
                self.login_error = (
                    "Seu perfil não possui permissão para acessar este portal."
                )
                return

            lojas_db = session.exec(
                select(Loja)
                .join(LoginLoja, LoginLoja.loja_id == Loja.id)
                .where(
                    LoginLoja.login_id == user_uuid,
                    Loja.ativo == True,  # noqa: E712
                )
                .order_by(Loja.codigo_erp)
            ).all()

            if not lojas_db:
                self.login_error = (
                    "Nenhuma loja ativa vinculada a este usuário. Contate o administrador."
                )
                return

            self.lojas = [
                LojaInfo(
                    id=loja.id,
                    codigo_erp=loja.codigo_erp,
                    nome=loja.nome,
                    cnpj=loja.cnpj or "",
                )
                for loja in lojas_db
            ]
            primeira = self.lojas[0]
            self.user_id = user_uuid
            self.user_name = (perfil.nome or "").strip() or auth_email
            self.user_email = auth_email
            self.user_role = role
            self.loja_ativa_id = primeira.id
            self.loja_ativa_nome = primeira.nome
            self.loja_ativa_codigo = primeira.codigo_erp
            self.is_authenticated = True
            self.login_password = ""
            self.login_error = ""

        return rx.redirect("/catalogo")

    @rx.event
    def sair(self):
        """Encerra a sessão atual e retorna à tela de login."""
        self.is_authenticated = False
        self.user_id = ""
        self.user_name = ""
        self.user_email = ""
        self.user_role = ""
        self.lojas = []
        self.loja_ativa_id = 0
        self.loja_ativa_nome = ""
        self.loja_ativa_codigo = ""
        self.login_password = ""
        self.login_error = ""
        return rx.redirect("/login")

    @rx.event
    def verificar_autenticacao(self):
        """Redireciona para /login caso o usuário não esteja autenticado."""
        if not self.is_authenticated:
            return rx.redirect("/login")

    @rx.event
    def redirecionar_se_autenticado(self):
        """Redireciona de /login para /catalogo quando já autenticado."""
        if self.is_authenticated:
            return rx.redirect("/catalogo")

    @rx.event
    async def trocar_loja(self, label_selecionada: str):
        """Alterna rapidamente a loja ativa do cliente multi-loja e recarrega os dados."""
        for loja in self.lojas:
            label = f"{loja.codigo_erp} - {loja.nome}"
            if label == label_selecionada:
                self.loja_ativa_id = loja.id
                self.loja_ativa_nome = loja.nome
                self.loja_ativa_codigo = loja.codigo_erp
                break

        from loja_mumix.state.loja_state import LojaState
        from loja_mumix.state.edicao_state import EdicaoState

        loja_state = await self.get_state(LojaState)
        edicao_state = await self.get_state(EdicaoState)
        edicao_state.fechar_modal_edicao()
        await loja_state.recarregar_tudo()
        return rx.toast.info(f"Loja ativa alterada para: {self.loja_ativa_nome}")
