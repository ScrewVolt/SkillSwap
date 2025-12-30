from app.extensions import db
from app.models import Notification

def notify(user_id: int, ntype: str, title: str, body: str = "", link: str = ""):
    n = Notification(
        user_id=user_id,
        type=ntype,
        title=title,
        body=body,
        link=link,
        is_read=False,
    )
    db.session.add(n)
    db.session.commit()
