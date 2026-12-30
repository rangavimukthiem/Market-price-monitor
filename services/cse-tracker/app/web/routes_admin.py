from fastapi import APIRouter, Depends, Form, Request, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from . import db
from .auth import check_csrf, csrf_token, require_admin

router=APIRouter()
templates=Jinja2Templates(directory="templates")


def page(request,name,user,**context):
    return templates.TemplateResponse(request=request,name=name,context={"user":user,"csrf":csrf_token(request),**context})


@router.get("/admin",response_class=HTMLResponse)
def dashboard(request:Request,user=Depends(require_admin)):
    counts=db.query("SELECT COUNT(*) total, SUM(active=1) active, SUM(tier='free') free, SUM(tier='pro') pro FROM users",one=True) or {}
    queue=db.query("SELECT SUM(status='pending') pending,SUM(status='failed') failed FROM alert_queue",one=True) or {}
    snap=db.query("SELECT MAX(updated_at) latest FROM price_snapshots",one=True) or {}
    try: db.redis_client().ping(); redis_status="Connected"
    except Exception: redis_status="Unavailable"
    return page(request,"admin/dashboard.html",user,kpis=counts,queue=queue,latest=snap.get("latest"),redis_status=redis_status)


@router.get("/admin/users",response_class=HTMLResponse)
def users_page(request:Request,user=Depends(require_admin)):
    rows=db.query("SELECT telegram_id,email,role,active,tier,last_login_at FROM users ORDER BY telegram_id")
    return page(request,"admin/users.html",user,rows=rows)


@router.post("/admin/users/{telegram_id}/toggle-active")
def toggle_active(telegram_id:int,request:Request,csrf:str=Form(...),user=Depends(require_admin)):
    check_csrf(request,csrf)
    row=db.user_by_id(telegram_id)
    if row:
        active=0 if row.get("active",1) else 1
        db.execute("UPDATE users SET active=%s WHERE telegram_id=%s",(active,telegram_id))
        db.audit(user["telegram_id"],"user.toggle_active",telegram_id,{"active":active})
    return RedirectResponse("/admin/users",303)


@router.post("/admin/users/{telegram_id}/set-tier")
def set_tier(telegram_id:int,request:Request,tier:str=Form(...),csrf:str=Form(...),user=Depends(require_admin)):
    check_csrf(request,csrf)
    if tier in {"free","pro"} and db.user_by_id(telegram_id):
        db.execute("UPDATE users SET tier=%s WHERE telegram_id=%s",(tier,telegram_id))
        db.audit(user["telegram_id"],"user.set_tier",telegram_id,{"tier":tier})
    return RedirectResponse("/admin/users",303)


@router.get("/admin/queue",response_class=HTMLResponse)
def queue_page(request:Request,user=Depends(require_admin)):
    rows=db.query("SELECT * FROM alert_queue ORDER BY id DESC LIMIT 300")
    return page(request,"admin/queue.html",user,rows=rows)


@router.post("/admin/queue/{queue_id}/retry")
def retry(queue_id:int,request:Request,csrf:str=Form(...),user=Depends(require_admin)):
    check_csrf(request,csrf)
    db.execute("UPDATE alert_queue SET status='pending' WHERE id=%s AND status='failed'",(queue_id,))
    db.audit(user["telegram_id"],"queue.retry",queue_id)
    return RedirectResponse("/admin/queue",303)


@router.post("/admin/queue/purge-sent")
def purge(request:Request,days:int=Form(30),csrf:str=Form(...),user=Depends(require_admin)):
    check_csrf(request,csrf); days=max(1,min(days,3650))
    db.execute("DELETE FROM alert_queue WHERE status='sent' AND created_at < DATE_SUB(CURRENT_TIMESTAMP, INTERVAL %s DAY)",(days,))
    db.audit(user["telegram_id"],"queue.purge_sent",details={"older_than_days":days})
    return RedirectResponse("/admin/queue",303)


@router.get("/admin/snapshots",response_class=HTMLResponse)
def snapshots(request:Request,q:str=Query("",max_length=40),user=Depends(require_admin)):
    rows=db.query("""SELECT p.symbol,p.last_price,p.pct_change,p.volume,p.updated_at FROM price_snapshots p
      JOIN (SELECT symbol,MAX(updated_at) updated_at FROM price_snapshots GROUP BY symbol) latest
      ON latest.symbol=p.symbol AND latest.updated_at=p.updated_at WHERE p.symbol LIKE %s ORDER BY p.symbol LIMIT 500""",("%"+q.strip()+"%",))
    return page(request,"admin/snapshots.html",user,rows=rows,q=q)
