"""PhotoPair Archive. Local catalog and conservative duplicate review."""
import os
import hashlib
import sqlite3
import threading
import queue
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageOps, ImageTk
import numpy as np
import cv2

RULES = {
    'Маммопластика': ('маммо','мамопл','груд','breast','mammo'),
    'Абдоминопластика': ('абдом','живот','abdom','tummy'),
    'Блефаропластика': ('блефар','веки','веко','bleph','eyelid'),
    'Фейслифтинг': ('фейсл','фейс лифт','подтяжка лица','facelift','face lift','smas','смас'),
    'Отопластика': ('отопл','уши','ушн','otopl'),
    'Ринопластика': ('риноп','рино ','нос ','rhin','nose'),
    'Липосакция': ('липос','lipos'),
    'Реконструкция': ('реконстр','reconstr'),
}
UNKNOWN='Без категории'
CATS=[*RULES,UNKNOWN]
STAGES=['Не указан','До операции','После операции','1 месяц','3 месяца','6 месяцев','1 год','Другой срок']
MODES=['Все фотографии','Точные копии','Похожие кадры','Одинаковые имена и размер, разное содержимое']
BIN='.PhotoPair-quarantine'
FORMATS={'.jpg','.jpeg','.png','.webp','.tif','.tiff','.bmp'}
BLOCK=1024*1024

def category(rel):
    text=' '+str(rel).casefold().replace('_',' ').replace('-',' ').replace('.',' ')+' '
    hits=[c for c,words in RULES.items() if any(w in text for w in words)]
    return hits[0] if len(hits)==1 else UNKNOWN

def digest(path):
    h=hashlib.sha256()
    with open(path,'rb') as src:
        for chunk in iter(lambda:src.read(BLOCK),b''):
            h.update(chunk)
    return h.hexdigest()

def equal(a,b):
    with open(a,'rb') as x, open(b,'rb') as y:
        while True:
            block=x.read(BLOCK)
            if block!=y.read(BLOCK):return False
            if not block:return True

def visual(im):
    small=np.float32(im.convert('L').resize((32,32),Image.Resampling.LANCZOS))
    coeff=cv2.dct(small)[:8,:8].flatten()[1:]
    return sum(1<<i for i,v in enumerate(coeff) if v>np.median(coeff))

@dataclass(eq=False)
class Photo:
    path:Path
    size:int
    sha:str
    ph:int
    dims:tuple
    cat:str
    patient:str=''
    stage:str=STAGES[0]
    manual:bool=False
    exact:object=None
    near:object=None
    conflict:object=None
    features:object=None
    date:str=''
    focus:float=0

def read(path,root):
    stat=path.stat()
    with Image.open(path) as im:
        if im.width*im.height>50000000:raise ValueError('> 50 MP')
        dims=im.size
        im.draft('RGB',(256,256))
        im.thumbnail((256,256))
        im=ImageOps.exif_transpose(im)
        ph=visual(im)
        from datetime import datetime
        date=str(im.getexif().get(36867) or im.getexif().get(306) or '')[:10].replace(':','-')
        if len(date)!=10:date=datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d')+'*'
        gray=np.array(im.convert('L').resize((128,128)))
        focus=float(cv2.Laplacian(gray,cv2.CV_32F).var())
        features=cv2.resize(gray,(16,16),interpolation=cv2.INTER_AREA).astype(np.float32).ravel()
        features-=features.mean()
        features/=max(1.,float(np.linalg.norm(features)))
    sha=digest(path)
    after=path.stat()
    if (stat.st_size,stat.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
        raise ValueError('changed')
    return Photo(path,after.st_size,sha,ph,dims,category(path.relative_to(root)),features=features,date=date,focus=focus)

def suggest(items):
    # Compare centered low-resolution intensity patterns to manually tagged examples.
    examples=defaultdict(dict)
    for p in items:
        if p.manual and p.cat!=UNKNOWN:examples[p.cat][p.sha]=p
    refs=[p for group in examples.values() for p in list(group.values())[:60]]
    if len(refs)<2:return
    matrix=np.stack([p.features for p in refs])
    for p in items:
        if p.manual or p.cat!=UNKNOWN:continue
        scores=matrix@p.features
        top=[i for i in np.argsort(-scores)[:4] if refs[i].sha!=p.sha]
        if len(top)>=2 and scores[top[1]]>.80 and refs[top[0]].cat==refs[top[1]].cat:
            if not any(refs[i].cat!=refs[top[0]].cat and scores[i]>scores[top[1]]-.06 for i in top):
                p.cat=refs[top[0]].cat

def classify(items):
    byhash={}
    names={}
    bands=defaultdict(list)
    for p in items:
        p.exact=p.near=p.conflict=None
        key=(p.path.name.casefold(),p.size)
        other=names.setdefault(key,p)
        first=byhash.setdefault((p.size,p.sha),p)
        if first is not p and equal(first.path,p.path):
            p.exact=first
        if other is not p and (other.sha!=p.sha or not equal(other.path,p.path)):
            p.conflict=other
            if not other.conflict:other.conflict=p
        if p.exact:continue
        best=6
        for shift in range(0,63,11):
            group=bands[shift,(p.ph>>shift)&2047]
            for candidate in reversed(group[-100:]):
                distance=(candidate.ph^p.ph).bit_count()
                if distance<best:
                    best=distance
                    p.near=candidate
                    if best==0:break
            group.append(p)
        if p.near and not p.near.near:p.near.near=p

def linked(path):
    return path.is_symlink() or getattr(path,'is_junction',lambda:False)()

def guard(root,path):
    path.relative_to(root)
    if '..' in path.parts or path.resolve()!=path or linked(path):
        raise ValueError('Недопустимый путь или ссылка.')
    if not path.resolve().is_relative_to(root):raise ValueError('За пределами архива.')

def relocate(root,p,restore=False):
    root=root.resolve()
    keeper=p.exact
    if any(part.casefold()==BIN.casefold() for part in p.path.relative_to(root).parts):raise ValueError('Путь карантина недопустим.')
    if not restore and keeper is None:raise ValueError('Нет подтверждённой копии.')
    target=root/BIN/p.path.relative_to(root)
    src,dst=(target,p.path) if restore else (p.path,target)
    for path in (src,dst):guard(root,path)
    if os.path.lexists(dst):raise FileExistsError('Место занято. Перезапись запрещена.')
    if not src.is_file() or digest(src)!=p.sha:raise ValueError('Файл изменился. Повторите сканирование.')
    if not restore:
        guard(root,keeper.path)
        if os.path.samefile(keeper.path,src) or digest(keeper.path)!=keeper.sha or not equal(src,keeper.path):
            raise ValueError('Содержимое отличается или это ссылка. Перемещение отменено.')
    dst.parent.mkdir(parents=True,exist_ok=True)
    guard(root,dst)
    if os.name=='nt':
        os.rename(src,dst)  # Windows never replaces existing destinations
    else:
        os.link(src,dst)
        src.unlink()

def paths(root,errors):
    for folder,dirs,files in os.walk(root,onerror=lambda e:errors.append(str(e.filename))):
        parent=Path(folder)
        dirs[:]=sorted(d for d in dirs if d.casefold()!=BIN.casefold() and not linked(parent/d))
        for name in sorted(files):
            path=parent/name
            if path.suffix.lower() in FORMATS and not linked(path):yield path

def catalog():
    folder=Path(os.getenv('LOCALAPPDATA',str(Path.home())))/'PhotoPair'
    folder.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(folder/'catalog.sqlite')
    db.execute('CREATE TABLE IF NOT EXISTS tags(path TEXT, sha TEXT, cat TEXT, patient TEXT, stage TEXT, PRIMARY KEY(path,sha))')
    return db

def scan(root,events,stop):
    db=catalog()
    items=[]
    errors=[]
    try:
        for i,path in enumerate(paths(root,errors)):
            if stop.is_set():return
            if i%10==0:events.put(('progress',i))
            try:p=read(path,root)
            except (OSError,ValueError,Image.DecompressionBombError,cv2.error,SyntaxError):
                errors.append(str(path))
                continue
            row=db.execute('SELECT cat,patient,stage FROM tags WHERE path=? AND sha=?',(str(path),p.sha)).fetchone()
            if row:p.cat,p.patient,p.stage,p.manual=*row,True
            items.append(p)
        classify(items)
        suggest(items)
        if not stop.is_set():events.put(('done',(items,errors)))
    finally:db.close()

def worker(root,events,stop):
    try:scan(root,events,stop)
    except Exception as e:events.put(('error',str(e)))

class Archive:
    def __init__(self,win):
        self.win=win
        win.title('PhotoPair   /   Фотоархив   0.3')
        win.geometry('1200x795')
        win.minsize(950,670)
        self.items=[]
        self.view=[]
        self.root=None
        self.stop=threading.Event()
        self.events=queue.Queue()
        self.images=[]
        self.page=0
        self.errors=[]
        self.busy=False
        win.protocol('WM_DELETE_WINDOW',self.close)
        def row(bg='#edf4f3'):
            f=tk.Frame(win,bg=bg)
            f.pack(fill='x')
            return f
        def btn(f,title,fn):
            b=tk.Button(f,text=title,command=fn,relief='flat',bg='#006e68',fg='white',font=('Segoe UI',10),padx=10,pady=5)
            b.pack(side='left',padx=4,pady=5)
            return b
        def combo(f,values,w):
            obj=ttk.Combobox(f,values=values,width=w,state='readonly')
            obj.current(0)
            obj.pack(side='left',padx=4,pady=6)
            return obj
        top=row('#122f39')
        tk.Label(top,text='  PhotoPair    /    Архив   ',bg='#122f39',fg='white',font=('Segoe UI',15,'bold')).pack(side='left')
        btn(top,'Выбрать папку',self.open)
        btn(top,'Обновить',self.start)
        btn(top,'Стоп',self.cancel)
        btn(top,'Карантин',self.recover)
        btn(top,'Пропущено',self.skipped)
        self.note=tk.StringVar(value='Выберите папку. Сканирование не меняет исходные файлы.')
        tk.Label(row(),textvariable=self.note,bg='#edf4f3',fg='#133942',font=('Segoe UI',10),anchor='w',padx=10).pack(fill='x')
        f=row()
        self.mode=combo(f,MODES,43)
        self.filter=combo(f,['Все категории']+CATS,22)
        self.query=tk.StringVar()
        tk.Label(f,text='Поиск',bg='#edf4f3').pack(side='left')
        ttk.Entry(f,textvariable=self.query,width=22).pack(side='left')
        self.query.trace_add('write',lambda *_:self.refresh())
        for box in (self.mode,self.filter):box.bind('<<ComboboxSelected>>',lambda e:self.refresh())
        btn(f,'‹',lambda:self.jump(-1))
        btn(f,'›',lambda:self.jump(1))
        self.counter=tk.Label(f,bg='#edf4f3')
        self.counter.pack(side='left')
        table=row()
        self.tree=ttk.Treeview(table,columns=('file','cat','code','stage','date','size','match'),show='headings',height=8)
        for col,title,width in zip(self.tree['columns'],('Путь','Категория','Код','Этап','Дата','Размер','Проверка'),(233,153,78,115,97,78,180)):
            self.tree.heading(col,text=title)
            self.tree.column(col,width=width,minwidth=45)
        scroll=ttk.Scrollbar(table,command=self.tree.yview)
        scroll.pack(side='right',fill='y')
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(fill='x')
        self.tree.bind('<<TreeviewSelect>>',self.select)
        f=row()
        self.cat=combo(f,CATS,21)
        tk.Label(f,text='Код без ФИО',bg='#edf4f3').pack(side='left')
        self.code=ttk.Entry(f,width=13)
        self.code.pack(side='left')
        self.stage=combo(f,STAGES,17)
        btn(f,'Сохранить метки',self.tag)
        btn(f,'Открыть пару',self.editor)
        self.move=btn(f,'В карантин',self.quarantine)
        self.move.config(state='disabled')
        self.info=tk.StringVar(value='Категория со знаком ? предложена по папке или имени. Код пациента задаётся вручную.')
        tk.Label(row(),textvariable=self.info,bg='#edf4f3',fg='#005e57',pady=4).pack()
        self.preview=tk.Canvas(win,bg='#122f39',highlightthickness=0)
        self.preview.pack(fill='both',expand=True)
        self.preview.bind('<Configure>',lambda e:self.paint())
        self.current=self.peer=None
        win.after(150,self.poll)

    def close(self):
        self.stop.set()
        self.win.destroy()

    def open(self):
        if self.busy:return
        folder=filedialog.askdirectory(parent=self.win)
        if folder:
            candidate=Path(folder).resolve()
            if any(part.casefold()==BIN.casefold() for part in candidate.parts):
                return messagebox.showwarning('Карантин','Выберите корневую папку архива.')
            self.root=candidate
            self.start()

    def start(self):
        if self.busy or not self.root:return
        self.busy=True
        self.stop=threading.Event()
        self.events=queue.Queue()
        self.items=[]
        self.errors=[]
        self.refresh()
        self.note.set('Чтение файлов…')
        threading.Thread(target=worker,args=(self.root,self.events,self.stop),daemon=True).start()

    def cancel(self):
        if self.busy:
            self.stop.set()
            self.events=queue.Queue()
            self.busy=False
            self.note.set('Сканирование остановлено. Файлы не изменены.')

    def poll(self):
        while not self.events.empty():
            kind,data=self.events.get_nowait()
            if kind=='progress':self.note.set(f'Проверено файлов: {data}. Читаю содержимое…')
            elif kind=='error':
                self.busy=False
                self.note.set('Ошибка сканирования: '+data)
            else:
                self.busy=False
                self.items,self.errors=data
                matches=[p for p in self.items if p.exact]
                self.note.set(f'Фото: {len(self.items)}    •    Точные копии: {len(matches)}    •    Объём копий: {sum(p.size for p in matches)/1048576:.1f} МБ    •    Пропущено: {len(self.errors)}    •    {self.root}')
                self.refresh()
        self.win.after(150,self.poll)

    def skipped(self):
        messagebox.showinfo('Пропущенные файлы и папки',('Первые 30 путей:\n'+'\n'.join(self.errors[:30])) if self.errors else 'Список пуст. Неподдерживаемые расширения не учитываются.',parent=self.win)

    def jump(self,n):
        self.page=max(0,min(max(0,(len(self.view)-1)//500),self.page+n))
        self.refresh(False)

    def refresh(self,reset=True):
        if reset:
            self.page=0
            mode=self.mode.current()
            term=self.query.get().casefold()
            self.view=[p for p in self.items if (True,p.exact,p.near,p.conflict)[mode]
                       and (not self.filter.current() or self.filter.get()==p.cat)
                       and term in f'{p.path} {p.patient} {p.stage} {p.date}'.casefold()]
        self.tree.delete(*self.tree.get_children())
        self.current=self.peer=None
        self.move.config(state='disabled')
        self.preview.delete('all')
        self.images=[]
        self.info.set('Выберите строку. Знак ? означает подсказку по пути или примерам. Дата со * — изменение файла.')
        self.counter.config(text=f'{self.page+1} / {max(1,(len(self.view)+499)//500)} • {len(self.view)}')
        for i in range(self.page*500,min(len(self.view),(self.page+1)*500)):
            p=self.view[i]
            status='Имя совпало, байты разные' if p.conflict else 'Точная копия' if p.exact else 'Похожий кадр' if p.near else ''
            self.tree.insert('', 'end', iid=str(i),values=(str(p.path.relative_to(self.root)),p.cat+('' if p.manual else ' ?'),p.patient,p.stage,p.date,f'{p.size/1024:.1f} КБ',status))

    def select(self,event):
        ids=self.tree.selection()
        if not ids:return
        p=self.view[int(ids[0])]
        self.current=p
        self.peer=(p.conflict or p.exact or p.near,p.exact,p.near,p.conflict)[self.mode.current()]
        self.cat.set(p.cat)
        self.code.delete(0,'end')
        self.code.insert(0,p.patient)
        self.stage.set(p.stage)
        eligible=self.mode.current()==1 and p.exact and len(ids)==1
        self.move.config(state='normal' if eligible else 'disabled')
        label='Точная копия. Справа остающийся файл.' if self.peer and self.peer is p.exact else 'Разные файлы. Сходство не подтверждает личность.' if self.peer else 'Второй снимок можно выбрать с Ctrl.'
        if len(ids)>1:self.peer=self.view[int(ids[1])]
        self.info.set(label if len(ids)==1 else f'Выбрано {len(ids)}. Метки применятся ко всем. Показаны первые два.')
        self.paint()

    def paint(self):
        c=self.preview
        c.delete('all')
        self.images=[]
        if not self.current:return
        w,h=c.winfo_width()//2,c.winfo_height()
        if h<95:return
        for i,p in enumerate((self.current,self.peer)):
            if not p:continue
            x=w*i+w//2
            c.create_text(x,24,text=str(p.path.relative_to(self.root)),fill='white',width=w-20)
            try:
                with Image.open(p.path) as src:
                    if src.width*src.height>50000000:raise ValueError()
                    src.thumbnail((w-20,h-85))
                    im=ImageOps.exif_transpose(src)
                    im.thumbnail((w-20,h-85))
                    ref=ImageTk.PhotoImage(im)
                self.images.append(ref)
                c.create_image(x,h//2+10,image=ref)
                c.create_text(x,h-14,text=f'{p.dims[0]} × {p.dims[1]}    /    {p.size:,} байт    /    Контраст границ {p.focus:.0f}',fill='#cce5df')
            except Exception:c.create_text(x,h//2,text='Не удалось прочитать файл',fill='white')

    def tag(self):
        ids=self.tree.selection()
        if not ids:return
        code=self.code.get().strip()
        if len(code)>32:return messagebox.showwarning('Код','Не более 32 символов.')
        if len(ids)>1 and not messagebox.askyesno('Метки',f'Заменить категорию, код и этап у {len(ids)} снимков?'):return
        chosen=[self.view[int(i)] for i in ids]
        values=(self.cat.get(),code,self.stage.get())
        db=catalog()
        try:
            with db:db.executemany('INSERT OR REPLACE INTO tags VALUES (?,?,?,?,?)',[(str(p.path),p.sha,*values) for p in chosen])
        finally:db.close()
        for p in chosen:p.cat,p.patient,p.stage,p.manual=*values,True
        self.refresh()
        self.info.set("Метки сохранены. Нажмите «Обновить» для поиска похожих примеров.")

    def editor(self):
        ids=self.tree.selection()
        if len(ids)!=2:return messagebox.showinfo('Редактор','Выделите две строки с Ctrl.')
        a,b=[self.view[int(i)] for i in ids]
        if a.patient and b.patient and a.patient!=b.patient:return messagebox.showwarning('Разные коды','Сверьте коды пациентов.')
        answer=messagebox.askyesnocancel('Порядок кадров',f'Проверили принадлежность снимков одному пациенту?\n\nДо: {a.path.relative_to(self.root)}\nПосле: {b.path.relative_to(self.root)}\n\nДа — открыть. Нет — поменять местами. Отмена — вернуться.')
        if answer is None:return
        from photopair import App,read_photo
        try:images=[read_photo(p.path) for p in (a,b)]
        except Exception as e:return messagebox.showerror('Редактор',str(e))
        editor=App(tk.Toplevel(self.win))
        editor.photos=images if answer else images[::-1]
        editor.reset()

    def quarantine(self):
        p=self.current
        if not p or self.mode.current()!=1 or not p.exact or len(self.tree.selection())!=1:return
        if not messagebox.askyesno('Перенести одну копию?',f'В карантин: {p.path}\n\nОстанется: {p.exact.path}\n\nДаже одинаковые снимки могут быть нужны в обеих папках. Проверьте назначение файлов.',default='no'):return
        try:relocate(self.root,p)
        except Exception as e:messagebox.showerror('Перенос отменён',str(e))
        self.start()

    def recover(self):
        if not self.root or self.busy:return
        folder=self.root/BIN
        if not folder.is_dir() or linked(folder):return messagebox.showinfo('Карантин','Карантин пуст.')
        name=filedialog.askopenfilename(initialdir=folder,parent=self.win)
        if not name:return
        try:
            path=Path(name)
            guard(folder,path)
            dest=self.root/path.relative_to(folder)
            if not messagebox.askyesno('Восстановление',f'Вернуть файл в {dest}?'):return
            relocate(self.root,Photo(dest,0,digest(path),0,(),UNKNOWN),True)
        except Exception as e:return messagebox.showerror('Восстановление отменено',str(e))
        self.start()

if __name__=='__main__':
    root=tk.Tk()
    Archive(root)
    root.mainloop()
