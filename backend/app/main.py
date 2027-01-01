import os, io, re, calendar
from datetime import date
from decimal import Decimal
from typing import Optional
import pandas as pd
import pdfplumber
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, String, Integer, Numeric, Date, ForeignKey, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker, Session

DATABASE_URL=os.getenv('DATABASE_URL','sqlite:///./financeiro.db')
connect_args={'check_same_thread':False} if DATABASE_URL.startswith('sqlite') else {}
engine=create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal=sessionmaker(bind=engine, autoflush=False, autocommit=False)
class Base(DeclarativeBase): pass
class Card(Base):
    __tablename__='cards'
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(80))
    brand: Mapped[str]=mapped_column(String(30))
    last4: Mapped[str]=mapped_column(String(4), default='')
    credit_limit: Mapped[Decimal]=mapped_column(Numeric(12,2), default=0)
    closing_day: Mapped[int]=mapped_column(Integer, default=1)
    due_day: Mapped[int]=mapped_column(Integer, default=10)
class Expense(Base):
    __tablename__='expenses'
    id: Mapped[int]=mapped_column(primary_key=True)
    description: Mapped[str]=mapped_column(String(180))
    category: Mapped[str]=mapped_column(String(60))
    amount: Mapped[Decimal]=mapped_column(Numeric(12,2)) # total purchase amount
    purchase_date: Mapped[date]=mapped_column(Date)
    card_id: Mapped[int]=mapped_column(ForeignKey('cards.id'))
    installments: Mapped[int]=mapped_column(Integer, default=1)
    card: Mapped[Card]=relationship()
Base.metadata.create_all(engine)
def db():
    s=SessionLocal()
    try: yield s
    finally: s.close()
class CardIn(BaseModel): name:str; brand:str; last4:str=''; credit_limit:float=0; closing_day:int=1; due_day:int=10
class ExpenseIn(BaseModel): description:str; category:str; amount:float=Field(gt=0); purchase_date:date; card_id:int; installments:int=Field(default=1,ge=1,le=48)
app=FastAPI(title='Gestão Financeira API',version='1.0.0')
app.add_middleware(CORSMiddleware,allow_origins=os.getenv('CORS_ORIGINS','http://localhost:5173').split(','),allow_methods=['*'],allow_headers=['*'])
@app.get('/api/health')
def health(): return {'status':'ok'}
@app.get('/api/cards')
def cards(s:Session=Depends(db)):
    return [dict(id=c.id,name=c.name,brand=c.brand,last4=c.last4,credit_limit=float(c.credit_limit),closing_day=c.closing_day,due_day=c.due_day) for c in s.query(Card).order_by(Card.id).all()]
@app.post('/api/cards')
def add_card(x:CardIn,s:Session=Depends(db)):
    if x.brand not in ['Visa','Mastercard']: raise HTTPException(400,'Bandeira deve ser Visa ou Mastercard')
    c=Card(**x.model_dump()); s.add(c); s.commit(); s.refresh(c); return {'id':c.id}
@app.delete('/api/cards/{card_id}')
def delete_card(card_id:int,s:Session=Depends(db)):
    c=s.get(Card,card_id)
    if not c: raise HTTPException(404,'Cartão não encontrado')
    if s.query(Expense).filter_by(card_id=card_id).first(): raise HTTPException(409,'Remova os lançamentos deste cartão antes de excluí-lo')
    s.delete(c); s.commit(); return {'ok':True}
@app.get('/api/expenses')
def expenses(month:Optional[str]=None,s:Session=Depends(db)):
    q=s.query(Expense)
    if month:
        try: y,m=map(int,month.split('-')); start=date(y,m,1); end=date(y,m,calendar.monthrange(y,m)[1])
        except: raise HTTPException(400,'Mês inválido. Use YYYY-MM')
        q=q.filter(Expense.purchase_date>=start,Expense.purchase_date<=end)
    return [dict(id=e.id,description=e.description,category=e.category,amount=float(e.amount),purchase_date=e.purchase_date.isoformat(),card_id=e.card_id,card_name=e.card.name,brand=e.card.brand,installments=e.installments,installment_amount=round(float(e.amount)/e.installments,2)) for e in q.order_by(Expense.purchase_date.desc()).all()]
@app.post('/api/expenses')
def add_expense(x:ExpenseIn,s:Session=Depends(db)):
    if not s.get(Card,x.card_id): raise HTTPException(404,'Cartão não encontrado')
    e=Expense(**x.model_dump()); s.add(e); s.commit(); s.refresh(e); return {'id':e.id}
@app.delete('/api/expenses/{expense_id}')
def delete_expense(expense_id:int,s:Session=Depends(db)):
    e=s.get(Expense,expense_id)
    if not e: raise HTTPException(404,'Lançamento não encontrado')
    s.delete(e); s.commit(); return {'ok':True}
@app.get('/api/dashboard')
def dashboard(month:str,s:Session=Depends(db)):
    try: y,m=map(int,month.split('-')); start=date(y,m,1); end=date(y,m,calendar.monthrange(y,m)[1])
    except: raise HTTPException(400,'Mês inválido')
    rows=s.query(Expense.category,func.sum(Expense.amount/Expense.installments)).filter(Expense.purchase_date<=end).all()
    # For the MVP, category chart uses purchases dated in selected month and installment value.
    selected=s.query(Expense.category,func.sum(Expense.amount/Expense.installments)).filter(Expense.purchase_date>=start,Expense.purchase_date<=end).group_by(Expense.category).all()
    total=sum(float(v or 0) for _,v in selected)
    return {'month':month,'total':round(total,2),'by_category':[{'category':k,'total':round(float(v),2)} for k,v in selected], 'cards':[{'card':c.name,'brand':c.brand,'total':round(sum(float(e.amount)/e.installments for e in s.query(Expense).filter(Expense.card_id==c.id,Expense.purchase_date>=start,Expense.purchase_date<=end).all()),2),'limit':float(c.credit_limit)} for c in s.query(Card).all()]}

def parse_rows(filename,content):
    if filename.lower().endswith(('.xlsx','.xls')):
        df=pd.read_excel(io.BytesIO(content)); return df.fillna('').to_dict(orient='records')
    if filename.lower().endswith('.pdf'):
        with pdfplumber.open(io.BytesIO(content)) as pdf: txt='\n'.join(p.extract_text() or '' for p in pdf.pages)
        # Conservative text extraction: date, description, amount; category/card are assigned by user/default.
        out=[]
        for line in txt.splitlines():
            m=re.search(r'(\d{2}/\d{2}/\d{4})\s+(.+?)\s+(\d+[.,]\d{2})\s*$',line)
            if m: out.append({'data':m.group(1),'descricao':m.group(2),'valor':m.group(3)})
        return out
    raise HTTPException(400,'Envie arquivo PDF, XLS ou XLSX')
@app.post('/api/import/preview')
async def import_preview(file:UploadFile=File(...)):
    content=await file.read()
    try: rows=parse_rows(file.filename or '',content)
    except Exception as ex: raise HTTPException(400,f'Não foi possível ler o arquivo: {ex}')
    return {'filename':file.filename,'count':len(rows),'rows':rows[:500],'note':'Prévia apenas. Revise e cadastre os lançamentos manualmente nesta versão; nenhuma linha é importada automaticamente.'}
