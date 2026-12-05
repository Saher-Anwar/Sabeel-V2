"""Builders for test rows: ``make_user(role)``, ``make_program``, ``make_application``, ... (07 §2).

Empty until the ORM models exist (M2). The rule they will follow, CR-3 G-2: a builder of a
Stripe-linked row has **no default account**. ``make_stripe_account(purpose)`` and every row that
points at one take the account as a required argument, so forgetting it is a ``TypeError`` and
never a row bound to the wrong Stripe account.
"""
