from services.account import debit
from services.customer import customer_status

def submit_payment():
    if customer_status():
        return debit()
    return False
