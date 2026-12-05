"""PDF receipts for wallet operations (bill, top-up, transfer, deposit, jar...). Simulated payments: demo document."""
import hashlib
import hmac
import io

from fpdf import FPDF
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Bill, Card, User, Wallet, WalletTransaction
from app.services.cards import qr_png

KIND = {"bill": "Paiement de facture", "topup": "Recharge telephonique", "transfer_out": "Transfert envoye",
        "transfer_in": "Transfert recu", "sale_credit": "Vente de matieres recyclables", "deposit": "Depot cash au point",
        "withdraw": "Retrait cash", "savings_in": "Versement Cha9a9a (epargne)", "savings_out": "Ouverture Cha9a9a",
        "fee": "Frais", "insurance": "Micro-assurance", "recharge": "Recharge wallet point",
        "cash_in": "Depot collecteur (point)", "cash_out": "Retrait collecteur (point)", "sale_payout": "Paiement vente"}


def _latin(s: str) -> str:
    """Core PDF fonts are latin-1: replace the few characters they cannot draw."""
    s = (s or "").replace("—", "-").replace("–", "-").replace("−", "-").replace("’", "'").replace("…", "...")
    return s.encode("latin-1", "replace").decode("latin-1")


def verify_code(tx: WalletTransaction) -> str:
    msg = f"{tx.id}:{tx.wallet_id}:{tx.amount_millimes}:{tx.created_at:%Y%m%d%H%M%S}".encode()
    return hmac.new(settings.secret_key.encode(), msg, hashlib.sha256).hexdigest()[:10].upper()


def balance_after(db: Session, wallet: Wallet, tx: WalletTransaction) -> int:
    rows = db.scalars(select(WalletTransaction).where(WalletTransaction.wallet_id == wallet.id)
                      .order_by(WalletTransaction.created_at.desc(), WalletTransaction.id.desc())).all()
    run = wallet.balance_millimes
    for t in rows:
        if t.id == tx.id:
            return run
        run -= t.amount_millimes
    return run


def dt(m: int) -> str:
    return f"{m / 1000:,.3f} DT".replace(",", " ")


def transaction_pdf(db: Session, user: User, tx: WalletTransaction) -> bytes:
    wallet = db.get(Wallet, tx.wallet_id)
    card = db.scalar(select(Card).where(Card.user_id == user.id, Card.active.is_(True)))
    bill = db.get(Bill, tx.ref_id) if tx.ref_type == "bill" and tx.ref_id else None
    fee = None
    if tx.type == "transfer_out":
        fee = db.scalar(select(WalletTransaction).where(WalletTransaction.wallet_id == wallet.id,
                                                        WalletTransaction.type == "fee",
                                                        WalletTransaction.id == tx.id + 1))
    code = verify_code(tx)
    number = f"REC-{tx.created_at:%Y%m%d}-{tx.id:06d}"

    pdf = FPDF(format="A5")
    pdf.set_auto_page_break(False)
    pdf.add_page()
    W = pdf.w - 20
    # header band
    pdf.set_fill_color(15, 107, 58)
    pdf.rect(0, 0, pdf.w, 30, "F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_xy(10, 8)
    pdf.set_font("Helvetica", "B", 20)
    pdf.cell(W / 2, 9, "Raskl")
    pdf.set_font("Helvetica", "", 9)
    pdf.set_xy(10, 18)
    pdf.cell(W / 2, 5, _latin("Wallet niveau 1 - recu de paiement"))
    pdf.set_xy(10 + W / 2, 9)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(W / 2, 5, number, align="R")
    pdf.set_xy(10 + W / 2, 15)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(W / 2, 5, tx.created_at.strftime("%d/%m/%Y a %H:%M"), align="R")

    pdf.set_text_color(19, 38, 27)
    pdf.set_xy(10, 38)
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(W, 7, _latin(KIND.get(tx.type, tx.type)))
    # status chip
    pdf.set_xy(10, 47)
    pdf.set_fill_color(221, 242, 228)
    pdf.set_text_color(15, 107, 58)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(28, 6, "PAYE  OK", fill=True, align="C")

    def row(label, value, bold=False, y=None):
        pdf.set_x(10)
        pdf.set_text_color(91, 107, 96)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(W * 0.45, 7, _latin(label))
        pdf.set_text_color(19, 38, 27)
        pdf.set_font("Helvetica", "B" if bold else "", 10)
        pdf.cell(W * 0.55, 7, _latin(value), align="R", new_x="LMARGIN", new_y="NEXT")

    pdf.set_y(58)
    row("Client", user.full_name)
    if card:
        row("Carte Raskl", card.code)
    if user.phone:
        row("Telephone", f"+216 {user.phone}")
    row("Operation", tx.label)
    if bill:
        row("Fournisseur", bill.provider)
        row("Reference facture", bill.ref)
    pdf.ln(2)
    pdf.set_draw_color(230, 240, 233)
    pdf.line(10, pdf.get_y(), 10 + W, pdf.get_y())
    pdf.ln(3)
    row("Montant", dt(abs(tx.amount_millimes)), bold=True)
    if fee:
        row("Frais (1 %)", dt(abs(fee.amount_millimes)))
        row("Total debite", dt(abs(tx.amount_millimes) + abs(fee.amount_millimes)), bold=True)
    row("Solde apres operation", dt(balance_after(db, wallet, fee or tx)))
    row("Reference transaction", f"TX{tx.id:06d}")

    # QR + verification
    qr = io.BytesIO(qr_png(f"RASKL-RECU:{number}:{code}", 6))
    y = pdf.get_y() + 6
    pdf.image(qr, x=10, y=y, w=32, h=32)
    pdf.set_xy(46, y + 4)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(W - 36, 6, f"Code de verification: {code}")
    pdf.set_xy(46, y + 11)
    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(91, 107, 96)
    pdf.multi_cell(W - 36, 4.2, _latin("Scannez le QR ou saisissez le code pour verifier ce recu aupres de Raskl. "
                                       "Ce recu sert de preuve de paiement et de revenu (historique wallet)."))
    pdf.set_xy(10, pdf.h - 16)
    pdf.set_font("Helvetica", "I", 7.5)
    pdf.multi_cell(W, 3.6, _latin("Document de demonstration (hackathon FINALL) - paiement simule, aucun argent reel. "
                                  "Raskl - raskl.tn - 71 000 000"), align="C")
    return bytes(pdf.output())
