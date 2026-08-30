"""Streamlit interface for the E-commerce Support Agent."""
from __future__ import annotations

import os
import time

import httpx
import streamlit as st

API_BASE = os.getenv("STREAMLIT_API_BASE", "http://localhost:8000")


def get_api_key() -> str:
    try:
        return st.secrets.get("API_KEY", os.getenv("API_KEY", ""))
    except Exception:
        return os.getenv("API_KEY", "")


def api_headers() -> dict:
    return {"X-API-Key": get_api_key(), "Content-Type": "application/json"}


# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="🛒 Suporte E-commerce — Agente IA",
    page_icon="🛒",
    layout="wide",
)

st.title("🛒 Agente de Suporte Técnico — E-commerce")
st.caption("Sistema agêntico com LangGraph · RAG · Aprovação Humana · Observabilidade")

# ── Sidebar: configuration ────────────────────────────────────────────────────
with st.sidebar:
    st.header("⚙️ Configuração")
    customer_id = st.text_input("Customer ID", value="CUST-001", key="customer_id")
    order_id = st.text_input("Order ID (opcional)", placeholder="ORD-A1B2C3D4", key="order_id")
    session_id = st.text_input("Session ID (opcional)", key="session_id")

    st.divider()
    st.subheader("🔍 Health Check")
    if st.button("Verificar API"):
        try:
            r = httpx.get(f"{API_BASE}/health", timeout=5)
            if r.status_code == 200:
                data = r.json()
                st.success(f"✅ API online — uptime: {data.get('uptime_seconds', '?')}s")
            else:
                st.error(f"⚠️ API degradada: {r.json()}")
        except Exception as exc:
            st.error(f"❌ API indisponível: {exc}")

# ── Session state ─────────────────────────────────────────────────────────────
if "tickets" not in st.session_state:
    st.session_state.tickets = []
if "current_ticket" not in st.session_state:
    st.session_state.current_ticket = None

# ── Main columns ──────────────────────────────────────────────────────────────
col_input, col_response = st.columns([1, 1])

with col_input:
    st.subheader("📨 Novo Ticket")
    with st.form("ticket_form", clear_on_submit=True):
        message = st.text_area(
            "Mensagem do cliente",
            placeholder="Ex: Quero cancelar meu pedido ORD-A1B2C3D4...",
            height=120,
            key="message_input",
        )
        submitted = st.form_submit_button("📤 Enviar Ticket", type="primary")

    if submitted and message.strip():
        with st.spinner("Processando ticket..."):
            payload = {
                "customer_id": customer_id,
                "message": message,
                "order_id": order_id.strip() or None,
                "session_id": session_id.strip() or None,
            }
            try:
                resp = httpx.post(
                    f"{API_BASE}/tickets",
                    json=payload,
                    headers=api_headers(),
                    timeout=60,
                )
                if resp.status_code == 201:
                    ticket_data = resp.json()
                    st.session_state.current_ticket = ticket_data
                    st.session_state.tickets.insert(0, ticket_data)
                    st.success(f"✅ Ticket criado: **{ticket_data['ticket_id']}**")
                else:
                    st.error(f"Erro ao criar ticket: {resp.text}")
            except Exception as exc:
                st.error(f"Erro de conexão: {exc}")

with col_response:
    st.subheader("🤖 Resposta do Agente")

    ticket = st.session_state.current_ticket
    if ticket:
        ticket_id = ticket["ticket_id"]

        # Poll current status
        try:
            status_resp = httpx.get(
                f"{API_BASE}/tickets/{ticket_id}",
                headers=api_headers(),
                timeout=10,
            )
            if status_resp.status_code == 200:
                ticket = status_resp.json()
                st.session_state.current_ticket = ticket
        except Exception:
            pass

        # Status badge
        status_colors = {
            "processing": "🔄",
            "awaiting_approval": "⏳",
            "completed": "✅",
            "blocked": "🚫",
        }
        icon = status_colors.get(ticket.get("status", ""), "❓")
        st.info(f"{icon} **Status:** `{ticket.get('status', '?')}` | Ticket: `{ticket_id}`")

        if ticket.get("category"):
            col_a, col_b = st.columns(2)
            col_a.metric("Categoria", ticket["category"])
            if ticket.get("intent"):
                col_b.metric("Intenção", ticket["intent"][:30] + "..." if len(ticket.get("intent", "")) > 30 else ticket.get("intent", ""))

        if ticket.get("security_flags"):
            st.error("🚨 **Ameaça de segurança detectada** — solicitação bloqueada.")

        if ticket.get("response"):
            st.success(f"💬 **{ticket['response']}**")

        # ── Human Approval Panel ──────────────────────────────────────────────
        if ticket.get("status") == "awaiting_approval":
            st.divider()
            st.subheader("⚠️ Aprovação Humana Necessária")
            st.warning(
                "Esta ação é irreversível e requer aprovação antes de ser executada. "
                "Analise os dados do pedido antes de decidir."
            )

            with st.form("approval_form"):
                approver_id = st.text_input("Seu ID de aprovador", placeholder="APPROVER-001")
                notes = st.text_input("Observações (opcional)")
                col1, col2 = st.columns(2)
                approve_btn = col1.form_submit_button("✅ Aprovar", type="primary")
                reject_btn = col2.form_submit_button("❌ Rejeitar")

                if approve_btn and approver_id:
                    _submit_approval(ticket_id, "approved", approver_id, notes)
                elif reject_btn and approver_id:
                    _submit_approval(ticket_id, "rejected", approver_id, notes)
                elif (approve_btn or reject_btn) and not approver_id:
                    st.error("Informe seu ID de aprovador.")
    else:
        st.info("Envie um ticket para ver a resposta do agente.")


def _submit_approval(ticket_id: str, decision: str, approver_id: str, notes: str) -> None:
    with st.spinner(f"Processando decisão: {decision}..."):
        try:
            resp = httpx.post(
                f"{API_BASE}/tickets/{ticket_id}/approve",
                json={"decision": decision, "approver_id": approver_id, "notes": notes},
                headers=api_headers(),
                timeout=60,
            )
            if resp.status_code == 200:
                st.success(f"✅ Aprovação registrada: **{decision}**")
                time.sleep(1)
                st.rerun()
            else:
                st.error(f"Erro: {resp.text}")
        except Exception as exc:
            st.error(f"Erro de conexão: {exc}")


# ── Session history ───────────────────────────────────────────────────────────
st.divider()
st.subheader("📋 Histórico de Tickets")

if st.session_state.tickets:
    for t in st.session_state.tickets[:10]:
        icon = status_colors.get(t.get("status", ""), "❓")
        if st.button(
            f"{icon} `{t['ticket_id']}` — {t.get('category', '?')} — {t.get('status', '?')}",
            key=t["ticket_id"],
        ):
            st.session_state.current_ticket = t
            st.rerun()
else:
    st.info("Nenhum ticket na sessão atual.")

# ── Audit trail / logs ────────────────────────────────────────────────────────
if ticket and ticket.get("audit_trail"):
    st.divider()
    st.subheader("🔍 Logs de Auditoria")
    with st.expander("Ver logs em tempo real", expanded=False):
        for entry in ticket["audit_trail"]:
            ts = entry.get("timestamp", "")[-8:]  # HH:MM:SS
            node = entry.get("node_name", "?")
            outcome = entry.get("outcome", "?")
            ms = entry.get("duration_ms")
            ms_str = f" ({ms:.0f}ms)" if ms else ""
            st.text(f"{ts} [{node}] → {outcome}{ms_str}")
