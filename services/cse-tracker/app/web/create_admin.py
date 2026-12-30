"""Create/promote an administrator using an interactive password prompt."""
import argparse
import getpass

from . import db
from .auth import hash_password


def main():
    parser=argparse.ArgumentParser(description="Create or promote a CSE portal admin")
    parser.add_argument("telegram_id",type=int)
    parser.add_argument("--email",required=True)
    args=parser.parse_args()
    password=getpass.getpass("New admin password (12+ characters): ")
    if password!=getpass.getpass("Confirm password: "):
        parser.error("Passwords do not match")
    hashed=hash_password(password)
    existing=db.user_by_id(args.telegram_id)
    if existing:
        db.execute("UPDATE users SET email=%s,password_hash=%s,role='admin' WHERE telegram_id=%s",(args.email.strip().lower(),hashed,args.telegram_id))
    else:
        db.execute("INSERT INTO users (telegram_id,email,password_hash,role,active,tier) VALUES (%s,%s,%s,'admin',1,'free')",(args.telegram_id,args.email.strip().lower(),hashed))
    print("Administrator account created/promoted.")


if __name__=="__main__": main()
