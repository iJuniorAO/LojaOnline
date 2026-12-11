"""Entrypoint da aplicação Reflex Loja Mumix e registro das páginas."""

import reflex as rx

from loja_mumix.pages.catalogo import catalogo_page
from loja_mumix.pages.login import login_page
from loja_mumix.pages.meus_pedidos import meus_pedidos_page
from loja_mumix.state.auth_state import AuthState
from loja_mumix.state.loja_state import LojaState

app = rx.App()

app.add_page(
    login_page,
    route="/",
    title="Loja Mumix | Portal B2B",
    on_load=AuthState.redirecionar_se_autenticado,
)
app.add_page(
    login_page,
    route="/login",
    title="Login | Loja Mumix",
    on_load=AuthState.redirecionar_se_autenticado,
)
app.add_page(
    catalogo_page,
    route="/catalogo",
    title="Catálogo | Loja Mumix",
    on_load=LojaState.ao_abrir_catalogo,
)
app.add_page(
    meus_pedidos_page,
    route="/meus-pedidos",
    title="Meus Pedidos | Loja Mumix",
    on_load=LojaState.ao_abrir_pedidos,
)
