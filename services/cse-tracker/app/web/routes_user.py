import re
from decimal import Decimal

from openpyxl import load_workbook
from fastapi import APIRouter, Depends, Form, Request, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from . import db
from .auth import check_csrf, csrf_token, require_user, verify_password

router = APIRouter()
templates = Jinja2Templates(directory="templates")
DISCLAIMER = "Public market price alerts only; not financial advice."


def page(request, name, **context):
    return templates.TemplateResponse(request=request, name=name, context={"csrf": csrf_token(request), "disclaimer": DISCLAIMER, **context})


@router.get("/", response_class=HTMLResponse)
def home(request: Request):
    if request.session.get("telegram_id"):
        return RedirectResponse("/portfolio", status_code=303)
    return page(request, "login.html", user=None, landing=True)


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return page(request, "login.html", user=None)


@router.post("/login")
def login(request: Request, email: str = Form(...), password: str = Form(...), csrf: str = Form(...)):
    check_csrf(request, csrf)
    user = db.user_by_email(email.strip().lower())
    if not user or not user.get("password_hash") or not user.get("active", 1) or not verify_password(password, user["password_hash"]):
        return page(request, "login.html", user=None, error="Email or password is incorrect.")
    request.session.clear()
    request.session["telegram_id"] = int(user["telegram_id"])
    csrf_token(request)
    db.execute("UPDATE users SET last_login_at=CURRENT_TIMESTAMP WHERE telegram_id=%s", (user["telegram_id"],))
    return RedirectResponse("/portfolio", status_code=303)


@router.post("/logout")
def logout(request: Request, csrf: str = Form(...)):
    check_csrf(request, csrf)
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


@router.get("/portfolio", response_class=HTMLResponse)
def portfolio(request: Request, user=Depends(require_user)):
    items = db.query("""SELECT w.id,w.symbol,w.avg_price,w.qty, p.last_price
        FROM watchlist w LEFT JOIN (SELECT symbol,MAX(updated_at) latest FROM price_snapshots GROUP BY symbol) x ON x.symbol=w.symbol
        LEFT JOIN price_snapshots p ON p.symbol=x.symbol AND p.updated_at=x.latest
        WHERE w.user_telegram_id=%s ORDER BY w.symbol""", (user["telegram_id"],))
    rows=[]; total_value=Decimal("0"); total_cost=Decimal("0")
    for item in items:
        qty=Decimal(str(item.get("qty") or 0)); avg=Decimal(str(item.get("avg_price") or 0)); price=Decimal(str(item.get("last_price") or 0))
        cost=qty*avg; value=qty*price; total_cost+=cost; total_value+=value
        bes=avg/Decimal("0.9776") if avg else Decimal("0")
        rows.append({**item,"cost":cost,"value":value,"pnl":value-cost,"bes":bes,
                     "bes_distance":((price/bes-1)*100 if bes else 0),"concentration":value})
    for row in rows: row["concentration"] = (row["value"]/total_value*100 if total_value else 0)
    return page(request,"portfolio.html",user=user,rows=rows,total_cost=total_cost,total_value=total_value,pnl=total_value-total_cost)


@router.get("/watchlist", response_class=HTMLResponse)
def watchlist(request: Request, user=Depends(require_user)):
    rows=db.query("SELECT id,symbol,avg_price,qty,target_pct,stop_pct,last_alert_state FROM watchlist WHERE user_telegram_id=%s ORDER BY symbol",(user["telegram_id"],))
    return page(request,"watchlist.html",user=user,rows=rows)


@router.post("/watchlist/add")
def add_watch(request: Request, symbol: str=Form(...), avg_price: float=Form(...), qty: float=Form(...), target_pct: float=Form(0), stop_pct: float=Form(0), csrf: str=Form(...), user=Depends(require_user)):
    check_csrf(request,csrf); symbol=symbol.strip().upper()
    if not re.fullmatch(r"[A-Z0-9&._-]{1,24}",symbol) or avg_price<0 or qty<=0: raise HTTPException(422,"Invalid symbol, price, or quantity")
    db.execute("INSERT INTO watchlist (user_telegram_id,symbol,avg_price,qty,target_pct,stop_pct,last_alert_state) VALUES (%s,%s,%s,%s,%s,%s,NULL)", (user["telegram_id"],symbol,avg_price,qty,target_pct,stop_pct))
    return RedirectResponse("/watchlist",303)


@router.post("/watchlist/{item_id}/update")
def update_watch(item_id:int, request:Request, symbol:str=Form(...),avg_price:float=Form(...),qty:float=Form(...),target_pct:float=Form(0),stop_pct:float=Form(0),csrf:str=Form(...),user=Depends(require_user)):
    check_csrf(request,csrf)
    symbol=symbol.strip().upper()
    if not re.fullmatch(r"[A-Z0-9&._-]{1,24}",symbol) or avg_price<0 or qty<=0: raise HTTPException(422,"Invalid symbol, price, or quantity")
    db.execute("UPDATE watchlist SET symbol=%s,avg_price=%s,qty=%s,target_pct=%s,stop_pct=%s,last_alert_state=NULL WHERE id=%s AND user_telegram_id=%s",(symbol,avg_price,qty,target_pct,stop_pct,item_id,user["telegram_id"]))
    return RedirectResponse("/watchlist",303)


@router.post("/watchlist/{item_id}/delete")
def delete_watch(item_id:int,request:Request,csrf:str=Form(...),user=Depends(require_user)):
    check_csrf(request,csrf); db.execute("DELETE FROM watchlist WHERE id=%s AND user_telegram_id=%s",(item_id,user["telegram_id"]))
    return RedirectResponse("/watchlist",303)


@router.get("/import",response_class=HTMLResponse)
def import_page(request:Request,user=Depends(require_user)):
    return page(request,"import.html",user=user)


@router.post("/import",response_class=HTMLResponse)
async def import_portfolio(request:Request,file:UploadFile=File(...),csrf:str=Form(...),user=Depends(require_user)):
    check_csrf(request,csrf)
    if not file.filename.lower().endswith(".xlsx"): raise HTTPException(400,"Upload an .xlsx workbook")
    try:
        workbook=load_workbook(file.file,read_only=True,data_only=True)
        sheet=workbook["Portfolio"]
        headers=[str(v).strip() if v is not None else "" for v in next(sheet.iter_rows(min_row=3,max_row=3,values_only=True))]
        columns={name:headers.index(name) for name in ("Security","Quantity","Avg Price")}
    except Exception as exc: raise HTTPException(400,"Expected sheet Portfolio with Security, Quantity, and Avg Price columns on row 3") from exc
    count=0
    for values in sheet.iter_rows(min_row=4,values_only=True):
        raw_symbol=values[columns["Security"]] if columns["Security"]<len(values) else None
        raw_qty=values[columns["Quantity"]] if columns["Quantity"]<len(values) else None
        raw_avg=values[columns["Avg Price"]] if columns["Avg Price"]<len(values) else None
        symbol=str(raw_symbol or "").strip().upper()
        if not re.fullmatch(r"[A-Z0-9&._-]+\.N\d+",symbol): continue
        try: qty=float(raw_qty); avg=float(raw_avg)
        except (ValueError,TypeError): continue
        if qty<=0 or avg<0: continue
        db.execute("INSERT INTO watchlist (user_telegram_id,symbol,avg_price,qty,target_pct,stop_pct,last_alert_state) VALUES (%s,%s,%s,%s,0,0,NULL) ON DUPLICATE KEY UPDATE avg_price=VALUES(avg_price),qty=VALUES(qty),last_alert_state=NULL",(user["telegram_id"],symbol,avg,qty))
        count+=1
    workbook.close()
    return page(request,"import.html",user=user,message=f"Imported or updated {count} rows.")
