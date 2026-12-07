"""Optional, explicit fictional logs for an EXISTING test account. Never runs on startup."""
import argparse
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from uuid import uuid4
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.main import Base, User, ProgressLog, engine

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--email', required=True, help='An existing disposable test account email')
parser.add_argument('--confirm-test-data', action='store_true')
args=parser.parse_args()
if not args.confirm_test_data: parser.error('Use --confirm-test-data only for a disposable test account')
Base.metadata.create_all(engine)
with Session(engine) as db:
    user=db.scalar(select(User).where(User.email==args.email.strip().lower()).with_for_update())
    if not user: parser.error('Test account not found. Register a separate test account first.')
    existing=set(db.scalars(select(ProgressLog.logged_on).where(ProgressLog.user_id==user.id)).all())
    today=datetime.now(ZoneInfo('Asia/Singapore')).date()
    added=0
    for index in range(14):
        day=today-timedelta(days=13-index)
        if day in existing: continue  # Never overwrite existing records.
        db.add(ProgressLog(id=str(uuid4()),user_id=user.id,logged_on=day,
            weight_kg=round(80-index*0.05,2),sleep_hours=round(6.5+(index%4)*0.3,1),
            steps=4500+index*160,active_minutes=20+(index%5)*5,stress_level=6-index%3,source='demo'))
        added+=1
    db.commit()
print(f'Added {added} fictional, explicitly labelled demo records. Existing records were preserved.')
