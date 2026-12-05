"""Lambda handler for the HTTP API and the Stripe event receiver (06 §3).

The app is built at import, so SnapStart snapshots it; the engine and the clients are created
lazily.
"""

from mangum import Mangum

from app.main import create_app

handler = Mangum(create_app(), lifespan="off")
