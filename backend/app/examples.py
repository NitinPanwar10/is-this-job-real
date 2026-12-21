"""Made-up reports, so the map isn't empty before real people use it. They're always labelled as examples,
they use phone numbers and websites reserved for fiction, and they never count as evidence against anyone."""
import random
import time

from sqlalchemy import func, select

from . import db, linking

GROUPS = [
    ("task_scam", 9, "Hello, I am {n} from a marketing agency. Like YouTube videos and earn $5 per like, daily salary up to ${m}. Add our receptionist on WhatsApp +1 352 555 01{a:02d} to start your first tasks today."),
    ("fake_check", 7, "Congratulations, you are hired as remote data entry clerk. I am {n}, your supervisor. We will mail you a check of ${m} for your home office. Deposit it and send the balance to our vendor. Questions: hr{a}@staffing-desk.example"),
    ("pay_first", 6, "Dear applicant, {n} from the hiring team. Your offer letter is ready. Please pay the refundable registration fee of ${m} at offers.career-portal.example to confirm your seat before midnight."),
    ("chat_app", 5, "Hi, this is {n}. Your resume was selected for the assistant position, ${m} weekly. Your interview will be by text on Telegram @hiring_desk_{a}. Please message the manager in the next hour."),
    ("reshipping", 4, "Work from home as a package handler. {n} will send you parcels, you put new labels on them and ship them again. ${m} monthly plus bonus. Call 352 555 01{a:02d} for details and the contract."),
    ("bank_login", 3, "Welcome aboard! {n} in payroll here. To set up your direct deposit of ${m}, reply with your online banking login and your bank name today. payroll{a}@team-onboard.example"),
    ("easy_money", 2, "Hi! {n} here, we found your resume online. Work 60 to 90 minutes a day and earn ${m} daily, no experience needed. Reply YES and I will explain everything about the job."),
]
NAMES = ["Anna", "Emily", "Grace", "Linda", "Sofia", "Daniel", "Mark", "Olivia", "Lucas", "Nora"]


def add_examples() -> None:
    with db.transaction("examples") as c:
        if c.execute(select(func.count()).select_from(db.reports).where(db.reports.c.example)).scalar():
            return
    pick = random.Random(7)
    for number, (kind, size, words) in enumerate(GROUPS):
        for i in range(size):
            text = words.format(n=pick.choice(NAMES), m=pick.randint(3, 60) * 10, a=20 + number * 3 + (i % 5 == 4))
            linking.save_report(text, "", kind, None, example=True, created=time.time() - pick.randint(1, 30 * 24) * 3600)
