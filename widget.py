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
state={'items':[],'enabled':False,'sent':{}}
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
    with lock:
        keep={str(i['id']) for i in clean}
        state.update(items=clean,enabled=data['enabled'],sent={k:v for k,v in state['sent'].items() if k in keep})
        persist()
    events.put(None)

def due(now):
    result=[]
    with lock:
        if not state['enabled']:return []
        for i in state['items']:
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
    root.geometry('350x435');root.minsize(310,380)
    icon=tk.PhotoImage(file=str(ROOT/'icon.png'));root.iconphoto(True,icon)
    def label(parent,text,bg=cream,size=12,bold=False):
        w=tk.Label(parent,text=text,bg=bg,fg=wine,font=('Arial',size,'bold' if bold else 'normal'),anchor='w',justify='left',padx=15,pady=9,wraplength=300)
        w.pack(fill='x');return w
    label(root,'ne.zabud’',milk,19,True)
    status=label(root,'',cream,10)
    rows=tk.Frame(root,bg=cream);rows.pack(fill='both',expand=True)
    def launch():webbrowser.open(ORIGIN)
    tk.Button(root,text='Открыть список',command=launch,highlightthickness=0,pady=7).pack(fill='x',padx=10,pady=10)
    def redraw():
        for w in rows.winfo_children():w.destroy()
        with lock:
            items=sorted(state['items'],key=lambda x:(x['date'],x['time']))
            on=state['enabled']
        status.config(text=('Сигналы включены' if on else 'Сигналы выключены')+'  ·  '+str(len(items))+' дел')
        if not items:label(rows,'Создайте своё напоминание в браузере. Примеры сюда не попадают.')
        for i in items[:4]:
            label(rows,datetime.strptime(i['date'],'%Y-%m-%d').strftime('%d.%m')+'   '+i['time']+'   '+i['name'][:38],cream,11)
    def popup(text):
        w=tk.Toplevel(root);w.title('ne.zabud’');w.configure(bg=cream)
        w.geometry('340x235');w.attributes('-topmost',True)
        label(w,'ne.zabud’',milk,17,True)
        label(w,text,cream,14,True)
        tk.Button(w,text='Закрыть',command=w.destroy).pack(side='bottom',pady=12)
        w.bell();w.lift()
    def check():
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
