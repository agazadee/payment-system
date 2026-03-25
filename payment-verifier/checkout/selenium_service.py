import logging
from django.conf import settings
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from checkout.models import Transaction

logger = logging.getLogger(__name__)


def run_chcget_invoice_flow(transaction_id: int):
    """
    Selenium flow:
    - Login
    - Create invoice
    - Extract account number
    - Save to DB (account_code)
    """

    username = settings.CHCGET_USERNAME
    password = settings.CHCGET_PASSWORD

    if not username or not password:
        logger.warning("CHCGET credentials missing. tx=%s", transaction_id)
        return None

    options = Options()
    if getattr(settings, "CHCGET_HEADLESS", True):
        options.add_argument("--headless=new")

    options.add_argument("--window-size=1440,900")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    driver = None

    try:
        tx = Transaction.objects.get(id=transaction_id)

        driver = webdriver.Chrome(options=options)
        wait = WebDriverWait(driver, 20)

        # --- LOGIN ---
        driver.get("https://chcget.net/")
        wait.until(EC.presence_of_element_located((By.NAME, "username"))).send_keys(username)
        wait.until(EC.presence_of_element_located((By.NAME, "password"))).send_keys(password)

        driver.find_element(By.CSS_SELECTOR, "input[type='submit']").click()

        # --- INVOICE PAGE ---
        driver.get("https://chcget.net/invoice/list")
        create_btn = wait.until(
            EC.element_to_be_clickable((By.XPATH, "//span[contains(text(),'Create a new invoice')]"))
        )
        create_btn.click()

        # --- AMOUNT ---
        amount_input = wait.until(EC.presence_of_element_located((By.ID, "amount")))
        amount_input.clear()
        amount_input.send_keys(str(tx.amount))

        # --- SAVE ---
        wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "input[name='save']"))).click()

        # --- ACCOUNT NUMBER ---
        account_number = wait.until(EC.presence_of_element_located((By.XPATH, "//strong"))).text.strip()

        # --- SAVE TO DB ---
        tx.account_code = account_number
        tx.save(update_fields=["account_code"])

        logger.info("Invoice created tx=%s account=%s", transaction_id, account_number)

        return account_number

    except Exception:
        logger.exception("Selenium flow failed tx=%s", transaction_id)
        return None

    finally:
        if driver:
            driver.quit()