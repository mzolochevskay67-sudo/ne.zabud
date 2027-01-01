"""ne.zabud’ 0.3 — loopback-only browser bridge and local Tk desktop widget."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os,json,secrets,threading,queue,time,webbrowser,sys
from pathlib import Path
from datetime import datetime
import tkinter as tk

HOST='127.0.0.1'
PORT=49327
ORIGIN=f'http://{HOST}:{PORT}'
TOKEN=secrets.token_urlsafe(32)
ROOT=Path(__file__).resolve().parent
FILE=Path.home()/'.ne-zabud-03'/'schedule.json'
events=queue.Queue()
state={'items':[],'enabled':False,'sent':{},'changes':[]}
lock=threading.RLock()

def persist():
    FILE.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    tmp=FILE.with_suffix('.tmp')
    with open(tmp,'w',encoding='utf-8',opener=lambda n,flags:os.open(n,flags,0o600)) as f:
        json.dump(state,f,ensure_ascii=False)
    tmp.replace(FILE)

def accept(data):
    items=data['items']
    if not isinstance(items,list) or type(data['enabled']) is not bool:raise ValueError()
    clean=[]
    for i in items:
        if not (type(i['id']) is int and isinstance(i['name'],str) and isinstance(i['at'],list) and all(type(x) is int for x in i['at'])):raise ValueError()
        datetime.strptime(i['date']+' '+i['time'],'%Y-%m-%d %H:%M')
        clean.append({k:i[k] for k in ('id','name','at','date','time')})
        clean[-1]['done']=bool(i.get('done'))
        clean[-1]['completed']=i.get('completed')
    with lock:
        ack=set(data.get('ack',[]))
        state['changes']=[c for c in state['changes'] if c['key'] not in ack]
        keep={str(i['id']) for i in clean}
        state.update(items=clean,enabled=data['enabled'],sent={k:v for k,v in state['sent'].items() if k in keep})
        persist()
    events.put(None)

def snapshot():
    items={i['id']:dict(i) for i in state['items']}
    for change in state['changes']:
        k=change['id']
        if 'name' in change and k not in items:
            items[k]=dict(id=k,name=change['name'],date=change['date'],time='',at=[])
        if k in items:
            items[k].update(done=change['done'],completed=change['date'] if change['done'] else None)
    return list(items.values())

def change_item(k,done,name=None):
    with lock:
        change=dict(id=k,done=done,date=datetime.now().date().isoformat(),key=secrets.token_hex(12))
        if name:change['name']=name
        state['changes'].append(change)
        try:persist()
        except OSError:
            state['changes'].pop()
            raise

def due(now):
    result=[]
    with lock:
        if not state['enabled']:return []
        for i in snapshot():
            if i.get('done'):continue
            last=max((x for x in i['at'] if now-86400000<x<=now),default=None)
            k=str(i['id'])
            if last and state['sent'].get(k)!=last:
                state['sent'][k]=last
                result.append(i['name'])
        if result:persist()
    return result

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def reply(self,status,body=b''):
        self.send_response(status)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; img-src data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header('Content-Length',str(len(body)))
        self.end_headers();self.wfile.write(body)
    def do_GET(self):
        if self.headers.get('Host')!=f'{HOST}:{PORT}' or self.path!='/':return self.reply(404)
        html=(ROOT/'index.html').read_text(encoding='utf-8')
        self.reply(200,html.replace('<script>',f'<script>window.NZ_DESKTOP="{TOKEN}";',1).encode())
    def do_POST(self):
        if self.headers.get('Origin')!=ORIGIN or self.headers.get('Host')!=f'{HOST}:{PORT}' or self.headers.get('X-NZ')!=TOKEN:return self.reply(403)
        if self.path=='/changes':
            with lock:body=json.dumps(state['changes']).encode()
            return self.reply(200,body)
        if self.path=='/test':events.put('Проверка уведомлений')
        elif self.path=='/schedule':
            try:
                size=int(self.headers['Content-Length'])
                if not 0<size<=5_000_000:raise ValueError()
                accept(json.loads(self.rfile.read(size)))
            except (TypeError,KeyError,ValueError,OSError):return self.reply(400)
        else:return self.reply(404)
        self.reply(204)

wine='#51121A'; milk='#A4B9CE'; cream='#FFFDF9'
def ui():
    root=tk.Tk();root.title('ne.zabud’ · 0.3');root.configure(bg=cream)
    root.geometry('380x520');root.minsize(340,405)
    icon=tk.PhotoImage(file=str(ROOT/'icon.png'));root.iconphoto(True,icon)
    def label(parent,text,bg=cream,size=12,bold=False):
        w=tk.Label(parent,text=text,bg=bg,fg=wine,font=('Arial',size,'bold' if bold else 'normal'),anchor='w',justify='left',padx=15,pady=9,wraplength=300)
        w.pack(fill='x');return w
    header=tk.Frame(root,bg=milk)
    header.pack(fill='x')
    pin=tk.BooleanVar(value=False)
    tk.Checkbutton(header,text='Поверх окон',variable=pin,bg=milk,fg=wine,
                   command=lambda:root.attributes('-topmost',pin.get())).pack(side='right',padx=8)
    label(header,'ne.zabud’',milk,18,True)
    status=label(root,'',cream,10)
    form=tk.Frame(root,bg=cream)
    form.pack(fill='x',padx=14,pady=4)
    entry=tk.Entry(form,font=('Arial',12),fg=wine,bg='white',relief='solid',bd=1)
    entry.pack(side='left',fill='x',expand=True,ipady=6)
    def commit(k,done,name=None):
        try:change_item(k,done,name)
        except OSError:
            status.config(text='Не удалось сохранить изменения')
            return
        if name:entry.delete(0,'end')
        redraw()
    def add(event=None):
        name=entry.get().strip()
        if name:
            if len(name)>240:
                status.config(text='Сократите название до 240 символов')
                return
            commit(time.time_ns()//1000,False,name)
            canvas.yview_moveto(0)
    entry.bind('<Return>',add)
    tk.Button(form,text='+ Сегодня',command=add).pack(side='right',padx=(6,0))
    def launch():webbrowser.open(ORIGIN)
    tk.Button(root,text='Открыть приложение',command=launch,pady=6).pack(side='bottom',fill='x',padx=14,pady=10)
    footer=label(root,'',cream,10)
    footer.pack_configure(side='bottom')
    scroll=tk.Scrollbar(root)
    scroll.pack(side='right',fill='y')
    canvas=tk.Canvas(root,bg=cream,highlightthickness=0,yscrollcommand=scroll.set)
    canvas.pack(fill='both',expand=True)
    scroll.config(command=canvas.yview)
    rows=tk.Frame(canvas,bg=cream)
    frame=canvas.create_window(0,0,anchor='nw',window=rows)
    rows.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.bind('<Configure>',lambda e:canvas.itemconfigure(frame,width=e.width))
    root.bind('<MouseWheel>',lambda e:canvas.yview_scroll(-1 if e.delta>0 else 1,'units'))
    for event,direction in [('<Button-4>',-1),('<Button-5>',1)]:
        root.bind(event,lambda e,d=direction:canvas.yview_scroll(d,'units'))
    def redraw():
        for w in rows.winfo_children():w.destroy()
        today=datetime.now().date().isoformat()
        with lock:
            items=snapshot()
            waiting=bool(state['changes'])
            on=state['enabled']
        active=[i for i in items if not i.get('done')]
        current=[i for i in active if i['date']<=today]
        later=[i for i in active if i['date']>today]
        done=[i for i in items if i.get('completed')==today]
        status.config(text=f'Сегодня и ранее    ·    Готово {len(done)} из {len(done)+len(current)}')
        footer.config(text='Сохранено в виджете · ожидает передачи' if waiting else
                      ('Сигналы включены' if on else 'Сигналы выключены'))
        if not current:label(rows,'На сегодня всё',cream,12,True)
        for title,group in [('',current),('Скоро',later),('Выполнено сегодня',done)]:
            if title and group:label(rows,title,cream,11,True)
            for i in sorted(group,key=lambda i:(i['date'],i['time'])):
                checked=bool(i.get('done'))
                stamp=datetime.strptime(i['date'],'%Y-%m-%d').strftime('%d.%m') if i['date']!=today else ''
                text=i['name']+'   '+stamp+'  '+i['time']
                var=tk.BooleanVar(value=checked)
                row=tk.Checkbutton(rows,text=text,variable=var,anchor='w',justify='left',
                    bg=cream,fg='#75666A' if checked else wine,activebackground=milk,
                    font=('Arial',11,'overstrike' if checked else 'normal'),wraplength=255,
                    command=lambda k=i['id'],v=var:commit(k,v.get()))
                row.pack(fill='x',padx=12,pady=5)
    shown_day=datetime.now().date()
    def popup(text):
        w=tk.Toplevel(root);w.title('ne.zabud’');w.configure(bg=cream)
        w.geometry('340x235');w.attributes('-topmost',True)
        label(w,'ne.zabud’',milk,17,True)
        label(w,text,cream,14,True)
        tk.Button(w,text='Закрыть',command=w.destroy).pack(side='bottom',pady=12)
        w.bell();w.lift()
    def check():
        nonlocal shown_day
        if shown_day!=datetime.now().date():
            shown_day=datetime.now().date()
            redraw()
        try:
            while not events.empty():
                msg=events.get()
                if msg:popup(msg)
                else:redraw()
            for title in due(int(time.time()*1000)):popup(title)
        except OSError:status.config(text='Не удалось сохранить расписание')
        root.after(1000,check)
    redraw();check()
    if '--no-browser' not in sys.argv:root.after(400,launch)
    root.mainloop()

if __name__=='__main__':
    if FILE.exists():state.update(json.loads(FILE.read_text(encoding='utf-8')))
    with ThreadingHTTPServer((HOST,PORT),Handler) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:ui()
        finally:server.shutdown()
