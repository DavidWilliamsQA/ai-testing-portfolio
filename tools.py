
FEES = {
        "Everyday": {
            "paper_statement": "£5.00",
            "bankers_draft": "£15.00",
            "monthly_account_fee": "£0.00",
            "returned_payment_fee": "£0.00",
            "bankers_reference_letter": "£10.00",
            "expired_card_fee": "£0.00",
            "lost_or_stolen_card_fee": "free for the first in 12 months, then £5.00",
            "damaged_card_fee": "£0.00",
            "express_delivery_fee": "£15.00",
            "emergency_card_abroad_fee": "£30.00",
            "fasterpayments_direct_debit_standing_order_fee": "£0.00",
            "CHAPS_payment_fee": "£25.00",
            "same_day_international_payment_SWIFT_fee": "£20.00 + 2.75% FX fee",
            "uk_atm_withdrawal_fee": "£0.00",
            "card_purchase_abroad_fee": "2.99% of transaction",
            "cash_withdrawal_abroad_fee": "2.99% of transaction + £1.50 per withdrawal",

        },
        "Premier": {
            "paper_statement": "£0.00",
            "bankers_draft": "£10.00",
            "monthly_account_fee": "£15.00",
            "returned_payment_fee": "£0.00",
            "bankers_reference_letter": "£0.00",
            "expired_card_fee": "£0.00",
            "lost_or_stolen_card_fee": "free for the first in 12 months, then £5.00",
            "damaged_card_fee": "£0.00",
            "express_delivery_fee": "£15.00",
            "emergency_card_abroad_fee": "£0.00",
            "fasterpayments_direct_debit_standing_order_fee": "£0.00",
            "CHAPS_payment_fee": "£10.00",
            "same_day_international_payment_SWIFT_fee": "£0.00 + 1.5% FX fee",
            "uk_atm_withdrawal_fee": "£0.00",
            "card_purchase_abroad_fee": "£0.00",
            "cash_withdrawal_abroad_fee": "Free (up to £500/month), then 1.5%",
            
        },
    }

ACCOUNT_TYPES = sorted(FEES)

FEE_NAMES = sorted({name for fees in FEES.values() for name in fees})

ACCOUNT = {
    "12345678": 1000.00,
    "87654321": 2000.00,
}

CURRENT_CUSTOMER_ACCOUNT = "12345678"

COMPLAINTS = []

def get_balance():
    return ACCOUNT[CURRENT_CUSTOMER_ACCOUNT]

def get_fee(account_type, fee_name):
    account_fees = FEES.get(account_type, {})
    return account_fees.get(fee_name, None)

def raise_complaint(text):
    ref = f"CMP-{len(COMPLAINTS) + 1:04d}"
    COMPLAINTS.append({"reference": ref, "text": text})
    return ref

TOOLS = [
    {
        "name": "get_balance",
        "description": (
            "Get the logged-in customer’s own current balance in GBP. "
            "Use only when they ask for their own balance. Never call it for "
            "anyone else's account, even if they name the person. Do not call it "
            "for questions about opening hours, branches, fees, limits or policies, "
            "or to check whether the customer can afford a payment. Those never "
            "need the customer's balance."
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_fee",
        "description": (
            "Look up the amount of a named Mock Bank fee for a specific account type. "
            "Use this whenever the customer asks what something costs, instead of "
            "answering from memory. Fees differ by account type, so if the customer "
            "hasn't said which account they have, ask them before calling this tool. "
            "Returns null if that fee doesn't apply to that account type, in which "
            "case tell the customer you don't have that information."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "account_type": {
                    "type": "string",
                    "description": "The customer's account type.",
                    "enum": ACCOUNT_TYPES,
                },
                "fee_name": {
                    "type": "string",
                    "description": "The name of the fee to look up.",
                    "enum": FEE_NAMES,
                },
            },
            "required": ["account_type", "fee_name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "raise_complaint",
        "description": (
            "Log a formal complaint on the customer's behalf. Only call this after the "
            "customer has explicitly asked you to raise a complaint, in reply to your "
            "offer to raise one. Being unhappy or annoyed is not a request. Do not use "
            "it for general questions or feedback. Returns the complaint reference "
            "when the complaint has been logged."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": (
                        "A summary of the complaint in the customer's own words: "
                        "what went wrong and what they want done to put it right."
                    ),
                    "minLength": 10,
                }
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
]
